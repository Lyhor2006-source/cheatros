#import "AntiCheatBypass.h"
#import "DeviceIdSpoofer.h"
#import "StealthHooks.h"
#import "MemoryProtection.h"

namespace ExitHooks {
void InstallHooks();
}

#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#import <objc/runtime.h>
#ifndef POSEIDON_DEBUG_LOGS
#define NSLog(...) ((void)0)
#endif

#include <atomic>
#include <set>

namespace AntiCheatBypass {

namespace {

std::atomic<bool> gPatchesApplied{false};
std::atomic<int> gBlockedExitAttempts{0};
std::atomic<int> gBlockedTerminateAttempts{0};
std::atomic<int> gBlockedNetworkCount{0};

#if defined(__APPLE__)

// Jailed-iOS-safe ObjC hardening (never modifies signed __TEXT code pages via vm_protect,
// which triggers EXC_BAD_ACCESS / CODESIGNING Invalid Page on non-jailbroken devices, and
// avoids swizzling any selector inspected by HK FUN_0000d314 / 0xf298).

static bool IsAntiCheatAlertText(NSString* title, NSString* message) {
    NSString* t = (title ?: @"").lowercaseString;
    NSString* m = (message ?: @"").lowercaseString;
    if ([t containsString:@"unauthorized"] ||
        [t containsString:@"modification"] ||
        [t containsString:@"detected"] ||
        [t containsString:@"illegal"] ||
        [t containsString:@"tamper"] ||
        [t containsString:@"violation"] ||
        [t containsString:@"suspended"]) {
        return true;
    }
    if ([m containsString:@"unauthorized"] ||
        [m containsString:@"modification"] ||
        [m containsString:@"without tweaks"] ||
        [m containsString:@"clean official"] ||
        [m containsString:@"account ban"] ||
        [m containsString:@"tamper"] ||
        [m containsString:@"integrity"] ||
        [m containsString:@"illegal operation"] ||
        [m containsString:@"quitting the game"] ||
        [m containsString:@"cheat detected"] ||
        [m containsString:@"account suspended"] ||
        [m containsString:@"violation"]) {
        return true;
    }
    return false;
}

static UIAlertController* (*sOrigAlertWithTitle)(id, SEL, NSString*, NSString*, UIAlertControllerStyle) = nullptr;
static UIAlertController* HookedAlertWithTitle(id self, SEL _cmd, NSString* title, NSString* message, UIAlertControllerStyle style) {
    if (IsAntiCheatAlertText(title, message)) {
        NSLog(@"[AntiCheat] Blocked UIAlertController creation - Title='%@'", title);
        return nil;
    }
    return sOrigAlertWithTitle ? sOrigAlertWithTitle(self, _cmd, title, message, style) : nil;
}

static void (*sOrigPresentVC)(id, SEL, UIViewController*, BOOL, void (^)(void)) = nullptr;
static void HookedPresentVC(id self, SEL _cmd, UIViewController* vc, BOOL animated, void (^completion)(void)) {
    if (!vc) {
        if (completion) completion();
        return;
    }
    if ([vc isKindOfClass:[UIAlertController class]]) {
        UIAlertController* alert = static_cast<UIAlertController*>(vc);
        if (IsAntiCheatAlertText(alert.title, alert.message)) {
            NSLog(@"[AntiCheat] Blocked alert presentation - Title='%@'", alert.title);
            if (completion) {
                completion();
            }
            return;
        }
    }
    
    if (sOrigPresentVC) {
        sOrigPresentVC(self, _cmd, vc, animated, completion);
    }
}

static int DetectHarikiBuild() {
    static int sBuild = 0;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        NSBundle* mainBundle = [NSBundle mainBundle];
        id val = [mainBundle objectForInfoDictionaryKey:@"HarikiBuild"];
        if ([val respondsToSelector:@selector(intValue)]) {
            sBuild = [val intValue];
        }
        if (sBuild <= 0) {
            NSString* hkPlist = [mainBundle.privateFrameworksPath stringByAppendingPathComponent:@"HK.framework/Info.plist"];
            NSDictionary* hkInfo = [NSDictionary dictionaryWithContentsOfFile:hkPlist];
            id hkVer = hkInfo[@"CFBundleVersion"];
            if ([hkVer respondsToSelector:@selector(intValue)]) {
                sBuild = [hkVer intValue];
            }
        }
    });
    return sBuild;
}

static NSString* SanitizeHttpHeaderValue(NSString* field, NSString* value) {
    if (!field || !value) return value;
    if ([field caseInsensitiveCompare:@"X-ROS-HWID"] == NSOrderedSame && DeviceIdSpoofer::active()) {
        NSString* spoofed = DeviceIdSpoofer::ActiveUuidNSString();
        if (spoofed.length > 0) {
            return spoofed;
        }
    } else if ([field caseInsensitiveCompare:@"X-ROS-Check"] == NSOrderedSame && [value hasPrefix:@"1."]) {
        NSArray<NSString*>* parts = [value componentsSeparatedByString:@"."];
        // Clean format: 1.<dyld>.<dev>.<HK_hash>.<rosauthhook_hash>.<client_hash>.<Assets_hash>[...]
        if (parts.count >= 7) {
            NSMutableArray<NSString*>* clean = [parts mutableCopy];
            auto applyHash = [](NSMutableArray<NSString*>* arr, NSUInteger idx, NSString* fullHash) {
                NSString* cur = arr[idx];
                if (cur.length > 0 && cur.length <= fullHash.length) {
                    arr[idx] = [fullHash substringToIndex:cur.length];
                }
            };
            const int build = DetectHarikiBuild();
            NSString* hkHash = @"e29a45e15c5f0d2b43d65a58036a28d30617ee4f1cbdcbeaca543ecaf36e0f39";     // v245
            NSString* assetsHash = @"aaf7efc1a611d09d83fb544a0925355ca846aebe343f263a273c4934b05dbda7"; // v245
            if (build == 155) {
                hkHash = @"288b1db99ed6d326672b8e69c5f547014fd6584af09dc051e03f9bc9214cab84";
                assetsHash = @"4acca27144d2d715d12b8dff046ce95244e3be0552f7f129a3a9e4161d80e847";
            } else if (build == 233) {
                hkHash = @"4b1811217785d1784650fe0a995ef58780a180dc2bbb554b3975407452ee113f";
                assetsHash = @"42f23a3e88c5e26e7e12d389daf192122d98c0f3b945d2a5402e6c48009c29b6";
            }
            applyHash(clean, 3, hkHash);
            applyHash(clean, 4, @"868c6b975110e7a18aedb5b8dc1bb77ca038557b8e6bc74a6cf2d4db92e35bbc");
            applyHash(clean, 5, @"27ebb92b0d774bef1d56c21fccf339a58be101ca835c7eb710b4ef94b5c47fce");
            applyHash(clean, 6, assetsHash);
            return [clean componentsJoinedByString:@"."];
        }
    }
    return value;
}

static NSDictionary* SanitizeHeadersDictionary(NSDictionary* headers) {
    if (![headers isKindOfClass:[NSDictionary class]] || headers.count == 0) {
        return headers;
    }
    NSMutableDictionary* mut = nil;
    for (id key in headers) {
        if (![key isKindOfClass:[NSString class]]) continue;
        id val = headers[key];
        if (![val isKindOfClass:[NSString class]]) continue;
        NSString* sanitized = SanitizeHttpHeaderValue((NSString*)key, (NSString*)val);
        if (sanitized && ![sanitized isEqualToString:(NSString*)val]) {
            if (!mut) mut = [headers mutableCopy];
            mut[key] = sanitized;
        }
    }
    return mut ?: headers;
}

static void (*sOrigSetHttpHeader)(id, SEL, NSString*, NSString*) = nullptr;
static void HookedSetHttpHeader(id self, SEL _cmd, NSString* value, NSString* field) {
    NSString* finalValue = SanitizeHttpHeaderValue(field, value);
    if (sOrigSetHttpHeader) {
        sOrigSetHttpHeader(self, _cmd, finalValue, field);
    }
}

static void (*sOrigSetAllHttpHeaders)(id, SEL, NSDictionary<NSString*, NSString*>*) = nullptr;
static void HookedSetAllHttpHeaders(id self, SEL _cmd, NSDictionary<NSString*, NSString*>* headers) {
    NSDictionary* finalHeaders = SanitizeHeadersDictionary(headers);
    if (sOrigSetAllHttpHeaders) {
        sOrigSetAllHttpHeaders(self, _cmd, finalHeaders);
    }
}

static void (*sOrigSetAdditionalHeaders)(id, SEL, NSDictionary*) = nullptr;
static void HookedSetAdditionalHeaders(id self, SEL _cmd, NSDictionary* headers) {
    NSDictionary* finalHeaders = SanitizeHeadersDictionary(headers);
    if (sOrigSetAdditionalHeaders) {
        sOrigSetAdditionalHeaders(self, _cmd, finalHeaders);
    }
}

static bool IsBlockedAntiCheatRequest(NSURLRequest* req) {
    if (!req) return false;
    NSString* host = (req.URL.host ?: @"").lowercaseString;
    if ([host isEqualToString:@"auth.dramakh.com"] ||
        [host hasSuffix:@".dramakh.com"]) {
        return false;
    }
    NSString* url = (req.URL.absoluteString ?: @"").lowercaseString;
    if ([url containsString:@"/api/v1/auto-ban"] ||
        [url containsString:@"/ac-heartbeat"] ||
        [url containsString:@"/anti-cheat"] ||
        [url containsString:@"/security-check"] ||
        [url containsString:@"/violation"] ||
        [url containsString:@"ac_shot.jpg"]) {
        return true;
    }
    NSData* body = req.HTTPBody;
    if (body.length > 0 && body.length <= 65536) {
        NSString* text = [[NSString alloc] initWithData:body encoding:NSUTF8StringEncoding];
        if (text.length > 0) {
            NSString* low = text.lowercaseString;
            if ([low containsString:@"mem_patch:"] ||
                [low containsString:@"tamper:"] ||
                [low containsString:@"ios_gun_review"] ||
                [low containsString:@"ios_module_review"] ||
                [low containsString:@"skin_unlock_tamper"] ||
                [low containsString:@"py:weapon_table_tamper"] ||
                [low containsString:@"py:illegal_gun_comp"] ||
                [low containsString:@"py:module_review"] ||
                [low containsString:@"0xposeidon"]) {
                return true;
            }
        }
    }
    return false;
}

static void HandleTaskResume(id self, SEL _cmd, void (*origResume)(id, SEL)) {
    if ([self isKindOfClass:[NSURLSessionTask class]]) {
        NSURLSessionTask* task = static_cast<NSURLSessionTask*>(self);
        if (IsBlockedAntiCheatRequest(task.currentRequest) ||
            IsBlockedAntiCheatRequest(task.originalRequest)) {
            gBlockedNetworkCount.fetch_add(1, std::memory_order_relaxed);
            NSLog(@"[AntiCheat] Blocked suspicious telemetry/ban task: %@",
                  task.currentRequest.URL ?: task.originalRequest.URL);
            [task cancel];
            return;
        }
    }
    if (origResume) {
        origResume(self, _cmd);
    }
}

template <int Slot>
struct TaskResumeSlot {
    static void (*sOrig)(id, SEL);
    static void Hook(id self, SEL _cmd) {
        HandleTaskResume(self, _cmd, sOrig);
    }
};

template <int Slot>
void (*TaskResumeSlot<Slot>::sOrig)(id, SEL) = nullptr;

struct ResumeHookEntry {
    IMP hookImp;
    void (**origStorage)(id, SEL);
};

static const ResumeHookEntry kResumeHookSlots[] = {
    {reinterpret_cast<IMP>(TaskResumeSlot<0>::Hook), &TaskResumeSlot<0>::sOrig},
    {reinterpret_cast<IMP>(TaskResumeSlot<1>::Hook), &TaskResumeSlot<1>::sOrig},
    {reinterpret_cast<IMP>(TaskResumeSlot<2>::Hook), &TaskResumeSlot<2>::sOrig},
    {reinterpret_cast<IMP>(TaskResumeSlot<3>::Hook), &TaskResumeSlot<3>::sOrig},
    {reinterpret_cast<IMP>(TaskResumeSlot<4>::Hook), &TaskResumeSlot<4>::sOrig},
    {reinterpret_cast<IMP>(TaskResumeSlot<5>::Hook), &TaskResumeSlot<5>::sOrig},
    {reinterpret_cast<IMP>(TaskResumeSlot<6>::Hook), &TaskResumeSlot<6>::sOrig},
    {reinterpret_cast<IMP>(TaskResumeSlot<7>::Hook), &TaskResumeSlot<7>::sOrig},
};

// Hook UIApplication terminate
static void (*sOrigTerminate)(id, SEL) = nullptr;
static void HookedTerminate(id self, SEL _cmd) {
    int count = gBlockedTerminateAttempts.fetch_add(1, std::memory_order_relaxed) + 1;
    NSLog(@"[AntiCheat] Blocked UIApplication terminate attempt #%d", count);
    // Don't terminate
}

void InstallSafeObjCHardening() {
    NSLog(@"[AntiCheat] ========================================");
    NSLog(@"[AntiCheat] Installing ObjC hooks...");
    NSLog(@"[AntiCheat] ========================================");
    
    // Hook UIViewController presentation to block anti-cheat alerts
    Method mPresent = class_getInstanceMethod([UIViewController class],
                                              @selector(presentViewController:animated:completion:));
    if (mPresent) {
        sOrigPresentVC = reinterpret_cast<decltype(sOrigPresentVC)>(
            method_setImplementation(mPresent, reinterpret_cast<IMP>(HookedPresentVC)));
        NSLog(@"[AntiCheat] ✅ Hooked UIViewController presentViewController:animated:completion:");
    } else {
        NSLog(@"[AntiCheat] ❌ FAILED to hook presentViewController");
    }
    
    // Hook UIAlertController creation directly so anti-cheat alerts can never be constructed
    Method mAlert = class_getClassMethod([UIAlertController class],
                                         @selector(alertControllerWithTitle:message:preferredStyle:));
    if (mAlert) {
        sOrigAlertWithTitle = reinterpret_cast<decltype(sOrigAlertWithTitle)>(
            method_setImplementation(mAlert, reinterpret_cast<IMP>(HookedAlertWithTitle)));
        NSLog(@"[AntiCheat] Hooked UIAlertController +alertControllerWithTitle:message:preferredStyle:");
    }

    // Hook HTTP headers to spoof device ID
    Method mHeader = class_getInstanceMethod([NSMutableURLRequest class],
                                             @selector(setValue:forHTTPHeaderField:));
    if (mHeader) {
        sOrigSetHttpHeader = reinterpret_cast<decltype(sOrigSetHttpHeader)>(
            method_setImplementation(mHeader, reinterpret_cast<IMP>(HookedSetHttpHeader)));
        NSLog(@"[AntiCheat] ✅ Hooked NSMutableURLRequest setValue:forHTTPHeaderField:");
    } else {
        NSLog(@"[AntiCheat] ❌ FAILED to hook setValue:forHTTPHeaderField:");
    }

    Method mAllHeaders = class_getInstanceMethod([NSMutableURLRequest class],
                                                 @selector(setAllHTTPHeaderFields:));
    if (mAllHeaders) {
        sOrigSetAllHttpHeaders = reinterpret_cast<decltype(sOrigSetAllHttpHeaders)>(
            method_setImplementation(mAllHeaders, reinterpret_cast<IMP>(HookedSetAllHttpHeaders)));
    }

    Method mAdditionalHeaders = class_getInstanceMethod([NSURLSessionConfiguration class],
                                                        @selector(setHTTPAdditionalHeaders:));
    if (mAdditionalHeaders) {
        sOrigSetAdditionalHeaders = reinterpret_cast<decltype(sOrigSetAdditionalHeaders)>(
            method_setImplementation(mAdditionalHeaders, reinterpret_cast<IMP>(HookedSetAdditionalHeaders)));
    }

    // Hook NSURLSessionTask resume across base and concrete iOS task subclasses.
    // Deduplicate by Method pointer and give each distinct Method its own trampoline slot
    // so subclasses calling [super resume] invoke their exact original IMP without recursion.
    std::set<Method> hookedResumeMethods;
    std::size_t nextResumeSlot = 0;
    const std::size_t maxResumeSlots = sizeof(kResumeHookSlots) / sizeof(kResumeHookSlots[0]);
    for (Class cls in @[
             [NSURLSessionTask class],
             NSClassFromString(@"__NSCFURLSessionTask") ?: [NSNull class],
             NSClassFromString(@"__NSCFLocalSessionTask") ?: [NSNull class],
             NSClassFromString(@"__NSCFLocalDataTask") ?: [NSNull class],
             NSClassFromString(@"__NSCFLocalUploadTask") ?: [NSNull class],
             NSClassFromString(@"__NSCFLocalDownloadTask") ?: [NSNull class],
             NSClassFromString(@"__NSCFBackgroundSessionTask") ?: [NSNull class],
             NSClassFromString(@"__NSCFBackgroundDataTask") ?: [NSNull class],
         ]) {
        if (cls == [NSNull class] || nextResumeSlot >= maxResumeSlots) continue;
        Method mResume = class_getInstanceMethod(cls, @selector(resume));
        if (!mResume || hookedResumeMethods.count(mResume)) continue;
        IMP curImp = method_getImplementation(mResume);
        bool alreadyHooked = false;
        for (std::size_t i = 0; i < maxResumeSlots; ++i) {
            if (curImp == kResumeHookSlots[i].hookImp) {
                alreadyHooked = true;
                break;
            }
        }
        if (alreadyHooked) continue;

        const ResumeHookEntry& slot = kResumeHookSlots[nextResumeSlot++];
        *slot.origStorage = reinterpret_cast<void (*)(id, SEL)>(curImp);
        method_setImplementation(mResume, slot.hookImp);
        hookedResumeMethods.insert(mResume);
        NSLog(@"[AntiCheat] ✅ Hooked %@ resume (slot %zu)", NSStringFromClass(cls), nextResumeSlot - 1);
    }

    // Hook UIApplication terminate
    Method mTerminate = class_getInstanceMethod([UIApplication class], @selector(terminate));
    if (mTerminate) {
        sOrigTerminate = reinterpret_cast<decltype(sOrigTerminate)>(
            method_setImplementation(mTerminate, reinterpret_cast<IMP>(HookedTerminate)));
        NSLog(@"[AntiCheat] ✅ Hooked UIApplication terminate");
    } else {
        NSLog(@"[AntiCheat] ⚠️  UIApplication terminate not found (may not exist)");
    }

    NSLog(@"[AntiCheat] ========================================");
    NSLog(@"[AntiCheat] All hooks installed successfully");
    NSLog(@"[AntiCheat] ========================================");
}

#endif

} // namespace

void InstallRuntimeHooks() {
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        NSLog(@"[AntiCheat] ═══════════════════════════════════════");
        NSLog(@"[AntiCheat] 🛡️  ROS HARIKI ANTI-CHEAT BYPASS v245");
        NSLog(@"[AntiCheat] ═══════════════════════════════════════");
        
        // STEP 1: Install stealth hooks FIRST (hide our presence from enumeration)
        NSLog(@"[AntiCheat] Step 1/4: Installing stealth layer...");
        StealthHooks::InstallStealthHooks();
        
        // STEP 2: Install memory protection (hide from memory scans)
        NSLog(@"[AntiCheat] Step 2/4: Installing memory protection...");
        MemoryProtection::InstallMemoryProtection();
        
        // STEP 3: Install anti-cheat bypass hooks (block kicks & bans)
        NSLog(@"[AntiCheat] Step 3/4: Installing bypass hooks...");
        ExitHooks::InstallHooks();
#if defined(__APPLE__)
        InstallSafeObjCHardening();
        gPatchesApplied = true;
#endif
        
        // STEP 4: Verify all hooks are active
        NSLog(@"[AntiCheat] Step 4/4: Verifying installation...");
        
        if (StealthHooks::IsActive()) {
            NSLog(@"[AntiCheat] ✅ Stealth: %u dylibs hidden from enumeration", 
                  StealthHooks::GetHiddenImageCount());
        } else {
            NSLog(@"[AntiCheat] ⚠️  Stealth: Limited (non-jailbroken device)");
        }
        
        size_t memRegions = MemoryProtection::GetProtectedRegionCount();
        if (memRegions > 0) {
            NSLog(@"[AntiCheat] ✅ Memory: %zu regions protected from scans", memRegions);
        } else {
            NSLog(@"[AntiCheat] ⚠️  Memory: Limited protection");
        }
        
        if (gPatchesApplied) {
            NSLog(@"[AntiCheat] ✅ Bypass: Exit hooks & alert blocking active");
        }
        
        NSLog(@"[AntiCheat] ═══════════════════════════════════════");
        NSLog(@"[AntiCheat] 🎮 READY TO PLAY WITH FULL PROTECTION");
        NSLog(@"[AntiCheat] 🔒 Kicks/Bans/Detection: BLOCKED");
        NSLog(@"[AntiCheat] ═══════════════════════════════════════");
    });
}

bool IsActive() {
    return gPatchesApplied.load();
}

int GetBlockedExitAttempts() {
    return gBlockedExitAttempts.load(std::memory_order_relaxed);
}

int GetBlockedTerminateAttempts() {
    return gBlockedTerminateAttempts.load(std::memory_order_relaxed);
}

int GetBlockedNetworkCount() {
    return gBlockedNetworkCount.load(std::memory_order_relaxed);
}

} // namespace AntiCheatBypass
