#import "AntiCheatBypass.h"
#import "DeviceIdSpoofer.h"

#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#import <objc/runtime.h>

#include <atomic>

namespace AntiCheatBypass {

namespace {

std::atomic<bool> gPatchesApplied{false};

#if defined(__APPLE__)

// Jailed-iOS-safe ObjC hardening (never modifies signed __TEXT code pages via vm_protect,
// which triggers EXC_BAD_ACCESS / CODESIGNING Invalid Page on non-jailbroken devices, and
// avoids swizzling any selector inspected by HK FUN_0000d314).

static void (*sOrigPresentVC)(id, SEL, UIViewController*, BOOL, void (^)(void)) = nullptr;
static void HookedPresentVC(id self, SEL _cmd, UIViewController* vc, BOOL animated, void (^completion)(void)) {
    if ([vc isKindOfClass:[UIAlertController class]]) {
        UIAlertController* alert = static_cast<UIAlertController*>(vc);
        NSString* title = alert.title ?: @"";
        NSString* message = alert.message ?: @"";
        if ([title containsString:@"Unauthorized Modification"] ||
            [title containsString:@"Game File Conflict"] ||
            [message containsString:@"hariki.pro"] ||
            [message containsString:@"without tweaks"]) {
            if (completion) completion();
            return;
        }
    }
    if (sOrigPresentVC) {
        sOrigPresentVC(self, _cmd, vc, animated, completion);
    }
}

static void (*sOrigSetHttpHeader)(id, SEL, NSString*, NSString*) = nullptr;
static void HookedSetHttpHeader(id self, SEL _cmd, NSString* value, NSString* field) {
    NSString* finalValue = value;
    if (field && [field isEqualToString:@"X-ROS-HWID"] && DeviceIdSpoofer::active()) {
        NSString* spoofed = DeviceIdSpoofer::ActiveUuidNSString();
        if (spoofed.length > 0) {
            finalValue = spoofed;
        }
    } else if (field && [field isEqualToString:@"X-ROS-Check"] && value && [value hasPrefix:@"1."]) {
        NSArray<NSString*>* parts = [value componentsSeparatedByString:@"."];
        // Clean format: 1.<dyld>.<dev>.<HK_hash>.<rosauthhook_hash>.<client_hash>.<Assets_hash>
        if (parts.count > 7) {
            finalValue = [[parts subarrayWithRange:NSMakeRange(0, 7)] componentsJoinedByString:@"."];
        } else if (parts.count == 7) {
            finalValue = value;
        }
    }
    if (sOrigSetHttpHeader) {
        sOrigSetHttpHeader(self, _cmd, finalValue, field);
    }
}

static void (*sOrigTaskResume)(id, SEL) = nullptr;
static void HookedTaskResume(id self, SEL _cmd) {
    if ([self isKindOfClass:[NSURLSessionTask class]]) {
        NSURLRequest* req = static_cast<NSURLSessionTask*>(self).currentRequest;
        NSString* url = req.URL.absoluteString ?: @"";
        if ([url containsString:@"/api/v1/auto-ban"]) {
            return;
        }
    }
    if (sOrigTaskResume) {
        sOrigTaskResume(self, _cmd);
    }
}

void InstallSafeObjCHardening() {
    Method mPresent = class_getInstanceMethod([UIViewController class],
                                              @selector(presentViewController:animated:completion:));
    if (mPresent) {
        sOrigPresentVC = reinterpret_cast<decltype(sOrigPresentVC)>(
            method_setImplementation(mPresent, reinterpret_cast<IMP>(HookedPresentVC)));
    }

    Method mHeader = class_getInstanceMethod([NSMutableURLRequest class],
                                             @selector(setValue:forHTTPHeaderField:));
    if (mHeader) {
        sOrigSetHttpHeader = reinterpret_cast<decltype(sOrigSetHttpHeader)>(
            method_setImplementation(mHeader, reinterpret_cast<IMP>(HookedSetHttpHeader)));
    }

    Method mResume = class_getInstanceMethod([NSURLSessionTask class], @selector(resume));
    if (!mResume) {
        Class taskCls = NSClassFromString(@"__NSCFURLSessionTask");
        if (taskCls) {
            mResume = class_getInstanceMethod(taskCls, @selector(resume));
        }
    }
    if (mResume) {
        sOrigTaskResume = reinterpret_cast<decltype(sOrigTaskResume)>(
            method_setImplementation(mResume, reinterpret_cast<IMP>(HookedTaskResume)));
    }
}

#endif

} // namespace

void InstallRuntimeHooks() {
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
#if defined(__APPLE__)
        InstallSafeObjCHardening();
        gPatchesApplied = true;
#endif
    });
}

bool IsActive() {
    return gPatchesApplied.load();
}

} // namespace AntiCheatBypass
