#import "AntiCheatBypass.h"

#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>
#import <objc/runtime.h>

#include <atomic>
#include <cstdint>
#include <cstring>

#if defined(__APPLE__)
#include <libkern/OSCacheControl.h>
#include <dlfcn.h>
#include <mach-o/dyld.h>
#include <mach-o/loader.h>
#include <mach/mach.h>
#include <mach/mach_init.h>
#include <mach/vm_map.h>
#endif

namespace AntiCheatBypass {

namespace {

std::atomic<bool> gPatchesApplied{false};

#if defined(__APPLE__)

bool SafePatchCode(uintptr_t addr, const void* data, size_t size) {
    if (!addr || !data || size == 0) return false;

    vm_size_t pageSize = vm_page_size ? vm_page_size : 4096;
    vm_address_t pageStart = addr & ~(pageSize - 1);
    vm_address_t pageEnd = (addr + size + pageSize - 1) & ~(pageSize - 1);
    vm_size_t protectSize = pageEnd - pageStart;

    kern_return_t kr = vm_protect(
        mach_task_self(),
        pageStart,
        protectSize,
        FALSE,
        VM_PROT_READ | VM_PROT_WRITE | VM_PROT_COPY);
    if (kr != KERN_SUCCESS) {
        return false;
    }

    std::memcpy(reinterpret_cast<void*>(addr), data, size);

    vm_protect(
        mach_task_self(),
        pageStart,
        protectSize,
        FALSE,
        VM_PROT_READ | VM_PROT_EXECUTE);

    sys_icache_invalidate(reinterpret_cast<void*>(addr), size);

    return true;
}

void PatchClientBinary(uintptr_t slide) {
    // Verified ROS Hariki iOS v149 client binary offsets (main executable base 0x100000000)
    const uint32_t patchOutlaw = 0xe00308aa; // mov x0, x8 (force Py_False)
    SafePatchCode(slide + 0x10104af90ULL, &patchOutlaw, sizeof(patchOutlaw)); // is_outlaw_device

    const uint32_t patchNop = 0x1f2003d5; // nop
    SafePatchCode(slide + 0x10104d664ULL, &patchNop, sizeof(patchNop)); // inspect_loaded_modules

    const uint32_t patchAcsdk[2] = {0xff0700f9, 0xff7f0039}; // str xzr, [sp, #8]; strb wzr, [sp, #0x1f]
    SafePatchCode(slide + 0x10104d4e0ULL, patchAcsdk, sizeof(patchAcsdk)); // mobile_acsdk_check

    const uint32_t patchAcCheck = 0xbf031ff8; // stur xzr, [x29, #-0x10]
    SafePatchCode(slide + 0x10104cddcULL, &patchAcCheck, sizeof(patchAcCheck)); // anti_cheat_check

    SafePatchCode(slide + 0x10104d710ULL, &patchOutlaw, sizeof(patchOutlaw)); // check_graphic_states
    SafePatchCode(slide + 0x10104d740ULL, &patchNop, sizeof(patchNop)); // inspect_system_processes
    SafePatchCode(slide + 0x10104d778ULL, &patchNop, sizeof(patchNop)); // inspect_system_windows
}

void PatchHkFramework(uintptr_t slide) {
    const uint32_t patchRet = 0xc0035fd6; // ret
    const uint32_t patchRetZero[2] = {0x00008052, 0xc0035fd6}; // mov w0, #0; ret
    const uint32_t patchRetOne[2] = {0x20008052, 0xc0035fd6}; // mov w0, #1; ret

    // Integrity / prologue / bundle checks
    SafePatchCode(slide + 0x4e60ULL, patchRetOne, sizeof(patchRetOne));   // FUN_00004e60
    SafePatchCode(slide + 0xcd64ULL, patchRetOne, sizeof(patchRetOne));   // FUN_0000cd64 (prologue check)
    SafePatchCode(slide + 0xbd18ULL, patchRetOne, sizeof(patchRetOne));   // FUN_0000bd18 (bundle path whitelist)

    // Dyld / Load Commands / Hook / View detectors
    SafePatchCode(slide + 0x4f34ULL, &patchRet, sizeof(patchRet));        // dyld add-image callback
    SafePatchCode(slide + 0xce50ULL, patchRetZero, sizeof(patchRetZero)); // LC_LOAD_DYLIB check
    SafePatchCode(slide + 0xd104ULL, patchRetZero, sizeof(patchRetZero)); // C hook check (14 funcs)
    SafePatchCode(slide + 0xd314ULL, patchRetZero, sizeof(patchRetZero)); // ObjC swizzle check (10 methods)
    SafePatchCode(slide + 0xb704ULL, &patchRet, sizeof(patchRet));        // UIWindow / UIView class image check

    // Cheat / NPK / Auto-ban / Alert / Exit handlers
    SafePatchCode(slide + 0x6014ULL, &patchRet, sizeof(patchRet));        // customoffsetpatcher / cheat scan
    SafePatchCode(slide + 0x6914ULL, &patchRet, sizeof(patchRet));        // character.npk / 7-file hash scan
    SafePatchCode(slide + 0x4574ULL, &patchRet, sizeof(patchRet));        // alert + report scheduler
    SafePatchCode(slide + 0x9890ULL, &patchRet, sizeof(patchRet));        // /api/v1/auto-ban POST sender
    SafePatchCode(slide + 0xa5d4ULL, &patchRet, sizeof(patchRet));        // delayed report + exit scheduler
    SafePatchCode(slide + 0xc78cULL, &patchRet, sizeof(patchRet));        // Unauthorized Modification UIAlert
    SafePatchCode(slide + 0xcd4cULL, &patchRet, sizeof(patchRet));        // _exit(1) kill block
}

void OnImageAdded(const struct mach_header* header, intptr_t slide) {
    if (!header || header->magic != MH_MAGIC_64) return;
    Dl_info info{};
    if (dladdr(header, &info) && info.dli_fname) {
        if (std::strstr(info.dli_fname, "HK.framework/HK") || std::strstr(info.dli_fname, "/HK")) {
            PatchHkFramework(static_cast<uintptr_t>(slide));
        }
    }
}

// ObjC runtime hardening (none of these selectors are monitored by HK FUN_0000d314):
// Note: Do NOT swizzle UIDevice identifierForVendor, NSURLSession dataTaskWithRequest:completionHandler:,
// NSFileManager, NSBundle, or UIApplication connectedScenes because HK FUN_0000d314 inspects their IMPs.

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
    if (field && [field isEqualToString:@"X-ROS-Check"] && value && [value hasPrefix:@"1."]) {
        NSArray<NSString*>* parts = [value componentsSeparatedByString:@"."];
        // Clean format: 1.<dyld>.<dev>.<HK_hash>.<rosauthhook_hash>.<client_hash>.<Assets_hash>
        if (parts.count >= 7) {
            finalValue = [NSString stringWithFormat:@"1.%@.%@.ea311d827beffe65.0f386db30158ef16.9d8e04bfd4957a84.%@",
                          parts[1], parts[2], parts[6]];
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
        // 1. Patch main executable client binary (works when code pages are writable / CS_DEBUGGED)
        const uintptr_t clientSlide = static_cast<uintptr_t>(_dyld_get_image_vmaddr_slide(0));
        PatchClientBinary(clientSlide);

        // 2. Scan currently loaded images for HK.framework
        const uint32_t count = _dyld_image_count();
        for (uint32_t i = 0; i < count; ++i) {
            const char* name = _dyld_get_image_name(i);
            if (name && (std::strstr(name, "HK.framework/HK") || std::strstr(name, "/HK"))) {
                const uintptr_t hkSlide = static_cast<uintptr_t>(_dyld_get_image_vmaddr_slide(i));
                PatchHkFramework(hkSlide);
                break;
            }
        }

        // 3. Register callback for late HK loading
        _dyld_register_func_for_add_image(OnImageAdded);

        // 4. Safe ObjC hardening for jailed iOS (alert suppression, X-ROS-Check cleanup, auto-ban drop)
        InstallSafeObjCHardening();

        gPatchesApplied = true;
#endif
    });
}

bool IsActive() {
    return gPatchesApplied.load();
}

} // namespace AntiCheatBypass
