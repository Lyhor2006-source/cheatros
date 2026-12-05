// Objective-C++, ROS Hariki iOS v148, iOS arm64, proprietary engine.
#import "DeviceIdSpoofer.h"
#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#import <objc/runtime.h>

namespace DeviceIdSpoofer {
namespace {
NSUUID* (*original_idfv)(id, SEL) = nullptr;
NSUUID* spoofed_idfv = nil;
NSString* const enabled_key = @"_ryomenx_spoofer_enabled";
NSString* const idfv_key = @"_ryomenx_spoofed_idfv";
bool installed = false;

NSUUID* hooked_idfv(id device, SEL selector) {
    return spoofed_idfv ?: (original_idfv ? original_idfv(device, selector) : nil);
}
}

bool install() {
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        NSString* bundle_id = [[NSBundle mainBundle] bundleIdentifier];
        if (![bundle_id isEqualToString:@"pro.hariki.ros"]) return;
        if (!enabled_for_next_launch()) return;

        NSString* saved_id = [[NSUserDefaults standardUserDefaults]
            stringForKey:idfv_key];
        spoofed_idfv = saved_id ? [[NSUUID alloc] initWithUUIDString:saved_id] : nil;
        if (!spoofed_idfv) {
            spoofed_idfv = [NSUUID UUID];
            [[NSUserDefaults standardUserDefaults] setObject:spoofed_idfv.UUIDString
                                                      forKey:idfv_key];
        }

        Method method = class_getInstanceMethod([UIDevice class],
                                                @selector(identifierForVendor));
        if (!method) return;
        original_idfv = reinterpret_cast<NSUUID* (*)(id, SEL)>(
            method_setImplementation(method, reinterpret_cast<IMP>(hooked_idfv)));
        installed = original_idfv != nullptr;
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
}
