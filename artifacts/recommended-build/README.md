# No-spoofer recommended build

Source branch: `codex/no-spoofer-presets`, commit `abdf9d65cffebd331f3969c1a9733d06216b881f`.
macOS GitHub Actions run: `47562532487`, completed successfully.

- `RosModV2UI.dylib`: arm64 iOS Mach-O, 1,717,216 bytes, UUID `3e952801-f31f-3ae0-80fe-609fd8f3c8d1`, SHA-256 `c9f879d9775db604953c7275f3fd789809767bcf90a539b0cb1aa6e8ed645c56`.
- `../ROS-Hariki-v146-Ultra-FINAL-CORRECT-Recommended-unsigned.ipa`: SHA-256 `548818df1484fbd3bdc1f2f1d9268a232a3193f319f23d9b9c40b1ead2ba9688`.

The IPA uses `D:\Ryomanx\ROSHAIRIKI_ORIGINAL\ROS-Hariki-v146-Ultra-FINAL-CORRECT-unsigned.ipa` as its exact base. Packaging replaced only `Payload/client.app/Frameworks/RosModV2UI.dylib` and removed the unused `Payload/client.app/Frameworks/0xposeidon.dylib`. The original `client`, `rosauthhook.dylib`, HK framework, and every other ZIP member were verified unchanged by CRC and uncompressed size. Full ZIP integrity passed.

The new UI has ESP, Aimbot, Loot, and Settings tabs. It has no device spoofer; Rapid Fire, its speed setting, and No Reload were removed from the UI and runtime config. No Recoil remains with Low strength. Fresh aim and ESP values are set in `include/IosUIBridge.h`; saved values load over them. Settings shows an explicit recommended preset button that applies and saves those values when tapped.

Checks run: headless compilation and rendering of the production menu across four tabs at 844x390, 390x844, and 1024x768; source whitespace check; successful macOS iOS build; arm64 Mach-O inspection; exact IPA package verification. Device launch and gameplay were not run. The IPA is unsigned and requires signing before installation.
