#pragma once

#include <cstdint>
#include <string>

namespace SelfIntegrity {

enum class TamperCode : int {
    None = 0,
    DebuggerSysctl = 1,
    ReversingDylib = 2,
    CsopsDebugged = 3,
    MachExceptionPort = 4,
    TextChunkMismatch = 5,
    LoadCommandsMismatch = 6,
};

struct AttestationDigest {
    std::string textSha256;
    std::string loadCommandsSha256;
    std::string bundleId;
    bool integrityStamped = false;
    bool integrityOk = true;
};

// Invokes direct ARM64 svc #0x80 SYS_ptrace(PT_DENY_ATTACH).
void ApplyDirectAntiDebug();

// Runs direct svc #0x80 sysctl + csops + Mach exception port + PKIT Mach-O verification.
TamperCode CheckTamper();

// Computes live Mach-O __TEXT.__text SHA-256, non-signature LC_* SHA-256, and bundle ID.
AttestationDigest CollectAttestation();

} // namespace SelfIntegrity
