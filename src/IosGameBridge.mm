#import "IosGameBridge.h"
#import "IosPythonRuntime.h"
#import "IosUI.h"
#import "KeyAuth.h"
#import "MemoryCheats.h"
#import "RosPayloadData.h"
#include "LootProtocol.h"
#include "EspProjection.h"

#import <CommonCrypto/CommonCryptor.h>
#import <CommonCrypto/CommonDigest.h>
#import <CommonCrypto/CommonHMAC.h>
#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <mutex>
#include <sstream>
#include <string>
#include <vector>
#include <sys/stat.h>

namespace IosGameBridge {

namespace {

class HostBackendImpl final : public IosUIBridge::IHostBackend {
public:
    void InitializeStorage() {
        NSArray<NSString*>* dirs = NSSearchPathForDirectoriesInDomains(NSCachesDirectory, NSUserDomainMask, YES);
        NSString* base = dirs.firstObject ?: NSTemporaryDirectory();
        NSString* dir = [base stringByAppendingPathComponent:@"RyomenX"];
        [[NSFileManager defaultManager] createDirectoryAtPath:dir
                                  withIntermediateDirectories:YES
                                                   attributes:nil
                                                        error:nil];
        baseDir_ = [dir UTF8String] ? [dir UTF8String] : "/tmp";
        espPath_ = baseDir_ + "/esp.txt";
        cfgPath_ = baseDir_ + "/aim_cfg.txt";
    }

    void TickFrame(float screenW, float screenH, float dt) override {
        (void)dt;
        auto& ctx = IosUIBridge::GetContext();

        // Auto-enable engine on first valid display if ESP or Aim is enabled
        if (!autoStarted_) {
            autoStarted_ = true;
            if (ctx.esp.masterEsp || ctx.aim.masterAim) {
                ctx.layout.engineStarted = true;
            }
        }

        // Apply pending Native memory freezes
        MemoryCheats::Tick();

        if ([UIApplication sharedApplication].applicationState != UIApplicationStateActive &&
                MemoryCheats::GetFlyEnabled()) {
            SetFlyEnabled(false);
        }

        const bool wantRuntime =
            ctx.layout.engineStarted ||
            ctx.esp.masterEsp ||
            ctx.visualGun.enabled || (ctx.layout.activeTab == 3 && ctx.layout.menuOpen) ||
            ctx.aim.masterAim || ctx.aim.rapidFire || ctx.aim.noReload || ctx.aim.freezeMagazine ||
            ctx.aim.silentAim || ctx.aim.silent360 || ctx.aim.silentTargetOnly ||
            ctx.esp.ipadView ||
            ctx.layout.enemyScale ||
            ctx.layout.walkThroughWalls || ctx.layout.underwaterWalk ||
            MemoryCheats::GetFlyEnabled() ||
            MemoryCheats::GetUndergroundEnabled() ||
            MemoryCheats::GetStatus(IosUIBridge::MemoryFeature::SpeedHack).enabled ||
            MemoryCheats::GetStatus(IosUIBridge::MemoryFeature::WallV1).enabled ||
            MemoryCheats::GetStatus(IosUIBridge::MemoryFeature::WallV2).enabled ||
            MemoryCheats::GetStatus(IosUIBridge::MemoryFeature::NoFallDamage).enabled ||
            MemoryCheats::GetStatus(IosUIBridge::MemoryFeature::NoGrass).enabled ||
            MemoryCheats::GetStatus(IosUIBridge::MemoryFeature::IpadView).enabled ||
            MemoryCheats::GetStatus(IosUIBridge::MemoryFeature::ClearFog).enabled ||
            MemoryCheats::GetStatus(IosUIBridge::MemoryFeature::NoRecoil).enabled ||
            MemoryCheats::GetStatus(IosUIBridge::MemoryFeature::SuperJump).enabled ||
            MemoryCheats::GetStatus(IosUIBridge::MemoryFeature::ZeroGravity).enabled ||
            MemoryCheats::GetStatus(IosUIBridge::MemoryFeature::AutoReload).enabled ||
            MemoryCheats::GetStatus(IosUIBridge::MemoryFeature::UnlimitedConsumables).enabled ||
            MemoryCheats::GetStatus(IosUIBridge::MemoryFeature::HealerAim).enabled;

        if (rapidFireWasEnabled_ != ctx.aim.rapidFire || noReloadWasEnabled_ != ctx.aim.noReload ||
                freezeMagazineWasEnabled_ != ctx.aim.freezeMagazine ||
                enemyScaleWasEnabled_ != ctx.layout.enemyScale ||
                wallWalkWasEnabled_ != ctx.layout.walkThroughWalls ||
                underwaterWalkWasEnabled_ != ctx.layout.underwaterWalk) {
            WriteAimConfig(screenW, screenH);
            rapidFireWasEnabled_ = ctx.aim.rapidFire;
            noReloadWasEnabled_ = ctx.aim.noReload;
            freezeMagazineWasEnabled_ = ctx.aim.freezeMagazine;
            enemyScaleWasEnabled_ = ctx.layout.enemyScale;
            wallWalkWasEnabled_ = ctx.layout.walkThroughWalls;
            underwaterWalkWasEnabled_ = ctx.layout.underwaterWalk;
        }
        if (!wantRuntime) {
            entities_.clear();
            lockablePlayers_.clear();
            inBattle_ = false;
            lastEspData_.clear();
            return;
        }

        ++tickCount_;
        if (tickCount_ % 10 == 1) {
            WriteAimConfig(screenW, screenH);
        }

        // Inject BigWorld Python runtime once BigWorld Py_IsInitialized() is ready
        if (!payloadInjected_ && (tickCount_ == 1 || tickCount_ % 60 == 0)) {
            TryInjectPayload();
        }

        if (payloadInjected_) {
            RefreshEspFrame(screenW, screenH);
        }
    }

    const std::vector<IosUIBridge::OverlayEntity>& GetEntities() override {
        return entities_;
    }

    const std::vector<IosUIBridge::LootEntry>& GetLootEntries(bool catalog) override {
        static const std::vector<IosUIBridge::LootEntry> empty;
        if (!inBattle_ || std::chrono::steady_clock::now() - lastLootFrame_ > std::chrono::milliseconds(500)) return empty;
        return catalog ? lootCatalog_ : lootEntries_;
    }

    IosUIBridge::AimLineTarget GetAimLineTarget() override {
        if (!inBattle_ || std::chrono::steady_clock::now() - lastAimLineFrame_ > std::chrono::milliseconds(300)) return {};
        return aimLineTarget_;
    }

    void SetEngineEnabled(bool enabled) override {
        auto& ctx = IosUIBridge::GetContext();
        ctx.layout.engineStarted = enabled;
        if (!enabled) {
            entities_.clear();
            lockablePlayers_.clear();
            inBattle_ = false;
            lastEspData_.clear();
            WriteAimConfig(844.0f, 390.0f);
            IosUI::PushToast("Engine paused");
        } else {
            payloadInjected_ = false;
            TryInjectPayload();
            IosUI::PushToast(payloadInjected_ ? "Engine active" : "Waiting for game match");
        }
    }

    void SetIpadView(bool enabled, float fovDeg) override {
        auto& ctx = IosUIBridge::GetContext();
        ctx.esp.ipadView = enabled;
        ctx.esp.cameraFovDeg = std::clamp(fovDeg, 80.0f, 130.0f);
        MemoryCheats::RequestFeature(IosUIBridge::MemoryFeature::IpadView, enabled, 1.0f);
        WriteAimConfig(lastW_, lastH_);
    }

    void ResetAllSettings() override {
        auto& ctx = IosUIBridge::GetContext();
        ctx.esp = IosUIBridge::EspSettings{};
        ctx.aim = IosUIBridge::AimSettings{};
        ctx.visualGun = IosUIBridge::VisualGunSettings{};
        if (MemoryCheats::GetStatus(IosUIBridge::MemoryFeature::NoRecoil).enabled)
            MemoryCheats::RequestFeature(IosUIBridge::MemoryFeature::NoRecoil, true, ctx.aim.RecoilReduction());
        ctx.layout.speedMultiplier = 2.0f;
        ctx.layout.flySpeed = 3.0f;
        ctx.layout.walkThroughWalls = false;
        ctx.layout.underwaterWalk = false;
        MemoryCheats::SetFlyEnabled(false);
        MemoryCheats::SetUndergroundEnabled(false);
        flyVerticalInput_.store(0.0f, std::memory_order_relaxed);
        hasSavedLoc_ = false;
        lockedPlayerId_ = 0;
        playerLockActive_ = false;
        airplaneLockActive_ = false;
        WriteAimConfig(lastW_, lastH_);
        IosUI::PushToast("Settings reset");
    }

    IosUIBridge::FeatureStatus GetMemoryFeatureStatus(IosUIBridge::MemoryFeature feature) override {
        auto status = MemoryCheats::GetStatus(feature);
        if (feature == IosUIBridge::MemoryFeature::UnlimitedConsumables && status.enabled) {
            status.active = false;
            const std::string path = baseDir_ + "/consumables_status.txt";
            struct stat info{};
            if (stat(path.c_str(), &info) == 0 && std::time(nullptr) - info.st_mtime <= 3) {
                FILE* fp = std::fopen(path.c_str(), "rb");
                if (fp) {
                    char text[512]{};
                    const size_t count = std::fread(text, 1, sizeof(text)-1, fp);
                    std::fclose(fp);
                    if (count) status.detail.assign(text, count);
                }
            } else {
                status.detail = inBattle_ ? "Waiting for consumables test data" : "Enter a playable scene to test consumables";
            }
        }
        if ((feature == IosUIBridge::MemoryFeature::HealerAim ||
             feature == IosUIBridge::MemoryFeature::AutoReload) && status.enabled) {
            const bool healer = feature == IosUIBridge::MemoryFeature::HealerAim;
            const std::string path = baseDir_ + (healer ? "/healer_status.txt" : "/ammo_status.txt");
            struct stat info = {};
            if (stat(path.c_str(), &info) == 0 && std::time(nullptr) - info.st_mtime <= 3) {
                FILE* fp = std::fopen(path.c_str(), "rb");
                if (fp) {
                    char buf[192] = {};
                    const size_t count = std::fread(buf, 1, sizeof(buf) - 1, fp);
                    std::fclose(fp);
                    if (count) status.detail.assign(buf, count);
                }
            } else {
                status.detail = payloadInjected_ ? "Runtime data pending" : "Engine loading";
            }
        }
        return status;
    }

    std::string GetAmmoDiagnosticReport() override {
        std::string report;
        for (const char* name : {"runtime_context.txt", "mode_inventory_catalog.txt", "ros_ammo_diag.txt"}) {
            const std::string path = baseDir_ + "/" + name;
            FILE* fp = std::fopen(path.c_str(), "rb");
            if (!fp) continue;
            char buf[65536]{};
            const size_t count = std::fread(buf, 1, sizeof(buf)-1, fp);
            std::fclose(fp);
            if (!count) continue;
            struct stat info{};
            const long age = stat(path.c_str(), &info) == 0 ? static_cast<long>(std::time(nullptr)-info.st_mtime) : -1;
            report += "\n=== " + std::string(name) + " (age " + std::to_string(age) + "s) ===\n";
            report.append(buf,count);
        }
        return report;
    }

    std::string GetConsumableDiagnosticReport() override {
        const std::string path = baseDir_ + "/consumables_diag.txt";
        FILE* fp = std::fopen(path.c_str(), "rb");
        if (!fp) return "Waiting for consumables report. Enter a playable scene with the engine running.";
        std::string data(60000, '\0');
        data.resize(std::fread(&data[0], 1, data.size(), fp));
        std::fclose(fp);
        struct stat info{};
        const long age = stat(path.c_str(), &info) == 0 ? static_cast<long>(std::time(nullptr)-info.st_mtime) : -1;
        return "Consumables report (age " + std::to_string(age) + "s)\n" + data;
    }

    bool RequestMemoryFeature(IosUIBridge::MemoryFeature feature, bool enable, float param) override {
        const bool ok = MemoryCheats::RequestFeature(feature, enable, param);
        WriteAimConfig(lastW_, lastH_);
        return ok;
    }

    void SetSpeedMultiplier(float multiplier) override {
        MemoryCheats::SetSpeedMultiplier(multiplier);
        WriteAimConfig(lastW_, lastH_);
    }

    const char* GetMemoryFeatureName(IosUIBridge::MemoryFeature feature) override {
        return MemoryCheats::GetFeatureName(feature);
    }

    bool GetFlyEnabled() override {
        return MemoryCheats::GetFlyEnabled();
    }

    void SetFlyEnabled(bool enabled) override {
        MemoryCheats::SetFlyEnabled(enabled);
        if (!enabled) {
            flyVerticalInput_.store(0.0f, std::memory_order_relaxed);
        }
        WriteAimConfig(lastW_, lastH_);
    }

    void SetFlyVerticalInput(float dir) override {
        const float clamped = std::isfinite(dir) ? std::clamp(dir, -1.0f, 1.0f) : 0.0f;
        if (std::fabs(clamped - flyVerticalInput_.load(std::memory_order_relaxed)) > 0.01f) {
            flyVerticalInput_.store(clamped, std::memory_order_relaxed);
            WriteAimConfig(lastW_, lastH_);
        }
    }

    std::string GetFlyStatus() override {
        if (!GetFlyEnabled()) return "OFF";
        if (!payloadInjected_) return injectionStatus_;
        const std::string path = baseDir_ + "/fly_status.txt";
        struct stat info{};
        if (stat(path.c_str(), &info) == 0 && std::time(nullptr) - info.st_mtime <= 3) {
            FILE* fp = std::fopen(path.c_str(), "rb");
            if (fp) {
                char text[384]{};
                const size_t count = std::fread(text, 1, sizeof(text) - 1, fp);
                std::fclose(fp);
                if (count) return std::string(text, count);
            }
        }
        return "Waiting for flight callback";
    }

    bool GetUndergroundEnabled() override {
        return MemoryCheats::GetUndergroundEnabled();
    }

    void SetUndergroundEnabled(bool enabled) override {
        MemoryCheats::SetUndergroundEnabled(enabled);
        WriteAimConfig(lastW_, lastH_);
    }

    bool GetPlaneFireEnabled() override { return false; }
    void SetPlaneFireEnabled(bool enabled) override {
        (void)enabled;
        IosUI::PushToast("Plane Fire not bundled");
    }

    bool HasSavedLocation() override { return hasSavedLoc_; }

    bool ExecuteTeleportAction(const char* action, const char* target, int arg) override {
        (void)target;
        (void)arg;
        if (!action) return false;
        const std::string act(action);

        if (act == "save") {
            if (!inBattle_) {
                IosUI::PushToast("Enter match or Rostopia to save location");
                return false;
            }
            savedX_ = localX_;
            savedY_ = localY_;
            savedZ_ = localZ_;
            hasSavedLoc_ = true;
            IosUI::PushToast("Location saved");
            return true;
        }

        if (act == "saved") {
            if (!hasSavedLoc_) {
                IosUI::PushToast("No saved location");
                return false;
            }
            if (!payloadInjected_) {
                IosUI::PushToast("Match Python runtime not active");
                return false;
            }
            char cmd[128];
            std::snprintf(cmd, sizeof(cmd), "_pb_teleport_to(%.4f, %.4f, %.4f)\n", savedX_, savedY_, savedZ_);
            const bool ok = IosPythonRuntime::Execute(cmd);
            IosUI::PushToast(ok ? "Teleported to saved" : "Teleport failed");
            return ok;
        }

        if (act == "parachute_jump") {
            if (!payloadInjected_) {
                IosUI::PushToast("Enter airplane first");
                return false;
            }
            const bool ok = IosPythonRuntime::Execute("_pb_jump_from_plane()\n");
            IosUI::PushToast(ok ? "Jump triggered" : "Jump unavailable");
            return ok;
        }

        if (act == "lock" || act == "unlock") {
            if (target && std::strcmp(target, "airplane") == 0) {
                airplaneLockActive_ = false;
                IosUI::PushToast("Airplane Lock not bundled");
                return false;
            }
            if (act == "unlock") {
                playerLockActive_ = false;
                return true;
            }
            if (!inBattle_ || entities_.empty()) {
                IosUI::PushToast("No enemy target in match");
                return false;
            }
            uint64_t targetId = lockedPlayerId_;
            if (targetId == 0) {
                float bestDist = 1e9f;
                for (const auto& e : entities_) {
                    if (ignoreBotsInLock_ && e.isBot) continue;
                    if (e.distanceMeters < bestDist) {
                        bestDist = e.distanceMeters;
                        targetId = e.playerId;
                    }
                }
            }
            if (targetId == 0) {
                IosUI::PushToast("No matching enemy");
                return false;
            }
            char cmd[96];
            std::snprintf(cmd, sizeof(cmd), "_pb_teleport_entity(%llu)\n", static_cast<unsigned long long>(targetId));
            const bool ok = IosPythonRuntime::Execute(cmd);
            IosUI::PushToast(ok ? "Teleported to enemy" : "Target unavailable");
            return ok;
        }

        if (act == "item") {
            IosUI::PushToast("Item Teleport not bundled");
            return false;
        }

        return false;
    }

    std::vector<IosUIBridge::PickerItemEntry> GetTeleportItems() override { return {}; }
    std::string GetSelectedItemName() override { return {}; }
    void SelectTeleportItem(int itemId) override {
        (void)itemId;
        IosUI::PushToast("Item Teleport not bundled");
    }
    bool GetMapTeleportEnabled() override { return false; }
    void SetMapTeleportEnabled(bool enabled) override {
        (void)enabled;
        IosUI::PushToast("Map Teleport not bundled");
    }

    std::vector<IosUIBridge::PlayerTargetEntry> GetLockablePlayers() override {
        return lockablePlayers_;
    }

    uint64_t GetBattleSession() override { return battleSession_; }

    uint64_t GetLockedPlayerId() override { return lockedPlayerId_; }
    void SetLockedPlayerId(uint64_t id) override { lockedPlayerId_ = id; }

    bool IsLockActive(const char* kind) override {
        if (kind && std::strcmp(kind, "airplane") == 0) return airplaneLockActive_;
        return playerLockActive_;
    }

    bool GetIgnoreBotsInLock() override { return ignoreBotsInLock_; }
    void SetIgnoreBotsInLock(bool ignore) override { ignoreBotsInLock_ = ignore; }

    int GetSelectedHandSlot() override { return -1; }
    bool IsHandOverrideEnabled() override { return false; }
    void DisableHandOverride() override {}
    bool SelectHandSlot(int slot) override {
        (void)slot;
        IosUI::PushToast("Hand Override not bundled");
        return false;
    }
    const char* GetHandSlotName(int slot) override {
        static const char* kNames[5] = {"AWM", "RPG", "BARRETT", "BOW", "CROSSBOW"};
        return (slot >= 0 && slot < 5) ? kNames[slot] : "Weapon";
    }

private:
    void TryInjectPayload() {
        if (baseDir_.empty()) {
            InitializeStorage();
        }
        if (!IosPythonRuntime::IsPythonInitialized()) {
            injectionStatus_ = "Python unavailable: " + IosPythonRuntime::GetDiagnostics();
            return;
        }

        std::uint8_t masterKey[32] = {};
        if (!KeyAuth::GetPayloadKey(masterKey)) {
            injectionStatus_ = "Payload authorization pending";
            return;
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
            injectionStatus_ = "Payload key mismatch; install the matching build";
            return;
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
            injectionStatus_ = "Payload decrypt initialization failed";
            return;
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
            injectionStatus_ = "Payload decryption failed";
            return;
        }

        std::string preamble = "_RYOMENX_DIR = '";
        preamble += baseDir_;
        preamble += "'\n";
        std::string script = preamble + plaintext;
        zeroMem(&plaintext[0], plaintext.size());

        std::string err;
        if (IosPythonRuntime::Execute(script, &err)) {
            payloadInjected_ = true;
            injectionStatus_ = "Payload running";
        } else {
            injectionStatus_ = err;
        }
        zeroMem(&script[0], script.size());
    }

    void WriteAimConfig(float screenW, float screenH) {
        if (cfgPath_.empty()) return;
        lastW_ = std::max(screenW, 1.0f);
        lastH_ = std::max(screenH, 1.0f);
        const float scale = static_cast<float>([UIScreen mainScreen].scale);
        const float fbW = lastW_ * std::max(scale, 1.0f);
        const float fbH = lastH_ * std::max(scale, 1.0f);

        const auto& ctx = IosUIBridge::GetContext();
        const auto& aim = ctx.aim;
        const auto& esp = ctx.esp;
        const auto& lay = ctx.layout;

        const float assistPct = std::clamp(aim.aimPower, 10.0f, 100.0f);
        const int speedOn = MemoryCheats::GetStatus(IosUIBridge::MemoryFeature::SpeedHack).enabled ? 1 : 0;
        const int noFallOn = MemoryCheats::GetStatus(IosUIBridge::MemoryFeature::NoFallDamage).enabled ? 1 : 0;
        const int camWideOn = MemoryCheats::GetStatus(IosUIBridge::MemoryFeature::IpadView).enabled ? 1 : 0;
        const int autoReloadOn = MemoryCheats::GetStatus(IosUIBridge::MemoryFeature::AutoReload).enabled ? 1 : 0;
        const int healerAimOn = MemoryCheats::GetStatus(IosUIBridge::MemoryFeature::HealerAim).enabled ? 1 : 0;
        const int consumablesOn = MemoryCheats::GetStatus(IosUIBridge::MemoryFeature::UnlimitedConsumables).enabled ? 1 : 0;

        char buf[1024];
        std::snprintf(
            buf, sizeof(buf),
            "%d %d %.2f %.2f %.2f %d %d %d %.2f %.2f %.2f 0 0 %d %d 1 %.2f %.2f 0 0 %.2f %.2f 0 %.2f 1 %d %d %d %.2f %d %.2f 0 %d 0 0 0 %d %d 0 0 0.00 0 0 %d %d %d %.2f %d %llu %llu %d %d %d %d %.2f %d %d %.2f %.2f %d %.2f %d %d %d\n",
            aim.masterAim ? 1 : 0,                                  // c[0]
            aim.triggerMode,                                        // c[1]
            aim.fovRadiusPx,                                        // c[2]
            1.0,                                                    // c[3] reserved, no extra smoothing
            assistPct,                                              // c[4] Aim Assist 10..100%
            aim.visibleCheck ? 1 : 0,                               // c[5]
            aim.ignoreKnocked ? 1 : 0,                              // c[6]
            aim.targetBone,                                         // c[7]
            lastW_,                                                 // c[8]
            lastH_,                                                 // c[9]
            aim.aimRangeMeters,                                     // c[10]
            aim.silentAim ? 1 : 0,                                  // c[13]
            aim.silent360 ? 1 : 0,                                  // c[14]
            fbW, fbH,                                               // c[16..17]
            fbW, fbH,                                               // c[20..21]
            std::clamp(aim.aimRangeMeters, 5.0f, 500.0f),           // c[23]
            (!aim.targetBots || esp.hideBots) ? 1 : 0,              // c[25]
            (esp.skeleton || esp.xray) ? 1 : 0,                     // c[26]
            esp.ipadView ? 1 : 0,                                   // c[27]
            esp.cameraFovDeg,                                       // c[28]
            speedOn,                                                // c[29]
            lay.speedMultiplier,                                    // c[30]
            noFallOn,                                               // c[32]
            0,                                                      // c[36] reserved; Fast Parachute uses native memory patch
            camWideOn,                                              // c[37]
            autoReloadOn,                                           // c[43]
            0,                                                      // c[44] reserved; removed ammo feature
            healerAimOn,                                            // c[45]
            std::clamp(aim.silentDistMeters, 10.0f, 1000.0f),          // c[46]
            aim.silentTargetOnly ? 1 : 0,                            // c[47]
            static_cast<unsigned long long>(aim.silentTargetId),     // c[48]
            static_cast<unsigned long long>(aim.silentTargetSession), // c[49]
            aim.showAimLine ? 1 : 0,                                  // c[50]
            aim.aimLineMode,                                          // c[51]
            consumablesOn,                                          // c[52], consumables experiment
            (aim.rapidFire && [UIApplication sharedApplication].applicationState == UIApplicationStateActive) ? 1 : 0, // c[53]
            std::clamp(aim.rapidFireMultiplier, 1.0f, 20.0f),          // c[54]
            (aim.noReload && [UIApplication sharedApplication].applicationState == UIApplicationStateActive) ? 1 : 0, // c[55]
            (MemoryCheats::GetFlyEnabled() && [UIApplication sharedApplication].applicationState == UIApplicationStateActive) ? 1 : 0, // c[56]
            std::clamp(lay.flySpeed, 1.0f, 10.0f),                    // c[57]
            flyVerticalInput_.load(std::memory_order_relaxed),      // c[58]
            (lay.enemyScale && [UIApplication sharedApplication].applicationState == UIApplicationStateActive) ? 1 : 0, // c[59]
            std::clamp(lay.enemyScaleVal, 1.0f, 10.0f),             // c[60]
            (aim.freezeMagazine && [UIApplication sharedApplication].applicationState == UIApplicationStateActive) ? 1 : 0, // c[61]
            (lay.walkThroughWalls && [UIApplication sharedApplication].applicationState == UIApplicationStateActive) ? 1 : 0, // c[62]
            (lay.underwaterWalk && [UIApplication sharedApplication].applicationState == UIApplicationStateActive) ? 1 : 0); // c[63]

        const std::string tmpPath = cfgPath_ + ".new";
        FILE* fp = std::fopen(tmpPath.c_str(), "wb");
        if (fp) {
            std::fwrite(buf, 1, std::strlen(buf), fp);
            std::fclose(fp);
            std::rename(tmpPath.c_str(), cfgPath_.c_str());
        }
        const auto& visual = ctx.visualGun;
        std::ostringstream loot;
        loot << (visual.enabled ? 1 : 0) << ' ' << std::clamp(visual.rangeMeters, 10.0f, 1000.0f) << '\n';
        for (int category = 0; category < 3; ++category) {
            loot << (visual.categories[category] ? 1 : 0);
            for (int id : visual.selected[category]) if (id > 0) loot << ' ' << id;
            loot << '\n';
        }
        const std::string lootText = loot.str();
        if (lootText != lastLootConfig_) {
            const std::string path = baseDir_ + "/visual_gun_cfg.txt", temp = path + ".new";
            FILE* output = std::fopen(temp.c_str(), "wb");
            if (output) {
                const bool written = std::fwrite(lootText.data(), 1, lootText.size(), output) == lootText.size();
                const bool closed = std::fclose(output) == 0;
                if (written && closed && std::rename(temp.c_str(), path.c_str()) == 0) lastLootConfig_ = lootText;
            }
        }
    }

    void RefreshEspFrame(float screenW, float screenH) {
        if (espPath_.empty()) return;
        FILE* fp = std::fopen(espPath_.c_str(), "rb");
        if (!fp) return;

        std::fseek(fp, 0, SEEK_END);
        const long fsize = std::ftell(fp);
        if (fsize <= 0 || fsize > 1024 * 1024) {
            std::fclose(fp);
            entities_.clear();
            lockablePlayers_.clear();
            inBattle_ = false;
            lastEspData_.clear();
            return;
        }
        std::fseek(fp, 0, SEEK_SET);
        std::string data(static_cast<size_t>(fsize), '\0');
        const size_t nread = std::fread(&data[0], 1, static_cast<size_t>(fsize), fp);
        std::fclose(fp);
        data.resize(nread);

        if (data == lastEspData_ && screenW == lastEspW_ && screenH == lastEspH_) return;
        lastEspData_ = data;
        lastEspW_ = screenW;
        lastEspH_ = screenH;

        ParseEspBuffer(data, screenW, screenH);
    }

    void ParseEspBuffer(const std::string& data, float screenW, float screenH) {
        entities_.clear();
        lootEntries_.clear();
        lootCatalog_.clear();
        lockablePlayers_.clear();
        aimLineTarget_ = {};

        const float scale = std::max(1.0f, static_cast<float>([UIScreen mainScreen].scale));
        int projectionUnits = 0;
        auto mapPoint = [&](float x, float y) -> std::pair<float, float> {
            return EspProjection::Map(x, y, screenW, screenH, scale, projectionUnits);
        };

        std::istringstream stream(data);
        std::string line;
        if (!std::getline(stream, line)) {
            inBattle_ = false;
            return;
        }

        int hdrCount = 0;
        float me6[9] = {};
        int mode = 0, bs = 0, trig = 0;
        std::istringstream hdrStream(line);
        if (!(hdrStream >> hdrCount)) {
            inBattle_ = false;
            return;
        }
        if (!(hdrStream >> me6[0] >> me6[1] >> me6[2] >> me6[3] >> me6[4] >> me6[5] >> me6[6] >> me6[7] >> me6[8] >> mode >> bs >> trig)) {
            inBattle_ = false;
            battleSession_ = 0;
            auto& aim = IosUIBridge::GetContext().aim;
            aim.silentTargetId = 0;
            aim.silentTargetSession = 0;
            aim.silentTargetLabel.clear();
            return;
        }
        inBattle_ = true;
        lastLootFrame_ = std::chrono::steady_clock::now();
        uint64_t session = 0;
        hdrStream >> session;
        int lineKind = 0, lineOnScreen = 0;
        uint64_t lineId = 0, frameNumber = 0;
        float lineX = 0, lineY = 0;
        if ((hdrStream >> lineKind >> lineId >> lineX >> lineY >> lineOnScreen >> frameNumber) &&
                lineKind >= 1 && lineKind <= 3 && lineId && frameNumber &&
                std::isfinite(lineX) && std::isfinite(lineY) &&
                std::fabs(lineX) <= 10000.0f && std::fabs(lineY) <= 10000.0f) {
            aimLineTarget_ = {true, lineOnScreen != 0, lineX, lineY};
            lastAimLineFrame_ = std::chrono::steady_clock::now();
        }
        // Optional frame-wide coordinate contract; old payloads retain legacy mapping.
        std::string projectionTag;
        int declaredUnits = 0;
        if (hdrStream >> projectionTag >> declaredUnits && projectionTag == "P1" &&
                declaredUnits >= 0 && declaredUnits <= 2) projectionUnits = declaredUnits;
        auto& aim = IosUIBridge::GetContext().aim;
        if (session != battleSession_) {
            aim.silentTargetId = 0;
            aim.silentTargetSession = 0;
            aim.silentTargetLabel.clear();
            battleSession_ = session;
        }
        localX_ = me6[0];
        localY_ = me6[1];
        localZ_ = me6[2];

        while (std::getline(stream, line)) {
            if (line.empty()) continue;
            if (line[0] == 'C' || line[0] == 'L') {
                IosUIBridge::LootEntry row;
                bool catalog = false;
                if (LootProtocol::Parse(line, row, catalog)) {
                    auto& entries = catalog ? lootCatalog_ : lootEntries_;
                    if (entries.size() < 512) entries.push_back(std::move(row));
                }
                continue;
            }
            const size_t sep1 = line.find('|');
            if (sep1 == std::string::npos) continue;
            const size_t sep2 = line.find('|', sep1 + 1);

            const std::string mainPart = line.substr(0, sep1);
            const std::string bonePart = (sep2 != std::string::npos)
                ? line.substr(sep1 + 1, sep2 - sep1 - 1)
                : line.substr(sep1 + 1);

            std::istringstream ms(mainPart);
            float fsx = 0, fsy = 0, hsx = 0, hsy = 0;
            int on = 0;
            float px = 0, py = 0, pz = 0, vx = 0, vy = 0, vz = 0;
            int hp = 0, mhp = 100, enemy = 0, vis = 0;
            float distRaw = 0;
            int knocked = 0, bot = 0, team = 0, sh = 0, msh = 0, inVeh = 0;
            uint64_t eid = 0;
            std::string nick;

            if (!(ms >> fsx >> fsy >> hsx >> hsy >> on >> px >> py >> pz >> vx >> vy >> vz
                     >> hp >> mhp >> enemy >> vis >> distRaw >> knocked >> bot >> team
                     >> sh >> msh >> inVeh >> eid >> nick)) {
                continue;
            }
            if (enemy == 0) continue;

            IosUIBridge::OverlayEntity ent;
            ent.isBot = (bot != 0);
            ent.isKnocked = (knocked != 0);
            ent.visible = (vis != 0);
            ent.onScreen = (on != 0);
            ent.teamId = team;
            ent.playerId = eid;
            ent.health = static_cast<float>(std::max(0, hp));
            ent.maxHealth = static_cast<float>(std::max(1, mhp));
            ent.distanceMeters = distRaw / 10.0f;
            ent.name = nick;

            EspProjection::Apply(ent, fsx, fsy, hsx, hsy, on, px, py, pz,
                                 me6, screenW, screenH, scale, projectionUnits);

            // Parse up to 16 bones separated by ';'
            std::istringstream bStream(bonePart);
            std::string bToken;
            int bIdx = 0;
            while (bIdx < 16 && std::getline(bStream, bToken, ';')) {
                int valid = 0;
                float bx = 0.0f, by = 0.0f;
                std::istringstream singleBone(bToken);
                if (singleBone >> valid >> bx >> by) {
                    if (valid != 0 && std::isfinite(bx) && std::isfinite(by)) {
                        auto [sbx, sby] = mapPoint(bx, by);
                        ent.boneValid[bIdx] = std::isfinite(sbx) && std::isfinite(sby);
                        ent.bonePos[bIdx][0] = sbx;
                        ent.bonePos[bIdx][1] = sby;
                    }
                }
                ++bIdx;
            }

            IosUIBridge::PlayerTargetEntry pt;
            pt.id = eid;
            char lbl[96];
            std::snprintf(lbl, sizeof(lbl), "%s (%.0fm)", nick.c_str(), ent.distanceMeters);
            pt.label = lbl;
            lockablePlayers_.push_back(std::move(pt));

            entities_.push_back(std::move(ent));
        }
    }

    std::string baseDir_;
    std::vector<IosUIBridge::LootEntry> lootEntries_, lootCatalog_;
    std::string lastLootConfig_;
    std::string lastAimConfig_;
    std::chrono::steady_clock::time_point lastLootFrame_{};
    uint64_t battleSession_ = 0;
    IosUIBridge::AimLineTarget aimLineTarget_;
    std::chrono::steady_clock::time_point lastAimLineFrame_{};
    std::string espPath_;
    std::string cfgPath_;
    std::string lastEspData_;
    float lastEspW_ = 0.0f;
    float lastEspH_ = 0.0f;

    std::vector<IosUIBridge::OverlayEntity> entities_;
    std::vector<IosUIBridge::PlayerTargetEntry> lockablePlayers_;
    std::atomic<float> flyVerticalInput_{0.0f};

    uint64_t tickCount_ = 0;
    bool rapidFireWasEnabled_ = false;
    bool noReloadWasEnabled_ = false;
    bool freezeMagazineWasEnabled_ = false;
    bool enemyScaleWasEnabled_ = false;
    bool wallWalkWasEnabled_ = false;
    bool underwaterWalkWasEnabled_ = false;
    bool autoStarted_ = false;
    bool payloadInjected_ = false;
    std::string injectionStatus_ = "Waiting for Python runtime";
    bool inBattle_ = false;
    bool hasSavedLoc_ = false;
    float localX_ = 0.0f, localY_ = 0.0f, localZ_ = 0.0f;
    float savedX_ = 0.0f, savedY_ = 0.0f, savedZ_ = 0.0f;
    float lastW_ = 844.0f, lastH_ = 390.0f;

    uint64_t lockedPlayerId_ = 0;
    bool playerLockActive_ = false;
    bool airplaneLockActive_ = false;
    bool ignoreBotsInLock_ = true;
};

HostBackendImpl& GetBackendInstance() {
    static HostBackendImpl instance;
    return instance;
}

} // namespace

void Initialize() {
    GetBackendInstance().InitializeStorage();
    MemoryCheats::Initialize();
    IosPythonRuntime::Resolve();
}

void Shutdown() {
    GetBackendInstance().SetFlyEnabled(false);
    MemoryCheats::Shutdown();
}

IosUIBridge::IHostBackend& Backend() {
    return GetBackendInstance();
}

} // namespace IosGameBridge
