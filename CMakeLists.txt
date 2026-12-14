# CMake, ROS Hariki v146 client, iOS arm64 Objective-C++ overlay build.
cmake_minimum_required(VERSION 3.20)
project(0xposeidon LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(APPLE)
    enable_language(OBJCXX)
    set(CMAKE_OBJCXX_STANDARD 17)
    set(CMAKE_OBJCXX_STANDARD_REQUIRED ON)
endif()

# Standalone iOS Metal + Dear ImGui UI overlay dylib (`RosModV2UI.dylib`):
#   - UIKit screen-capture container (`CaptureContainerView`)
#   - Metal + ImGui 1.85 WIP HUD overlay & dylib auto-attach (`RyomenXOverlayView`)
#   - Six-tab ImGui menu, Dynamic Island pill, floating HUD, & ESP drawer (`IosUI`)
#
# Building requires an Apple iOS ARM64 SDK (Xcode / Clang targeting iphoneos)
# plus Dear ImGui 1.85 (`IMGUI_DIR`, including `backends/imgui_impl_metal.mm`).
# Define ROSMODV2_DISABLE_AUTO_ATTACH if you attach `RyomenXOverlayView` manually.

if(NOT APPLE)
    message(FATAL_ERROR "RosModV2UI is an iOS dylib and must be configured on macOS with an Apple iOS SDK (Xcode/Clang). Windows cannot compile the UIKit/Metal Objective-C++ sources.")
endif()

set(IMGUI_DIR "${CMAKE_CURRENT_SOURCE_DIR}/third_party/imgui" CACHE PATH "Path to Dear ImGui 1.85 source tree")

set(ROSMODV2_UI_SOURCES
    src/BrandAssetsData.cpp
    src/CaptureContainerView.mm
    src/RyomenXOverlayView.mm
    src/IosUI.mm
    # src/KeyAuth.mm  # REMOVED - no license system
    src/ui/Theme.cpp
    src/ui/Widgets.cpp
    src/MachMemory.cpp
    src/GuardedRecoil.cpp
    src/MemoryCheats.cpp
    src/IosPythonRuntime.mm
    src/RosPayloadData.cpp
    src/IosGameBridge.mm
    src/LegacyBypass.mm
    src/DeviceIdSpoofer.mm
    src/AntiCheatBypass.mm
    src/StealthHooks.mm
    src/MemoryProtection.mm
    src/ExitHooks.mm
    src/IdleTimerBypass.mm
    third_party/fishhook/fishhook.c
)

set(ROSMODV2_IMGUI_SOURCES
    "${IMGUI_DIR}/imgui.cpp"
    "${IMGUI_DIR}/imgui_draw.cpp"
    "${IMGUI_DIR}/imgui_tables.cpp"
    "${IMGUI_DIR}/imgui_widgets.cpp"
    "${IMGUI_DIR}/backends/imgui_impl_metal.mm"
)

if(EXISTS "${IMGUI_DIR}/imgui.cpp")
    list(APPEND ROSMODV2_UI_SOURCES ${ROSMODV2_IMGUI_SOURCES})
else()
    message(WARNING "IMGUI_DIR ('${IMGUI_DIR}') does not contain imgui.cpp yet; pass -DIMGUI_DIR=/path/to/imgui when building RosModV2UI.dylib on macOS/iOS.")
endif()

add_library(RosModV2UI SHARED
    ${ROSMODV2_UI_SOURCES}
)

set_target_properties(RosModV2UI PROPERTIES
    PREFIX ""
    SUFFIX ".dylib"
    OUTPUT_NAME "RosModV2UI"
    MACOSX_RPATH ON
    INSTALL_NAME_DIR "@rpath"
)

target_include_directories(RosModV2UI
    PUBLIC
        "${CMAKE_CURRENT_SOURCE_DIR}/include"
        "${CMAKE_CURRENT_SOURCE_DIR}/third_party/fishhook"
        "${IMGUI_DIR}"
        "${IMGUI_DIR}/backends"
)

target_compile_options(RosModV2UI PRIVATE
    -fvisibility=hidden
    -fvisibility-inlines-hidden
    -O3
    $<$<COMPILE_LANGUAGE:OBJCXX>:-fobjc-arc>
)

add_custom_command(TARGET RosModV2UI POST_BUILD
    COMMAND strip -x "$<TARGET_FILE:RosModV2UI>"
    COMMENT "Stripping non-essential symbols from RosModV2UI.dylib"
)

if(APPLE)
    target_link_libraries(RosModV2UI PRIVATE
        "-framework Foundation"
        "-framework UIKit"
        "-framework Metal"
        "-framework MetalKit"
        "-framework QuartzCore"
        "-framework CoreGraphics"
        "-framework Security"
    )
endif()
