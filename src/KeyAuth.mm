#import "KeyAuth.h"
#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>

#include <atomic>
#include <cstring>
#include <dlfcn.h>
#include <mutex>
#include <string>
#include <sys/sysctl.h>
#include <unistd.h>

namespace KeyAuth {

namespace {

std::atomic<bool> gAuthorized{false};
std::atomic<bool> gBusy{false};
std::atomic<bool> gTampered{false};
std::mutex gMutex;
std::string gStatus = "Enter your 0xposeidon license key";
std::string gDeviceId;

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

void ApplyAntiDebug() {
    using ptrace_fn = int (*)(int, pid_t, caddr_t, int);
    auto fn = reinterpret_cast<ptrace_fn>(dlsym(RTLD_DEFAULT, "ptrace"));
    if (fn) {
        fn(31 /* PT_DENY_ATTACH */, 0, nullptr, 0);
    }
    if (CheckDebuggerSysctl()) {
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
        std::lock_guard<std::mutex> lock(gMutex);
        gStatus = "Security check failed";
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
        @"build": @"0xposeidon-v146"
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

    NSURLSessionDataTask* task = [[NSURLSession sharedSession]
        dataTaskWithRequest:req
          completionHandler:^(NSData* data, NSURLResponse* response, NSError* error) {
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
                      if (d) {
                          [[NSUserDefaults standardUserDefaults] setDouble:[d timeIntervalSince1970] forKey:@"poseidon_key_exp_v1"];
                      }
                  } else {
                      [[NSUserDefaults standardUserDefaults] setDouble:0.0 forKey:@"poseidon_key_exp_v1"];
                  }
                  [[NSUserDefaults standardUserDefaults] synchronize];
                  std::lock_guard<std::mutex> lock(gMutex);
                  gStatus = "Authorized";
                  gAuthorized.store(true);
              } else {
                  std::lock_guard<std::mutex> lock(gMutex);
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
        ApplyAntiDebug();
        NSString* bundleId = [[NSBundle mainBundle] bundleIdentifier];
        if (!bundleId || ![bundleId isEqualToString:@"pro.hariki.ros"]) {
            gTampered.store(true);
            gAuthorized.store(false);
            std::lock_guard<std::mutex> lock(gMutex);
            gStatus = "Unsupported app";
            return;
        }
        NSString* idfv = [[[UIDevice currentDevice] identifierForVendor] UUIDString];
        if (idfv && idfv.length > 0) {
            gDeviceId = [idfv UTF8String];
        } else {
            gDeviceId = "ios-unknown-device";
        }
        NSString* saved = [[NSUserDefaults standardUserDefaults] stringForKey:kSavedKeyDefaults];
        if (saved && saved.length > 0) {
            PerformActivation(saved);
        }
    });
}

bool IsAuthorized() {
    if (IsTampered()) return false;
    return gAuthorized.load();
}

bool IsBusy() {
    return gBusy.load();
}

bool IsTampered() {
    if (gTampered.load()) return true;
    if (CheckDebuggerSysctl()) {
        gTampered.store(true);
        gAuthorized.store(false);
        return true;
    }
    return false;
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
    long long hours = (totalSec % 86400) / 3600;
    long long mins = (totalSec % 3600) / 60;
    long long secs = totalSec % 60;
    char tmp[64];
    std::snprintf(tmp, sizeof(tmp), "%lldd %02lldh %02lldm %02llds", days, hours, mins, secs);
    buf = tmp;
    return buf.c_str();
}

const char* GetDeviceId() {
    if (gDeviceId.empty()) {
        NSString* idfv = [[[UIDevice currentDevice] identifierForVendor] UUIDString];
        gDeviceId = (idfv && idfv.length > 0) ? [idfv UTF8String] : "ios-unknown-device";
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
    gStatus = "Logged out";
}

} // namespace KeyAuth
