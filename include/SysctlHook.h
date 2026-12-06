#pragma once

namespace SysctlHook {

// Install low-level sysctl hooks to spoof kern.uuid
bool Install();

// Generate a new spoofed UUID (requires app restart to take effect)
void RotateUuid();

// Get the currently spoofed UUID
const char* GetSpoofedUuid();

// Get the real hardware UUID (bypasses hook)
const char* GetRealUuid();

} // namespace SysctlHook
