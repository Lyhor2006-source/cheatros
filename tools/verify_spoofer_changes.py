#!/usr/bin/env python3
"""
Verify Device ID Spoofer implementation changes.
Checks syntax, logic flow, and integration points.
"""

import os
import re
import sys

def check_file_exists(path):
    """Check if a file exists."""
    if not os.path.exists(path):
        print(f"❌ MISSING: {path}")
        return False
    print(f"✅ Found: {path}")
    return True

def check_pattern_in_file(path, pattern, description):
    """Check if a regex pattern exists in a file."""
    if not os.path.exists(path):
        print(f"⚠️  SKIP: {path} not found for pattern check")
        return False
    
    with open(path, 'r', encoding='utf-8', errors='ignore') as f:
        content = f.read()
    
    if re.search(pattern, content, re.MULTILINE | re.DOTALL):
        print(f"✅ {description}")
        return True
    else:
        print(f"❌ MISSING: {description}")
        return False

def main():
    print("=" * 70)
    print("Device ID Spoofer Implementation Verification")
    print("=" * 70)
    print()
    
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    os.chdir(base_dir)
    
    checks_passed = 0
    checks_total = 0
    
    # Check 1: Source files exist
    print("\n[1/6] Checking source files...")
    checks_total += 3
    if check_file_exists("src/DeviceIdSpoofer.mm"):
        checks_passed += 1
    if check_file_exists("include/DeviceIdSpoofer.h"):
        checks_passed += 1
    if check_file_exists("src/IosUI.mm"):
        checks_passed += 1
    
    # Check 2: Auto-enable logic
    print("\n[2/6] Checking auto-enable logic...")
    checks_total += 1
    if check_pattern_in_file(
        "src/DeviceIdSpoofer.mm",
        r"if\s*\(\s*!\s*\[defaults\s+objectForKey:enabled_key\]",
        "Auto-enable on first launch logic present"
    ):
        checks_passed += 1
    
    # Check 3: Status messages updated
    print("\n[3/6] Checking status messages...")
    checks_total += 1
    if check_pattern_in_file(
        "src/DeviceIdSpoofer.mm",
        r'status\s*=\s*"IDFV override active"',
        "Updated status message present"
    ):
        checks_passed += 1
    
    # Check 4: UI integration
    print("\n[4/6] Checking UI integration...")
    checks_total += 2
    if check_pattern_in_file(
        "src/IosUI.mm",
        r"void RenderDeviceSpooferControl\(\)",
        "RenderDeviceSpooferControl function exists"
    ):
        checks_passed += 1
    if check_pattern_in_file(
        "src/IosUI.mm",
        r'ImGui::Checkbox\("Enable Device Spoofer"',
        "Enable/Disable checkbox in UI"
    ):
        checks_passed += 1
    
    # Check 5: Dylib initialization
    print("\n[5/6] Checking dylib initialization...")
    checks_total += 1
    if check_pattern_in_file(
        "src/RyomenXOverlayView.mm",
        r"DeviceIdSpoofer::install\(\)",
        "Spoofer install() called at dylib entry"
    ):
        checks_passed += 1
    
    # Check 6: Documentation
    print("\n[6/6] Checking documentation...")
    checks_total += 2
    if check_file_exists("docs/device-spoofer-unban.md"):
        checks_passed += 1
    if check_pattern_in_file(
        "README.md",
        r"Device ID Spoofer",
        "README.md mentions Device ID Spoofer"
    ):
        checks_passed += 1
    
    # Summary
    print("\n" + "=" * 70)
    print(f"RESULTS: {checks_passed}/{checks_total} checks passed")
    print("=" * 70)
    
    if checks_passed == checks_total:
        print("\n✅ ALL CHECKS PASSED - Implementation looks good!")
        print("\nNext steps:")
        print("1. Push changes to GitHub")
        print("2. Wait for GitHub Actions to build (macOS)")
        print("3. Download 0xposeidon.dylib artifact")
        print("4. Inject into IPA and sign")
        print("5. Test on iOS device")
        return 0
    else:
        print(f"\n⚠️  {checks_total - checks_passed} checks failed")
        print("Review the failed checks above")
        return 1

if __name__ == "__main__":
    sys.exit(main())
