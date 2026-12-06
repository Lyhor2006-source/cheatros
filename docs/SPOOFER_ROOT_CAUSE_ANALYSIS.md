# Device ID Spoofer - Root Cause Analysis

## Problem
Spoofer does NOT work because game bypasses UIDevice entirely and uses low-level sysctl() syscalls.

## Evidence
From `analysis_v146/anticheat_audit/native_bytes_evidence.json`:

```
"+[NtDeviceHardcodeData _getSysCtl64WithSpecifier:]"
"_getSysCtl64WithSpecifier:"
"_readSysCtlUInt:type:"
"sysctlbyname size with specifier '%s' has failed"
```

**The game uses:**
1. Custom Objective-C class: `NtDeviceHardcodeData`
2. Method: `_getSysCtl64WithSpecifier:`
3. Low-level C function: `sysctlbyname()` or `sysctl()`
4. These directly query kernel for hardware info

## Why Our Hook Fails

```
Game Code Path:
[NtDeviceHardcodeData _getSysCtl64WithSpecifier:@"kern.uuid"]
  → sysctlbyname("kern.uuid", ...)
    → kernel returns REAL hardware UUID
    → NO HOOK POSSIBLE at Objective-C level

Our Hook:
[[UIDevice currentDevice] identifierForVendor]
  → Our swizzled method (hooked ✅)
  → Returns spoofed UUID

Problem: Game NEVER calls UIDevice!
```

## Sysctl Hardware Identifiers

Possible sysctl keys the game might query:
- `kern.uuid` - Hardware UUID (platform-specific)
- `hw.machine` - Device model (iPhone14,2)
- `kern.hostname` - Device name  
- `kern.osversion` - iOS version/build
- `hw.model` - Hardware model string

**IDFV is NOT available via sysctl** - it's calculated by iOS from:
- App's bundle ID
- Hardware identifiers
- Vendor-specific data

## The Real Fix Needed

We need to hook **sysctlbyname()** and **sysctl()** C functions, not Objective-C methods.

### Option 1: Fish Hook (Function Interposing)
```objc
#import <dlfcn.h>
#import <substrate.h> // or fishhook

static int (*original_sysctlbyname)(const char*, void*, size_t*, void*, size_t) = NULL;

int hooked_sysctlbyname(const char* name, void* oldp, size_t* oldlenp, void* newp, size_t newlen) {
    if (strcmp(name, "kern.uuid") == 0) {
        // Return spoofed UUID
        NSString* spoofed = [[DeviceIdSpoofer getSpoofedID] UUIDString];
        strlcpy((char*)oldp, [spoofed UTF8String], *oldlenp);
        return 0;
    }
    return original_sysctlbyname(name, oldp, oldlenp, newp, newlen);
}
```

### Option 2: Objective-C Method Swizzling on NtDeviceHardcodeData
```objc
Method original = class_getClassMethod([NtDeviceHardcodeData class],
                                       @selector(_getSysCtl64WithSpecifier:));
method_setImplementation(original, (IMP)hooked_getSysCtl64);
```

### Option 3: MSHookFunction (Substrate/Substitute)
```objc
MSHookFunction(&sysctlbyname, &hooked_sysctlbyname, &original_sysctlbyname);
```

## Why IDFV Might Still Be Involved

Even though game uses sysctl, iOS calculates IDFV from:
1. Hardware UUID (from sysctl)
2. App bundle ID
3. Vendor signing

So spoofing `kern.uuid` via sysctl hook → Changes calculated IDFV

## Next Steps

1. Implement sysctlbyname() hook using fishhook
2. Intercept `kern.uuid` and other hardware identifiers
3. Return spoofed values consistently
4. Test on device to verify server receives spoofed ID

## Status
❌ Current UIDevice hook is INEFFECTIVE
⏳ Need low-level sysctl hook implementation
