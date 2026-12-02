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
