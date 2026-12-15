#import <CommonCrypto/CommonCryptor.h>
#import <CommonCrypto/CommonDigest.h>
#import <CommonCrypto/CommonHMAC.h>
#import <Foundation/Foundation.h>

#include "PythonBridge.h"
#include "IosPythonRuntime.h"
#include "KeyAuth.h"
#include "MemoryCheats.h"
#include "RosPayloadData.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <mutex>
#include <sstream>
#include <sys/stat.h>
#include <thread>
#include <utility>

namespace Poseidon {

namespace {

std::mutex gBridgeMtx;
std::atomic<bool> gMemScanBusy{false};

dispatch_queue_t MemScanQueue() {
    static dispatch_queue_t q = nil;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        dispatch_queue_attr_t attr = dispatch_queue_attr_make_with_qos_class(
            DISPATCH_QUEUE_SERIAL, QOS_CLASS_UTILITY, 0);
        q = dispatch_queue_create("com.0xposeidon.memscan", attr);
    });
    return q;
}

inline const char* SkipSpaces(const char* p, const char* end) {
    while (p < end && (*p == ' ' || *p == '\t' || *p == '\r')) ++p;
    return p;
}

inline bool ParseFloat(const char*& p, const char* end, float& out) {
    p = SkipSpaces(p, end);
    if (p >= end) return false;
    char* next = nullptr;
    out = std::strtof(p, &next);
    if (next == p || next > end) return false;
    p = next;
    return true;
}

inline bool ParseInt(const char*& p, const char* end, int& out) {
    p = SkipSpaces(p, end);
    if (p >= end) return false;
    char* next = nullptr;
    long v = std::strtol(p, &next, 10);
    if (next == p || next > end) return false;
    out = static_cast<int>(v);
    p = next;
    return true;
}

inline bool ParseToken(const char*& p, const char* end, std::string& out) {
    p = SkipSpaces(p, end);
    if (p >= end) return false;
    const char* start = p;
    while (p < end && *p != ' ' && *p != '\t' && *p != '\r' && *p != '\n' && *p != '|') ++p;
    if (p == start) return false;
    out.assign(start, static_cast<size_t>(p - start));
    return true;
}

double SteadySeconds() {
    using namespace std::chrono;
    return duration<double>(steady_clock::now().time_since_epoch()).count();
}

double EpochSeconds() {
    using namespace std::chrono;
    return duration<double>(system_clock::now().time_since_epoch()).count();
}

std::pair<float, float> MapProjectedPoint(float x, float y, float width, float height,
                                          float scaleX, float scaleY, int mode) {
    if (mode == 1 || (std::fabs(x) <= 2.0f && std::fabs(y) <= 2.0f)) {
        return {x * width, y * height};
    }
    return {x / std::max(1.0f, scaleX), y / std::max(1.0f, scaleY)};
}

} // namespace

std::string CheatConfig::serializeAimCfg(float screenW, float screenH, float scaleX, float scaleY, double nowEpochSec) const {
    const float fbW = screenW * std::max(scaleX, 1.0f);
    const float fbH = screenH * std::max(scaleY, 1.0f);

    double c[100] = {0.0};
    c[0]  = aimMaster ? 1.0 : 0.0;
    c[1]  = static_cast<double>(aimTriggerMode);
    c[2]  = static_cast<double>(aimFovRadius);
    c[3]  = aimLock ? 0.0 : static_cast<double>(aimSmoothness);
    c[4]  = aimLock ? 1.0 : static_cast<double>(aimPower);
    c[5]  = aimVisibleCheck ? 1.0 : 0.0;
    c[6]  = aimIgnoreKnocked ? 1.0 : 0.0;
    c[7]  = static_cast<double>(aimBoneMode);
    c[8]  = static_cast<double>(screenW);
    c[9]  = static_cast<double>(screenH);
    c[10] = static_cast<double>(aimDistance);
    c[11] = static_cast<double>((aimSilent || aimSilent360) ? std::max(10.0f, aimSilentDistance) : aimDistance);
    c[13] = aimSilent ? 1.0 : 0.0;
    c[14] = (aimSilent360 || aimSilent360Target) ? 1.0 : 0.0;
    // Framebuffer & viewport metrics [16..21] expected by _pb_aim_screen
    c[16] = static_cast<double>(fbW);
    c[17] = static_cast<double>(fbH);
    c[18] = 0.0;
    c[19] = 0.0;
    c[20] = static_cast<double>(fbW);
    c[21] = static_cast<double>(fbH);
    c[25] = espHideBots ? 1.0 : 0.0;
    c[26] = espSkeleton ? 1.0 : 0.0;
    c[42] = nowEpochSec;
    c[44] = espMaster ? 1.0 : 0.0;
    c[45] = static_cast<double>(aimDistance);
    c[46] = 600.0;
    c[47] = (aimSilent || aimSilent360 || aimSilent360Target) ? 1.0 : 0.0;
    c[48] = static_cast<double>(aimSilentTargetId);
    c[54] = 1.0;
    c[61] = memFreezeMagazine ? 1.0 : 0.0;
    c[68] = (espXRay && !(settingsHideInRecordings && screenRecordingActive)) ? 1.0 : 0.0;
    c[99] = 0.0;

    std::ostringstream oss;
    for (int i = 0; i < 100; ++i) {
        if (i > 0) oss << ' ';
        oss << c[i];
    }
    return oss.str();
}

PythonBridge& PythonBridge::Instance() {
    static PythonBridge inst;
    return inst;
}

void PythonBridge::Start() {
    std::lock_guard<std::mutex> lock(gBridgeMtx);
    if (running_) return;

    @autoreleasepool {
        NSArray<NSString*>* caches = NSSearchPathForDirectoriesInDomains(NSCachesDirectory, NSUserDomainMask, YES);
        NSString* base = caches.firstObject ?: NSTemporaryDirectory();
        NSString* dir = [base stringByAppendingPathComponent:@"0xposeidon"];
        [[NSFileManager defaultManager] createDirectoryAtPath:dir withIntermediateDirectories:YES attributes:nil error:nil];
        workDir_ = dir.UTF8String ? dir.UTF8String : "/tmp";
        std::remove((workDir_ + "/.surface_data.bin").c_str());
    }

    running_ = true;
    std::thread(&PythonBridge::WorkerLoop, this).detach();
}

void PythonBridge::Stop() {
    std::lock_guard<std::mutex> lock(gBridgeMtx);
    running_ = false;
}

void PythonBridge::UpdateScreenMetrics(float width, float height, float scaleX, float scaleY) {
    std::lock_guard<std::mutex> lock(gBridgeMtx);
    screenW_ = width;
    screenH_ = height;
    scaleX_  = scaleX;
    scaleY_  = scaleY;
}

std::shared_ptr<const EspSnapshot> PythonBridge::GetLatestSnapshot() const {
    std::lock_guard<std::mutex> lock(gBridgeMtx);
    if (!latestSnap_ || SteadySeconds() - latestSnap_->timestampSec > 0.35) return nullptr;
    return latestSnap_;
}

std::string PythonBridge::GetStatus() const {
    std::lock_guard<std::mutex> lock(gBridgeMtx);
    return status_;
}

bool PythonBridge::BootstrapSupportScript() {
    if (!KeyAuth::IsAuthorized()) {
        std::lock_guard<std::mutex> lock(gBridgeMtx);
        status_ = "Waiting for license activation";
        return false;
    }

    if (!IosPythonRuntime::IsPythonInitialized()) {
        std::lock_guard<std::mutex> lock(gBridgeMtx);
        status_ = "Waiting for Python: " + IosPythonRuntime::GetDiagnostics();
        return false;
    }

    std::uint8_t masterKey[32] = {};
    if (!KeyAuth::GetPayloadKey(masterKey)) {
        std::lock_guard<std::mutex> lock(gBridgeMtx);
        status_ = "Payload authorization pending";
        return false;
    }

    auto zeroMem = [](void* ptr, std::size_t len) {
        volatile std::uint8_t* p = static_cast<volatile std::uint8_t*>(ptr);
        while (len--) {
            *p++ = 0;
        }
    };

    std::uint8_t encKey[CC_SHA256_DIGEST_LENGTH] = {};
    std::uint8_t macKey[CC_SHA256_DIGEST_LENGTH] = {};
    {
        CC_SHA256_CTX ctx;
        CC_SHA256_Init(&ctx);
        CC_SHA256_Update(&ctx, masterKey, sizeof(masterKey));
        CC_SHA256_Update(&ctx, "enc", 3);
        CC_SHA256_Final(encKey, &ctx);

        CC_SHA256_Init(&ctx);
        CC_SHA256_Update(&ctx, masterKey, sizeof(masterKey));
        CC_SHA256_Update(&ctx, "mac", 3);
        CC_SHA256_Final(macKey, &ctx);
    }
    zeroMem(masterKey, sizeof(masterKey));

    std::uint8_t computedMac[CC_SHA256_DIGEST_LENGTH] = {};
    {
        CCHmacContext hmacCtx;
        CCHmacInit(&hmacCtx, kCCHmacAlgSHA256, macKey, sizeof(macKey));
        CCHmacUpdate(&hmacCtx, RosPayload::kPayloadIv, sizeof(RosPayload::kPayloadIv));
        CCHmacUpdate(&hmacCtx, RosPayload::kPayloadCiphertext, RosPayload::kPayloadCiphertextLength);
        CCHmacFinal(&hmacCtx, computedMac);
    }
    zeroMem(macKey, sizeof(macKey));

    std::uint8_t diff = 0;
    for (std::size_t i = 0; i < sizeof(computedMac); ++i) {
        diff |= (computedMac[i] ^ RosPayload::kPayloadHmac[i]);
    }
    zeroMem(computedMac, sizeof(computedMac));
    if (diff != 0) {
        zeroMem(encKey, sizeof(encKey));
        std::lock_guard<std::mutex> lock(gBridgeMtx);
        status_ = "Payload key mismatch; install matching build";
        return false;
    }

    std::string plaintext(RosPayload::kPayloadCiphertextLength, '\0');
    CCCryptorRef cryptor = nullptr;
    CCCryptorStatus st = CCCryptorCreateWithMode(
        kCCDecrypt,
        kCCModeCTR,
        kCCAlgorithmAES,
        ccNoPadding,
        RosPayload::kPayloadIv,
        encKey,
        sizeof(encKey),
        nullptr,
        0,
        0,
        kCCModeOptionCTR_BE,
        &cryptor);
    zeroMem(encKey, sizeof(encKey));
    if (st != kCCSuccess || !cryptor) {
        if (cryptor) CCCryptorRelease(cryptor);
        std::lock_guard<std::mutex> lock(gBridgeMtx);
        status_ = "Payload decrypt init failed";
        return false;
    }

    size_t outMoved = 0;
    st = CCCryptorUpdate(
        cryptor,
        RosPayload::kPayloadCiphertext,
        RosPayload::kPayloadCiphertextLength,
        &plaintext[0],
        plaintext.size(),
        &outMoved);
    CCCryptorRelease(cryptor);
    if (st != kCCSuccess || outMoved != plaintext.size()) {
        zeroMem(&plaintext[0], plaintext.size());
        std::lock_guard<std::mutex> lock(gBridgeMtx);
        status_ = "Payload decryption failed";
        return false;
    }

    std::string script = "_POSEIDON_DIR = '" + workDir_ + "'\n" + plaintext;
    zeroMem(&plaintext[0], plaintext.size());

    __block bool ok = false;
    __block std::string err;
    const std::string* scriptPtr = &script;
    if ([NSThread isMainThread]) {
        ok = IosPythonRuntime::Execute(*scriptPtr, &err);
    } else {
        dispatch_sync(dispatch_get_main_queue(), ^{
            ok = IosPythonRuntime::Execute(*scriptPtr, &err);
        });
    }
    zeroMem(&script[0], script.size());

    {
        std::lock_guard<std::mutex> lock(gBridgeMtx);
        status_ = ok ? "Python support active" : ("Payload error: " + err);
    }
    return ok;
}

void PythonBridge::WriteAimConfig(const CheatConfig& cfg, float screenW, float screenH, float scaleX, float scaleY) {
    struct CfgSig {
        bool aimMaster, aimLock, aimVisibleCheck, aimIgnoreKnocked;
        bool aimSilent, aimSilent360, aimSilent360Target;
        bool espMaster, espHideBots, espSkeleton, espXRay, settingsHideInRecordings, screenRecordingActive, memFreezeMagazine;
        int aimTriggerMode, aimBoneMode, aimSilentTargetId;
        float aimFovRadius, aimSmoothness, aimPower, aimDistance, aimSilentDistance;
        float screenW, screenH, scaleX, scaleY;
        bool operator==(const CfgSig& o) const { return std::memcmp(this, &o, sizeof(CfgSig)) == 0; }
    };
    static CfgSig sLastSig{};
    static bool sHasSig = false;
    static double sLastWriteSec = 0.0;

    CfgSig sig{};
    sig.aimMaster = cfg.aimMaster;
    sig.aimLock = cfg.aimLock;
    sig.aimVisibleCheck = cfg.aimVisibleCheck;
    sig.aimIgnoreKnocked = cfg.aimIgnoreKnocked;
    sig.aimSilent = cfg.aimSilent;
    sig.aimSilent360 = cfg.aimSilent360;
    sig.aimSilent360Target = cfg.aimSilent360Target;
    sig.espMaster = cfg.espMaster;
    sig.espHideBots = cfg.espHideBots;
    sig.espSkeleton = cfg.espSkeleton;
    sig.espXRay = cfg.espXRay;
    sig.settingsHideInRecordings = cfg.settingsHideInRecordings;
    sig.screenRecordingActive = cfg.screenRecordingActive;
    sig.memFreezeMagazine = cfg.memFreezeMagazine;
    sig.aimTriggerMode = cfg.aimTriggerMode;
    sig.aimBoneMode = cfg.aimBoneMode;
    sig.aimSilentTargetId = cfg.aimSilentTargetId;
    sig.aimFovRadius = cfg.aimFovRadius;
    sig.aimSmoothness = cfg.aimSmoothness;
    sig.aimPower = cfg.aimPower;
    sig.aimDistance = cfg.aimDistance;
    sig.aimSilentDistance = cfg.aimSilentDistance;
    sig.screenW = screenW;
    sig.screenH = screenH;
    sig.scaleX = scaleX;
    sig.scaleY = scaleY;

    const double nowSteady = SteadySeconds();
    const double heartbeatSec = (cfg.aimSilent || cfg.aimSilent360 || cfg.aimSilent360Target) ? 0.5 : 1.5;
    if (sHasSig && sig == sLastSig && (nowSteady - sLastWriteSec) < heartbeatSec) {
        return;
    }
    sLastSig = sig;
    sHasSig = true;
    sLastWriteSec = nowSteady;

    std::string tmpPath = workDir_ + "/aim_cfg.txt.tmp";
    std::string dstPath = workDir_ + "/aim_cfg.txt";
    std::string content = cfg.serializeAimCfg(screenW, screenH, scaleX, scaleY, EpochSeconds());
    if (std::FILE* fp = std::fopen(tmpPath.c_str(), "wb")) {
        std::fwrite(content.data(), 1, content.size(), fp);
        std::fclose(fp);
        std::rename(tmpPath.c_str(), dstPath.c_str());
    }
}

void PythonBridge::ReadSurfaceData(float screenW, float screenH, float scaleX, float scaleY) {
    if (screenW <= 0.0f || screenH <= 0.0f) return;

    std::string path = workDir_ + "/.surface_data.bin";
    struct stat st{};
    if (stat(path.c_str(), &st) != 0 || st.st_size <= 0) return;

    static time_t sLastMtimeSec = 0;
    static long sLastMtimeNsec = 0;
    static off_t sLastSize = -1;
    if (st.st_mtimespec.tv_sec == sLastMtimeSec &&
        st.st_mtimespec.tv_nsec == sLastMtimeNsec &&
        st.st_size == sLastSize) {
        return;
    }
    sLastMtimeSec = st.st_mtimespec.tv_sec;
    sLastMtimeNsec = st.st_mtimespec.tv_nsec;
    sLastSize = st.st_size;

    static std::string raw;
    raw.resize(static_cast<size_t>(st.st_size));
    std::FILE* fp = std::fopen(path.c_str(), "rb");
    if (!fp) return;
    const size_t got = std::fread(&raw[0], 1, raw.size(), fp);
    std::fclose(fp);
    if (got == 0) return;
    raw.resize(got);

    // _pb_publish() in 0xposeidon_hariki.py XOR-scrambles .surface_data.bin with 0x5A
    if (raw[0] != '0' && (raw[0] < '1' || raw[0] > '9')) {
        for (char& ch : raw) {
            ch = static_cast<char>(static_cast<unsigned char>(ch) ^ 0x5Au);
        }
    }

    const char* cur = raw.data();
    const char* dataEnd = cur + raw.size();
    const char* nl = static_cast<const char*>(std::memchr(cur, '\n', static_cast<size_t>(dataEnd - cur)));
    const char* hdrEnd = nl ? nl : dataEnd;
    if (hdrEnd == cur) return;

    auto snap = std::make_shared<EspSnapshot>();
    snap->timestampSec = SteadySeconds();

    if ((hdrEnd - cur == 1 && cur[0] == '0') || (hdrEnd - cur == 2 && cur[0] == '0' && cur[1] == '\r')) {
        std::lock_guard<std::mutex> lock(gBridgeMtx);
        latestSnap_ = std::move(snap);
        return;
    }

    {
        const char* hp = cur;
        int trigInt = 0;
        ParseInt(hp, hdrEnd, snap->playerCount);
        for (int i = 0; i < 9; ++i) ParseFloat(hp, hdrEnd, snap->localPos[i]);
        ParseInt(hp, hdrEnd, snap->mode);
        ParseInt(hp, hdrEnd, snap->battleState);
        ParseInt(hp, hdrEnd, trigInt);
        snap->aimTriggered = (trigInt != 0);
    }

    const float* view = snap->localPos;
    const float dir2 = view[6] * view[6] + view[7] * view[7] + view[8] * view[8];
    const bool dirKnown = std::isfinite(dir2) && dir2 > 0.000001f;
    const float camYaw = std::atan2(view[6], view[8]);
    snap->entities.reserve(32);

    cur = nl ? (nl + 1) : dataEnd;
    while (cur < dataEnd) {
        const char* lineEnd = static_cast<const char*>(std::memchr(cur, '\n', static_cast<size_t>(dataEnd - cur)));
        const char* nextCur = lineEnd ? (lineEnd + 1) : dataEnd;
        if (!lineEnd) lineEnd = dataEnd;
        if (lineEnd > cur && *(lineEnd - 1) == '\r') --lineEnd;
        if (lineEnd == cur) {
            cur = nextCur;
            continue;
        }

        const char* pipe1 = static_cast<const char*>(std::memchr(cur, '|', static_cast<size_t>(lineEnd - cur)));
        const char* mainEnd = pipe1 ? pipe1 : lineEnd;
        const char* pipe2 = pipe1 ? static_cast<const char*>(std::memchr(pipe1 + 1, '|', static_cast<size_t>(lineEnd - (pipe1 + 1)))) : nullptr;

        EspEntity e;
        float rawFootX = 0.0f, rawFootY = 0.0f, rawHeadX = 0.0f, rawHeadY = 0.0f;
        int on = 0, enemy = 0, vis = 0, kn = 0, bot = 0, inVeh = 0;
        const char* p = cur;
        if (!(ParseFloat(p, mainEnd, rawFootX) && ParseFloat(p, mainEnd, rawFootY) &&
              ParseFloat(p, mainEnd, rawHeadX) && ParseFloat(p, mainEnd, rawHeadY) &&
              ParseInt(p, mainEnd, on) &&
              ParseFloat(p, mainEnd, e.worldX) && ParseFloat(p, mainEnd, e.worldY) && ParseFloat(p, mainEnd, e.worldZ) &&
              ParseFloat(p, mainEnd, e.velX) && ParseFloat(p, mainEnd, e.velY) && ParseFloat(p, mainEnd, e.velZ) &&
              ParseInt(p, mainEnd, e.hp) && ParseInt(p, mainEnd, e.maxHp) &&
              ParseInt(p, mainEnd, enemy) && ParseInt(p, mainEnd, vis) &&
              ParseFloat(p, mainEnd, e.distance) &&
              ParseInt(p, mainEnd, kn) && ParseInt(p, mainEnd, bot) &&
              ParseInt(p, mainEnd, e.teamId) && ParseInt(p, mainEnd, e.shield) && ParseInt(p, mainEnd, e.maxShield) &&
              ParseInt(p, mainEnd, inVeh) && ParseInt(p, mainEnd, e.entityId) &&
              ParseToken(p, mainEnd, e.name))) {
            cur = nextCur;
            continue;
        }

        const float dx = e.worldX - view[3];
        const float dy = e.worldY - view[4];
        const float dz = e.worldZ - view[5];
        const float depth = dx * view[6] + dy * view[7] + dz * view[8];
        const bool front = !dirKnown || (std::isfinite(depth) && depth > 0.0f);
        e.offscreenAngleRad = std::atan2(dx, dz) - camYaw;

        const auto feet = MapProjectedPoint(rawFootX, rawFootY, screenW, screenH, scaleX, scaleY, snap->mode);
        const auto head = MapProjectedPoint(rawHeadX, rawHeadY, screenW, screenH, scaleX, scaleY, snap->mode);
        e.footX = feet.first;
        e.footY = feet.second;
        e.headX = head.first;
        e.headY = head.second;

        const float boxH = std::max(8.0f, std::fabs(e.footY - e.headY));
        const float centerX = (e.footX + e.headX) * 0.5f;
        const float minY = std::min(e.headY, e.footY);
        const float maxY = std::max(e.headY, e.footY);
        const bool finiteProj = std::isfinite(rawFootX) && std::isfinite(rawFootY) &&
                                std::isfinite(rawHeadX) && std::isfinite(rawHeadY) &&
                                std::fabs(rawFootX) < 99990.0f && std::fabs(rawFootY) < 99990.0f &&
                                std::fabs(rawHeadX) < 99990.0f && std::fabs(rawHeadY) < 99990.0f;

        e.onScreen = (on != 0) && front && finiteProj &&
                     std::isfinite(centerX) && std::isfinite(minY) && std::isfinite(maxY) &&
                     centerX >= 0.0f && centerX <= screenW &&
                     maxY >= 0.0f && minY <= screenH &&
                     boxH <= screenH * 2.0f;
        if (!e.onScreen && on != 0 && front && finiteProj) {
            e.offscreenAngleRad = std::atan2(centerX - screenW * 0.5f,
                                             screenH * 0.5f - (e.footY + e.headY) * 0.5f);
        }

        e.isEnemy   = (enemy != 0);
        e.isVisible = (vis != 0);
        e.isKnocked = (kn != 0);
        e.isBot     = (bot != 0);
        e.inVehicle = (inVeh != 0);

        if (pipe1) {
            const char* bp = pipe1 + 1;
            const char* bEnd = pipe2 ? pipe2 : lineEnd;
            if (bp < bEnd) {
                e.bones.reserve(16);
                while (bp < bEnd) {
                    const char* semi = static_cast<const char*>(std::memchr(bp, ';', static_cast<size_t>(bEnd - bp)));
                    const char* tokEnd = semi ? semi : bEnd;
                    const char* tp = bp;
                    int valid = 0;
                    float bx = 0.0f, by = 0.0f;
                    if (ParseInt(tp, tokEnd, valid) && ParseFloat(tp, tokEnd, bx) && ParseFloat(tp, tokEnd, by)) {
                        BoneJoint j;
                        if (valid != 0 && front) {
                            auto mp = MapProjectedPoint(bx, by, screenW, screenH, scaleX, scaleY, snap->mode);
                            j.valid = std::isfinite(mp.first) && std::isfinite(mp.second);
                            j.x = mp.first;
                            j.y = mp.second;
                        }
                        e.bones.push_back(j);
                    }
                    bp = semi ? (semi + 1) : bEnd;
                }
            }
        }

        snap->entities.push_back(std::move(e));
        cur = nextCur;
    }

    std::lock_guard<std::mutex> lock(gBridgeMtx);
    latestSnap_ = std::move(snap);
}

void PythonBridge::WorkerLoop() {
    int memTick = 0;
    while (true) {
        float w = 0.0f, h = 0.0f, sx = 1.0f, sy = 1.0f;
        {
            std::lock_guard<std::mutex> lock(gBridgeMtx);
            if (!running_) break;
            w = screenW_;
            h = screenH_;
            sx = scaleX_;
            sy = scaleY_;
        }

        if (!KeyAuth::IsAuthorized()) {
            std::this_thread::sleep_for(std::chrono::milliseconds(250));
            continue;
        }

        if (!injected_) {
            injected_ = BootstrapSupportScript();
            if (!injected_) {
                std::this_thread::sleep_for(std::chrono::milliseconds(400));
                continue;
            }
        }

        WriteAimConfig(GetConfig(), w, h, sx, sy);
        ReadSurfaceData(w, h, sx, sy);

        if (++memTick >= 15) {
            memTick = 0;
            bool expected = false;
            if (gMemScanBusy.compare_exchange_strong(expected, true)) {
                dispatch_async(MemScanQueue(), ^{
                    MemoryCheats::Instance().SyncFromConfig();
                    gMemScanBusy.store(false);
                });
            }
        }

        std::this_thread::sleep_for(std::chrono::milliseconds(20));
    }
}

} // namespace Poseidon
