#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#import <objc/runtime.h>
#import "DeviceIdSpoofer.h"
#include <dlfcn.h>
#include <string>
#include <sys/sysctl.h>

// Hook NSURLRequest body data to replace device IDs before sending to server
static NSData* (*original_NSMutableURLRequest_HTTPBody)(id self, SEL _cmd) = nullptr;
static void (*original_NSMutableURLRequest_setHTTPBody)(id self, SEL _cmd, NSData* body) = nullptr;

// Store spoofed UUIDs
static std::string spoofed_uuid;
static std::string spoofed_idfv;
static std::string real_idfv;

static NSData* hooked_NSMutableURLRequest_HTTPBody(id self, SEL _cmd) {
    NSData* originalBody = original_NSMutableURLRequest_HTTPBody(self, _cmd);
    
    if (!DeviceIdSpoofer::active() || !originalBody) {
        return originalBody;
    }
    
    // Convert to string for inspection
    NSString* bodyString = [[NSString alloc] initWithData:originalBody encoding:NSUTF8StringEncoding];
    if (!bodyString) {
        // Not text data, might be binary
        return originalBody;
    }
    
    // Use the ID captured before the UIDevice method was swizzled.
    NSString* realIDFV = !real_idfv.empty() ? [NSString stringWithUTF8String:real_idfv.c_str()] : nil;
    NSString* spoofedIDFV = !spoofed_idfv.empty() ? [NSString stringWithUTF8String:spoofed_idfv.c_str()] : nil;
    
    if (!realIDFV || !spoofedIDFV) {
        return originalBody;
    }
    
    // Replace real IDFV with spoofed one
    NSString* modifiedString = [bodyString stringByReplacingOccurrencesOfString:realIDFV 
                                                                     withString:spoofedIDFV 
                                                                        options:NSCaseInsensitiveSearch 
                                                                          range:NSMakeRange(0, [bodyString length])];
    
    // Also replace kern.uuid if present
    if (!spoofed_uuid.empty()) {
        char real_uuid[128] = {0};
        size_t size = sizeof(real_uuid);
        sysctlbyname("kern.uuid", real_uuid, &size, nullptr, 0);
        
        if (real_uuid[0]) {
            NSString* realUUID = [NSString stringWithUTF8String:real_uuid];
            NSString* spoofedUUID = [NSString stringWithUTF8String:spoofed_uuid.c_str()];
            modifiedString = [modifiedString stringByReplacingOccurrencesOfString:realUUID 
                                                                       withString:spoofedUUID 
                                                                          options:NSCaseInsensitiveSearch 
                                                                            range:NSMakeRange(0, [modifiedString length])];
        }
    }
    
    // Check if anything was modified
    if (![modifiedString isEqualToString:bodyString]) {
        NSLog(@"[NetworkDeviceHook] 🔄 Replaced device IDs in HTTP body");
        return [modifiedString dataUsingEncoding:NSUTF8StringEncoding];
    }
    
    return originalBody;
}

static void hooked_NSMutableURLRequest_setHTTPBody(id self, SEL _cmd, NSData* body) {
    if (!DeviceIdSpoofer::active() || !body) {
        original_NSMutableURLRequest_setHTTPBody(self, _cmd, body);
        return;
    }
    
    // Apply same replacement logic
    NSString* bodyString = [[NSString alloc] initWithData:body encoding:NSUTF8StringEncoding];
    if (!bodyString) {
        original_NSMutableURLRequest_setHTTPBody(self, _cmd, body);
        return;
    }
    
    NSString* realIDFV = !real_idfv.empty() ? [NSString stringWithUTF8String:real_idfv.c_str()] : nil;
    NSString* spoofedIDFV = !spoofed_idfv.empty() ? [NSString stringWithUTF8String:spoofed_idfv.c_str()] : nil;
    
    if (!realIDFV || !spoofedIDFV) {
        original_NSMutableURLRequest_setHTTPBody(self, _cmd, body);
        return;
    }
    
    NSString* modifiedString = [bodyString stringByReplacingOccurrencesOfString:realIDFV 
                                                                     withString:spoofedIDFV 
                                                                        options:NSCaseInsensitiveSearch 
                                                                          range:NSMakeRange(0, [bodyString length])];
    
    if (!spoofed_uuid.empty()) {
        char real_uuid[128] = {0};
        size_t size = sizeof(real_uuid);
        sysctlbyname("kern.uuid", real_uuid, &size, nullptr, 0);
        
        if (real_uuid[0]) {
            NSString* realUUID = [NSString stringWithUTF8String:real_uuid];
            NSString* spoofedUUID = [NSString stringWithUTF8String:spoofed_uuid.c_str()];
            modifiedString = [modifiedString stringByReplacingOccurrencesOfString:realUUID 
                                                                       withString:spoofedUUID 
                                                                          options:NSCaseInsensitiveSearch 
                                                                            range:NSMakeRange(0, [modifiedString length])];
        }
    }
    
    if (![modifiedString isEqualToString:bodyString]) {
        NSLog(@"[NetworkDeviceHook] 🔄 Replaced device IDs in setHTTPBody");
        body = [modifiedString dataUsingEncoding:NSUTF8StringEncoding];
    }
    
    original_NSMutableURLRequest_setHTTPBody(self, _cmd, body);
}

namespace NetworkDeviceHook {
    void Install() {
        NSLog(@"[NetworkDeviceHook] Installing HTTP body interception...");
        
        // Capture both values after the IDFV hook is installed.
        const char* detected = DeviceIdSpoofer::detected_idfv();
        NSString* spoofed = [[[UIDevice currentDevice] identifierForVendor] UUIDString];
        if (detected && spoofed) {
            real_idfv = detected;
            spoofed_idfv = [spoofed UTF8String];
            spoofed_uuid = spoofed_idfv;
        }
        
        // Hook NSMutableURLRequest HTTPBody getter/setter
        Class urlRequestClass = NSClassFromString(@"NSMutableURLRequest");
        if (urlRequestClass) {
            Method bodyGetter = class_getInstanceMethod(urlRequestClass, @selector(HTTPBody));
            Method bodySetter = class_getInstanceMethod(urlRequestClass, @selector(setHTTPBody:));
            
            if (bodyGetter) {
                original_NSMutableURLRequest_HTTPBody = (NSData* (*)(id, SEL))method_getImplementation(bodyGetter);
                method_setImplementation(bodyGetter, (IMP)hooked_NSMutableURLRequest_HTTPBody);
                NSLog(@"[NetworkDeviceHook] ✅ Hooked HTTPBody getter");
            }
            
            if (bodySetter) {
                original_NSMutableURLRequest_setHTTPBody = (void (*)(id, SEL, NSData*))method_getImplementation(bodySetter);
                method_setImplementation(bodySetter, (IMP)hooked_NSMutableURLRequest_setHTTPBody);
                NSLog(@"[NetworkDeviceHook] ✅ Hooked setHTTPBody:");
            }
        }
        
        NSLog(@"[NetworkDeviceHook] ✅ Network interception active");
    }
}
