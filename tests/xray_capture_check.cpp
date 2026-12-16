#include "CheatConfig.h"
#include "ESPRenderer.h"
#include "ui/Theme.h"
#include "imgui.h"

#include <cassert>
#include <cmath>
#include <cstdio>
#include <limits>
#include <sstream>

namespace ui {
Fonts& GetFonts() { static Fonts fonts; return fonts; }
}

static Poseidon::EspSnapshot BodySnapshot() {
    Poseidon::EspEntity entity;
    entity.isEnemy = entity.onScreen = true;
    entity.headX = entity.footX = 100.f;
    entity.headY = 35.f;
    entity.footY = 165.f;
    entity.distance = 100.f;
    const float joints[][2] = {
        {100,35},{100,45},{100,65},{100,95},
        {82,60},{70,77},{65,90},{118,60},{130,77},{135,90},
        {90,100},{90,135},{90,160},{110,100},{110,135},{110,160}
    };
    for (const auto& point : joints) entity.bones.push_back({true, point[0], point[1]});
    Poseidon::EspSnapshot snapshot;
    snapshot.entities.push_back(entity);
    return snapshot;
}

static int Render(const Poseidon::CheatConfig& cfg, const Poseidon::EspSnapshot& snapshot) {
    ImGui::NewFrame();
    Poseidon::RenderESPOverlay(300.f, 250.f, ImGui::GetBackgroundDrawList(), snapshot, cfg);
    ImGui::Render();
    return ImGui::GetDrawData()->TotalVtxCount;
}

int main() {
    Poseidon::CheatConfig cfg;
    cfg.espMaster = cfg.espSkeleton = cfg.aimShowFovCircle = false;
    cfg.espXRay = cfg.settingsHideInRecordings = cfg.captureProtectionActive = true;
    auto snapshot = BodySnapshot();

    // The production serializer must keep native color out of the game image
    // in Hide mode, even before recording/screenshot capture begins.
    for (bool hide : {false, true}) {
        for (bool recording : {false, true}) {
            cfg.settingsHideInRecordings = hide;
            cfg.screenRecordingActive = recording;
            double slots[100];
            std::istringstream input(cfg.serializeAimCfg(300,250,1,1,1797372000.125));
            for (double& slot : slots) assert(input >> slot);
            assert(slots[68] == (hide ? 0. : 1.));
            assert(slots[69] == (hide ? 1. : 0.));
            assert(slots[26] == (hide ? 1. : 0.)); // Skeleton ESP is OFF.
        }
    }

    ImGui::CreateContext();
    auto& io = ImGui::GetIO();
    io.IniFilename = nullptr;
    io.DisplaySize = ImVec2(300,250);
    io.DeltaTime = 1.f/60.f;
    io.Fonts->AddFontDefault();
    unsigned char* pixels; int w,h;
    io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);

    cfg.settingsHideInRecordings = true;
    cfg.screenRecordingActive = false;
    const int live = Render(cfg,snapshot);
    assert(live > 0);
    cfg.screenRecordingActive = true;
    assert(Render(cfg,snapshot) == live); // Recording must not hide local color.
    cfg.captureProtectionActive = false;
    assert(Render(cfg,snapshot) == 0); // No highlight in an unsecured fallback.
    cfg.captureProtectionActive = true;
    cfg.settingsHideInRecordings = false;
    assert(Render(cfg,snapshot) == 0); // Native path has no duplicate overlay.
    cfg.settingsHideInRecordings = true;
    cfg.espXRay = false;
    assert(Render(cfg,snapshot) == 0);
    cfg.espXRay = true;
    snapshot.entities[0].isEnemy = false;
    assert(Render(cfg,snapshot) == 0);
    snapshot.entities[0].isEnemy = true;
    for (auto& joint : snapshot.entities[0].bones)
        joint.x = std::numeric_limits<float>::quiet_NaN();
    assert(Render(cfg,snapshot) == 0);
    ImGui::DestroyContext();
    std::puts("X-Ray capture routing and local rendering checks passed; OS capture unverified");
}
