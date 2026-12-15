#pragma once
#include <cstddef>

namespace ui {

enum class Tab { Aimbot, Visuals, Settings };

// Unified Poseidon UI state — synced every frame into Poseidon::CheatConfig.
struct UiModel {
    Tab tab = Tab::Aimbot;
    bool menuOpen = false;

    // --- Aimbot tab ---
    bool masterAim = false;
    bool aimLock = false;             // Sticky 1:1 super-glue Aim Lock (ignores Aim Assist)
    int triggerMode = 0;              // index into kTriggerModes

    bool silentAim = false;
    bool silent360 = false;
    bool aimSilent360Target = false;
    float silentDistance = 150.f;     // m, 10..500

    float fov = 120.f;                // px, 20..500
    float aimRange = 300.f;           // m, 10..1000
    float aimAssist = 60.f;           // %, 10..100 (used when aimLock is OFF)

    bool visibleCheck = true;
    bool ignoreKnocked = true;
    bool targetBots = true;
    bool fovCircle = true;
    bool aimLine = false;
    int targetBone = 0;               // index into kTargetBones

    // --- Visuals tab (Hariki ESP + X-Ray) ---
    bool espMaster = true;
    bool espLines = true;
    bool espShowBox = true;
    bool espSkeleton = false;
    bool espHealthBar = true;
    bool espPlayerName = true;
    bool espDistance = true;
    bool espEdgeArrows = false;
    bool espEnemyCount = true;
    bool espXRay = false;
    int espBoxStyle = 1;              // 0=2D Box, 1=Corner Box
    int espLineOrigin = 0;            // 0=Top, 1=Crosshair, 2=Bottom, 3=Floating Bar
    float espLineHeight = 120.f;      // px, 20..500

    // --- Settings tab (Hariki Memory Cheats + Preferences) ---
    bool memSpeed = false;
    float memSpeedValue = 1.4f;       // 1.4..3.0x
    bool memFastParachute = false;
    bool memNoRecoil = false;
    bool memAutoScope = false;
    int memAutoScopeMode = 0;         // 0=Red Dot, 1=X4

    bool screenCrosshair = false;
    bool hideInRecordings = false;
    bool resetRequested = false;

    static constexpr const char* kTriggerModes[] = {
        "Trigger: Always",
        "Trigger: Scoped",
        "Trigger: Firing",
        "Trigger: Scoped or Firing",
    };
    static constexpr const char* kTargetBones[] = {
        "Dynamic Crosshair",
        "Head",
        "Chest",
        "Pelvis",
    };
    static constexpr const char* kBoxStyles[] = {
        "2D Box",
        "Corner Box",
    };
    static constexpr const char* kLineOrigins[] = {
        "Line: Top",
        "Line: Crosshair",
        "Line: Bottom",
        "Line: Floating Bar",
    };
    static constexpr const char* kAutoScopeModes[] = {
        "Red Dot",
        "X4 Scope",
    };

    static constexpr int kFrameHistory = 120;
    float frameMs[kFrameHistory] = {};
    int frameHead = 0;
    int frameCount = 0;

    void PushFrameMs(float ms) {
        frameMs[frameHead] = ms;
        frameHead = (frameHead + 1) % kFrameHistory;
        if (frameCount < kFrameHistory) ++frameCount;
    }

    int Linearize(float* out) const {
        const int start = (frameHead - frameCount + kFrameHistory) % kFrameHistory;
        for (int i = 0; i < frameCount; ++i) out[i] = frameMs[(start + i) % kFrameHistory];
        return frameCount;
    }
};

}  // namespace ui
