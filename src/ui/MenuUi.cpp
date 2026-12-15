#include "ui/MenuUi.h"

#include <algorithm>
#include <cstdio>
#include <cstring>

#include "CheatConfig.h"
#include "KeyAuth.h"
#include "PythonBridge.h"
#include "imgui.h"
#include "ui/Theme.h"
#include "ui/Widgets.h"

namespace ui {

FrameContext& Frame() {
    static FrameContext ctx;
    return ctx;
}

namespace {

constexpr float kMargin = 12.f;
constexpr float kSidebarWide = 176.f;
constexpr float kSidebarRail = 60.f;
constexpr float kWideFrom = 760.f;
constexpr float kTwoColumnFrom = 520.f;
constexpr float kGap = 12.f;
constexpr float kMaxColumnW = 520.f;
constexpr float kRowGap = 6.f;
constexpr float kNavH = 44.f;
constexpr float kTopBarH = 36.f;

constexpr float kPanelPad = 10.f;
constexpr float kHeadingH = 34.f;
constexpr float kToggleH = 44.f;
constexpr float kSliderH = 66.f;
constexpr float kDropdownH = 78.f;

constexpr const char* kBrandName = "0xposeidon";
constexpr const char* kBrandSub = "ROS Hariki";

struct NavEntry {
    const char* id;
    const char* label;
    Icon icon;
};
constexpr NavEntry kNav[] = {
    {"nav_aimbot", "Aimbot", Icon::Target},
    {"nav_visuals", "Visuals", Icon::Eye},
    {"nav_settings", "Settings", Icon::Gear},
};
constexpr int kNavCount = static_cast<int>(sizeof kNav / sizeof kNav[0]);

int TabIndex(Tab t) { return std::clamp(static_cast<int>(t), 0, kNavCount - 1); }

void DrawBackground(ImVec2 display) {
    ImGui::GetBackgroundDrawList()->AddRectFilledMultiColor(
        ImVec2(0.f, 0.f), display,
        WithAlpha(col::BgTopLeft, 0.90f),
        WithAlpha(col::BgTopRight, 0.90f),
        WithAlpha(col::BgBottomRight, 0.92f),
        WithAlpha(col::BgBottomLeft, 0.92f));
}

bool ActionButton(ImDrawList* dl, const char* id, float x, float y, float w, float h,
                  const char* label, bool primary) {
    const ImVec2 p0(x, y), p1(x + w, y + h);
    ImGui::SetCursorScreenPos(p0);
    const bool clicked = ImGui::InvisibleButton(id, ImVec2(w, h));
    const bool held = ImGui::IsItemActive();
    const ImU32 fill = primary ? (held ? col::AccentSoft : col::Accent) : (held ? col::RowHeld : col::Row);
    const ImU32 border = primary ? col::RowSelBorder : col::RowBorder;
    dl->AddRectFilled(p0, p1, fill, 12.f);
    dl->AddRect(p0, p1, border, 12.f, 0, 1.f);
    const Fonts& f = GetFonts();
    const float tw = TextWidth(f.bodyBold, label);
    const float th = FontHeight(f.bodyBold);
    TextAt(dl, f.bodyBold, ImVec2(x + (w - tw) * 0.5f, y + (h - th) * 0.5f), col::Text, label);
    return clicked;
}

void DrawSidebar(ImDrawList* dl, UiModel& m, float x, float y, float w, float h, bool wide, bool authorized) {
    const Fonts& f = GetFonts();
    Panel(dl, x, y, w, h, 26.f);

    constexpr float kAvatarR = 19.f;
    const ImVec2 av(wide ? x + 14.f + kAvatarR : x + w * 0.5f, y + 14.f + kAvatarR);
    dl->AddCircleFilled(av, kAvatarR, IM_COL32(20, 38, 66, 255), 28);
    dl->AddCircle(av, kAvatarR, col::PanelBorder, 28, 1.f);
    DrawIcon(dl, Icon::Trident, av, 20.f, col::AccentSoft);
    if (wide) {
        const float tx = av.x + kAvatarR + 10.f;
        const float nameH = FontHeight(f.bodyBold);
        const float top = av.y - (nameH + 3.f + FontHeight(f.caption)) * 0.5f;
        TextFit(dl, f.bodyBold, ImVec2(tx, top), col::Text, kBrandName, x + w - 10.f - tx);
        TextFit(dl, f.caption, ImVec2(tx, top + nameH + 3.f), col::TextFaint, kBrandSub, x + w - 10.f - tx);
    }

    if (!authorized) return;

    const float navX = x + 8.f;
    const float navW = w - 16.f;
    const float navTop = y + 14.f + kAvatarR * 2.f + 18.f;
    const float idx = Animate(ImGui::GetID("##nav_idx"), static_cast<float>(TabIndex(m.tab)), 16.f);
    const float hy = navTop + idx * (kNavH + kRowGap);
    dl->AddRectFilled(ImVec2(navX, hy), ImVec2(navX + navW, hy + kNavH), col::NavSel, 14.f);
    dl->AddRect(ImVec2(navX, hy), ImVec2(navX + navW, hy + kNavH), col::PanelBorder, 14.f, 0, 1.f);

    for (int i = 0; i < kNavCount; ++i) {
        const float sel = std::clamp(1.f - std::abs(idx - static_cast<float>(i)), 0.f, 1.f);
        if (NavButton(dl, kNav[i].id, navX, navTop + static_cast<float>(i) * (kNavH + kRowGap), navW, kNavH, kNav[i].label,
                      kNav[i].icon, wide, sel)) {
            m.tab = static_cast<Tab>(i);
        }
    }
}

float DrawLicensePage(ImDrawList* dl, float ox, float oy, float cw) {
    static char sKeyBuf[128] = "";
    const float cardW = std::min(cw, 440.f);
    const float x = ox + std::max(0.f, (cw - cardW) * 0.5f);
    const float cardH = 266.f;
    SectionPanel(dl, x, oy, cardW, cardH, "0XPOSEIDON LICENSE");

    const Fonts& f = GetFonts();
    const float rx = x + kPanelPad + 6.f;
    const float rw = cardW - (kPanelPad + 6.f) * 2.f;
    float ry = oy + kPanelPad + kHeadingH + 4.f;

    // Key display / input box
    const float boxH = 42.f;
    dl->AddRectFilled(ImVec2(rx, ry), ImVec2(rx + rw, ry + boxH), col::Chip, 12.f);
    dl->AddRect(ImVec2(rx, ry), ImVec2(rx + rw, ry + boxH), col::ChipBorder, 12.f, 0, 1.f);
    const char* keyDisplay = (sKeyBuf[0] != '\0') ? sKeyBuf : "Tap Paste to insert license key...";
    const ImU32 keyCol = (sKeyBuf[0] != '\0') ? col::Text : col::TextFaint;
    TextFit(dl, f.body, ImVec2(rx + 12.f, ry + (boxH - FontHeight(f.body)) * 0.5f), keyCol, keyDisplay, rw - 24.f);
    ry += boxH + 12.f;

    // Paste & Activate buttons
    const float btnH = 42.f;
    const float pasteW = 104.f;
    const float actW = std::max(rw - pasteW - 10.f, 100.f);
    if (ActionButton(dl, "##paste_key", rx, ry, pasteW, btnH, "Paste", false)) {
        std::string clip = ReadClipboardText();
        if (!clip.empty()) {
            std::snprintf(sKeyBuf, sizeof sKeyBuf, "%s", clip.c_str());
        }
    }
    if (!KeyAuth::IsBusy()) {
        if (ActionButton(dl, "##activate_key", rx + pasteW + 10.f, ry, actW, btnH, "Activate Key", true)) {
            KeyAuth::Activate(sKeyBuf);
        }
    } else {
        ActionButton(dl, "##activate_busy", rx + pasteW + 10.f, ry, actW, btnH, "Verifying...", false);
    }
    ry += btnH + 14.f;

    // Status & HWID
    char statusLine[192];
    std::snprintf(statusLine, sizeof statusLine, "Status: %s", KeyAuth::GetStatusMessage());
    TextFit(dl, f.caption, ImVec2(rx, ry), col::TextDim, statusLine, rw);
    ry += FontHeight(f.caption) + 8.f;

    char hwidLine[192];
    std::snprintf(hwidLine, sizeof hwidLine, "HWID: %s", KeyAuth::GetDeviceId());
    TextFit(dl, f.caption, ImVec2(rx, ry), col::TextFaint, hwidLine, rw);
    ry += FontHeight(f.caption) + 12.f;

    if (ActionButton(dl, "##copy_hwid", rx, ry, rw, 36.f, "Copy HWID", false)) {
        WriteClipboardText(KeyAuth::GetDeviceId());
    }

    return oy + cardH + kGap;
}

// ------------------------------------------------------------------------------------------
// Aimbot page

constexpr int kTriggerModeCount = static_cast<int>(sizeof UiModel::kTriggerModes / sizeof UiModel::kTriggerModes[0]);
constexpr int kTargetBoneCount  = static_cast<int>(sizeof UiModel::kTargetBones / sizeof UiModel::kTargetBones[0]);
constexpr int kBoxStyleCount    = static_cast<int>(sizeof UiModel::kBoxStyles / sizeof UiModel::kBoxStyles[0]);
constexpr int kLineOriginCount  = static_cast<int>(sizeof UiModel::kLineOrigins / sizeof UiModel::kLineOrigins[0]);
constexpr int kScopeModeCount   = static_cast<int>(sizeof UiModel::kAutoScopeModes / sizeof UiModel::kAutoScopeModes[0]);

float SectionAimAssist(ImDrawList* dl, UiModel& m, float x, float y, float w) {
    const float h = kPanelPad * 2.f + kHeadingH + kToggleH * 2.f + kDropdownH;
    SectionPanel(dl, x, y, w, h, "AIM ASSIST");
    const float rx = x + kPanelPad, rw = w - kPanelPad * 2.f;
    float ry = y + kPanelPad + kHeadingH;
    ToggleLine(dl, "master_aim", rx, ry, rw, kToggleH, "Master Aim", &m.masterAim);
    ry += kToggleH;
    ToggleLine(dl, "aim_lock", rx, ry, rw, kToggleH, "Aim Lock (Sticky 1:1)", &m.aimLock);
    ry += kToggleH;
    DropdownField(dl, "trigger_mode", rx, ry, rw, kDropdownH, "Trigger Mode", UiModel::kTriggerModes, kTriggerModeCount, &m.triggerMode);
    return y + h;
}

float SectionSilentAim(ImDrawList* dl, UiModel& m, float x, float y, float w) {
    const float h = kPanelPad * 2.f + kHeadingH + kToggleH * 3.f + kSliderH;
    SectionPanel(dl, x, y, w, h, "SILENT AIM");
    const float rx = x + kPanelPad, rw = w - kPanelPad * 2.f;
    float ry = y + kPanelPad + kHeadingH;
    if (ToggleLine(dl, "silent_aim", rx, ry, rw, kToggleH, "Silent Aim", &m.silentAim) && m.silentAim) {
        m.fovCircle = true;
    }
    ry += kToggleH;
    ToggleLine(dl, "silent_360", rx, ry, rw, kToggleH, "360 Silent Aim", &m.silent360);
    ry += kToggleH;
    ToggleLine(dl, "silent_360_target", rx, ry, rw, kToggleH, "Aim Silent 360 Target", &m.aimSilent360Target);
    ry += kToggleH;
    char v[24];
    std::snprintf(v, sizeof v, "%dm", static_cast<int>(m.silentDistance));
    SliderLine(dl, "silent_distance", rx, ry, rw, kSliderH, "Silent Aim Distance", v, &m.silentDistance, 10.f, 500.f, 5.f);
    return y + h;
}

float SectionAimConfig(ImDrawList* dl, UiModel& m, float x, float y, float w) {
    const float h = kPanelPad * 2.f + kHeadingH + kSliderH * (m.aimLock ? 2.f : 3.f);
    SectionPanel(dl, x, y, w, h, "AIM CONFIG");
    const float rx = x + kPanelPad, rw = w - kPanelPad * 2.f;
    float ry = y + kPanelPad + kHeadingH;
    char v[24];
    std::snprintf(v, sizeof v, "%d px", static_cast<int>(m.fov));
    SliderLine(dl, "fov", rx, ry, rw, kSliderH, "FOV", v, &m.fov, 20.f, 500.f, 1.f);
    ry += kSliderH;
    std::snprintf(v, sizeof v, "%dm", static_cast<int>(m.aimRange));
    SliderLine(dl, "aim_range", rx, ry, rw, kSliderH, "Aim Range", v, &m.aimRange, 10.f, 1000.f, 1.f);
    if (!m.aimLock) {
        ry += kSliderH;
        std::snprintf(v, sizeof v, "%d%%", static_cast<int>(m.aimAssist));
        SliderLine(dl, "aim_assist", rx, ry, rw, kSliderH, "Aim Assist", v, &m.aimAssist, 10.f, 100.f, 1.f);
    }
    return y + h;
}

float SectionTargeting(ImDrawList* dl, UiModel& m, float x, float y, float w) {
    const float h = kPanelPad * 2.f + kHeadingH + kToggleH * 5.f + kDropdownH;
    SectionPanel(dl, x, y, w, h, "TARGETING");
    const float rx = x + kPanelPad, rw = w - kPanelPad * 2.f;
    float ry = y + kPanelPad + kHeadingH;
    ToggleLine(dl, "visible_check", rx, ry, rw, kToggleH, "Visible Check", &m.visibleCheck);
    ry += kToggleH;
    ToggleLine(dl, "ignore_knocked", rx, ry, rw, kToggleH, "Ignore Knocked", &m.ignoreKnocked);
    ry += kToggleH;
    ToggleLine(dl, "target_bots", rx, ry, rw, kToggleH, "Target Bots", &m.targetBots);
    ry += kToggleH;
    ToggleLine(dl, "fov_circle", rx, ry, rw, kToggleH, "FOV Circle", &m.fovCircle);
    ry += kToggleH;
    ToggleLine(dl, "aim_line", rx, ry, rw, kToggleH, "Aim Line", &m.aimLine);
    ry += kToggleH;
    DropdownField(dl, "target_bone", rx, ry, rw, kDropdownH, "Target Bone", UiModel::kTargetBones, kTargetBoneCount, &m.targetBone);
    return y + h;
}

float DrawAimbotPage(ImDrawList* dl, UiModel& m, float ox, float oy, float cw) {
    const bool two = cw >= kTwoColumnFrom;
    const float colW = std::min(two ? (cw - kGap) * 0.5f : cw, kMaxColumnW);
    const float used = two ? colW * 2.f + kGap : colW;
    const float xl = ox + std::max(0.f, (cw - used) * 0.5f);
    const float xr = xl + colW + kGap;

    float yl = SectionAimAssist(dl, m, xl, oy, colW) + kGap;
    yl = SectionSilentAim(dl, m, xl, yl, colW) + kGap;
    float yr = two ? oy : yl;
    yr = SectionAimConfig(dl, m, two ? xr : xl, yr, colW) + kGap;
    yr = SectionTargeting(dl, m, two ? xr : xl, yr, colW) + kGap;
    return std::max(yl, yr);
}

// ------------------------------------------------------------------------------------------
// Visuals page

float SectionPlayerEsp(ImDrawList* dl, UiModel& m, float x, float y, float w) {
    const float h = kPanelPad * 2.f + kHeadingH + kToggleH * 10.f;
    SectionPanel(dl, x, y, w, h, "PLAYER ESP");
    const float rx = x + kPanelPad, rw = w - kPanelPad * 2.f;
    float ry = y + kPanelPad + kHeadingH;
    ToggleLine(dl, "esp_master", rx, ry, rw, kToggleH, "Master ESP", &m.espMaster);
    ry += kToggleH;
    ToggleLine(dl, "esp_lines", rx, ry, rw, kToggleH, "ESP Lines", &m.espLines);
    ry += kToggleH;
    ToggleLine(dl, "esp_box", rx, ry, rw, kToggleH, "Show Box", &m.espShowBox);
    ry += kToggleH;
    ToggleLine(dl, "esp_skel", rx, ry, rw, kToggleH, "Skeleton", &m.espSkeleton);
    ry += kToggleH;
    ToggleLine(dl, "esp_hp", rx, ry, rw, kToggleH, "Health Bar", &m.espHealthBar);
    ry += kToggleH;
    ToggleLine(dl, "esp_name", rx, ry, rw, kToggleH, "Player Name", &m.espPlayerName);
    ry += kToggleH;
    ToggleLine(dl, "esp_dist", rx, ry, rw, kToggleH, "Distance", &m.espDistance);
    ry += kToggleH;
    ToggleLine(dl, "esp_arrows", rx, ry, rw, kToggleH, "Edge Arrows", &m.espEdgeArrows);
    ry += kToggleH;
    ToggleLine(dl, "esp_count", rx, ry, rw, kToggleH, "Enemy Count", &m.espEnemyCount);
    ry += kToggleH;
    ToggleLine(dl, "esp_xray", rx, ry, rw, kToggleH, "X-Ray (Full Color)", &m.espXRay);
    return y + h;
}

float SectionEspStyle(ImDrawList* dl, UiModel& m, float x, float y, float w) {
    const bool showHeight = (m.espLines && m.espLineOrigin == 3);
    const float h = kPanelPad * 2.f + kHeadingH + kDropdownH * 2.f + (showHeight ? kSliderH : 0.f);
    SectionPanel(dl, x, y, w, h, "ESP STYLE");
    const float rx = x + kPanelPad, rw = w - kPanelPad * 2.f;
    float ry = y + kPanelPad + kHeadingH;
    DropdownField(dl, "box_style", rx, ry, rw, kDropdownH, "Box Style", UiModel::kBoxStyles, kBoxStyleCount, &m.espBoxStyle);
    ry += kDropdownH;
    DropdownField(dl, "line_origin", rx, ry, rw, kDropdownH, "Line Origin", UiModel::kLineOrigins, kLineOriginCount, &m.espLineOrigin);
    if (showHeight) {
        ry += kDropdownH;
        char v[24];
        std::snprintf(v, sizeof v, "%d px", static_cast<int>(m.espLineHeight));
        SliderLine(dl, "line_height", rx, ry, rw, kSliderH, "Line Height", v, &m.espLineHeight, 20.f, 500.f, 5.f);
    }
    return y + h;
}

float DrawVisualsPage(ImDrawList* dl, UiModel& m, float ox, float oy, float cw) {
    const bool two = cw >= kTwoColumnFrom;
    const float colW = std::min(two ? (cw - kGap) * 0.5f : cw, kMaxColumnW);
    const float used = two ? colW * 2.f + kGap : colW;
    const float xl = ox + std::max(0.f, (cw - used) * 0.5f);
    const float xr = xl + colW + kGap;

    float yl = SectionPlayerEsp(dl, m, xl, oy, colW) + kGap;
    float yr = two ? oy : yl;
    yr = SectionEspStyle(dl, m, two ? xr : xl, yr, colW) + kGap;
    return std::max(yl, yr);
}

// ------------------------------------------------------------------------------------------
// Settings page

float SectionMovement(ImDrawList* dl, UiModel& m, float x, float y, float w) {
    const float h = kPanelPad * 2.f + kHeadingH + kToggleH * 2.f + kSliderH;
    SectionPanel(dl, x, y, w, h, "MOVEMENT");
    const float rx = x + kPanelPad, rw = w - kPanelPad * 2.f;
    float ry = y + kPanelPad + kHeadingH;
    ToggleLine(dl, "mem_speed", rx, ry, rw, kToggleH, "Speed Hack", &m.memSpeed);
    ry += kToggleH;
    char v[24];
    std::snprintf(v, sizeof v, "%.1fx", m.memSpeedValue);
    SliderLine(dl, "mem_speed_val", rx, ry, rw, kSliderH, "Speed Multiplier", v, &m.memSpeedValue, 1.4f, 3.0f, 0.1f);
    ry += kSliderH;
    ToggleLine(dl, "mem_para", rx, ry, rw, kToggleH, "Fast Parachute (60)", &m.memFastParachute);
    return y + h;
}

float SectionWeapons(ImDrawList* dl, UiModel& m, float x, float y, float w) {
    const float h = kPanelPad * 2.f + kHeadingH + kToggleH * 2.f + kDropdownH;
    SectionPanel(dl, x, y, w, h, "WEAPON CONTROL");
    const float rx = x + kPanelPad, rw = w - kPanelPad * 2.f;
    float ry = y + kPanelPad + kHeadingH;
    ToggleLine(dl, "mem_norecoil", rx, ry, rw, kToggleH, "No Recoil", &m.memNoRecoil);
    ry += kToggleH;
    ToggleLine(dl, "mem_autoscope", rx, ry, rw, kToggleH, "Auto Scope", &m.memAutoScope);
    ry += kToggleH;
    DropdownField(dl, "scope_mode", rx, ry, rw, kDropdownH, "Scope Mode", UiModel::kAutoScopeModes, kScopeModeCount, &m.memAutoScopeMode);
    return y + h;
}

float SectionPreferences(ImDrawList* dl, UiModel& m, float x, float y, float w) {
    const float h = kPanelPad * 2.f + kHeadingH + kToggleH * 3.f + 98.f;
    SectionPanel(dl, x, y, w, h, "PREFERENCES");
    const float rx = x + kPanelPad, rw = w - kPanelPad * 2.f;
    float ry = y + kPanelPad + kHeadingH;
    ToggleLine(dl, "pref_crosshair", rx, ry, rw, kToggleH, "Screen Crosshair", &m.screenCrosshair);
    ry += kToggleH;
    ToggleLine(dl, "pref_hide_rec", rx, ry, rw, kToggleH, "Hide in Recordings", &m.hideInRecordings);
    ry += kToggleH;
    bool resetClick = false;
    if (ToggleLine(dl, "pref_reset", rx, ry, rw, kToggleH, "Reset All Settings", &resetClick) && resetClick) {
        m.resetRequested = true;
    }
    ry += kToggleH + 6.f;
    char expLine[128];
    std::snprintf(expLine, sizeof expLine, "Key Expires: %s", KeyAuth::GetRemainingTimeText());
    TextFit(dl, GetFonts().caption, ImVec2(rx + 6.f, ry), col::TextDim, expLine, rw - 12.f);
    ry += FontHeight(GetFonts().caption) + 5.f;
    char engLine[160];
    std::snprintf(engLine, sizeof engLine, "Engine: %s", Poseidon::PythonBridge::Instance().GetStatus().c_str());
    TextFit(dl, GetFonts().caption, ImVec2(rx + 6.f, ry), col::TextFaint, engLine, rw - 12.f);
    ry += FontHeight(GetFonts().caption) + 10.f;
    if (ActionButton(dl, "##logout_key", rx, ry, rw, 36.f, "Change License Key", false)) {
        KeyAuth::Logout();
    }
    return y + h;
}

float DrawSettingsPage(ImDrawList* dl, UiModel& m, float ox, float oy, float cw) {
    const bool two = cw >= kTwoColumnFrom;
    const float colW = std::min(two ? (cw - kGap) * 0.5f : cw, kMaxColumnW);
    const float used = two ? colW * 2.f + kGap : colW;
    const float xl = ox + std::max(0.f, (cw - used) * 0.5f);
    const float xr = xl + colW + kGap;

    float yl = SectionMovement(dl, m, xl, oy, colW) + kGap;
    yl = SectionWeapons(dl, m, xl, yl, colW) + kGap;
    float yr = two ? oy : yl;
    yr = SectionPreferences(dl, m, two ? xr : xl, yr, colW) + kGap;
    return std::max(yl, yr);
}

int MapUiBoneToPayload(int uiBone) {
    // UiModel::kTargetBones = {0:"Dynamic Crosshair", 1:"Head", 2:"Chest", 3:"Pelvis"}
    // Payload: 0=head, 1=chest, 2=pelvis, 3=dynamic
    switch (uiBone) {
        case 0: return 3;
        case 1: return 0;
        case 2: return 1;
        case 3: return 2;
        default: return 0;
    }
}

void SyncModelToCheatConfig(const UiModel& m) {
    auto& cfg = Poseidon::GetConfig();
    cfg.menuOpen = m.menuOpen;

    // Aimbot
    cfg.aimMaster          = m.masterAim;
    cfg.aimLock            = m.aimLock;
    cfg.aimTriggerMode     = m.triggerMode;
    cfg.aimSilent          = m.silentAim;
    cfg.aimSilent360       = m.silent360;
    cfg.aimSilent360Target = m.aimSilent360Target;
    cfg.aimSilentDistance  = m.silentDistance;
    cfg.aimFovRadius       = m.fov;
    cfg.aimDistance        = m.aimRange;
    cfg.aimSmoothness      = std::clamp(1.0f + (100.0f - m.aimAssist) * 0.24f, 1.0f, 25.0f);
    cfg.aimPower           = std::clamp(0.5f + m.aimAssist * 0.02f, 0.5f, 2.5f);
    cfg.aimVisibleCheck    = m.visibleCheck;
    cfg.aimIgnoreKnocked   = m.ignoreKnocked;
    cfg.aimShowFovCircle   = m.fovCircle;
    cfg.aimShowLine        = m.aimLine;
    cfg.aimBoneMode        = MapUiBoneToPayload(m.targetBone);

    // Visuals / ESP
    cfg.espMaster     = m.espMaster;
    cfg.espLines      = m.espLines;
    cfg.espShowBox    = m.espShowBox;
    cfg.espSkeleton   = m.espSkeleton;
    cfg.espHealthBar  = m.espHealthBar;
    cfg.espPlayerName = m.espPlayerName;
    cfg.espDistance   = m.espDistance;
    cfg.espEdgeArrows = m.espEdgeArrows;
    cfg.espEnemyCount = m.espEnemyCount;
    cfg.espXRay       = m.espXRay;
    cfg.espBoxStyle   = m.espBoxStyle;
    cfg.espLineOrigin = m.espLineOrigin;
    cfg.espLineHeight = m.espLineHeight;
    cfg.espHideBots   = !m.targetBots;

    // Memory & Preferences
    cfg.memSpeed                 = m.memSpeed;
    cfg.memSpeedValue            = m.memSpeedValue;
    cfg.memFastParachute         = m.memFastParachute;
    cfg.memNoRecoil              = m.memNoRecoil;
    cfg.memAutoScope             = m.memAutoScope;
    cfg.memAutoScopeMode         = m.memAutoScopeMode;
    cfg.settingsCrosshair        = m.screenCrosshair;
    cfg.settingsHideInRecordings = m.hideInRecordings;
}

}  // namespace

void Draw(UiModel& model, LogBuffer& /*log*/) {
    FrameContext& fc = Frame();
    fc.out = FrameOutput{};

    ImGuiIO& io = ImGui::GetIO();
    model.PushFrameMs(io.DeltaTime * 1000.f);
    ApplyQuality(fc.in.lowQuality);

    const ImVec2 display = io.DisplaySize;
    DrawBackground(display);

    const Insets& sa = fc.in.safeArea;
    const float left   = std::max(sa.left, 0.f) + kMargin;
    const float top    = std::max(sa.top, 0.f) + kMargin;
    const float right  = std::max(display.x - std::max(sa.right, 0.f) - kMargin, left + 240.f);
    const float bottom = std::max(display.y - std::max(sa.bottom, 0.f) - kMargin, top + 200.f);

    const bool wide       = (right - left) >= kWideFrom;
    const float sideW     = wide ? kSidebarWide : kSidebarRail;
    const float contentX  = left + sideW + kMargin;
    const float contentW  = std::max(right - contentX, 120.f);
    const float childY    = top + kTopBarH + 8.f;
    const float childH    = std::max(bottom - childY, 80.f);
    const bool authorized = KeyAuth::IsAuthorized();

    ImGui::SetNextWindowPos(ImVec2(0.f, 0.f));
    ImGui::SetNextWindowSize(display);
    ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(0.f, 0.f));
    ImGui::PushStyleVar(ImGuiStyleVar_WindowRounding, 0.f);
    ImGui::PushStyleVar(ImGuiStyleVar_WindowBorderSize, 0.f);
    const ImGuiWindowFlags flags = ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoMove |
                                   ImGuiWindowFlags_NoSavedSettings | ImGuiWindowFlags_NoBringToFrontOnFocus |
                                   ImGuiWindowFlags_NoNav | ImGuiWindowFlags_NoScrollWithMouse |
                                   ImGuiWindowFlags_NoBackground;
    ImGui::Begin("##root", nullptr, flags);
    ImGui::PopStyleVar(3);

    ImDrawList* dl = ImGui::GetWindowDrawList();
    DrawSidebar(dl, model, left, top, sideW, bottom - top, wide, authorized);
    if (authorized && IconButton(dl, "gear", contentX, top, kTopBarH, Icon::Gear)) {
        model.tab = Tab::Settings;
    }

    // Close menu button on top-right
    {
        const float closeX = right - kTopBarH;
        const ImVec2 p0(closeX, top), p1(closeX + kTopBarH, top + kTopBarH);
        ImGui::SetCursorScreenPos(p0);
        if (ImGui::InvisibleButton("##close_poseidon", ImVec2(kTopBarH, kTopBarH))) {
            model.menuOpen = false;
            SaveUiPreferences(model);
        }
        const bool held = ImGui::IsItemActive();
        dl->AddRectFilled(p0, p1, held ? col::RowHeld : col::Panel, 12.f);
        dl->AddRect(p0, p1, col::PanelBorder, 12.f, 0, 1.f);
        const ImVec2 c(closeX + kTopBarH * 0.5f, top + kTopBarH * 0.5f);
        dl->AddLine(ImVec2(c.x - 5.f, c.y - 5.f), ImVec2(c.x + 5.f, c.y + 5.f), col::TextDim, 1.8f);
        dl->AddLine(ImVec2(c.x + 5.f, c.y - 5.f), ImVec2(c.x - 5.f, c.y + 5.f), col::TextDim, 1.8f);
    }

    ImGui::SetCursorScreenPos(ImVec2(contentX, childY));
    ImGui::BeginChild("##content", ImVec2(contentW, childH), ImGuiChildFlags_None, ImGuiWindowFlags_NoScrollbar);

    const float dy = fc.in.scrollDeltaY;
    if (dy != 0.f) ImGui::SetScrollY(ImGui::GetScrollY() - dy);

    ImDrawList* cdl = ImGui::GetWindowDrawList();
    const ImVec2 origin = ImGui::GetCursorScreenPos();
    const float ox = origin.x + 1.f, cw = contentW - 2.f;

    float endY = origin.y;
    if (!authorized) {
        endY = DrawLicensePage(cdl, ox, origin.y, cw);
    } else {
        switch (model.tab) {
            case Tab::Aimbot:   endY = DrawAimbotPage(cdl, model, ox, origin.y, cw); break;
            case Tab::Visuals:  endY = DrawVisualsPage(cdl, model, ox, origin.y, cw); break;
            case Tab::Settings: endY = DrawSettingsPage(cdl, model, ox, origin.y, cw); break;
        }
    }

    ImGui::SetCursorScreenPos(ImVec2(origin.x, std::max(endY - 1.f, origin.y)));
    ImGui::Dummy(ImVec2(1.f, 1.f));

    fc.out.atTop    = ImGui::GetScrollY() <= 0.5f;
    fc.out.atBottom = ImGui::GetScrollY() >= ImGui::GetScrollMaxY() - 0.5f;
    ImGui::EndChild();
    ImGui::End();

    SyncModelToCheatConfig(model);
}

}  // namespace ui
