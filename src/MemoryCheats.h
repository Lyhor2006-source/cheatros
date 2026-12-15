#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace Poseidon {

enum class MemoryFeature : int {
    AutoScope     = 6,
    NoRecoil      = 8,
    Speed         = 11,
    FastParachute = 15,
};

struct MemoryPatchRecord {
    uintptr_t address = 0;
    std::vector<uint8_t> originalBytes;
    std::vector<uint8_t> patchedBytes;
};

struct FeatureStatus {
    bool active = false;
    bool scanning = false;
    size_t matchedCount = 0;
    std::string message;
};

class MemoryCheats {
public:
    static MemoryCheats& Instance();

    static bool ReadMemory(uintptr_t addr, void* outBuf, size_t len);
    static bool WriteMemory(uintptr_t addr, const void* data, size_t len);

    void SyncFromConfig();
    FeatureStatus GetStatus(MemoryFeature feat) const;
    void RestoreAll();

private:
    MemoryCheats() = default;
    bool ApplyOrRestore(MemoryFeature feat, bool enable, float param);

    std::vector<MemoryPatchRecord> records_[24];
    FeatureStatus status_[24];
};

} // namespace Poseidon
