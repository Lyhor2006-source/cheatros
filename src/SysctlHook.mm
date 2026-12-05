// Low-level sysctl hook to spoof hardware identifiers
// This bypasses NtDeviceHardcodeData and other native code that queries kernel directly

#import "SysctlHook.h"
#import "fishhook.h"
#import <Foundation/Foundation.h>
#import <dlfcn.h>
#import <sys/sysctl.h>
#import <cstring>
#import <string>

namespace SysctlHook {

namespace {
// Function pointers to original syscalls
static int (*original_sysctl)(int*, u_int, void*, size_t*, void*, size_t) = nullptr;
static int (*original_sysctlbyname)(const char*, void*, size_t*, void*, size_t) = nullptr;

// Spoofed UUID storage
static NSString* g_spoofed_uuid = nil;
static std::string g_spoofed_uuid_cstr;

// Initialize spoofed UUID
void EnsureSpoofedUuid() {
    if (!g_spoofed_uuid) {
        // Try to load from NSUserDefaults
        NSString* saved = [[NSUserDefaults standardUserDefaults] stringForKey:@"_ryomenx_sysctl_spoofed_uuid"];
        if (saved && saved.length > 0) {
            g_spoofed_uuid = [saved copy];
        } else {
            // Generate new UUID
            g_spoofed_uuid = [[NSUUID UUID] UUIDString];
            [[NSUserDefaults standardUserDefaults] setObject:g_spoofed_uuid forKey:@"_ryomenx_sysctl_spoofed_uuid"];
            [[NSUserDefaults standardUserDefaults] synchronize];
        }
        g_spoofed_uuid_cstr = [g_spoofed_uuid UTF8String];
        NSLog(@"[SysctlHook] Spoofed kern.uuid initialized: %@", g_spoofed_uuid);
    }
}

// Hooked sysctlbyname
int hooked_sysctlbyname(const char* name, void* oldp, size_t* oldlenp, void* newp, size_t newlen) {
    // LOG ALL SYSCTL CALLS TO DEBUG
    if (name) {
        NSLog(@"[SysctlHook] sysctl called: %s", name);
    }
    
    if (name && strcmp(name, "kern.uuid") == 0 && oldp && oldlenp) {
        EnsureSpoofedUuid();
        NSLog(@"[SysctlHook] ✅ Intercepted kern.uuid - returning spoofed: %@", g_spoofed_uuid);
        
        // Copy spoofed UUID to output buffer
        size_t len = g_spoofed_uuid_cstr.length() + 1;
        if (*oldlenp >= len) {
            strlcpy((char*)oldp, g_spoofed_uuid_cstr.c_str(), *oldlenp);
            *oldlenp = len;
            return 0; // Success
        } else {
            *oldlenp = len;
            return -1; // Buffer too small
        }
    }
    
    // Spoof other hardware identifiers too
    if (name && strcmp(name, "hw.machine") == 0 && oldp && oldlenp) {
        NSLog(@"[SysctlHook] ✅ Intercepted hw.machine - returning spoofed model");
        const char* spoofed_model = "iPhone14,2"; // Spoof as iPhone 13 Pro
        strlcpy((char*)oldp, spoofed_model, *oldlenp);
        return 0;
    }
    
    if (name && strcmp(name, "kern.hostname") == 0 && oldp && oldlenp) {
        NSLog(@"[SysctlHook] ✅ Intercepted kern.hostname - returning spoofed");
        const char* spoofed_hostname = "unbanned-device";
        strlcpy((char*)oldp, spoofed_hostname, *oldlenp);
        return 0;
    }
    
    // Pass through to original sysctlbyname
    return original_sysctlbyname ? original_sysctlbyname(name, oldp, oldlenp, newp, newlen) : -1;
}

// Hooked sysctl (for array-based queries)
int hooked_sysctl(int* name, u_int namelen, void* oldp, size_t* oldlenp, void* newp, size_t newlen) {
    // Check if this is kern.uuid (CTL_KERN, KERN_UUID)
    if (name && namelen >= 2 && name[0] == CTL_KERN && name[1] == 65 /* KERN_UUID */ && oldp && oldlenp) {
        EnsureSpoofedUuid();
        NSLog(@"[SysctlHook] Intercepted sysctl kern.uuid (array) - returning spoofed");
        
        size_t len = g_spoofed_uuid_cstr.length() + 1;
        if (*oldlenp >= len) {
            strlcpy((char*)oldp, g_spoofed_uuid_cstr.c_str(), *oldlenp);
            *oldlenp = len;
            return 0;
        } else {
            *oldlenp = len;
            return -1;
        }
    }
    
    // Pass through to original sysctl
    return original_sysctl ? original_sysctl(name, namelen, oldp, oldlenp, newp, newlen) : -1;
}

} // anonymous namespace

bool Install() {
    static bool installed = false;
    if (installed) return true;
    
    NSLog(@"[SysctlHook] Installing low-level sysctl hooks via fishhook...");
    
    // Get pointers to original functions first
    original_sysctlbyname = (int (*)(const char*, void*, size_t*, void*, size_t))dlsym(RTLD_DEFAULT, "sysctlbyname");
    original_sysctl = (int (*)(int*, u_int, void*, size_t*, void*, size_t))dlsym(RTLD_DEFAULT, "sysctl");
    
    if (!original_sysctlbyname || !original_sysctl) {
        NSLog(@"[SysctlHook] ERROR: Failed to find original sysctl functions");
        return false;
    }
    
    // Use fishhook to rebind syscall symbols
    struct rebinding rebindings[2] = {
        {"sysctlbyname", (void *)hooked_sysctlbyname, (void **)&original_sysctlbyname},
        {"sysctl", (void *)hooked_sysctl, (void **)&original_sysctl}
    };
    
    int result = rebind_symbols(rebindings, 2);
    if (result != 0) {
        NSLog(@"[SysctlHook] ERROR: fishhook rebind_symbols failed with code %d", result);
        return false;
    }
    
    // Test the hook
    EnsureSpoofedUuid();
    char test_buf[256];
    size_t test_size = sizeof(test_buf);
    sysctlbyname("kern.uuid", test_buf, &test_size, NULL, 0);
    NSString* retrieved = [NSString stringWithUTF8String:test_buf];
    
    if ([retrieved isEqualToString:g_spoofed_uuid]) {
        NSLog(@"[SysctlHook] ✅ Hook ACTIVE - sysctl returns spoofed UUID: %@", retrieved);
        installed = true;
        return true;
    } else {
        NSLog(@"[SysctlHook] ❌ Hook FAILED - sysctl still returns real UUID: %@", retrieved);
        return false;
    }
}

void RotateUuid() {
    g_spoofed_uuid = [[NSUUID UUID] UUIDString];
    g_spoofed_uuid_cstr = [g_spoofed_uuid UTF8String];
    [[NSUserDefaults standardUserDefaults] setObject:g_spoofed_uuid forKey:@"_ryomenx_sysctl_spoofed_uuid"];
    [[NSUserDefaults standardUserDefaults] synchronize];
    NSLog(@"[SysctlHook] Generated new spoofed UUID: %@", g_spoofed_uuid);
}

const char* GetSpoofedUuid() {
    EnsureSpoofedUuid();
    return g_spoofed_uuid_cstr.c_str();
}

const char* GetRealUuid() {
    char buf[256];
    size_t size = sizeof(buf);
    if (original_sysctlbyname && original_sysctlbyname("kern.uuid", buf, &size, NULL, 0) == 0) {
        static std::string real_uuid(buf);
        return real_uuid.c_str();
    }
    return "unavailable";
}

} // namespace SysctlHook
