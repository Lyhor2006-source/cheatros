#include "GuardedRecoil.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include <limits>
#include <utility>

namespace GuardedRecoil {
namespace {
constexpr size_t kChunk = 65536;
constexpr size_t kSpan = 512;
constexpr double kTolerance = 1e-6;

bool Near(double value, double expected) {
    return std::isfinite(value) && std::fabs(value - expected) <= kTolerance;
}

bool Allowed(const Access& access, uintptr_t address) {
    return address && address <= std::numeric_limits<uintptr_t>::max() - sizeof(double) &&
           !MachMemory::IsRangeProtected(address, sizeof(double)) &&
           access.eligible && access.eligible(address, sizeof(double));
}

bool Read(const Access& access, uintptr_t address, double& value) {
    return Allowed(access, address) && access.read && access.read(address, &value, sizeof(value));
}

bool Marker(const Access& access, const Match& match) {
    const uintptr_t distance = match.target > match.marker ? match.target - match.marker : match.marker - match.target;
    double marker = 0;
    return distance <= kSpan && Read(access, match.marker, marker) && Near(marker, 30000000.0);
}
}

Access CurrentProcess() {
    return {MachMemory::ReadMemory, MachMemory::WriteMemory, MachMemory::IsHeapAddressWritable};
}

std::vector<Match> Scan(const std::vector<MachMemory::MemoryRegion>& regions,
                        const Access& access, const std::atomic<bool>& wanted) {
    std::vector<Match> matches;
    if (!access.read || !access.eligible) return matches;
    // The Smooth dylib uses a protected stack buffer, not a heap copy of game
    // memory that can itself become a numerical search result.
    std::array<unsigned char, kChunk + 2 * kSpan + sizeof(double)> buffer{};
    MachMemory::ProtectedRange protect(buffer.data(), buffer.size());
    for (const auto& region : regions) {
        if (region.end <= region.start || region.end - region.start < sizeof(double)) continue;
        for (uintptr_t core = region.start; core < region.end;) {
            if (!wanted.load(std::memory_order_relaxed)) return {};
            const size_t length = static_cast<size_t>(std::min<uintptr_t>(kChunk, region.end - core));
            const size_t prefix = static_cast<size_t>(std::min<uintptr_t>(kSpan, core - region.start));
            const uintptr_t begin = core - prefix;
            const size_t suffix = static_cast<size_t>(std::min<uintptr_t>(kSpan + sizeof(double), region.end - core - length));
            const size_t readSize = prefix + length + suffix;
            if (access.read(begin, buffer.data(), readSize)) {
                size_t offset = prefix + static_cast<size_t>((4 - (core & 3)) & 3);
                for (; offset < prefix + length && offset + sizeof(double) <= readSize; offset += 4) {
                    double marker = 0;
                    std::memcpy(&marker, buffer.data() + offset, sizeof(marker));
                    if (!Near(marker, 30000000.0) || !Allowed(access, begin + offset)) continue;
                    size_t first = offset > kSpan ? offset - kSpan : 0;
                    first += static_cast<size_t>((4 - ((begin + first) & 3)) & 3);
                    const size_t last = std::min(readSize - sizeof(double), offset + kSpan);
                    for (size_t candidate = first; candidate <= last; candidate += 4) {
                        double value = 0;
                        std::memcpy(&value, buffer.data() + candidate, sizeof(value));
                        if (Near(value, 1.0) && Allowed(access, begin + candidate)) {
                            matches.push_back({begin + candidate, begin + offset});
                        }
                    }
                }
            }
            core += length;
        }
    }
    std::sort(matches.begin(), matches.end(), [](const Match& a, const Match& b) {
        if (a.target != b.target) return a.target < b.target;
        const auto da = a.target > a.marker ? a.target - a.marker : a.marker - a.target;
        const auto db = b.target > b.marker ? b.target - b.marker : b.marker - b.target;
        return da < db;
    });
    matches.erase(std::unique(matches.begin(), matches.end(), [](const Match& a, const Match& b) {
        return a.target == b.target;
    }), matches.end());
    return matches;
}

struct Controller::Patch {
    Match match{};
    double original = 0;
    double written = 0;
    bool verified = false;
    MachMemory::ProtectedRange protection;
    Patch() : protection(this, sizeof(*this)) {}
    ~Patch() {
        // Do not leave a floating-point search term behind in freed storage.
        volatile unsigned char* bytes = reinterpret_cast<volatile unsigned char*>(&original);
        for (size_t i = 0; i < sizeof(original); ++i) bytes[i] = 0;
        bytes = reinterpret_cast<volatile unsigned char*>(&written);
        for (size_t i = 0; i < sizeof(written); ++i) bytes[i] = 0;
    }
};

Controller::Controller(Access access) : access_(std::move(access)) {}
Controller::~Controller() = default;

size_t Controller::Count() const {
    return static_cast<size_t>(std::count_if(patches_.begin(), patches_.end(),
        [](const std::unique_ptr<Patch>& patch) { return patch->verified; }));
}

Result Controller::Apply(const std::vector<MachMemory::MemoryRegion>& regions,
                          const std::atomic<bool>& wanted, double reduction) {
    Result result;
    reduction = std::isfinite(reduction) ? std::clamp(reduction, 0.0, 1.0) : 1.0;
    auto writePatch = [&](Patch& patch) {
        patch.verified = false;
        const double desired = patch.original * (1.0 - reduction);
        double confirm = 0;
        if (!Read(access_, patch.match.target, confirm) ||
                std::memcmp(&confirm, &patch.written, sizeof(confirm)) || !Marker(access_, patch.match) ||
                !wanted.load(std::memory_order_relaxed)) return false;
        if (!access_.write || !Allowed(access_, patch.match.target) ||
                !access_.write(patch.match.target, &desired, sizeof(desired))) {
            ++result.failed;
            return false;
        }
        patch.written = desired;
        double readback = 0;
        if (Read(access_, patch.match.target, readback) &&
                std::memcmp(&readback, &patch.written, sizeof(readback)) == 0) {
            patch.verified = true;
            ++result.applied;
        } else {
            ++result.failed;
        }
        return true;
    };
    for (auto it = patches_.begin(); it != patches_.end();) {
        if (!wanted.load(std::memory_order_relaxed)) break;
        double value = 1;
        if (!Read(access_, (*it)->match.target, value) || !Marker(access_, (*it)->match) ||
            std::memcmp(&value, &(*it)->written, sizeof(value)) != 0) {
            ++result.retired;
            it = patches_.erase(it);
        } else {
            const double desired = (*it)->original * (1.0 - reduction);
            if (std::memcmp(&desired, &(*it)->written, sizeof(desired)) == 0) (*it)->verified = true;
            else writePatch(**it);
            ++it;
        }
    }
    const auto matches = Scan(regions, access_, wanted);
    result.matched = matches.size();
    for (const auto& match : matches) {
        if (!wanted.load(std::memory_order_relaxed)) break;
        if (std::any_of(patches_.begin(), patches_.end(), [&](const std::unique_ptr<Patch>& patch) {
            return patch->match.target == match.target;
        })) continue;
        double current = 0;
        if (!Read(access_, match.target, current) || !Near(current, 1.0) || !Marker(access_, match)) continue;
        auto patch = std::make_unique<Patch>();
        patch->match = match;
        patch->original = current;
        patch->written = current;
        // Recheck both the target and the group marker immediately before write.
        double confirm = 0;
        if (!Read(access_, match.target, confirm) || std::memcmp(&current, &confirm, sizeof(current)) ||
            !Marker(access_, match) || !wanted.load(std::memory_order_relaxed)) continue;
        // Track the backup before writing so a failed verification is still restorable.
        patches_.push_back(std::move(patch));
        if (!writePatch(*patches_.back())) {
            patches_.pop_back();
        }
    }
    if (!wanted.load(std::memory_order_relaxed)) {
        result.cancelled = true;
        const auto restore = Restore();
        result.restored += restore.restored;
        result.retired += restore.retired;
        result.failed += restore.failed;
    }
    return result;
}

Result Controller::Restore() {
    Result result;
    for (auto it = patches_.begin(); it != patches_.end();) {
        const auto& patch = *it;
        double current = 1;
        if (!Read(access_, patch->match.target, current) || !Marker(access_, patch->match) ||
            std::memcmp(&current, &patch->written, sizeof(current)) != 0) {
            // A retired/reused/changed address is no longer ours to restore.
            ++result.retired;
            it = patches_.erase(it);
            continue;
        }
        if (Allowed(access_, patch->match.target) && access_.write &&
            access_.write(patch->match.target, &patch->original, sizeof(patch->original))) {
            double verified = 0;
            if (Read(access_, patch->match.target, verified) &&
                std::memcmp(&verified, &patch->original, sizeof(verified)) == 0) {
                ++result.restored;
                it = patches_.erase(it);
                continue;
            }
        }
        ++result.failed;
        ++it;
    }
    return result;
}

} // namespace GuardedRecoil
