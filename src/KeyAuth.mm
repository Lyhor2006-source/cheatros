// Objective-C++, ROS Hariki v146 client, iOS arm64, native key authorization.
#import "KeyAuth.h"
#import "LegacyBypass.h"
#include "ObfStr.h"
#import <CFNetwork/CFNetwork.h>
#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>

#include <array>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <dlfcn.h>
#include <mach-o/dyld.h>
#include <mutex>
#include <string>
#include <sys/sysctl.h>
#include <unistd.h>

namespace KeyAuth {

namespace {

std::atomic<bool> gAuthorized{false};
std::atomic<bool> gBusy{false};
std::atomic<bool> gTampered{false};
std::atomic<int> gTamperReason{0}; // 0=none, 1=debugger, 2=reversing-dylib
std::atomic<double> gExpiryEpoch{0.0};
std::atomic<long long> gLastTamperCheckMs{0};
std::mutex gMutex;
std::string gStatus = "Enter your 0xposeidon license key";
std::string gDeviceId;
std::array<std::uint8_t, 32> gPayloadKey{};
bool gHasPayloadKey = false;

void SecureZero(void* ptr, std::size_t len) {
    volatile std::uint8_t* p = static_cast<volatile std::uint8_t*>(ptr);
    while (len--) {
        *p++ = 0;
    }
}

void ClearPayloadKeyLocked() {
    SecureZero(gPayloadKey.data(), gPayloadKey.size());
    gHasPayloadKey = false;
}

bool ParseHexKey(NSString* hexStr, std::array<std::uint8_t, 32>& outKey) {
    if (![hexStr isKindOfClass:[NSString class]] || hexStr.length != 64) {
        return false;
    }
    const char* s = [hexStr UTF8String];
    if (!s) return false;
    auto hexVal = [](char c) -> int {
        if (c >= '0' && c <= '9') return c - '0';
        if (c >= 'a' && c <= 'f') return 10 + (c - 'a');
        if (c >= 'A' && c <= 'F') return 10 + (c - 'A');
        return -1;
    };
    for (std::size_t i = 0; i < 32; ++i) {
        int hi = hexVal(s[i * 2]);
        int lo = hexVal(s[i * 2 + 1]);
        if (hi < 0 || lo < 0) return false;
        outKey[i] = static_cast<std::uint8_t>((hi << 4) | lo);
    }
    return true;
}

static NSString* const kSavedKeyDefaults = @"0xposeidon_license_key_v1";
static std::string DecodeAuthUrl() {
    static const unsigned char kEnc[] = {
        0x32, 0x2e, 0x2e, 0x2a, 0x29, 0x60, 0x75, 0x75, 0x3b, 0x2f, 0x2e, 0x32, 0x74, 0x3e,
        0x28, 0x3b, 0x37, 0x3b, 0x31, 0x32, 0x74, 0x39, 0x35, 0x37, 0x75, 0x3b, 0x2a, 0x33,
        0x75, 0x2c, 0x6b, 0x75, 0x3b, 0x39, 0x2e, 0x33, 0x2c, 0x3b, 0x2e, 0x3f
    };
    std::string out(sizeof(kEnc), '\0');
    for (size_t i = 0; i < sizeof(kEnc); ++i) {
        out[i] = static_cast<char>(kEnc[i] ^ 0x5A);
    }
    return out;
}

bool CheckDebuggerSysctl() {
    int mib[4] = {CTL_KERN, KERN_PROC, KERN_PROC_PID, getpid()};
    struct kinfo_proc info;
    std::memset(&info, 0, sizeof(info));
    size_t size = sizeof(info);
    if (sysctl(mib, 4, &info, &size, nullptr, 0) == 0) {
        return (info.kp_proc.p_flag & P_TRACED) != 0;
    }
    return false;
}

bool CheckInjectedDylibs() {
    const uint32_t count = _dyld_image_count();
    for (uint32_t i = 0; i < count; ++i) {
        const char* name = _dyld_get_image_name(i);
        if (!name) continue;
        if (std::strstr(name, OBF_STR("FridaGadget")) ||
            std::strstr(name, OBF_STR("frida-agent")) ||
            std::strstr(name, OBF_STR("cycript")) ||
            std::strstr(name, OBF_STR("RevealServer")) ||
            std::strstr(name, OBF_STR("SSLKillSwitch")) ||
            std::strstr(name, OBF_STR("TrustMe")) ||
            std::strstr(name, OBF_STR("FLEX"))) {
            return true;
        }
    }
    return false;
}

bool CheckSystemProxy() {
    CFDictionaryRef proxySettings = CFNetworkCopySystemProxySettings();
    if (!proxySettings) return false;
    NSDictionary* dict = CFBridgingRelease(proxySettings);
    BOOL httpOn = [dict[@"HTTPEnable"] boolValue];
    BOOL httpsOn = [dict[@"HTTPSEnable"] boolValue];
    BOOL socksOn = [dict[@"SOCKSEnable"] boolValue];
    return (httpOn || httpsOn || socksOn);
}

void ApplyAntiDebug() {
    using ptrace_fn = int (*)(int, pid_t, caddr_t, int);
    auto fn = reinterpret_cast<ptrace_fn>(dlsym(RTLD_DEFAULT, OBF_STR("ptrace")));
    if (fn) {
        fn(31 /* PT_DENY_ATTACH */, 0, nullptr, 0);
    }
    if (CheckDebuggerSysctl()) {
        gTamperReason.store(1, std::memory_order_relaxed);
        gTampered.store(true);
        gAuthorized.store(false);
    } else if (CheckInjectedDylibs()) {
        gTamperReason.store(2, std::memory_order_relaxed);
        gTampered.store(true);
        gAuthorized.store(false);
    }
}

void PerformActivation(NSString* keyStr) {
    if (!keyStr || keyStr.length == 0) {
        std::lock_guard<std::mutex> lock(gMutex);
        gStatus = "License key cannot be empty";
        return;
    }
    if (IsTampered()) {
        int reason = gTamperReason.load(std::memory_order_relaxed);
        std::lock_guard<std::mutex> lock(gMutex);
        gStatus = (reason == 1)   ? "Security check failed (DBG)"
                  : (reason == 2) ? "Security check failed (RE)"
                                  : "Security check failed";
        return;
    }

    if (CheckSystemProxy()) {
        std::lock_guard<std::mutex> lock(gMutex);
        ClearPayloadKeyLocked();
        gStatus = "Disable proxy/MITM to activate";
        gAuthorized.store(false);
        return;
    }

    gBusy.store(true);
    {
        std::lock_guard<std::mutex> lock(gMutex);
        gStatus = "Verifying key...";
    }

    NSString* devId = [NSString stringWithUTF8String:GetDeviceId()];
    NSDictionary* bodyDict = @{
        @"activation_key": keyStr,
        @"device_id": devId,
        @"build": @"0xposeidon-v155"
    };

    NSError* jsonErr = nil;
    NSData* bodyData = [NSJSONSerialization dataWithJSONObject:bodyDict options:0 error:&jsonErr];
    if (!bodyData || jsonErr) {
        std::lock_guard<std::mutex> lock(gMutex);
        gStatus = "Request encode error";
        gBusy.store(false);
        return;
    }

    std::string authUrl = DecodeAuthUrl();
    NSURL* url = [NSURL URLWithString:[NSString stringWithUTF8String:authUrl.c_str()]];
    NSMutableURLRequest* req = [NSMutableURLRequest requestWithURL:url
                                                       cachePolicy:NSURLRequestReloadIgnoringLocalCacheData
                                                   timeoutInterval:12.0];
    req.HTTPMethod = @"POST";
    [req setValue:@"application/json" forHTTPHeaderField:@"Content-Type"];
    req.HTTPBody = bodyData;

    NSURLSessionConfiguration* sessionCfg = [NSURLSessionConfiguration ephemeralSessionConfiguration];
    sessionCfg.connectionProxyDictionary = @{};
    sessionCfg.requestCachePolicy = NSURLRequestReloadIgnoringLocalCacheData;
    NSURLSession* authSession = [NSURLSession sessionWithConfiguration:sessionCfg];
    NSURLSessionDataTask* task = [authSession
        dataTaskWithRequest:req
          completionHandler:^(NSData* data, NSURLResponse* response, NSError* error) {
              [authSession finishTasksAndInvalidate];
              if (error || !data) {
                  std::lock_guard<std::mutex> lock(gMutex);
                  gStatus = "Server unreachable";
                  gAuthorized.store(false);
                  gBusy.store(false);
                  return;
              }

              NSDictionary* resp = [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
              BOOL ok = [resp[@"success"] boolValue];
              NSString* msg = resp[@"message"];

              if (ok && !IsTampered()) {
                  [[NSUserDefaults standardUserDefaults] setObject:keyStr forKey:kSavedKeyDefaults];
                  id expObj = resp[@"expires_at"];
                  if ([expObj isKindOfClass:[NSString class]] && [(NSString*)expObj length] > 0) {
                      NSISO8601DateFormatter* iso = [[NSISO8601DateFormatter alloc] init];
                      iso.formatOptions = NSISO8601DateFormatWithInternetDateTime | NSISO8601DateFormatWithFractionalSeconds;
                      NSDate* d = [iso dateFromString:(NSString*)expObj];
                      if (!d) {
                          iso.formatOptions = NSISO8601DateFormatWithInternetDateTime;
                          d = [iso dateFromString:(NSString*)expObj];
                      }
                      if (!d || [d timeIntervalSinceNow] <= 0) {
                          std::lock_guard<std::mutex> lock(gMutex);
                          gStatus = "Invalid or expired license";
                          gAuthorized.store(false);
                          gBusy.store(false);
                          return;
                      } else {
                          double expVal = [d timeIntervalSince1970];
                          gExpiryEpoch.store(expVal, std::memory_order_relaxed);
                          [[NSUserDefaults standardUserDefaults] setDouble:expVal forKey:@"poseidon_key_exp_v1"];
                      }
                  } else {
                      gExpiryEpoch.store(0.0, std::memory_order_relaxed);
                      [[NSUserDefaults standardUserDefaults] setDouble:0.0 forKey:@"poseidon_key_exp_v1"];
                  }
                  [[NSUserDefaults standardUserDefaults] synchronize];
                  std::array<std::uint8_t, 32> parsedKey{};
                  NSString* pkField = [NSString stringWithUTF8String:OBF_STR("payload_key")];
                  bool hasKey = ParseHexKey(resp[pkField], parsedKey);
                  std::lock_guard<std::mutex> lock(gMutex);
                  if (hasKey) {
                      gPayloadKey = parsedKey;
                      gHasPayloadKey = true;
                      SecureZero(parsedKey.data(), parsedKey.size());
                      gStatus = "Authorized";
                      gAuthorized.store(true);
                  } else {
                      ClearPayloadKeyLocked();
                      gStatus = "Authorization failed";
                      gAuthorized.store(false);
                  }
              } else {
                  std::lock_guard<std::mutex> lock(gMutex);
                  ClearPayloadKeyLocked();
                  gStatus = msg ? [msg UTF8String] : "Invalid or expired key";
                  gAuthorized.store(false);
              }
              gBusy.store(false);
          }];
    [task resume];
}

} // namespace

void Init() {
    static std::once_flag once;
    std::call_once(once, []() {
        LegacyBypass::Init();
        ApplyAntiDebug();
        NSString* idfv = [[[UIDevice currentDevice] identifierForVendor] UUIDString];
        const char* idfv_text = [idfv UTF8String];
        gDeviceId = idfv_text && *idfv_text ? idfv_text : "ios-unknown-device";
        NSString* saved = [[NSUserDefaults standardUserDefaults] stringForKey:kSavedKeyDefaults];
        if (saved && saved.length > 0) {
            PerformActivation(saved);
        }
    });
}

bool IsAuthorized() {
    if (!gAuthorized.load(std::memory_order_relaxed) || IsTampered()) return false;
    double expiry = gExpiryEpoch.load(std::memory_order_relaxed);
    if (expiry > 0.0 && static_cast<double>(std::time(nullptr)) >= expiry) {
        gAuthorized.store(false);
        return false;
    }
    return true;
}

bool IsBusy() {
    return gBusy.load();
}

bool HasSavedKey() {
    @autoreleasepool {
        NSString* saved = [[NSUserDefaults standardUserDefaults] stringForKey:kSavedKeyDefaults];
        return saved != nil && saved.length > 0;
    }
}

bool IsTampered() {
    if (gTampered.load(std::memory_order_relaxed)) return true;
    const long long nowMs = std::chrono::duration_cast<std::chrono::milliseconds>(
                                std::chrono::steady_clock::now().time_since_epoch())
                                .count();
    const long long prevMs = gLastTamperCheckMs.load(std::memory_order_relaxed);
    if (prevMs != 0 && (nowMs - prevMs) < 10000) {
        return false;
    }
    gLastTamperCheckMs.store(nowMs, std::memory_order_relaxed);
    if (CheckDebuggerSysctl()) {
        gTamperReason.store(1, std::memory_order_relaxed);
        gTampered.store(true);
        gAuthorized.store(false);
        std::lock_guard<std::mutex> lock(gMutex);
        ClearPayloadKeyLocked();
        return true;
    }
    if (CheckInjectedDylibs()) {
        gTamperReason.store(2, std::memory_order_relaxed);
        gTampered.store(true);
        gAuthorized.store(false);
        std::lock_guard<std::mutex> lock(gMutex);
        ClearPayloadKeyLocked();
        return true;
    }
    return false;
}

bool GetPayloadKey(std::uint8_t outKey[32]) {
    if (!outKey) return false;
    if (!IsAuthorized()) {
        SecureZero(outKey, 32);
        return false;
    }
    std::lock_guard<std::mutex> lock(gMutex);
    if (!gHasPayloadKey) {
        SecureZero(outKey, 32);
        return false;
    }
    std::memcpy(outKey, gPayloadKey.data(), 32);
    return true;
}

const char* GetStatusMessage() {
    std::lock_guard<std::mutex> lock(gMutex);
    return gStatus.c_str();
}

const char* GetRemainingTimeText() {
    static thread_local std::string buf;
    double expEpoch = [[NSUserDefaults standardUserDefaults] doubleForKey:@"poseidon_key_exp_v1"];
    if (expEpoch <= 0.0) {
        buf = "Lifetime";
        return buf.c_str();
    }
    double rem = expEpoch - [[NSDate date] timeIntervalSince1970];
    if (rem <= 0.0) {
        buf = "Expired";
        return buf.c_str();
    }
    long long totalSec = static_cast<long long>(rem);
    long long days = totalSec / 86400;
    char tmp[64];
    if (days >= 1) {
        std::snprintf(tmp, sizeof(tmp), "%lld day%s left", days, days == 1 ? "" : "s");
    } else {
        long long hours = totalSec / 3600;
        std::snprintf(tmp, sizeof(tmp), "%lldh left", hours);
    }
    buf = tmp;
    return buf.c_str();
}

const char* GetDeviceId() {
    if (gDeviceId.empty()) {
        NSString* idfv = [[[UIDevice currentDevice] identifierForVendor] UUIDString];
        const char* idfv_text = [idfv UTF8String];
        gDeviceId = idfv_text && *idfv_text ? idfv_text : "ios-unknown-device";
    }
    return gDeviceId.c_str();
}

void Activate(const char* key) {
    if (!key) return;
    PerformActivation([NSString stringWithUTF8String:key]);
}

void Logout() {
    [[NSUserDefaults standardUserDefaults] removeObjectForKey:kSavedKeyDefaults];
    [[NSUserDefaults standardUserDefaults] synchronize];
    gAuthorized.store(false);
    std::lock_guard<std::mutex> lock(gMutex);
    ClearPayloadKeyLocked();
    gStatus = "Logged out";
}

} // namespace KeyAuth
