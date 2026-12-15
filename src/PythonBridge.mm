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
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <mutex>
#include <sstream>
#include <sys/stat.h>
#include <thread>
#include <utility>

namespace Poseidon {

namespace {

std::mutex gBridgeMtx;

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
    c[14] = aimSilent360 ? 1.0 : 0.0;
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
    c[54] = 1.0;
    c[68] = espXRay ? 1.0 : 0.0;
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

bool PythonBridge::GetLatestSnapshot(EspSnapshot& outSnap) const {
    std::lock_guard<std::mutex> lock(gBridgeMtx);
    if (SteadySeconds() - latestSnap_.timestampSec > 0.35) return false;
    outSnap = latestSnap_;
    return true;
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
    static std::string sLastStatic;
    static double sLastWriteSec = 0.0;

    const double nowSteady = SteadySeconds();
    std::string probe = cfg.serializeAimCfg(screenW, screenH, scaleX, scaleY, 0.0);
    if (probe == sLastStatic && (nowSteady - sLastWriteSec) < 0.25) {
        return;
    }
    sLastStatic = std::move(probe);
    sLastWriteSec = nowSteady;

    std::string tmpPath = workDir_ + "/aim_cfg.txt.tmp";
    std::string dstPath = workDir_ + "/aim_cfg.txt";
    std::string content = cfg.serializeAimCfg(screenW, screenH, scaleX, scaleY, EpochSeconds());
    std::ofstream ofs(tmpPath, std::ios::trunc);
    if (ofs.is_open()) {
        ofs << content;
        ofs.close();
        std::rename(tmpPath.c_str(), dstPath.c_str());
    }
}

void PythonBridge::ReadSurfaceData(float screenW, float screenH, float scaleX, float scaleY) {
    if (screenW <= 0.0f || screenH <= 0.0f) return;

    std::string path = workDir_ + "/.surface_data.bin";
    struct stat st{};
    if (stat(path.c_str(), &st) != 0) return;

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

    std::ifstream ifs(path, std::ios::binary);
    if (!ifs.is_open()) return;

    std::string raw((std::istreambuf_iterator<char>(ifs)), std::istreambuf_iterator<char>());
    if (raw.empty()) return;

    // _pb_publish() in 0xposeidon_hariki.py XOR-scrambles .surface_data.bin with 0x5A
    if (raw[0] != '0' && (raw[0] < '1' || raw[0] > '9')) {
        for (char& ch : raw) {
            ch = static_cast<char>(static_cast<unsigned char>(ch) ^ 0x5Au);
        }
    }

    std::istringstream iss(raw);
    std::string header;
    if (!std::getline(iss, header) || header.empty()) return;

    EspSnapshot snap;
    snap.timestampSec = SteadySeconds();

    if (header == "0") {
        std::lock_guard<std::mutex> lock(gBridgeMtx);
        latestSnap_ = std::move(snap);
        return;
    }

    {
        int trigInt = 0;
        std::istringstream hss(header);
        hss >> snap.playerCount
            >> snap.localPos[0] >> snap.localPos[1] >> snap.localPos[2]
            >> snap.localPos[3] >> snap.localPos[4] >> snap.localPos[5]
            >> snap.localPos[6] >> snap.localPos[7] >> snap.localPos[8]
            >> snap.mode >> snap.battleState >> trigInt;
        snap.aimTriggered = (trigInt != 0);
    }

    const float* view = snap.localPos;
    const float dir2 = view[6] * view[6] + view[7] * view[7] + view[8] * view[8];
    const bool dirKnown = std::isfinite(dir2) && dir2 > 0.000001f;
    const float camYaw = std::atan2(view[6], view[8]);

    std::string line;
    while (std::getline(iss, line)) {
        if (line.empty()) continue;
        const size_t pipe1 = line.find('|');
        const size_t pipe2 = (pipe1 == std::string::npos) ? std::string::npos : line.find('|', pipe1 + 1);
        const std::string mainPart = (pipe1 == std::string::npos) ? line : line.substr(0, pipe1);

        EspEntity e;
        float rawFootX = 0.0f, rawFootY = 0.0f, rawHeadX = 0.0f, rawHeadY = 0.0f;
        int on = 0, enemy = 0, vis = 0, kn = 0, bot = 0, inVeh = 0;
        std::istringstream lss(mainPart);
        if (!(lss >> rawFootX >> rawFootY >> rawHeadX >> rawHeadY >> on
                  >> e.worldX >> e.worldY >> e.worldZ
                  >> e.velX >> e.velY >> e.velZ
                  >> e.hp >> e.maxHp >> enemy >> vis >> e.distance
                  >> kn >> bot >> e.teamId >> e.shield >> e.maxShield
                  >> inVeh >> e.entityId >> e.name)) {
            continue;
        }

        const float dx = e.worldX - view[3];
        const float dy = e.worldY - view[4];
        const float dz = e.worldZ - view[5];
        const float depth = dx * view[6] + dy * view[7] + dz * view[8];
        const bool front = !dirKnown || (std::isfinite(depth) && depth > 0.0f);
        e.offscreenAngleRad = std::atan2(dx, dz) - camYaw;

        const auto feet = MapProjectedPoint(rawFootX, rawFootY, screenW, screenH, scaleX, scaleY, snap.mode);
        const auto head = MapProjectedPoint(rawHeadX, rawHeadY, screenW, screenH, scaleX, scaleY, snap.mode);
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

        if (pipe1 != std::string::npos) {
            const std::string bonePart = (pipe2 == std::string::npos)
                                             ? line.substr(pipe1 + 1)
                                             : line.substr(pipe1 + 1, pipe2 - pipe1 - 1);
            std::istringstream bss(bonePart);
            std::string token;
            while (std::getline(bss, token, ';')) {
                int valid = 0;
                float bx = 0.0f, by = 0.0f;
                std::istringstream tss(token);
                if (tss >> valid >> bx >> by) {
                    BoneJoint j;
                    if (valid != 0 && front) {
                        auto mp = MapProjectedPoint(bx, by, screenW, screenH, scaleX, scaleY, snap.mode);
                        j.valid = std::isfinite(mp.first) && std::isfinite(mp.second);
                        j.x = mp.first;
                        j.y = mp.second;
                    }
                    e.bones.push_back(j);
                }
            }
        }

        snap.entities.push_back(std::move(e));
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
            MemoryCheats::Instance().SyncFromConfig();
        }

        std::this_thread::sleep_for(std::chrono::milliseconds(20));
    }
}

} // namespace Poseidon
