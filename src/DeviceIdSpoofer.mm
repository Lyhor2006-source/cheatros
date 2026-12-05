// Objective-C++, ROS Hariki iOS v148, iOS arm64, proprietary engine.
#import "DeviceIdSpoofer.h"
#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#import <objc/runtime.h>
#include <string>

namespace DeviceIdSpoofer {
namespace {
NSUUID* (*original_idfv)(id, SEL) = nullptr;
NSUUID* spoofed_idfv = nil;
NSString* const enabled_key = @"_ryomenx_spoofer_enabled";
NSString* const idfv_key = @"_ryomenx_spoofed_idfv";
bool installed = false;
std::string detected_id;
const char* status = "Inactive";

NSUUID* hooked_idfv(id device, SEL selector) {
    // Log every time the hook is called to verify it's being triggered
    NSLog(@"[DeviceIdSpoofer] HOOK CALLED - returning spoofed ID: %@", spoofed_idfv.UUIDString);
    return spoofed_idfv ?: (original_idfv ? original_idfv(device, selector) : nil);
}
}

bool install() {
    NSString* executable = [[NSBundle mainBundle] objectForInfoDictionaryKey:@"CFBundleExecutable"];
    if (![executable isEqualToString:@"client"]) {
        status = "Wrong app executable";
        return false;
    }
    
    // Auto-enable on first run if not explicitly disabled
    NSUserDefaults* defaults = [NSUserDefaults standardUserDefaults];
    if (![defaults objectForKey:enabled_key]) {
        // First launch - auto-enable spoofer
        [defaults setBool:YES forKey:enabled_key];
        [defaults synchronize];
    }
    
    if (!enabled_for_next_launch()) {
        status = "Spoofer disabled by user";
        return false;
    }
    
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        NSString* saved_id = [defaults stringForKey:idfv_key];
        spoofed_idfv = saved_id ? [[NSUUID alloc] initWithUUIDString:saved_id] : nil;
        if (!spoofed_idfv) {
            spoofed_idfv = [NSUUID UUID];
            [defaults setObject:spoofed_idfv.UUIDString forKey:idfv_key];
            [defaults synchronize];
        }

        Method method = class_getInstanceMethod([UIDevice class],
                                                @selector(identifierForVendor));
        if (!method) {
            status = "iOS IDFV method unavailable";
            return;
        }
        original_idfv = reinterpret_cast<NSUUID* (*)(id, SEL)>(
            method_setImplementation(method, reinterpret_cast<IMP>(hooked_idfv)));
        if (!original_idfv || original_idfv == hooked_idfv) {
            status = "IDFV hook install failed";
            return;
        }
        NSUUID* observed = [[UIDevice currentDevice] identifierForVendor];
        installed = [observed isEqual:spoofed_idfv];
        status = installed ? "IDFV override active" : "iOS returned a different IDFV";
    });
    return installed;
}

bool enabled_for_next_launch() {
    return [[NSUserDefaults standardUserDefaults] boolForKey:enabled_key];
}

void set_enabled_for_next_launch(bool enabled) {
    [[NSUserDefaults standardUserDefaults] setBool:enabled forKey:enabled_key];
}

bool active() { return installed; }

void rotate_for_next_launch() {
    [[NSUserDefaults standardUserDefaults] setObject:[NSUUID UUID].UUIDString
                                              forKey:idfv_key];
}

const char* detected_idfv() {
    if (detected_id.empty()) {
        UIDevice* device = [UIDevice currentDevice];
        NSUUID* value = installed && original_idfv
            ? original_idfv(device, @selector(identifierForVendor))
            : [device identifierForVendor];
        NSString* uuid_string = [value UUIDString];
        const char* chars = [uuid_string UTF8String];
        detected_id = chars ? chars : "unavailable";
    }
    return detected_id.c_str();
}

bool activate_now() {
    detected_idfv();
    rotate_for_next_launch();
    set_enabled_for_next_launch(true);
    if (install()) return true;
    set_enabled_for_next_launch(false);
    return false;
}

const char* status_message() { return status; }
}
