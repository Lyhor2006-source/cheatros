#include "GuardedRecoil.h"
#include <cassert>
#include <cstring>
#include <iostream>
#include <vector>

namespace {
struct Fixture {
    std::vector<unsigned char> bytes = std::vector<unsigned char>(2 * 65536 + 2048, 0x55);
    bool failWrite = false, ignoreWrite = false;
    size_t writes = 0, protectedReads = 0;
    std::atomic<bool>* cancelOnWrite = nullptr;
    uintptr_t base() const { return reinterpret_cast<uintptr_t>(bytes.data()); }
    bool inside(uintptr_t address, size_t size) const {
        return address >= base() && address - base() <= bytes.size() && size <= bytes.size() - (address - base());
    }
    void put(size_t offset, double value) { std::memcpy(bytes.data() + offset, &value, sizeof(value)); }
    double get(size_t offset) const { double value = 0; std::memcpy(&value, bytes.data() + offset, sizeof(value)); return value; }
    std::vector<MachMemory::MemoryRegion> regions() const { return {{base(),base()+bytes.size(),3}}; }
    GuardedRecoil::Access access() {
        return {
            [this](uintptr_t address, void* out, size_t size) {
                if (!inside(address,size)) return false;
                if (size > 8) {
                    assert(MachMemory::IsRangeProtected(reinterpret_cast<uintptr_t>(out),size));
                    ++protectedReads;
                }
                std::memcpy(out,reinterpret_cast<const void*>(address),size);
                return true;
            },
            [this](uintptr_t address, const void* data, size_t size) {
                if (!inside(address,size) || failWrite || MachMemory::IsRangeProtected(address,size)) return false;
                if (!ignoreWrite) std::memcpy(reinterpret_cast<void*>(address),data,size);
                ++writes;
                if (cancelOnWrite) cancelOnWrite->store(false);
                return true;
            },
            [this](uintptr_t address,size_t size) { return inside(address,size); }
        };
    }
};
}

int main() {
    std::atomic<bool> wanted{true};
    {
        Fixture f;
        f.put(65532,30000000.0); // Marker straddles a read-chunk boundary.
        f.put(65532-512,1.0);
        f.put(65532+512,1.0+5e-7);
        f.put(65532+528,1.0);
        const auto matches=GuardedRecoil::Scan(f.regions(),f.access(),wanted);
        assert(matches.size()==2 && f.protectedReads>0);
        assert(matches[0].target==f.base()+65532-512);
        assert(matches[1].target==f.base()+65532+512);
    }
    {
        Fixture f;
        f.put(1024,30000000.0);
        f.put(1000,1.0+2e-6); // The removed 0.01 matcher incorrectly accepted this.
        assert(GuardedRecoil::Scan(f.regions(),f.access(),wanted).empty());
        f.put(1000,1.0);
        f.put(1024,30000000.0+2e-6);
        assert(GuardedRecoil::Scan(f.regions(),f.access(),wanted).empty());
        f.put(1024,30000000.0);
        {
            MachMemory::ProtectedRange guard(f.bytes.data()+1004,4); // Partial overlap protects the whole candidate.
            assert(GuardedRecoil::Scan(f.regions(),f.access(),wanted).empty());
        }
        {
            MachMemory::ProtectedRange guard(f.bytes.data()+1024,8);
            assert(GuardedRecoil::Scan(f.regions(),f.access(),wanted).empty());
        }
        assert(GuardedRecoil::Scan(f.regions(),f.access(),wanted).size()==1);
        // Do not form a group across two separate VM regions.
        std::vector<MachMemory::MemoryRegion> split={{f.base(),f.base()+1016,3},{f.base()+1016,f.base()+f.bytes.size(),3}};
        assert(GuardedRecoil::Scan(split,f.access(),wanted).empty());
    }
    {
        Fixture f;
        f.put(1000,1.0); f.put(1024,30000000.0); f.put(1048,30000000.0);
        GuardedRecoil::Controller controller(f.access());
        for (int cycle=0;cycle<100;++cycle) {
            const auto result=controller.Apply(f.regions(),wanted);
            assert(result.matched==1 && result.applied==1 && controller.Count()==1 && f.get(1000)==0);
            const auto restore=controller.Restore();
            assert(restore.restored==1 && controller.Count()==0 && f.get(1000)==1);
        }
        controller.Apply(f.regions(),wanted);
        f.put(1000,0.5); // Game/new allocation takes ownership; never overwrite it on disable.
        assert(controller.Restore().retired==1 && f.get(1000)==0.5);
        f.put(1000,1.0);
        controller.Apply(f.regions(),wanted);
        f.put(1024,0); f.put(1048,0); // Marker/owner has disappeared.
        assert(controller.Restore().retired==1 && f.get(1000)==0);
    }
    {
        Fixture f;
        f.put(1000,1); f.put(1024,30000000);
        GuardedRecoil::Controller controller(f.access());
        f.failWrite=true;
        assert(controller.Apply(f.regions(),wanted).failed==1 && controller.Count()==0 && f.get(1000)==1);
        f.failWrite=false; f.ignoreWrite=true;
        assert(controller.Apply(f.regions(),wanted).failed==1 && controller.Count()==0 && f.get(1000)==1);
        assert(controller.Restore().retired==1);
        f.ignoreWrite=false;
        controller.Apply(f.regions(),wanted);
        f.failWrite=true;
        assert(controller.Restore().failed==1 && controller.Count()==1);
        f.failWrite=false;
        assert(controller.Restore().restored==1 && controller.Count()==0);
    }
    {
        Fixture f;
        f.put(1000,1); f.put(1024,30000000);
        f.cancelOnWrite=&wanted;
        GuardedRecoil::Controller controller(f.access());
        const auto result=controller.Apply(f.regions(),wanted);
        assert(result.cancelled && result.restored==1 && controller.Count()==0 && f.get(1000)==1);
        const auto writes=f.writes;
        controller.Apply(f.regions(),wanted);
        assert(f.writes==writes);
        wanted.store(true);
    }
    {
        Fixture f;
        const double original=1.0+5e-7;
        f.put(1000,original); f.put(1024,30000000);
        GuardedRecoil::Controller controller(f.access());
        // Retune tracked allocations directly; never multiply an already reduced value.
        for (int cycle=0;cycle<100;++cycle) {
            for (double strength : {0.5,0.75,1.0,0.75,0.5}) {
                controller.Apply(f.regions(),wanted,strength);
                assert(controller.Count()==1 && f.get(1000)==original*(1-strength));
                const auto writes=f.writes;
                controller.Apply(f.regions(),wanted,strength);
                assert(f.writes==writes); // An unchanged preset needs no rewrite.
            }
        }
        assert(controller.Restore().restored==1 && f.get(1000)==original);
        controller.Apply(f.regions(),wanted,0.5);
        f.failWrite=true;
        assert(controller.Apply(f.regions(),wanted,0.75).failed==1 && f.get(1000)==original*0.5);
        f.failWrite=false;
        assert(controller.Restore().restored==1 && f.get(1000)==original);
        controller.Apply(f.regions(),wanted,0.5);
        f.put(1000,0.3); // A game-owned change prevents a strength update or restore.
        assert(controller.Apply(f.regions(),wanted,0.75).retired==1 && f.get(1000)==0.3);
        assert(controller.Restore().restored==0 && f.get(1000)==0.3);
        f.put(1000,original);
        controller.Apply(f.regions(),wanted,0.5);
        f.cancelOnWrite=&wanted;
        const auto cancelled=controller.Apply(f.regions(),wanted,0.75);
        assert(cancelled.cancelled && cancelled.restored==1 && f.get(1000)==original);
        wanted.store(true);
    }
#if defined(__APPLE__)
    {
        Fixture f;
        f.put(1000,1); f.put(1024,30000000);
        assert(MachMemory::IsHeapAddressWritable(f.base()+1000,8));
        GuardedRecoil::Controller controller;
        assert(controller.Apply(f.regions(),wanted).applied==1 && f.get(1000)==0);
        assert(controller.Restore().restored==1 && f.get(1000)==1);
        assert(controller.Apply(f.regions(),wanted,0.5).applied==1 && f.get(1000)==0.5);
        assert(controller.Apply(f.regions(),wanted,0.75).applied==1 && f.get(1000)==0.25);
        assert(controller.Apply(f.regions(),wanted,1.0).applied==1 && f.get(1000)==0);
        assert(controller.Restore().restored==1 && f.get(1000)==1);
        const double zero=0;
        MachMemory::ProtectedRange guard(f.bytes.data()+1000,8);
        assert(!MachMemory::WriteMemory(f.base()+1000,&zero,8) && f.get(1000)==1);
    }
#endif
    std::cout << "guarded recoil: strict signature, exclusions, 100 cycles, live Low/Normal/Strong transitions, restoration, failures and cancellation passed\n";
}
