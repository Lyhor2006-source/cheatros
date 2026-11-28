#pragma once

#include "MachMemory.h"
#include <atomic>
#include <functional>
#include <memory>
#include <vector>

namespace GuardedRecoil {

struct Access {
    std::function<bool(uintptr_t, void*, size_t)> read;
    std::function<bool(uintptr_t, const void*, size_t)> write;
    std::function<bool(uintptr_t, size_t)> eligible;
};

Access CurrentProcess();

struct Match { uintptr_t target = 0, marker = 0; };
struct Result {
    size_t matched = 0, applied = 0, restored = 0, retired = 0, failed = 0;
    bool cancelled = false;
};

std::vector<Match> Scan(const std::vector<MachMemory::MemoryRegion>& regions,
                        const Access& access, const std::atomic<bool>& wanted);

// Owned by the existing serial memory worker; no calls from the render thread.
class Controller {
public:
    explicit Controller(Access access = CurrentProcess());
    ~Controller();
    Result Apply(const std::vector<MachMemory::MemoryRegion>& regions,
                 const std::atomic<bool>& wanted, double reduction = 1.0);
    Result Restore();
    size_t Count() const;
private:
    struct Patch;
    Access access_;
    std::vector<std::unique_ptr<Patch>> patches_;
};

} // namespace GuardedRecoil
