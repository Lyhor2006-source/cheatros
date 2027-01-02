// Objective-C++, 0xposeidon iOS arm64, direct-syscall anti-debug & Mach-O PKIT self-integrity.
#import "SelfIntegrity.h"
#include "ObfStr.h"
#import <CommonCrypto/CommonDigest.h>
#import <Foundation/Foundation.h>

#include <cstddef>
#include <cstdint>
#include <cstring>
#include <dlfcn.h>
#include <mach-o/dyld.h>
#include <mach-o/loader.h>
#include <mach/mach.h>
#include <sys/sysctl.h>
#include <unistd.h>

namespace SelfIntegrity {

namespace {

constexpr std::uint32_t kPkitVersion = 1u;
constexpr std::uint32_t kPkitChunkSize = 0x40000u; // 256 KB chunks (matches Kingmod __zbb011f)
constexpr std::uint32_t kPkitMaxChunks = 64u;      // Supports up to 16 MB __TEXT.__text
constexpr std::uint32_t kCsOpsStatus = 0u;
constexpr std::uint32_t kCsDebuggedFlag = 0x10000000u;

struct __attribute__((packed)) PkitTable {
    char magic[4];
    std::uint32_t version;
    std::uint32_t enabled; // 0 = unstamped local dev build; 1 = stamped by tools/stamp_integrity.py
    std::uint32_t chunk_size;
    std::uint32_t chunk_count;
    std::uint32_t text_size;
    std::uint8_t load_cmds_sha256[32];
    std::uint8_t text_sha256[32];
    std::uint8_t chunk_hashes[kPkitMaxChunks][32];
};

// Placed in __DATA_CONST,__pkit so tools/stamp_integrity.py can locate and stamp it post-strip.
// Accessed via asm barrier to prevent Clang -O3 constant folding of initial zeros.
__attribute__((used, aligned(8), section("__DATA_CONST,__pkit")))
static const PkitTable kPkitTable = {
    {'P', 'K', 'I', 'T'},
    kPkitVersion,
    0u,
    kPkitChunkSize,
    0u,
    0u,
    {},
    {},
    {},
};

const PkitTable* GetPkitTableNoFold() {
    const PkitTable* ptr = &kPkitTable;
    asm volatile("" : "+r"(ptr) :: "memory");
    return ptr;
}

bool ConstantTimeEqual32(const std::uint8_t a[32], const std::uint8_t b[32]) {
    std::uint8_t diff = 0;
    for (int i = 0; i < 32; ++i) {
        diff |= static_cast<std::uint8_t>(a[i] ^ b[i]);
    }
    return diff == 0;
}

std::string HexEncode32(const std::uint8_t digest[32]) {
    static const char kHex[] = "0123456789abcdef";
    std::string out(64, '0');
    for (int i = 0; i < 32; ++i) {
        out[i * 2] = kHex[(digest[i] >> 4) & 0x0F];
        out[i * 2 + 1] = kHex[digest[i] & 0x0F];
    }
    return out;
}

#if defined(__APPLE__) && defined(__aarch64__)

long DirectSysPtrace(int request, pid_t pid, void* addr, int data) {
    register long x0 asm("x0") = request;
    register long x1 asm("x1") = pid;
    register long x2 asm("x2") = reinterpret_cast<long>(addr);
    register long x3 asm("x3") = data;
    register long x16 asm("x16") = 26; // SYS_ptrace
    long carry = 0;
    asm volatile(
        "svc #0x80\n"
        "cset %1, cs\n"
        : "+r"(x0), "=r"(carry)
        : "r"(x1), "r"(x2), "r"(x3), "r"(x16)
        : "memory", "cc");
    return carry ? -1 : x0;
}

long DirectSysSysctl(int* name, unsigned int namelen, void* oldp, size_t* oldlenp, void* newp, size_t newlen) {
    register long x0 asm("x0") = reinterpret_cast<long>(name);
    register long x1 asm("x1") = namelen;
    register long x2 asm("x2") = reinterpret_cast<long>(oldp);
    register long x3 asm("x3") = reinterpret_cast<long>(oldlenp);
    register long x4 asm("x4") = reinterpret_cast<long>(newp);
    register long x5 asm("x5") = static_cast<long>(newlen);
    register long x16 asm("x16") = 202; // SYS___sysctl
    long carry = 0;
    asm volatile(
        "svc #0x80\n"
        "cset %1, cs\n"
        : "+r"(x0), "=r"(carry)
        : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5), "r"(x16)
        : "memory", "cc");
    return carry ? -1 : x0;
}

long DirectSysCsops(pid_t pid, unsigned int ops, void* useraddr, size_t usersize) {
    register long x0 asm("x0") = pid;
    register long x1 asm("x1") = ops;
    register long x2 asm("x2") = reinterpret_cast<long>(useraddr);
    register long x3 asm("x3") = static_cast<long>(usersize);
    register long x16 asm("x16") = 169; // SYS_csops
    long carry = 0;
    asm volatile(
        "svc #0x80\n"
        "cset %1, cs\n"
        : "+r"(x0), "=r"(carry)
        : "r"(x1), "r"(x2), "r"(x3), "r"(x16)
        : "memory", "cc");
    return carry ? -1 : x0;
}

#endif // __APPLE__ && __aarch64__

bool CheckDebuggerDirectSysctl() {
    int mib[4] = {CTL_KERN, KERN_PROC, KERN_PROC_PID, getpid()};
    struct kinfo_proc info;
    std::memset(&info, 0, sizeof(info));
    size_t size = sizeof(info);
#if defined(__APPLE__) && defined(__aarch64__)
    if (DirectSysSysctl(mib, 4, &info, &size, nullptr, 0) == 0) {
        return (info.kp_proc.p_flag & P_TRACED) != 0;
    }
#else
    if (sysctl(mib, 4, &info, &size, nullptr, 0) == 0) {
        return (info.kp_proc.p_flag & P_TRACED) != 0;
    }
#endif
    return false;
}

bool CheckCsopsDebugged() {
#if defined(__APPLE__) && defined(__aarch64__)
    std::uint32_t csFlags = 0;
    if (DirectSysCsops(getpid(), kCsOpsStatus, &csFlags, sizeof(csFlags)) == 0) {
        return (csFlags & kCsDebuggedFlag) != 0;
    }
#endif
    return false;
}

bool CheckMachExceptionPorts() {
    exception_mask_t masks[EXC_TYPES_COUNT] = {};
    mach_msg_type_number_t count = EXC_TYPES_COUNT;
    mach_port_t ports[EXC_TYPES_COUNT] = {};
    exception_behavior_t behaviors[EXC_TYPES_COUNT] = {};
    thread_state_flavor_t flavors[EXC_TYPES_COUNT] = {};

    const exception_mask_t targetMask = EXC_MASK_BREAKPOINT | EXC_MASK_SOFTWARE;
    kern_return_t kr = task_get_exception_ports(
        mach_task_self(), targetMask, masks, &count, ports, behaviors, flavors);
    if (kr != KERN_SUCCESS) return false;

    bool found = false;
    for (mach_msg_type_number_t i = 0; i < count; ++i) {
        if (MACH_PORT_VALID(ports[i])) {
            found = true;
            mach_port_deallocate(mach_task_self(), ports[i]);
        }
    }
    return found;
}

const struct mach_header_64* GetSelfMachHeader() {
    Dl_info info{};
    if (dladdr(reinterpret_cast<const void*>(&GetSelfMachHeader), &info) == 0 || !info.dli_fbase) {
        return nullptr;
    }
    const auto* hdr = static_cast<const struct mach_header_64*>(info.dli_fbase);
    if (hdr->magic != MH_MAGIC_64) return nullptr;
    return hdr;
}

bool LocateSelfTextSection(const struct mach_header_64* hdr,
                           const std::uint8_t** outStart,
                           std::uint64_t* outSize) {
    if (!hdr || !outStart || !outSize) return false;
    const auto* base = reinterpret_cast<const std::uint8_t*>(hdr);
    const std::uint8_t* cursor = base + sizeof(struct mach_header_64);
    for (std::uint32_t i = 0; i < hdr->ncmds; ++i) {
        const auto* lc = reinterpret_cast<const struct load_command*>(cursor);
        if (lc->cmd == LC_SEGMENT_64) {
            const auto* seg = reinterpret_cast<const struct segment_command_64*>(cursor);
            if (std::strncmp(seg->segname, "__TEXT", 6) == 0) {
                const auto* sects = reinterpret_cast<const struct section_64*>(seg + 1);
                for (std::uint32_t s = 0; s < seg->nsects; ++s) {
                    if (std::strncmp(sects[s].sectname, "__text", 6) == 0) {
                        *outStart = base + sects[s].offset;
                        *outSize = sects[s].size;
                        return true;
                    }
                }
            }
        }
        cursor += lc->cmdsize;
    }
    return false;
}

void ComputeLoadCommandsSha256(const struct mach_header_64* hdr, std::uint8_t outDigest[32]) {
    CC_SHA256_CTX ctx;
    CC_SHA256_Init(&ctx);
    const auto* base = reinterpret_cast<const std::uint8_t*>(hdr);
    const std::uint8_t* cursor = base + sizeof(struct mach_header_64);
    for (std::uint32_t i = 0; i < hdr->ncmds; ++i) {
        const auto* lc = reinterpret_cast<const struct load_command*>(cursor);
        bool skip = (lc->cmd == LC_CODE_SIGNATURE);
        if (!skip && lc->cmd == LC_SEGMENT_64) {
            const auto* seg = reinterpret_cast<const struct segment_command_64*>(cursor);
            if (std::strncmp(seg->segname, "__LINKEDIT", 10) == 0) {
                skip = true;
            }
        }
        if (!skip) {
            CC_SHA256_Update(&ctx, cursor, static_cast<CC_LONG>(lc->cmdsize));
        }
        cursor += lc->cmdsize;
    }
    CC_SHA256_Final(outDigest, &ctx);
}

TamperCode VerifyPkitMachO(std::uint8_t* outTextSha, std::uint8_t* outLcSha, bool* outStamped) {
    const struct mach_header_64* hdr = GetSelfMachHeader();
    if (!hdr) return TamperCode::None;

    const std::uint8_t* textPtr = nullptr;
    std::uint64_t textSize = 0;
    if (!LocateSelfTextSection(hdr, &textPtr, &textSize) || !textPtr || textSize == 0) {
        return TamperCode::None;
    }

    std::uint8_t fullTextSha[32] = {};
    CC_SHA256(textPtr, static_cast<CC_LONG>(textSize), fullTextSha);

    std::uint8_t lcSha[32] = {};
    ComputeLoadCommandsSha256(hdr, lcSha);

    if (outTextSha) std::memcpy(outTextSha, fullTextSha, 32);
    if (outLcSha) std::memcpy(outLcSha, lcSha, 32);

    const PkitTable* tbl = GetPkitTableNoFold();
    if (std::memcmp(tbl->magic, "PKIT", 4) != 0 || tbl->version != kPkitVersion || tbl->enabled == 0) {
        if (outStamped) *outStamped = false;
        return TamperCode::None;
    }
    if (outStamped) *outStamped = true;

    if (tbl->text_size != static_cast<std::uint32_t>(textSize) ||
        tbl->chunk_size == 0 ||
        tbl->chunk_count == 0 ||
        tbl->chunk_count > kPkitMaxChunks) {
        return TamperCode::TextChunkMismatch;
    }

    if (!ConstantTimeEqual32(fullTextSha, tbl->text_sha256)) {
        return TamperCode::TextChunkMismatch;
    }

    for (std::uint32_t i = 0; i < tbl->chunk_count; ++i) {
        const std::uint64_t off = static_cast<std::uint64_t>(i) * tbl->chunk_size;
        if (off >= textSize) return TamperCode::TextChunkMismatch;
        const std::uint64_t rem = textSize - off;
        const std::uint32_t len = static_cast<std::uint32_t>(rem < tbl->chunk_size ? rem : tbl->chunk_size);
        std::uint8_t chunkSha[32] = {};
        CC_SHA256(textPtr + off, static_cast<CC_LONG>(len), chunkSha);
        if (!ConstantTimeEqual32(chunkSha, tbl->chunk_hashes[i])) {
            return TamperCode::TextChunkMismatch;
        }
    }

    if (!ConstantTimeEqual32(lcSha, tbl->load_cmds_sha256)) {
        return TamperCode::LoadCommandsMismatch;
    }

    return TamperCode::None;
}

} // namespace

void ApplyDirectAntiDebug() {
#if defined(__APPLE__) && defined(__aarch64__)
    DirectSysPtrace(31 /* PT_DENY_ATTACH */, 0, nullptr, 0);
#endif
}

TamperCode CheckTamper() {
    if (CheckDebuggerDirectSysctl()) {
        return TamperCode::DebuggerSysctl;
    }
    if (CheckCsopsDebugged()) {
        return TamperCode::CsopsDebugged;
    }
    if (CheckMachExceptionPorts()) {
        return TamperCode::MachExceptionPort;
    }
    TamperCode pkit = VerifyPkitMachO(nullptr, nullptr, nullptr);
    if (pkit != TamperCode::None) {
        return pkit;
    }
    return TamperCode::None;
}

AttestationDigest CollectAttestation() {
    AttestationDigest d{};
    std::uint8_t textSha[32] = {};
    std::uint8_t lcSha[32] = {};
    bool stamped = false;
    TamperCode rc = VerifyPkitMachO(textSha, lcSha, &stamped);
    d.textSha256 = HexEncode32(textSha);
    d.loadCommandsSha256 = HexEncode32(lcSha);
    d.integrityStamped = stamped;
    d.integrityOk = (rc == TamperCode::None);
    @autoreleasepool {
        NSString* bid = [[NSBundle mainBundle] bundleIdentifier];
        if (bid && bid.length > 0) {
            d.bundleId = [bid UTF8String];
        }
    }
    return d;
}

} // namespace SelfIntegrity
