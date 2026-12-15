#include "MemoryCheats.h"
#include "CheatConfig.h"
#include "GuardedRecoil.h"
#include "MachMemory.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <mach/mach.h>
#include <mach/vm_map.h>
#include <mutex>
#include <vector>

namespace Poseidon {

namespace {

std::mutex gMemMtx;
GuardedRecoil::Controller gRecoilController;

struct VmRegion {
    vm_address_t start;
    vm_size_t size;
};

std::vector<VmRegion> EnumerateWritableRegions() {
    std::vector<VmRegion> regions;
    vm_address_t addr = 0;
    vm_size_t size = 0;
    natural_t depth = 0;

    while (true) {
        vm_region_submap_info_data_64_t info{};
        mach_msg_type_number_t count = VM_REGION_SUBMAP_INFO_COUNT_64;
        kern_return_t kr = vm_region_recurse_64(
            mach_task_self(), &addr, &size, &depth,
            reinterpret_cast<vm_region_recurse_info_t>(&info), &count);
        if (kr != KERN_SUCCESS) break;

        if (info.is_submap) {
            depth++;
            continue;
        }

        const bool rw = (info.protection & (VM_PROT_READ | VM_PROT_WRITE)) == (VM_PROT_READ | VM_PROT_WRITE);
        const bool exec = (info.protection & VM_PROT_EXECUTE) != 0;
        if (rw && !exec && size >= 4096 && size <= (64ULL * 1024 * 1024)) {
            regions.push_back({addr, size});
        }
        addr += size;
    }
    return regions;
}

template <typename T>
std::vector<uintptr_t> ScanNearPair(T anchorVal, T targetVal, size_t windowBytes, size_t maxMatches = 64) {
    std::vector<uintptr_t> hits;
    auto regions = EnumerateWritableRegions();
    constexpr size_t kChunk = 256 * 1024;
    std::vector<uint8_t> buf(kChunk + windowBytes);

    for (const auto& reg : regions) {
        for (vm_size_t off = 0; off < reg.size; off += kChunk) {
            size_t toRead = std::min<size_t>(buf.size(), static_cast<size_t>(reg.size - off));
            if (toRead < sizeof(T) * 2) continue;
            if (!MemoryCheats::ReadMemory(static_cast<uintptr_t>(reg.start + off), buf.data(), toRead)) {
                continue;
            }
            const size_t step = alignof(T) >= 4 ? 4 : 1;
            const size_t limit = std::min<size_t>(kChunk, toRead - sizeof(T));
            for (size_t i = 0; i <= limit; i += step) {
                T v{};
                std::memcpy(&v, buf.data() + i, sizeof(T));
                if (v != anchorVal) continue;

                const size_t end = std::min<size_t>(toRead - sizeof(T), i + windowBytes);
                for (size_t j = i + sizeof(T); j <= end; j += step) {
                    T tv{};
                    std::memcpy(&tv, buf.data() + j, sizeof(T));
                    if (tv == targetVal) {
                        hits.push_back(static_cast<uintptr_t>(reg.start + off + j));
                        if (hits.size() >= maxMatches) return hits;
                    }
                }
            }
        }
    }
    return hits;
}

} // namespace

MemoryCheats& MemoryCheats::Instance() {
    static MemoryCheats inst;
    return inst;
}

bool MemoryCheats::ReadMemory(uintptr_t addr, void* outBuf, size_t len) {
    if (!addr || !outBuf || len == 0) return false;
    vm_size_t outSize = 0;
    kern_return_t kr = vm_read_overwrite(mach_task_self(),
                                         static_cast<vm_address_t>(addr),
                                         static_cast<vm_size_t>(len),
                                         reinterpret_cast<vm_address_t>(outBuf),
                                         &outSize);
    return kr == KERN_SUCCESS && outSize == len;
}

bool MemoryCheats::WriteMemory(uintptr_t addr, const void* data, size_t len) {
    if (!addr || !data || len == 0) return false;
    kern_return_t kr = vm_write(mach_task_self(),
                                static_cast<vm_address_t>(addr),
                                reinterpret_cast<vm_offset_t>(data),
                                static_cast<mach_msg_type_number_t>(len));
    if (kr == KERN_SUCCESS) return true;

    vm_address_t page = addr & ~(vm_page_size - 1);
    vm_size_t span = ((addr + len + vm_page_size - 1) & ~(vm_page_size - 1)) - page;
    kr = vm_protect(mach_task_self(), page, span, FALSE, VM_PROT_READ | VM_PROT_WRITE);
    if (kr != KERN_SUCCESS) return false;
    kr = vm_write(mach_task_self(),
                  static_cast<vm_address_t>(addr),
                  reinterpret_cast<vm_offset_t>(data),
                  static_cast<mach_msg_type_number_t>(len));
    return kr == KERN_SUCCESS;
}

bool MemoryCheats::ApplyOrRestore(MemoryFeature feat, bool enable, float param) {
    const int idx = static_cast<int>(feat);
    if (idx < 0 || idx >= 24) return false;

    std::lock_guard<std::mutex> lock(gMemMtx);
    auto& recs = records_[idx];
    auto& st   = status_[idx];

    if (feat == MemoryFeature::NoRecoil) {
        if (!enable) {
            gRecoilController.Restore();
            st.active = false;
            st.matchedCount = 0;
            st.message = "OFF";
            return true;
        }
        st.scanning = true;
        std::atomic<bool> wanted{true};
        auto regions = MachMemory::QueryAllWritableRegions();
        auto res = gRecoilController.Apply(regions, wanted, 1.0);
        st.scanning = false;
        st.matchedCount = gRecoilController.Count();
        st.active = st.matchedCount > 0 || res.applied > 0;
        st.message = st.active ? "ACTIVE" : "Waiting for weapon";
        return st.active;
    }

    for (const auto& r : recs) {
        if (!r.originalBytes.empty()) {
            WriteMemory(r.address, r.originalBytes.data(), r.originalBytes.size());
        }
    }
    recs.clear();

    if (!enable) {
        st.active = false;
        st.matchedCount = 0;
        st.message = "OFF";
        return true;
    }

    st.scanning = true;

    if (feat == MemoryFeature::Speed) {
        double anchor = -2000.0;
        double target = 1.1;
        double newVal = static_cast<double>(param < 1.4f ? 1.4f : param);
        auto hits = ScanNearPair<double>(anchor, target, 0x100);
        for (uintptr_t addr : hits) {
            MemoryPatchRecord rec;
            rec.address = addr;
            rec.originalBytes.resize(sizeof(double));
            rec.patchedBytes.resize(sizeof(double));
            std::memcpy(rec.originalBytes.data(), &target, sizeof(double));
            std::memcpy(rec.patchedBytes.data(), &newVal, sizeof(double));
            if (WriteMemory(addr, &newVal, sizeof(double))) {
                recs.push_back(std::move(rec));
            }
        }
        st.active = !recs.empty();
        st.matchedCount = recs.size();
        if (st.active) {
            char buf[64];
            std::snprintf(buf, sizeof(buf), "ACTIVE (%.1fx)", newVal);
            st.message = buf;
        } else {
            st.message = "Speed target not found";
        }
    } else if (feat == MemoryFeature::FastParachute) {
        int32_t anchor = 0xA000;
        int32_t target = 2000;
        int32_t newVal = 60;
        auto hits = ScanNearPair<int32_t>(anchor, target, 0x200);
        for (uintptr_t addr : hits) {
            MemoryPatchRecord rec;
            rec.address = addr;
            rec.originalBytes.resize(sizeof(int32_t));
            rec.patchedBytes.resize(sizeof(int32_t));
            std::memcpy(rec.originalBytes.data(), &target, sizeof(int32_t));
            std::memcpy(rec.patchedBytes.data(), &newVal, sizeof(int32_t));
            if (WriteMemory(addr, &newVal, sizeof(int32_t))) {
                recs.push_back(std::move(rec));
            }
        }
        st.active = !recs.empty();
        st.matchedCount = recs.size();
        st.message = st.active ? "ACTIVE (60)" : "Parachute value not found";
    } else if (feat == MemoryFeature::AutoScope) {
        int32_t anchor = 0x500;
        int32_t target = 0x4E55;
        int32_t newVal = (static_cast<int>(param) == 0) ? 1271 : 1274;
        auto hits = ScanNearPair<int32_t>(anchor, target, 0x200);
        for (uintptr_t addr : hits) {
            MemoryPatchRecord rec;
            rec.address = addr;
            rec.originalBytes.resize(sizeof(int32_t));
            rec.patchedBytes.resize(sizeof(int32_t));
            std::memcpy(rec.originalBytes.data(), &target, sizeof(int32_t));
            std::memcpy(rec.patchedBytes.data(), &newVal, sizeof(int32_t));
            if (WriteMemory(addr, &newVal, sizeof(int32_t))) {
                recs.push_back(std::move(rec));
            }
        }
        st.active = !recs.empty();
        st.matchedCount = recs.size();
        st.message = st.active ? (newVal == 1271 ? "ACTIVE (Red Dot)" : "ACTIVE (X4)")
                               : "Waiting for weapon data";
    }

    st.scanning = false;
    return st.active;
}

void MemoryCheats::SyncFromConfig() {
    const auto& cfg = GetConfig();
    static bool lastSpeed = false, lastPara = false, lastScope = false, lastRecoil = false;
    static float lastSpeedVal = 1.4f;
    static int lastScopeMode = -1;

    if (cfg.memSpeed != lastSpeed || (cfg.memSpeed && std::fabs(cfg.memSpeedValue - lastSpeedVal) > 0.01f)) {
        ApplyOrRestore(MemoryFeature::Speed, cfg.memSpeed, cfg.memSpeedValue);
        lastSpeed = cfg.memSpeed;
        lastSpeedVal = cfg.memSpeedValue;
    }
    if (cfg.memFastParachute != lastPara) {
        ApplyOrRestore(MemoryFeature::FastParachute, cfg.memFastParachute, 60.0f);
        lastPara = cfg.memFastParachute;
    }
    if (cfg.memAutoScope != lastScope || (cfg.memAutoScope && cfg.memAutoScopeMode != lastScopeMode)) {
        ApplyOrRestore(MemoryFeature::AutoScope, cfg.memAutoScope, static_cast<float>(cfg.memAutoScopeMode));
        lastScope = cfg.memAutoScope;
        lastScopeMode = cfg.memAutoScopeMode;
    }
    if (cfg.memNoRecoil != lastRecoil) {
        ApplyOrRestore(MemoryFeature::NoRecoil, cfg.memNoRecoil, 1.0f);
        lastRecoil = cfg.memNoRecoil;
    }
}

FeatureStatus MemoryCheats::GetStatus(MemoryFeature feat) const {
    const int idx = static_cast<int>(feat);
    std::lock_guard<std::mutex> lock(gMemMtx);
    if (idx < 0 || idx >= 24) return {};
    return status_[idx];
}

void MemoryCheats::RestoreAll() {
    ApplyOrRestore(MemoryFeature::Speed, false, 1.0f);
    ApplyOrRestore(MemoryFeature::FastParachute, false, 0.0f);
    ApplyOrRestore(MemoryFeature::AutoScope, false, 0.0f);
    ApplyOrRestore(MemoryFeature::NoRecoil, false, 0.0f);
}

} // namespace Poseidon
