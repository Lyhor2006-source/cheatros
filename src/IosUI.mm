// iOS arm64 Objective-C++ Dear ImGui overlay UI for RosModV2UI; existing backend feature integration.
#import "IosUI.h"
#import "KeyAuth.h"
#import "MemoryCheats.h"
#import "DeviceIdSpoofer.h"
#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>

#include "imgui_internal.h"
#include "EspDraw.h"
#include "ui/Theme.h"
#include "ui/Widgets.h"
#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

namespace IosUIBridge {
UiContext& GetContext() {
    static UiContext gCtx;
    return gCtx;
}
} // namespace IosUIBridge

namespace Aimbot {

void DrawFovCircle(ImDrawList* draw, ImVec2 center) {
    if (!draw || !KeyAuth::IsAuthorized()) return;
    const auto& aim = IosUIBridge::GetContext().aim;
    const bool healer = MemoryCheats::GetStatus(IosUIBridge::MemoryFeature::HealerAim).enabled;
    if ((!aim.masterAim && !healer) || !aim.showFovCircle) return;

    float r = aim.fovRadiusPx;
    draw->AddCircle(center, r, IM_COL32(245, 245, 247, 24), 128, 7.0f);
    draw->AddCircle(center, r, IM_COL32(245, 245, 247, 210), 128, 1.8f);
    draw->AddCircle(center, std::max(r - 2.0f, 1.0f), IM_COL32(245, 245, 247, 45), 128, 0.8f);
}

} // namespace Aimbot

namespace IosUI {

static ImFont* gHeaderTitleFont = nullptr;
static ImDrawListSplitter gCardSplitter;
static int gDraggedHudKind = -1;   // 0=menu, 1=island, 2=autofire, 3=hidemenu, 10..13=feature, 20..24=tp
static ImVec2 gDragTouchStart(0, 0);
static ImVec2 gDragOrigPos(0, 0);
static bool gDragMoved = false;

void SetHeaderTitleFont(ImFont* font) {
    gHeaderTitleFont = font;
}

void PushToast(const char* text) {
    auto& ctx = IosUIBridge::GetContext();
    ctx.toastText = text ? text : "";
    ctx.toastStartTime = ImGui::GetCurrentContext() ? ImGui::GetTime() : 0.0;
}

static NSString* GetSettingsPlistPath() {
    NSArray* paths = NSSearchPathForDirectoriesInDomains(NSDocumentDirectory, NSUserDomainMask, YES);
    NSString* dir = [paths firstObject];
    if (!dir) return nil;
    return [dir stringByAppendingPathComponent:@"ryomenx_settings.plist"];
}

void SaveSettings() {
    auto& ctx = IosUIBridge::GetContext();
    const auto& esp = ctx.esp;
    const auto& aim = ctx.aim;
    const auto& layout = ctx.layout;

    NSMutableDictionary* dict = [NSMutableDictionary dictionaryWithCapacity:64];
    const auto& visual = ctx.visualGun;
    dict[@"visual_gun"] = @(visual.enabled);
    dict[@"visual_gun_range"] = @(visual.rangeMeters);
    dict[@"visual_gun_filter_version"] = @2;
    for (int category = 0; category < 3; ++category) {
        NSMutableArray* ids = [NSMutableArray array];
        for (int value : visual.selected[category]) [ids addObject:@(value)];
        dict[[NSString stringWithFormat:@"visual_gun_ids_%d", category]] = ids;
        dict[[NSString stringWithFormat:@"visual_gun_category_%d", category]] = @(visual.categories[category]);
    }

    // ESP settings
    dict[@"esp"] = @(esp.masterEsp);
    dict[@"style"] = @(esp.style);
    dict[@"box_style"] = @(esp.boxStyle);
    dict[@"box"] = @(esp.boxes);
    dict[@"skeleton"] = @(esp.skeleton);
    dict[@"health"] = @(esp.health);
    dict[@"name"] = @(esp.name);
    dict[@"team"] = @(esp.teamId);
    dict[@"player_id"] = @(esp.playerId);
    dict[@"player_count"] = @(esp.playerCount);
    dict[@"distance"] = @(esp.distance);
    dict[@"edge"] = @(esp.edgeArrows);
    dict[@"filter_bots"] = @(esp.hideBots);
    dict[@"lines"] = @(esp.snaplines);
    dict[@"line_origin"] = @(esp.snaplineOrigin);
    dict[@"esp_range"] = @(esp.espRangeMeters);
    dict[@"xray"] = @(esp.xray);
    dict[@"xray_part"] = @(esp.xrayPart);
    dict[@"xray_rgb"] = @(esp.xrayRgb);
    dict[@"xray_color"] = @[@(esp.xrayColor[0]), @(esp.xrayColor[1]), @(esp.xrayColor[2]), @(esp.xrayColor[3])];

    // Layout settings
    dict[@"scale"] = @(layout.uiScale);
    dict[@"crosshair"] = @(layout.crosshair);
    dict[@"watermark"] = @(layout.watermark);
    dict[@"hide_record"] = @(layout.hideRecording);
    dict[@"panel_x"] = @(layout.menuPosX);
    dict[@"panel_y"] = @(layout.menuPosY);
    dict[@"panel_width"] = @(layout.menuWidth);
    dict[@"panel_height"] = @(layout.menuHeight);
    dict[@"ipad_view"] = @(esp.ipadView);
    dict[@"ipad_fov"] = @(esp.cameraFovDeg);
    dict[@"vip_float_features"] = @(layout.showFeatureIcons);
    dict[@"vip_float_teleport"] = @(layout.showTeleportIcons);
    dict[@"memory_speed"] = @(layout.speedMultiplier);
    dict[@"fly_dock_x"] = @(layout.flyDockX);
    dict[@"fly_dock_y"] = @(layout.flyDockY);

    // Aim settings
    dict[@"auto_fire"] = @(aim.autoFire);
    dict[@"aim"] = @(aim.masterAim);
    dict[@"bone"] = @(aim.targetBone);
    dict[@"fov"] = @(aim.fovRadiusPx);
    dict[@"aim_range"] = @(aim.aimRangeMeters);
    dict[@"silent"] = @(aim.silentAim);
    dict[@"silent360"] = @(aim.silent360);
    dict[@"silent_target_only"] = @(aim.silentTargetOnly);
    dict[@"visible"] = @(aim.visibleCheck);
    dict[@"ignore_knocked"] = @(aim.ignoreKnocked);
    dict[@"instant"] = @(aim.instantAim);
    dict[@"trigger"] = @(aim.triggerMode);
    dict[@"silent_range"] = @(aim.silentDistMeters);
    dict[@"power"] = @(aim.aimPower);
    dict[@"aim_bots"] = @(aim.targetBots);
    dict[@"fov_circle"] = @(aim.showFovCircle);
    dict[@"aim_line"] = @(aim.showAimLine);
    dict[@"aim_line_mode"] = @(aim.aimLineMode);
    dict[@"recoil_level"] = @(aim.recoilLevel);
    dict[@"scope_type"] = @(aim.scopeType);
    dict[@"scope_height"] = @(aim.scopeHeight);

    // Note: Memory features are strictly session-only (never persisted; always default OFF on app launch)

    NSUserDefaults* defs = [NSUserDefaults standardUserDefaults];
    [defs setObject:dict forKey:@"RyomenX.Settings.v1"];
    [defs synchronize];

    NSString* filePath = GetSettingsPlistPath();
    if (filePath) {
        [dict writeToFile:filePath atomically:YES];
    }
}

void LoadSettings() {
    NSDictionary* dict = nil;
    NSString* filePath = GetSettingsPlistPath();
    if (filePath && [[NSFileManager defaultManager] fileExistsAtPath:filePath]) {
        dict = [NSDictionary dictionaryWithContentsOfFile:filePath];
    }
    if (!dict) {
        NSUserDefaults* defs = [NSUserDefaults standardUserDefaults];
        dict = [defs dictionaryForKey:@"RyomenX.Settings.v1"];
    }
    if (!dict) return;

    auto& ctx = IosUIBridge::GetContext();
    auto& esp = ctx.esp;
    auto& aim = ctx.aim;
    auto& layout = ctx.layout;

    auto readBool = [&](NSString* k, bool& out) {
        id v = dict[k];
        if (v && [v respondsToSelector:@selector(boolValue)]) out = [v boolValue];
    };
    auto readInt = [&](NSString* k, int& out) {
        id v = dict[k];
        if (v && [v respondsToSelector:@selector(intValue)]) out = [v intValue];
    };
    auto readFloat = [&](NSString* k, float& out) {
        id v = dict[k];
        if (v && [v respondsToSelector:@selector(floatValue)]) out = [v floatValue];
    };

    readBool(@"esp", esp.masterEsp);
    auto& visual = ctx.visualGun;
    readBool(@"visual_gun", visual.enabled);
    int visualFilterVersion = 0;
    readInt(@"visual_gun_filter_version", visualFilterVersion);
    readFloat(@"visual_gun_range", visual.rangeMeters);
    visual.rangeMeters = std::isfinite(visual.rangeMeters) ? std::clamp(visual.rangeMeters, 10.0f, 1000.0f) : 200.0f;
    for (int category = 0; category < 3; ++category) {
        readBool([NSString stringWithFormat:@"visual_gun_category_%d", category], visual.categories[category]);
        id values = dict[[NSString stringWithFormat:@"visual_gun_ids_%d", category]];
        visual.selected[category].clear();
        if ([values isKindOfClass:[NSArray class]]) {
            for (id value in values) {
                if (![value isKindOfClass:[NSNumber class]]) continue;
                int itemId = [value intValue];
                if (category == 0 && itemId == 1011 && visualFilterVersion < 2)
                    itemId = IosUIBridge::VisualGunSettings::HealerGunFilter;
                auto& ids = visual.selected[category];
                if (itemId > 0 && itemId <= 100000000 && ids.size() < 384 && std::find(ids.begin(), ids.end(), itemId) == ids.end()) ids.push_back(itemId);
            }
        }
    }
    readInt(@"style", esp.style);
    readInt(@"box_style", esp.boxStyle);
    readBool(@"box", esp.boxes);
    readBool(@"skeleton", esp.skeleton);
    readBool(@"health", esp.health);
    readBool(@"name", esp.name);
    readBool(@"team", esp.teamId);
    readBool(@"player_id", esp.playerId);
    readBool(@"player_count", esp.playerCount);
    readBool(@"distance", esp.distance);
    readBool(@"edge", esp.edgeArrows);
    readBool(@"filter_bots", esp.hideBots);
    readBool(@"lines", esp.snaplines);
    readInt(@"line_origin", esp.snaplineOrigin);
    readFloat(@"esp_range", esp.espRangeMeters);
    readBool(@"xray", esp.xray);
    readInt(@"xray_part", esp.xrayPart);
    readBool(@"xray_rgb", esp.xrayRgb);
    id xrayColObj = dict[@"xray_color"];
    if ([xrayColObj isKindOfClass:[NSArray class]] && [(NSArray*)xrayColObj count] == 4) {
        NSArray* arr = (NSArray*)xrayColObj;
        for (int i = 0; i < 4; ++i) {
            if ([arr[i] isKindOfClass:[NSNumber class]]) esp.xrayColor[i] = [arr[i] floatValue];
        }
    }

    readFloat(@"scale", layout.uiScale);
    readFloat(@"fly_dock_x", layout.flyDockX);
    readFloat(@"fly_dock_y", layout.flyDockY);
    readBool(@"crosshair", layout.crosshair);
    readBool(@"watermark", layout.watermark);
    readBool(@"hide_record", layout.hideRecording);
    readFloat(@"panel_x", layout.menuPosX);
    readFloat(@"panel_y", layout.menuPosY);
    readFloat(@"panel_width", layout.menuWidth);
    readFloat(@"panel_height", layout.menuHeight);
    readBool(@"ipad_view", esp.ipadView);
    readFloat(@"ipad_fov", esp.cameraFovDeg);
    readBool(@"vip_float_features", layout.showFeatureIcons);
    readBool(@"vip_float_teleport", layout.showTeleportIcons);
    readFloat(@"memory_speed", layout.speedMultiplier);

    readBool(@"auto_fire", aim.autoFire);
    readBool(@"aim", aim.masterAim);
    readInt(@"bone", aim.targetBone);
    readFloat(@"fov", aim.fovRadiusPx);
    readFloat(@"aim_range", aim.aimRangeMeters);
    readBool(@"silent", aim.silentAim);
    readBool(@"silent360", aim.silent360);
    readBool(@"silent_target_only", aim.silentTargetOnly);
    readBool(@"visible", aim.visibleCheck);
    readBool(@"ignore_knocked", aim.ignoreKnocked);
    readBool(@"instant", aim.instantAim);
    readInt(@"trigger", aim.triggerMode);
    readFloat(@"silent_range", aim.silentDistMeters);
    readFloat(@"power", aim.aimPower);
    readBool(@"aim_bots", aim.targetBots);
    readBool(@"fov_circle", aim.showFovCircle);
    readBool(@"aim_line", aim.showAimLine);
    readInt(@"aim_line_mode", aim.aimLineMode);
    aim.aimLineMode = std::clamp(aim.aimLineMode, 0, 2);
    readInt(@"recoil_level", aim.recoilLevel);
    aim.recoilLevel = std::clamp(aim.recoilLevel, 0, 2);
    readInt(@"scope_type", aim.scopeType);
    readFloat(@"scope_height", aim.scopeHeight);
    aim.scopeType = std::clamp(aim.scopeType, 0, 3);
    aim.scopeHeight = std::isfinite(aim.scopeHeight) ? std::clamp(aim.scopeHeight, 19.4f, 95.0f) : 19.4f;
    aim.targetBone = std::clamp(aim.targetBone, 0, 3);

    if (esp.masterEsp || aim.masterAim || visual.enabled) {
        layout.engineStarted = true;
    }

    // Always start with menu closed on game launch
    layout.menuOpen = false;

    // Memory features intentionally not restored (always default OFF on game launch)

    if (ctx.backend) {
        if (layout.engineStarted) {
            ctx.backend->SetEngineEnabled(true);
        }
        ctx.backend->SetSpeedMultiplier(layout.speedMultiplier);
        if (esp.ipadView) {
            ctx.backend->SetIpadView(true, esp.cameraFovDeg);
        }
    }
}

static ImVec2 ResolveSlotPos(ImVec2 storedPos, ImVec2 fallbackPos, float viewW, float viewH, float w, float h) {
    if (storedPos.x >= 0.0f && storedPos.y >= 0.0f) {
        return ImVec2(
            std::clamp(storedPos.x, 4.0f, std::max(4.0f, viewW - w - 4.0f)),
            std::clamp(storedPos.y, 4.0f, std::max(4.0f, viewH - h - 4.0f)));
    }
    return fallbackPos;
}

static ImVec2 GetFeatureIconPos(int idx, float viewW, float viewH) {
    auto& layout = IosUIBridge::GetContext().layout;
    ImVec2 defPos(18.0f, 70.0f + idx * 42.0f);
    return ResolveSlotPos(ImVec2(layout.featurePos[idx][0], layout.featurePos[idx][1]),
                          defPos, viewW, viewH, 94.0f, 30.0f);
}

static ImVec2 GetIslandPos(float width, float height, float viewW, float viewH) {
    auto& layout = IosUIBridge::GetContext().layout;
    ImVec2 defPos((viewW - width) * 0.5f, 10.0f);
    return ResolveSlotPos(ImVec2(layout.islandPosX, layout.islandPosY),
                          defPos, viewW, viewH, width, height);
}

static ImRect GetIslandTouchRect(float viewW, float viewH) {
    const auto& layout = IosUIBridge::GetContext().layout;
    if (layout.hubBackdropActive) {
        return ImRect(layout.hubBackdropX, layout.hubBackdropY,
                      layout.hubBackdropX + layout.hubBackdropW,
                      layout.hubBackdropY + layout.hubBackdropH);
    }
    const ImVec2 origin = GetIslandPos(114.0f, 30.0f, viewW, viewH);
    return ImRect(origin.x, origin.y, origin.x + 114.0f, origin.y + 30.0f);
}

static bool RectContains(ImVec2 origin, float w, float h, float px, float py) {
    return px >= origin.x && px <= (origin.x + w) && py >= origin.y && py <= (origin.y + h);
}

void ApplyTheme() {
    ui::ApplyStyle();
    ImGuiStyle& s = ImGui::GetStyle();
    s.WindowPadding = ImVec2(12.0f, 8.0f);
    s.WindowRounding = 16.0f;
    s.WindowBorderSize = 1.0f;
    s.ChildRounding = 10.0f;
    s.ChildBorderSize = 0.0f;
    s.PopupRounding = 10.0f;
    s.PopupBorderSize = 1.0f;
    s.FramePadding = ImVec2(10.0f, 8.0f);
    s.FrameRounding = 8.0f;
    s.FrameBorderSize = 0.0f;
    s.ItemSpacing = ImVec2(8.0f, 4.0f);
    s.ScrollbarSize = 6.0f;
    s.ScrollbarRounding = 6.0f;
    s.GrabRounding = 6.0f;

    ImVec4* c = s.Colors;
    c[ImGuiCol_Text]                 = ImGui::ColorConvertU32ToFloat4(ui::col::Text);
    c[ImGuiCol_TextDisabled]         = ImGui::ColorConvertU32ToFloat4(ui::col::TextDim);
    c[ImGuiCol_WindowBg]             = ImGui::ColorConvertU32ToFloat4(ui::col::Window);
    c[ImGuiCol_ChildBg]              = ImVec4(0.00f, 0.00f, 0.00f, 0.00f);
    c[ImGuiCol_PopupBg]              = ImGui::ColorConvertU32ToFloat4(ui::col::CardBg);
    c[ImGuiCol_Border]               = ImGui::ColorConvertU32ToFloat4(ui::col::PanelBorder);
    c[ImGuiCol_BorderShadow]         = ImVec4(0.00f, 0.00f, 0.00f, 0.00f);
    c[ImGuiCol_FrameBg]              = ImGui::ColorConvertU32ToFloat4(ui::col::InputBg);
    c[ImGuiCol_FrameBgHovered]       = ImGui::ColorConvertU32ToFloat4(ui::col::NavSelectedBg);
    c[ImGuiCol_FrameBgActive]        = ImGui::ColorConvertU32ToFloat4(ui::col::BtnSecondaryDown);
    c[ImGuiCol_TitleBg]              = c[ImGuiCol_WindowBg];
    c[ImGuiCol_TitleBgActive]        = c[ImGuiCol_WindowBg];
    c[ImGuiCol_ScrollbarBg]          = ImVec4(0.00f, 0.00f, 0.00f, 0.00f);
    c[ImGuiCol_ScrollbarGrab]        = ImGui::ColorConvertU32ToFloat4(ui::col::TrackFill);
    c[ImGuiCol_ScrollbarGrabHovered] = ImGui::ColorConvertU32ToFloat4(ui::col::TextDim);
    c[ImGuiCol_ScrollbarGrabActive]  = ImGui::ColorConvertU32ToFloat4(ui::col::Accent);
    c[ImGuiCol_CheckMark]            = ImGui::ColorConvertU32ToFloat4(ui::col::Accent);
    c[ImGuiCol_SliderGrab]           = ImGui::ColorConvertU32ToFloat4(ui::col::Knob);
    c[ImGuiCol_SliderGrabActive]     = ImGui::ColorConvertU32ToFloat4(ui::col::Accent);
    c[ImGuiCol_Button]               = ImGui::ColorConvertU32ToFloat4(ui::col::BtnSecondary);
    c[ImGuiCol_ButtonHovered]        = ImGui::ColorConvertU32ToFloat4(ui::col::BtnSecondaryDown);
    c[ImGuiCol_ButtonActive]         = ImGui::ColorConvertU32ToFloat4(ui::col::NavSelectedBg);
    c[ImGuiCol_Header]               = ImGui::ColorConvertU32ToFloat4(ui::col::NavSelectedBg);
    c[ImGuiCol_HeaderHovered]        = ImGui::ColorConvertU32ToFloat4(ui::col::BtnSecondaryDown);
    c[ImGuiCol_HeaderActive]         = ImGui::ColorConvertU32ToFloat4(ui::col::Accent);
    c[ImGuiCol_Separator]            = ImGui::ColorConvertU32ToFloat4(ui::col::Divider);
}

void DrawBadgeBox(ImDrawList* draw, ImVec2 minPt, ImVec2 maxPt, bool active, ImU32 accentColor) {
    if (!draw) return;
    draw->AddRectFilled(
        ImVec2(minPt.x + 1.0f, minPt.y + 2.0f),
        ImVec2(maxPt.x + 1.0f, maxPt.y + 2.0f),
        IM_COL32(0, 0, 0, 75), 11.0f);
    draw->AddRectFilled(minPt, maxPt, IM_COL32(17, 26, 39, 235), 11.0f);
    if (active) {
        draw->AddRectFilled(minPt, maxPt, (accentColor & 0x00FFFFFF) | 0x22000000, 11.0f);
    }
    draw->AddRect(minPt, maxPt, active ? accentColor : IM_COL32(95, 110, 130, 130), 11.0f, 0, 1.2f);
    draw->AddLine(
        ImVec2(minPt.x + 10.0f, minPt.y + 1.5f),
        ImVec2(maxPt.x - 10.0f, minPt.y + 1.5f),
        IM_COL32(240, 209, 143, 65), 0.8f);
}

void DrawVectorIcon(ImDrawList* draw, int iconId, ImVec2 center, ImU32 color, float size) {
    if (!draw) return;
    float s = size / 24.0f;
    float cx = center.x;
    float cy = center.y;
    auto pt = [&](float x, float y) { return ImVec2(cx + x * s, cy + y * s); };

    switch (iconId) {
        case 0: // Player / Enemy person icon
        case 3: {
            draw->AddCircle(pt(0.0f, -5.0f), 3.3f * s, color, 20, 1.8f * s);
            draw->PathClear();
            draw->PathArcTo(pt(0.0f, 8.0f), 7.5f * s, 3.1415926f, 6.283185f, 16);
            draw->PathStroke(color, 0, 1.8f * s);
            break;
        }
        case 1: { // Bot / Robot icon
            draw->AddRect(pt(-7.0f, -4.0f), pt(7.0f, 7.0f), color, 2.5f * s, 0, 1.7f * s);
            draw->AddLine(pt(0.0f, -4.0f), pt(0.0f, -9.0f), color, 1.65f * s);
            draw->AddCircleFilled(pt(0.0f, -10.0f), 1.4f * s, color, 12);
            draw->AddCircleFilled(pt(-3.0f, -0.5f), 1.4f * s, color, 12);
            draw->AddCircleFilled(pt(3.0f, -0.5f), 1.4f * s, color, 12);
            draw->AddLine(pt(-3.0f, 4.0f), pt(3.0f, 4.0f), color, 1.65f * s);
            break;
        }
        case 2: { // Save pin / compass point
            draw->PathClear();
            draw->PathArcTo(pt(0.0f, 0.0f), 7.0f * s, 0.0f, 6.283185f, 20);
            draw->PathStroke(color, ImDrawFlags_Closed, 1.65f * s);
            draw->AddCircleFilled(pt(0.0f, 0.0f), 2.5f * s, color, 12);
            draw->AddLine(pt(0.0f, -11.0f), pt(0.0f, -7.0f), color, 1.65f * s);
            draw->AddLine(pt(0.0f, 7.0f), pt(0.0f, 11.0f), color, 1.65f * s);
            draw->AddLine(pt(-11.0f, 0.0f), pt(-7.0f, 0.0f), color, 1.65f * s);
            draw->AddLine(pt(7.0f, 0.0f), pt(11.0f, 0.0f), color, 1.65f * s);
            break;
        }
        case 4: { // Airplane icon
            ImVec2 poly[] = {
                pt(0.0f, -10.0f), pt(2.0f, -3.0f), pt(9.0f, 2.0f),
                pt(2.0f, 2.0f), pt(3.0f, 8.0f), pt(-3.0f, 8.0f),
                pt(-2.0f, 2.0f), pt(-9.0f, 2.0f), pt(-2.0f, -3.0f)
            };
            draw->AddPolyline(poly, 9, color, ImDrawFlags_Closed, 1.7f * s);
            break;
        }
        case 5: { // Isometric crate / Item icon
            ImVec2 hex[] = {
                pt(0.0f, -10.0f), pt(9.0f, -5.0f), pt(9.0f, 5.0f),
                pt(0.0f, 10.0f), pt(-9.0f, 5.0f), pt(-9.0f, -5.0f)
            };
            draw->AddPolyline(hex, 6, color, ImDrawFlags_Closed, 1.65f * s);
            draw->AddLine(pt(-9.0f, -5.0f), pt(0.0f, 0.0f), color, 1.65f * s);
            draw->AddLine(pt(9.0f, -5.0f), pt(0.0f, 0.0f), color, 1.65f * s);
            draw->AddLine(pt(0.0f, 0.0f), pt(0.0f, 10.0f), color, 1.65f * s);
            draw->AddLine(pt(-4.5f, -7.5f), pt(4.5f, -2.5f), color, 1.65f * s);
            break;
        }
        case 6: // AutoFire / Chevron Right
        case 7: { // HideMenu / Chevron Left
            float dir = (iconId == 6) ? 1.0f : -1.0f;
            float t = 1.65f * s;
            draw->AddLine(pt(-6.5f, dir * -0.5f), pt(0.0f, dir * -6.5f), color, t);
            draw->AddLine(pt(0.0f, dir * -6.5f), pt(6.5f, dir * -0.5f), color, t);
            draw->AddLine(pt(-6.5f, dir * 7.5f), pt(0.0f, dir * 1.5f), color, t);
            draw->AddLine(pt(0.0f, dir * 1.5f), pt(6.5f, dir * 7.5f), color, t);
            break;
        }
        case 8: { // Crosshair / Target Teleport
            draw->AddCircle(pt(0.0f, 0.0f), 8.0f * s, color, 28, 1.6f * s);
            draw->AddLine(pt(-11.0f, 0.0f), pt(11.0f, 0.0f), color, 1.65f * s);
            draw->AddLine(pt(0.0f, -11.0f), pt(0.0f, 11.0f), color, 1.65f * s);
            break;
        }
        case 9: { // Fast Move lightning bolt
            ImVec2 bolt[] = {
                pt(2.0f, -10.0f), pt(-6.0f, 1.0f), pt(-1.0f, 1.0f),
                pt(-3.0f, 10.0f), pt(7.0f, -3.0f), pt(1.0f, -3.0f)
            };
            draw->AddPolyline(bolt, 6, color, ImDrawFlags_Closed, 1.8f * s);
            draw->AddLine(pt(-11.0f, -5.0f), pt(-6.0f, -5.0f), color, 1.65f * s);
            draw->AddLine(pt(6.0f, 6.0f), pt(11.0f, 6.0f), color, 1.65f * s);
            break;
        }
        case 10: { // No Fall icon
            draw->PathClear();
            draw->PathArcTo(pt(0.0f, -1.0f), 9.0f * s, 0.0f, 6.283185f, 20);
            draw->PathStroke(color, 0, 1.8f * s);
            draw->AddLine(pt(-3.0f, 7.0f), pt(3.0f, 7.0f), color, 1.65f * s);
            draw->AddLine(pt(-10.0f, 10.0f), pt(10.0f, 10.0f), color, 1.65f * s);
            break;
        }
        case 11: { // Wallhack grid icon
            draw->AddRect(pt(-9.0f, -8.0f), pt(9.0f, 8.0f), color, 1.5f * s, 0, 1.7f * s);
            draw->AddLine(pt(-9.0f, -2.0f), pt(9.0f, -2.0f), color, 1.65f * s);
            draw->AddLine(pt(-9.0f, 3.0f), pt(9.0f, 3.0f), color, 1.65f * s);
            draw->AddLine(pt(0.0f, -8.0f), pt(0.0f, -2.0f), color, 1.65f * s);
            draw->AddLine(pt(-3.0f, -2.0f), pt(-3.0f, 3.0f), color, 1.65f * s);
            draw->AddLine(pt(3.0f, -2.0f), pt(3.0f, 3.0f), color, 1.65f * s);
            break;
        }
        case 12: { // Fly / Wing icon
            draw->AddLine(pt(0.0f, -9.0f), pt(-9.0f, 4.0f), color, 1.65f * s);
            draw->AddLine(pt(0.0f, -9.0f), pt(9.0f, 4.0f), color, 1.65f * s);
            draw->AddLine(pt(-4.0f, 0.0f), pt(4.0f, 0.0f), color, 1.65f * s);
            draw->AddLine(pt(-3.0f, -10.0f), pt(3.0f, -10.0f), color, 1.65f * s);
            draw->AddLine(pt(-2.0f, 8.0f), pt(2.0f, 8.0f), color, 1.65f * s);
            break;
        }
        case 13: { // Crown / Brand Header Emblem
            ImVec2 crown[] = {
                pt(-10.0f, -5.0f), pt(-6.0f, -2.0f), pt(-2.0f, -5.0f),
                pt(0.0f, 5.0f), pt(5.0f, -5.0f), pt(10.0f, -5.0f), pt(7.0f, 5.0f)
            };
            draw->AddPolyline(crown, 7, color, ImDrawFlags_Closed, 1.7f * s);
            break;
        }
        default: {
            draw->AddCircle(pt(0.0f, 0.0f), 6.0f * s, color, 16, 1.6f * s);
            break;
        }
    }
}

void DrawBrandOrSpecialWidget(ImDrawList* draw, int iconId, ImVec2 pos) {
    if (!draw) return;
    ImU32 cyan = IM_COL32(70, 221, 225, 255);
    switch (iconId) {
        case 0: // Radar / eye dot
            draw->AddCircleFilled(pos, 2.8f, cyan, 16);
            draw->AddCircle(pos, 5.5f, cyan, 16, 1.3f);
            break;
        case 1: // Color gradient bar emblem
            draw->AddRectFilled(ImVec2(pos.x - 5.5f, pos.y - 3.5f), ImVec2(pos.x + 5.5f, pos.y + 3.5f), cyan, 2.5f);
            break;
        case 2: // Palette / Display prism
            draw->AddRectFilledMultiColor(
                ImVec2(pos.x - 5.5f, pos.y - 4.5f),
                ImVec2(pos.x + 5.5f, pos.y + 4.5f),
                IM_COL32(255, 220, 155, 255),
                IM_COL32(145, 106, 52, 255),
                cyan,
                IM_COL32(55, 26, 144, 192));
            break;
        case 3: // Hex cluster
            draw->AddCircleFilled(pos, 5.0f, cyan, 16);
            draw->AddCircleFilled(pos, 2.2f, IM_COL32(12, 10, 12, 255), 12);
            break;
        case 4: // Crosshair mini
            draw->AddCircle(pos, 4.5f, cyan, 16, 1.2f);
            draw->AddCircleFilled(pos, 1.5f, cyan, 8);
            draw->AddLine(ImVec2(pos.x - 6.5f, pos.y), ImVec2(pos.x - 2.5f, pos.y), cyan, 1.2f);
            draw->AddLine(ImVec2(pos.x + 2.5f, pos.y), ImVec2(pos.x + 6.5f, pos.y), cyan, 1.2f);
            break;
        default: // Triangle / Speed arrow
            draw->AddTriangleFilled(
                ImVec2(pos.x - 7.0f, pos.y + 5.0f),
                ImVec2(pos.x + 7.0f, pos.y + 5.0f),
                ImVec2(pos.x, pos.y - 5.0f),
                cyan);
            break;
    }
}

void BeginCard(const char* id, const char* title, int iconId, bool accentBorder) {
    (void)accentBorder;
    float availW = ImGui::GetContentRegionAvail().x;
    ImGui::PushID(id);
    ImGui::BeginGroup();

    ImDrawList* dl = ImGui::GetWindowDrawList();
    gCardSplitter.Split(dl, 2);
    gCardSplitter.SetCurrentChannel(dl, 1);

    ImGui::Dummy(ImVec2(0.0f, 2.0f));
    ImGui::Indent(8.0f);
    ImGui::PushTextWrapPos(ImGui::GetCursorPosX() + std::max(availW - 16.0f, 1.0f));
    ImGui::PushItemWidth(std::max(availW - 16.0f, 1.0f));
    ImGui::BeginGroup();

    ImGui::PushStyleColor(ImGuiCol_Text, ImGui::ColorConvertU32ToFloat4(ui::col::TextDim));
    ImGui::TextUnformatted(title);
    ImGui::PopStyleColor(1);
    ImGui::Dummy(ImVec2(0.0f, 2.0f));
}

void EndCard() {
    ImGui::EndGroup();
    ImGui::PopItemWidth();
    ImGui::PopTextWrapPos();
    ImGui::Unindent(8.0f);
    ImGui::Dummy(ImVec2(0.0f, 2.0f));
    ImGui::EndGroup();

    ImVec2 mn = ImGui::GetItemRectMin();
    ImVec2 mx = ImGui::GetItemRectMax();
    ImDrawList* dl = ImGui::GetWindowDrawList();
    gCardSplitter.SetCurrentChannel(dl, 0);
    dl->AddRectFilled(mn, mx, ui::col::CardBg, 12.0f);
    dl->AddRect(mn, mx, ui::col::CardBorder, 12.0f, 0, 1.0f);
    gCardSplitter.Merge(dl);
    ImGui::PopID();
    ImGui::Spacing();
}

bool ToggleSwitch(const char* label, bool* value, const char* badgeText, ImU32 badgeColor) {
    ImVec2 pos = ImGui::GetCursorScreenPos();
    float availW = std::max(ImGui::GetContentRegionAvail().x, 1.0f);
    float pillW = 40.0f;
    float pillH = 20.0f;
    float wrapW = std::max(availW - 50.0f, 24.0f);

    ImFont* font = ImGui::GetFont();
    float fontSz = ImGui::GetFontSize();
    ImVec2 txtSz = font->CalcTextSizeA(fontSz, FLT_MAX, wrapW, label);
    float rowH = std::max(txtSz.y + 10.0f, 34.0f);

    ImGui::PushID(label);
    ImGui::SetCursorScreenPos(ImVec2(pos.x + availW - pillW - 8.0f, pos.y));
    bool pressed = ImGui::InvisibleButton("##switch", ImVec2(pillW + 8.0f, rowH));
    bool hovered = ImGui::IsItemHovered();
    ImGui::SetCursorScreenPos(pos);
    ImGui::Dummy(ImVec2(availW, rowH));
    if (pressed && value) {
        *value = !(*value);
        PushToast((*value) ? (std::string(label) + " ON").c_str() : (std::string(label) + " OFF").c_str());
        SaveSettings();
    }
    ImDrawList* dl = ImGui::GetWindowDrawList();
    ImVec2 rowMax(pos.x + availW, pos.y + rowH);
    if (hovered) {
        dl->AddRectFilled(pos, rowMax, ui::col::NavSelectedBg, 6.0f);
    }

    float textY = pos.y + (rowH - txtSz.y) * 0.5f;
    dl->AddText(font, fontSz, ImVec2(pos.x + 4.0f, textY), ui::col::Text, label, nullptr, wrapW);
    if (badgeText && badgeText[0]) {
        dl->AddText(font, fontSz * 0.85f, ImVec2(pos.x + 8.0f + txtSz.x, textY + 1.0f), badgeColor, badgeText);
    }

    bool on = (value && *value);
    ImVec2 trackMin(rowMax.x - pillW - 4.0f, pos.y + (rowH - pillH) * 0.5f);
    ImVec2 trackMax(trackMin.x + pillW, trackMin.y + pillH);
    dl->AddRectFilled(
        trackMin, trackMax,
        on ? ui::col::Accent : ui::col::Track,
        10.0f);

    float knobX = on ? (trackMax.x - 10.0f) : (trackMin.x + 10.0f);
    float knobY = trackMin.y + pillH * 0.5f;
    dl->AddCircleFilled(
        ImVec2(knobX, knobY), 7.5f,
        on ? IM_COL32(18, 18, 22, 255) : ui::col::TextDim,
        20);

    ImGui::PopID();
    return pressed;
}

bool LabeledCombo(const char* label, const char* id, int* current, const char* const items[], int count) {
    ImGui::PushStyleColor(ImGuiCol_Text, ImGui::ColorConvertU32ToFloat4(ui::col::TextDim));
    ImGui::TextUnformatted(label);
    ImGui::PopStyleColor(1);
    ImGui::PushStyleVar(ImGuiStyleVar_FrameRounding, 8.0f);
    ImGui::PushStyleVar(ImGuiStyleVar_FrameBorderSize, 1.0f);
    ImGui::PushStyleVar(ImGuiStyleVar_FramePadding, ImVec2(10.0f, 7.0f));
    ImGui::PushStyleColor(ImGuiCol_FrameBg, ImGui::ColorConvertU32ToFloat4(ui::col::InputBg));
    ImGui::PushStyleColor(ImGuiCol_FrameBgHovered, ImGui::ColorConvertU32ToFloat4(ui::col::NavSelectedBg));
    ImGui::PushStyleColor(ImGuiCol_Border, ImGui::ColorConvertU32ToFloat4(ui::col::InputBorder));
    ImGui::PushStyleColor(ImGuiCol_PopupBg, ImGui::ColorConvertU32ToFloat4(ui::col::CardBg));
    ImGui::PushStyleColor(ImGuiCol_Header, ImGui::ColorConvertU32ToFloat4(ui::col::NavSelectedBg));
    ImGui::PushStyleColor(ImGuiCol_HeaderHovered, ImGui::ColorConvertU32ToFloat4(ui::col::Accent));

    ImGui::SetNextItemWidth(std::max(ImGui::GetContentRegionAvail().x - 4.0f, 1.0f));
    const char* preview = (*current >= 0 && *current < count) ? items[*current] : "";
    bool changed = false;
    if (ImGui::BeginCombo(id, preview)) {
        for (int i = 0; i < count; ++i) {
            bool selected = (*current == i);
            if (ImGui::Selectable(items[i], selected)) {
                *current = i;
                changed = true;
                SaveSettings();
            }
            if (selected) {
                ImGui::SetItemDefaultFocus();
            }
        }
        ImGui::EndCombo();
    }

    ImGui::PopStyleColor(6);
    ImGui::PopStyleVar(3);
    ImGui::Spacing();
    return changed;
}

bool LabeledSlider(const char* id, const char* label, float* value, float minVal, float maxVal, const char* fmt) {
    ImVec2 p = ImGui::GetCursorScreenPos();
    float availW = std::max(ImGui::GetContentRegionAvail().x - 4.0f, 1.0f);
    ImGui::TextUnformatted(label);

    ImGui::PushID(id);
    const float btnW = 24.0f;
    const float gap = 6.0f;
    const float step = (maxVal - minVal) * 0.05f;
    bool changed = false;

    ImGui::PushStyleVar(ImGuiStyleVar_FrameRounding, 6.0f);
    if (ImGui::Button("-", ImVec2(btnW, 24.0f))) {
        *value = std::clamp(*value - step, minVal, maxVal);
        changed = true;
        SaveSettings();
    }
    ImGui::SameLine(0.0f, gap);

    ImVec2 trackOrigin = ImGui::GetCursorScreenPos();
    float trackW = std::max(availW - (btnW + gap) * 2.0f, 20.0f);
    ImGui::InvisibleButton("##slider", ImVec2(trackW, 26.0f));

    ImGuiID sliderID = ImGui::GetID("##slider");
    static ImGuiID sActiveSliderID = 0;
    static ImVec2 sDragStartPos(0.0f, 0.0f);
    static bool sSliderHasDragged = false;

    if (ImGui::IsItemActivated()) {
        sActiveSliderID = sliderID;
        sDragStartPos = ImGui::GetIO().MousePos;
        sSliderHasDragged = false;
    }

    if (ImGui::IsItemActive() && sActiveSliderID == sliderID) {
        ImVec2 curPos = ImGui::GetIO().MousePos;
        float dx = std::fabs(curPos.x - sDragStartPos.x);
        float dy = std::fabs(curPos.y - sDragStartPos.y);
        // Do not jump on touch. Require intentional horizontal drag (dx > 8.0f and dx > dy * 1.15f)
        if (dx > 8.0f && dx > dy * 1.15f) {
            sSliderHasDragged = true;
        }
    } else if (sActiveSliderID == sliderID) {
        sActiveSliderID = 0;
        sSliderHasDragged = false;
    }

    if (ImGui::IsItemActive() && sActiveSliderID == sliderID && sSliderHasDragged) {
        float mouseX = ImGui::GetIO().MousePos.x;
        float t = std::clamp((mouseX - trackOrigin.x) / trackW, 0.0f, 1.0f);
        float newVal = minVal + t * (maxVal - minVal);
        if (std::fabs(newVal - *value) > 1e-4f) {
            *value = newVal;
            changed = true;
            SaveSettings();
        }
    }

    ImGui::SameLine(0.0f, gap);
    if (ImGui::Button("+", ImVec2(btnW, 24.0f))) {
        *value = std::clamp(*value + step, minVal, maxVal);
        changed = true;
        SaveSettings();
    }
    ImGui::PopStyleVar();

    char buf[32];
    std::snprintf(buf, sizeof(buf), fmt, *value);
    ImVec2 valSz = ImGui::CalcTextSize(buf);
    ImDrawList* dl = ImGui::GetWindowDrawList();
    dl->AddText(ImVec2(p.x + availW - valSz.x, p.y), ui::col::Accent, buf);

    float norm = (maxVal > minVal) ? std::clamp((*value - minVal) / (maxVal - minVal), 0.0f, 1.0f) : 0.0f;
    float cy = trackOrigin.y + 13.0f;
    dl->AddRectFilled(ImVec2(trackOrigin.x, cy - 2.0f), ImVec2(trackOrigin.x + trackW, cy + 2.0f), ui::col::Track, 2.0f);
    if (norm > 0.0f) {
        dl->AddRectFilled(ImVec2(trackOrigin.x, cy - 2.0f), ImVec2(trackOrigin.x + trackW * norm, cy + 2.0f), ui::col::Accent, 2.0f);
    }
    ImVec2 knobCenter(trackOrigin.x + trackW * norm, cy);
    dl->AddCircleFilled(knobCenter, 6.5f, ui::col::Knob, 16);
    dl->AddCircle(knobCenter, 6.5f, ui::col::PanelBorder, 16, 1.0f);

    ImGui::PopID();
    ImGui::Spacing();
    return changed;
}

void HandleFingerScroll(float* lastScrollY, bool* draggingScroll, bool allow) {
    ImGuiIO& io = ImGui::GetIO();
    if (!allow || !io.MouseDown[0]) {
        *draggingScroll = false;
        return;
    }
    if (!*draggingScroll && ImGui::IsWindowHovered(ImGuiHoveredFlags_AllowWhenBlockedByActiveItem)) {
        *draggingScroll = true;
        *lastScrollY = io.MousePos.y;
    } else if (*draggingScroll) {
        float dy = io.MousePos.y - *lastScrollY;
        *lastScrollY = io.MousePos.y;
        ImGui::SetScrollY(ImGui::GetScrollY() - dy);
    }
}

// Keep the swipe decision through the release frame: Selectable activates on
// release, when IsMouseDragging() has already become false.
struct PickerFingerScroll {
    bool tracking = false;
    bool scrolled = false;
    bool moved = false;
    ImVec2 start{}, last{};

    void Reset() { tracking = scrolled = moved = false; }

    bool Update() {
        const auto& io = ImGui::GetIO();
        auto* window = ImGui::GetCurrentWindow();
        if (ImGui::IsWindowAppearing()) Reset();
        if (ImGui::IsMouseClicked(0)) {
            Reset();
            // The native scrollbar retains its own drag behavior.
            tracking = !ImGui::IsWindowAppearing() &&
                ImGui::IsWindowHovered(ImGuiHoveredFlags_AllowWhenBlockedByActiveItem) &&
                io.MousePos.x < window->InnerRect.Max.x;
            start = last = io.MousePos;
        }
        if (!tracking) return false;
        const float dx = io.MousePos.x - start.x;
        const float dy = io.MousePos.y - start.y;
        moved = moved || dx * dx + dy * dy >= 64.0f;
        if (!scrolled && std::fabs(dy) >= 8.0f && std::fabs(dy) > std::fabs(dx)) {
            scrolled = true;
            last = start;
        }
        if (scrolled) {
            ImGui::SetScrollY(std::clamp(ImGui::GetScrollY() - (io.MousePos.y - last.y),
                                       0.0f, ImGui::GetScrollMaxY()));
        }
        last = io.MousePos;
        const bool suppressTap = moved;
        if (!io.MouseDown[0]) tracking = false;
        return suppressTap;
    }
};

void HandleWindowDrag(ImVec2 windowSize, bool isHeader, bool allowDrag, ImVec2* pos, float screenW, float screenH, bool clamped) {
    (void)windowSize;
    if (!allowDrag || !isHeader) return;
    ImGuiIO& io = ImGui::GetIO();
    if (io.MouseDown[0] && ImGui::IsWindowHovered(ImGuiHoveredFlags_AllowWhenBlockedByPopup)) {
        pos->x += io.MouseDelta.x;
        pos->y += io.MouseDelta.y;
        if (clamped) {
            pos->x = std::clamp(pos->x, 6.0f, std::max(6.0f, screenW - 40.0f));
            pos->y = std::clamp(pos->y, 6.0f, std::max(6.0f, screenH - 40.0f));
        }
    }
}

void RenderFeatureRow(IosUIBridge::MemoryFeature feature, const char* customLabel) {
    auto* be = IosUIBridge::GetContext().backend;
    IosUIBridge::FeatureStatus st = be ? be->GetMemoryFeatureStatus(feature) : IosUIBridge::FeatureStatus{};
    const char* name = customLabel ? customLabel : (be ? be->GetMemoryFeatureName(feature) : "Feature");

    const char* badge = "Inactive";
    ImU32 badgeCol = IM_COL32(175, 180, 195, 255);
    if (st.pending) {
        badge = "Applying...";
        badgeCol = IM_COL32(255, 198, 107, 255);
    } else if (st.error) {
        badge = "Error";
        badgeCol = IM_COL32(255, 80, 90, 255);
    } else if (st.enabled) {
        badge = st.active ? "Active" : "Enabled";
        badgeCol = IM_COL32(70, 221, 225, 255);
    }

    bool val = st.enabled;
    if (ToggleSwitch(name, &val, badge, badgeCol) && be) {
        float param = (feature == IosUIBridge::MemoryFeature::SpeedHack)
            ? IosUIBridge::GetContext().layout.speedMultiplier
            : (feature == IosUIBridge::MemoryFeature::NoRecoil ? IosUIBridge::GetContext().aim.RecoilReduction() : 1.0f);
        if (feature == IosUIBridge::MemoryFeature::AutoScope) param = static_cast<float>(IosUIBridge::GetContext().aim.scopeType);
        if (feature == IosUIBridge::MemoryFeature::HighScope) param = IosUIBridge::GetContext().aim.scopeHeight;
        bool ok = be->RequestMemoryFeature(feature, val, param);
        if (!ok) {
            PushToast((std::string(name) + ": Request not accepted").c_str());
        } else {
            PushToast((std::string(name) + " requested").c_str());
        }
        SaveSettings();
    }
}

void RenderFeatureToggle(const char* label, bool* localState, IosUIBridge::MemoryFeature feature) {
    auto* be = IosUIBridge::GetContext().backend;
    IosUIBridge::FeatureStatus st = be ? be->GetMemoryFeatureStatus(feature) : IosUIBridge::FeatureStatus{};
    if (be && !st.pending) {
        *localState = st.enabled;
    }
    const char* badge = nullptr;
    ImU32 badgeCol = IM_COL32(175, 180, 195, 255);
    if (st.pending) {
        badge = "Applying...";
        badgeCol = IM_COL32(255, 198, 107, 255);
    } else if (st.error) {
        badge = "Error";
        badgeCol = IM_COL32(255, 80, 90, 255);
    } else if (st.enabled) {
        badge = st.active ? "Active" : "Enabled";
        badgeCol = IM_COL32(70, 221, 225, 255);
    }
    ImGui::BeginDisabled(st.pending);
    if (ToggleSwitch(label, localState, badge, badgeCol) && be) {
        be->RequestMemoryFeature(feature, *localState, 1.0f);
        PushToast((std::string(label) + (*localState ? " requested" : " off")).c_str());
        SaveSettings();
    }
    ImGui::EndDisabled();
}

void RenderEspTab() {
    auto& ctx = IosUIBridge::GetContext();
    auto& esp = ctx.esp;
    float availW = ImGui::GetContentRegionAvail().x;
    int cols = (availW >= 480.0f) ? 2 : 1;

    ImGui::PushStyleVar(ImGuiStyleVar_CellPadding, ImVec2(5.0f, 4.0f));
    if (ImGui::BeginTable("##visuals_grid", cols, ImGuiTableFlags_SizingStretchSame)) {
        ImGui::TableNextColumn();
        BeginCard("##esp_master", "PLAYER ESP", 0, true);
        ToggleSwitch("Master ESP", &esp.masterEsp, nullptr, IM_COL32(175, 180, 195, 255));

        ImVec2 lp = ImGui::GetCursorScreenPos();
        float lw = std::max(ImGui::GetContentRegionAvail().x - 4.0f, 1.0f);
        ImGui::GetWindowDrawList()->AddLine(lp, ImVec2(lp.x + lw, lp.y), IM_COL32(60, 68, 83, 180), 1.0f);
        ImGui::Dummy(ImVec2(lw, 1.0f));

        ToggleSwitch("Boxes", &esp.boxes, nullptr, IM_COL32(175, 180, 195, 255));
        ToggleSwitch("Skeleton", &esp.skeleton, nullptr, IM_COL32(175, 180, 195, 255));
        ToggleSwitch("Health", &esp.health, nullptr, IM_COL32(175, 180, 195, 255));
        ToggleSwitch("Name", &esp.name, nullptr, IM_COL32(175, 180, 195, 255));
        ToggleSwitch("Distance", &esp.distance, nullptr, IM_COL32(175, 180, 195, 255));
        ToggleSwitch("Edge Arrows", &esp.edgeArrows, nullptr, IM_COL32(175, 180, 195, 255));
        ToggleSwitch("Snaplines", &esp.snaplines, nullptr, IM_COL32(175, 180, 195, 255));
        static const char* kOrigins[] = {"Line: Top", "Line: Crosshair", "Line: Bottom"};
        esp.snaplineOrigin = std::clamp(esp.snaplineOrigin, 0, 2);
        LabeledCombo("Snapline Origin", "##line_origin", &esp.snaplineOrigin, kOrigins, 3);
        ToggleSwitch("Hide Bots", &esp.hideBots, nullptr, IM_COL32(175, 180, 195, 255));
        esp.teamId = false;
        esp.playerId = false;
        ToggleSwitch("Player Count Hub", &esp.playerCount, nullptr, IM_COL32(175, 180, 195, 255));
        EndCard();

        ImGui::TableNextColumn();
        BeginCard("##esp_detail", "DISPLAY", 2, true);
        LabeledSlider("##esp_range", "ESP Range", &esp.espRangeMeters, 50.0f, 3000.0f, "%.0fm");
        esp.boxStyle = 0;

        ImVec2 lp2 = ImGui::GetCursorScreenPos();
        float lw2 = std::max(ImGui::GetContentRegionAvail().x - 4.0f, 1.0f);
        ImGui::GetWindowDrawList()->AddLine(lp2, ImVec2(lp2.x + lw2, lp2.y), IM_COL32(60, 68, 83, 180), 1.0f);
        ImGui::Dummy(ImVec2(lw2, 1.0f));

        if (ToggleSwitch("iPad View", &esp.ipadView, nullptr, IM_COL32(175, 180, 195, 255)) && ctx.backend) {
            ctx.backend->SetIpadView(esp.ipadView, esp.cameraFovDeg);
        }
        if (esp.ipadView) {
            if (LabeledSlider("##ipad_fov", "Camera FOV", &esp.cameraFovDeg, 80.0f, 130.0f, "%.0f deg") && ctx.backend) {
                ctx.backend->SetIpadView(true, esp.cameraFovDeg);
            }
        }
        if (ToggleSwitch("X-Ray Body", &esp.xray, nullptr, IM_COL32(175, 180, 195, 255))) {
            SaveSettings();
        }
        if (esp.xray) {
            static const char* kXrayParts[] = {"Part: Full Body", "Part: Head", "Part: Body", "Part: Legs"};
            esp.xrayPart = std::clamp(esp.xrayPart, 0, 3);
            if (LabeledCombo("X-Ray Part", "##xray_part", &esp.xrayPart, kXrayParts, 4)) {
                SaveSettings();
            }
            if (ToggleSwitch("X-Ray RGB", &esp.xrayRgb, nullptr, IM_COL32(175, 180, 195, 255))) {
                SaveSettings();
            }
            if (!esp.xrayRgb) {
                if (ImGui::ColorEdit4("X-Ray Color", esp.xrayColor, ImGuiColorEditFlags_NoInputs | ImGuiColorEditFlags_AlphaBar)) {
                    SaveSettings();
                }
            }
        }
        EndCard();
        ImGui::EndTable();
    }
    ImGui::PopStyleVar(1);
}

void RenderAimTab() {
    auto& aim = IosUIBridge::GetContext().aim;
    float availW = ImGui::GetContentRegionAvail().x;
    int cols = (availW >= 480.0f) ? 2 : 1;

    ImGui::PushStyleVar(ImGuiStyleVar_CellPadding, ImVec2(5.0f, 4.0f));
    if (ImGui::BeginTable("##aim_grid", cols, ImGuiTableFlags_SizingStretchSame)) {
        ImGui::TableNextColumn();
        BeginCard("##aim_master", "AIM ASSIST", 3, false);
        ToggleSwitch("Master Aim", &aim.masterAim, nullptr, IM_COL32(175, 180, 195, 255));
        static const char* kTriggers[] = {"Trigger: Always", "Trigger: Scoped", "Trigger: Hip Firing", "Trigger: Scoped or Firing"};
        LabeledCombo("Trigger Mode", "##aim_trigger", &aim.triggerMode, kTriggers, 4);
        EndCard();

        BeginCard("##aim_silent", "SILENT AIM", 3, false);
        ToggleSwitch("Silent Aim", &aim.silentAim, nullptr, IM_COL32(175, 180, 195, 255));
        ToggleSwitch("360 Silent Aim", &aim.silent360, nullptr, IM_COL32(175, 180, 195, 255));
        if (ToggleSwitch("Aim Silent 360 Target", &aim.silentTargetOnly, nullptr, IM_COL32(175, 180, 195, 255)) && aim.silentTargetOnly) {
            aim.masterAim = true;
            SaveSettings();
        }
        if (aim.silentTargetOnly) {
            auto* backend = IosUIBridge::GetContext().backend;
            auto players = backend ? backend->GetLockablePlayers() : std::vector<IosUIBridge::PlayerTargetEntry>{};
            std::sort(players.begin(), players.end(), [](const auto& a, const auto& b) { return a.id < b.id; });
            ImGui::TextUnformatted("Silent 360: selected player only");
            ImGui::SetNextItemWidth(-1.0f);
            const char* preview = aim.silentTargetId ? aim.silentTargetLabel.c_str() : "Select a player";
            static PickerFingerScroll pickerScroll;
            ImGui::PushStyleVar(ImGuiStyleVar_ScrollbarSize, 16.0f);
            if (ImGui::BeginCombo("##silent_target_player", preview, ImGuiComboFlags_HeightLarge)) {
                const bool suppressTap = pickerScroll.Update();
                const float rowHeight = std::max(38.0f, ImGui::GetTextLineHeightWithSpacing());
                if (ImGui::Selectable("None", aim.silentTargetId == 0, ImGuiSelectableFlags_DontClosePopups, ImVec2(0, rowHeight)) && !suppressTap) {
                    aim.silentTargetId = 0;
                    aim.silentTargetSession = 0;
                    aim.silentTargetLabel.clear();
                    ImGui::CloseCurrentPopup();
                }
                for (const auto& player : players) {
                    const std::string label = player.label + " [" + std::to_string(player.id) + "]";
                    if (ImGui::Selectable(label.c_str(), aim.silentTargetId == player.id,
                                          ImGuiSelectableFlags_DontClosePopups, ImVec2(0, rowHeight)) && !suppressTap) {
                        aim.silentTargetId = player.id;
                        aim.silentTargetSession = backend->GetBattleSession();
                        aim.silentTargetLabel = label;
                        ImGui::CloseCurrentPopup();
                    }
                }
                ImGui::EndCombo();
            } else {
                pickerScroll.Reset();
            }
            ImGui::PopStyleVar();
            const bool present = std::any_of(players.begin(), players.end(), [&](const auto& p) { return p.id == aim.silentTargetId; });
            ImGui::TextWrapped("%s", players.empty() ? "Waiting for players in match" :
                (aim.silentTargetId && !present ? "Selected player unavailable; normal Aim Assist" :
                 "Normal Aim Assist until the selected player qualifies"));
        }
        LabeledSlider("##silent_dist", "Silent Aim Distance", &aim.silentDistMeters, 10.0f, 1000.0f, "%.0fm");
        EndCard();

        BeginCard("##aim_weapon", "WEAPON CONTROL", 7, false);
        ToggleSwitch("Rapid Fire", &aim.rapidFire, nullptr, IM_COL32(175, 180, 195, 255));
        LabeledSlider("##rapid_fire_speed", "Rapid Fire Speed", &aim.rapidFireMultiplier, 1.0f, 20.0f, "%.1fx");
        ToggleSwitch("No Reload", &aim.noReload, nullptr, IM_COL32(175, 180, 195, 255));
        ToggleSwitch("Freeze Magazine", &aim.freezeMagazine, nullptr, IM_COL32(175, 180, 195, 255));
        RenderFeatureRow(IosUIBridge::MemoryFeature::NoRecoil, "No Recoil");
        static const char* kRecoilLevels[] = {"Low", "Normal", "Strong"};
        if (LabeledCombo("No Recoil Strength", "##recoil_strength", &aim.recoilLevel, kRecoilLevels, 3)) {
            if (auto* backend = IosUIBridge::GetContext().backend) {
                if (backend->GetMemoryFeatureStatus(IosUIBridge::MemoryFeature::NoRecoil).enabled)
                    backend->RequestMemoryFeature(IosUIBridge::MemoryFeature::NoRecoil, true, aim.RecoilReduction());
            }
        }
        if (auto* backend = IosUIBridge::GetContext().backend) {
            const auto state = backend->GetMemoryFeatureStatus(IosUIBridge::MemoryFeature::NoRecoil);
            if (!state.detail.empty()) ImGui::TextWrapped("%s", state.detail.c_str());
        }
        EndCard();

        BeginCard("##scope_controls", "SCOPE CONTROL", 4, false);
        RenderFeatureRow(IosUIBridge::MemoryFeature::AutoScope, "Auto Scope");
        static const char* kScopeTypes[] = {"Red Dot", "2x", "4x", "8x"};
        if (LabeledCombo("Scope Type", "##scope_type", &aim.scopeType, kScopeTypes, 4)) {
            if (auto* backend = IosUIBridge::GetContext().backend) {
                if (backend->GetMemoryFeatureStatus(IosUIBridge::MemoryFeature::AutoScope).enabled)
                    backend->RequestMemoryFeature(IosUIBridge::MemoryFeature::AutoScope, true, static_cast<float>(aim.scopeType));
            }
        }
        RenderFeatureRow(IosUIBridge::MemoryFeature::HighScope, "High Scope");
        if (LabeledSlider("##scope_height", "Scope Height", &aim.scopeHeight, 19.4f, 95.0f, "%.1f")) {
            if (auto* backend = IosUIBridge::GetContext().backend) {
                if (backend->GetMemoryFeatureStatus(IosUIBridge::MemoryFeature::HighScope).enabled)
                    backend->RequestMemoryFeature(IosUIBridge::MemoryFeature::HighScope, true, aim.scopeHeight);
            }
        }
        EndCard();

        ImGui::TableNextColumn();
        BeginCard("##aim_config", "AIM CONFIG", 2, false);
        LabeledSlider("##fov_radius", "FOV", &aim.fovRadiusPx, 30.0f, 450.0f, "%.0f px");
        LabeledSlider("##aim_dist", "Aim Range", &aim.aimRangeMeters, 10.0f, 1000.0f, "%.0fm");
        aim.aimPower = std::clamp(aim.aimPower, 10.0f, 100.0f);
        LabeledSlider("##aim_power", "Aim Assist", &aim.aimPower, 10.0f, 100.0f, "%.0f%%");
        EndCard();

        BeginCard("##aim_targeting", "TARGETING", 3, false);
        ToggleSwitch("Visible Check", &aim.visibleCheck, nullptr, IM_COL32(175, 180, 195, 255));
        ToggleSwitch("Ignore Knocked", &aim.ignoreKnocked, nullptr, IM_COL32(175, 180, 195, 255));
        ToggleSwitch("Target Bots", &aim.targetBots, nullptr, IM_COL32(175, 180, 195, 255));
        ToggleSwitch("FOV Circle", &aim.showFovCircle, nullptr, IM_COL32(175, 180, 195, 255));
        ToggleSwitch("Aim Line", &aim.showAimLine, nullptr, IM_COL32(175, 180, 195, 255));
        if (aim.showAimLine) {
            static const char* kAimLineModes[] = {"Always", "Firing Only", "Firing or Scoped"};
            LabeledCombo("Aim Line Mode", "##aim_line_mode", &aim.aimLineMode, kAimLineModes, 3);
        }
        static const char* kBones[] = {"Bone: Head", "Bone: Chest", "Bone: Pelvis", "Dynamic Crosshair"};
        LabeledCombo("Target Bone", "##aim_bone", &aim.targetBone, kBones, 4);
        EndCard();
        ImGui::EndTable();
    }
    ImGui::PopStyleVar(1);
}

void RenderVisualGunTab() {
    auto& ctx = IosUIBridge::GetContext();
    auto& visual = ctx.visualGun;
    BeginCard("##visual_gun_master", "VISUAL GUN", 5, true);
    ToggleSwitch("Ground Item ESP", &visual.enabled, nullptr, IM_COL32(175, 180, 195, 255));
    LabeledSlider("##loot_range", "Display Distance", &visual.rangeMeters, 10.0f, 1000.0f, "%.0fm");
    EndCard();

    static int category = 0;
    static const char* names[] = {"Guns", "Ammo", "Components"};
    static PickerFingerScroll scrolling[3];
    const float buttonWidth = std::max(1.0f, (ImGui::GetContentRegionAvail().x - 8.0f) / 3.0f);
    static const ImVec4 kTabActiveColors[3] = {
        ImVec4(0.86f, 0.48f, 0.14f, 0.95f), // Guns: amber
        ImVec4(0.14f, 0.68f, 0.44f, 0.95f), // Ammo: emerald
        ImVec4(0.54f, 0.34f, 0.86f, 0.95f), // Components: violet
    };
    static const ImVec4 kTabIdleColors[3] = {
        ImVec4(0.24f, 0.16f, 0.10f, 0.85f),
        ImVec4(0.10f, 0.22f, 0.17f, 0.85f),
        ImVec4(0.18f, 0.13f, 0.26f, 0.85f),
    };
    ImGui::PushStyleVar(ImGuiStyleVar_FrameRounding, 8.0f);
    for (int i = 0; i < 3; ++i) {
        if (i) ImGui::SameLine(0, 6);
        ImGui::PushStyleColor(ImGuiCol_Button, i == category ? kTabActiveColors[i] : kTabIdleColors[i]);
        ImGui::PushStyleColor(ImGuiCol_ButtonHovered, kTabActiveColors[i]);
        if (ImGui::Button(names[i], ImVec2(buttonWidth, 34))) category = i;
        ImGui::PopStyleColor(2);
    }
    ImGui::PopStyleVar();
    ImGui::Spacing();
    ImGui::PushID(category);
    BeginCard("##loot_selection", "ITEM FILTER", 5, false);
    ToggleSwitch((std::string("Show ") + names[category]).c_str(), &visual.categories[category], nullptr, IM_COL32(175, 180, 195, 255));
    auto& selected = visual.selected[category];
    static const std::vector<IosUIBridge::LootEntry> emptyCatalog;
    const auto& catalog = ctx.backend ? ctx.backend->GetLootEntries(true) : emptyCatalog;
    std::vector<IosUIBridge::LootEntry> choices;
    for (const auto& row : catalog) if (row.category == category) choices.push_back(row);
    const int pinned = category == 0 ? IosUIBridge::VisualGunSettings::HealerGunFilter : (category == 1 ? IosUIBridge::VisualGunSettings::HealerAmmoFilter : 0);
    if (pinned) {
        auto found = std::find_if(choices.begin(), choices.end(), [&](const auto& row) { return row.id == pinned; });
        if (found == choices.end()) {
            IosUIBridge::LootEntry row; row.id = pinned; row.category = category;
            row.label = category == 0 ? "Healer Gun" : "Healer Ammo"; choices.push_back(row);
        } else found->label = category == 0 ? "Healer Gun" : "Healer Ammo";
    }
    if (category == 0 && std::none_of(choices.begin(), choices.end(), [](const auto& row) {
            return row.id == IosUIBridge::VisualGunSettings::AwmGunFilter;
        })) {
        IosUIBridge::LootEntry row;
        row.id = IosUIBridge::VisualGunSettings::AwmGunFilter;
        row.label = "AWM";
        choices.push_back(std::move(row));
    }
    for (int id : selected) if (std::none_of(choices.begin(), choices.end(), [&](const auto& row) { return row.id == id; })) {
        IosUIBridge::LootEntry row; row.id = id; row.category = category;
        row.label = "Saved item #" + std::to_string(id); choices.push_back(row);
    }
    std::sort(choices.begin(), choices.end(), [pinned](const auto& a, const auto& b) {
        if ((a.id == pinned) != (b.id == pinned)) return a.id == pinned;
        return a.label < b.label;
    });
    ImGui::TextColored(ImVec4(.35f,.87f,.82f,1), "%zu selected", selected.size());
    ImGui::SameLine();
    if (ImGui::SmallButton("Clear")) { selected.clear(); SaveSettings(); }
    ImGui::TextDisabled("Swipe to browse. Tap a row to select.");
    ImGui::PushStyleVar(ImGuiStyleVar_ScrollbarSize, 18.0f);
    const float listHeight = std::clamp(ImGui::GetContentRegionAvail().y - 12.0f, 150.0f, 280.0f);
    if (ImGui::BeginChild("##loot_items", ImVec2(0, listHeight), true, ImGuiWindowFlags_AlwaysVerticalScrollbar)) {
        const bool suppressTap = scrolling[category].Update();
        for (const auto& choice : choices) {
            const auto found = std::find(selected.begin(), selected.end(), choice.id);
            const bool chosen = found != selected.end();
            ImGui::PushID(choice.id);
            const std::string label = std::string(chosen ? "[x]  " : "[ ]  ") + choice.label;
            if (ImGui::Selectable(label.c_str(), chosen, 0, ImVec2(0, 44)) && !suppressTap) {
                if (chosen) selected.erase(found);
                else if (selected.size() < 384) selected.push_back(choice.id);
                SaveSettings();
            }
            ImGui::PopID();
        }
        if (choices.empty()) ImGui::TextWrapped("No recognized ground items loaded yet.");
    }
    ImGui::EndChild();
    ImGui::PopStyleVar();
    ImGui::TextDisabled("Only selected items are displayed.");
    EndCard();
    ImGui::PopID();
}

void RenderMemoryTab() {
    auto& ctx = IosUIBridge::GetContext();
    auto* be = ctx.backend;
    float availW = ImGui::GetContentRegionAvail().x;
    int cols = (availW >= 480.0f) ? 2 : 1;

    ImGui::PushStyleVar(ImGuiStyleVar_CellPadding, ImVec2(5.0f, 4.0f));
    if (ImGui::BeginTable("##memory_grid", cols, ImGuiTableFlags_SizingStretchSame)) {
        ImGui::TableNextColumn();
        BeginCard("##movement", "MOVEMENT", 0, false);
        {
            bool fly = be && be->GetFlyEnabled();
            if (ToggleSwitch("Fly", &fly, nullptr, IM_COL32(175, 180, 195, 255)) && be) {
                be->SetFlyEnabled(fly);
            }
            LabeledSlider("##fly_speed", "Fly Vertical Speed", &ctx.layout.flySpeed, 1.0f, 10.0f, "%.1f");
            ImGui::TextWrapped("Hold the arrows to move up or down. Drag the center grip to move the controls. Release to hover; disable Fly here to restore movement.");
            if (fly && be) ImGui::TextWrapped("Fly: %s", be->GetFlyStatus().c_str());
        }
        RenderFeatureRow(IosUIBridge::MemoryFeature::NoFallDamage, "No Fall");
        EndCard();

        BeginCard("##pass_through", "PASS THROUGH", 2, false);
        ToggleSwitch("Walk Through Walls", &ctx.layout.walkThroughWalls, nullptr, IM_COL32(175, 180, 195, 255));
        ToggleSwitch("Underwater Walk", &ctx.layout.underwaterWalk, nullptr, IM_COL32(175, 180, 195, 255));
        EndCard();

        BeginCard("##fast", "FAST MODE", 5, false);
        // SpeedHack: custom toggle that passes slider value as param
        {
            auto* be = ctx.backend;
            IosUIBridge::FeatureStatus spSt = be
                ? be->GetMemoryFeatureStatus(IosUIBridge::MemoryFeature::SpeedHack)
                : IosUIBridge::FeatureStatus{};
            const char* spBadge = spSt.pending ? "Applying..."
                                : spSt.error   ? "Error"
                                : spSt.enabled ? "Active"
                                               : "Inactive";
            ImU32 spBadgeCol = spSt.pending ? IM_COL32(255,198,107,255)
                             : spSt.error   ? IM_COL32(255, 80, 90,255)
                             : spSt.enabled ? IM_COL32( 70,221,225,255)
                                           : IM_COL32(175,180,195,255);
            bool spVal = spSt.enabled;
            ImGui::BeginDisabled(spSt.pending);
            if (ToggleSwitch("Fast Move", &spVal, spBadge, spBadgeCol) && be) {
                be->RequestMemoryFeature(
                    IosUIBridge::MemoryFeature::SpeedHack, spVal,
                    ctx.layout.speedMultiplier);
                PushToast(spVal ? "Fast Move requested" : "Fast Move off");
            }
            ImGui::EndDisabled();
        }
        if (LabeledSlider("##speed_slider", "Speed Multiplier", &ctx.layout.speedMultiplier, 1.1f, 50.0f, "%.1fx") && be) {
            be->SetSpeedMultiplier(ctx.layout.speedMultiplier);
        }
        RenderFeatureRow(IosUIBridge::MemoryFeature::FastParachute);
        ToggleSwitch("Enemy Scale", &ctx.layout.enemyScale, nullptr, IM_COL32(255, 165, 80, 255));
        if (ctx.layout.enemyScale) {
            LabeledSlider("##enemy_scale", "Enemy Scale", &ctx.layout.enemyScaleVal, 1.0f, 10.0f, "%.1fx");
        }
        EndCard();

        ImGui::TableNextColumn();
        BeginCard("##unlimited", "UNLIMITED", 1, false);
        constexpr bool showAmmoReportButton = false;
        if (showAmmoReportButton && ImGui::Button("Copy ammo report")) {
            const std::string report = ctx.backend ? ctx.backend->GetAmmoDiagnosticReport() : std::string();
            if (report.empty()) {
                PushToast("Enter a match and wait for ammo data");
            } else {
                NSString* text = [[NSString alloc] initWithBytes:report.data()
                                                       length:report.size()
                                                     encoding:NSUTF8StringEncoding];
                if (text) {
                    [UIPasteboard generalPasteboard].string = text;
                    PushToast("Ammo report copied");
                } else {
                    PushToast("Ammo report encoding error");
                }
            }
        }
        if (false) {
            ImGui::Spacing();
            RenderFeatureRow(IosUIBridge::MemoryFeature::UnlimitedConsumables, "Unlimited Consumables (Diagnostic Only)");
            if (ImGui::Button("Copy consumables report")) {
                const std::string report = ctx.backend ? ctx.backend->GetConsumableDiagnosticReport() : "Engine unavailable";
                NSString* text = [[NSString alloc] initWithBytes:report.data()
                                                        length:report.size()
                                                      encoding:NSUTF8StringEncoding];
                if (text) {
                    [UIPasteboard generalPasteboard].string = text;
                    PushToast("Consumables report copied");
                } else {
                    PushToast("Consumables report encoding error");
                }
            }
        }
        EndCard();

        ImGui::TableNextColumn();
        BeginCard("##healer_aim", "HEALER ASSIST", 1, false);
        static bool healerAim = false;
        RenderFeatureToggle("Healer Aim", &healerAim, IosUIBridge::MemoryFeature::HealerAim);
        EndCard();

        ImGui::EndTable();
    }
    ImGui::PopStyleVar(1);
}

void RenderDeviceSpooferControl() {
    ImGui::Text("Device ID Spoofer (Unban)");
    ImGui::Separator();
    
    bool is_active = DeviceIdSpoofer::active();
    bool is_enabled = DeviceIdSpoofer::enabled_for_next_launch();
    
    if (is_active) {
        ImGui::TextColored(ImGui::ColorConvertU32ToFloat4(ui::col::Green), "Status: Active (Unbanned)");
    } else {
        ImGui::TextColored(ImGui::ColorConvertU32ToFloat4(ui::col::Yellow), "Status: Inactive");
    }
    
    ImGui::Spacing();
    
    // Show BOTH IDs for verification
    ImGui::Text("Real Device ID (Hardware):");
    ImGui::PushStyleColor(ImGuiCol_Text, ImGui::ColorConvertU32ToFloat4(ui::col::TextDim));
    ImGui::TextWrapped("%s", DeviceIdSpoofer::detected_idfv());
    ImGui::PopStyleColor();
    
    ImGui::Spacing();
    ImGui::Text("Spoofed ID (Sent to Server):");
    if (is_active) {
#if defined(__APPLE__) && defined(__OBJC__)
        @autoreleasepool {
            UIDevice* device = [UIDevice currentDevice];
            NSUUID* uuid = [device identifierForVendor];
            NSString* spoofedStr = [uuid UUIDString];
            ImGui::PushStyleColor(ImGuiCol_Text, ImGui::ColorConvertU32ToFloat4(ui::col::Green));
            ImGui::TextWrapped("%s", [spoofedStr UTF8String]);
            ImGui::PopStyleColor();
        }
#else
        ImGui::PushStyleColor(ImGuiCol_Text, ImGui::ColorConvertU32ToFloat4(ui::col::Green));
        ImGui::TextWrapped("(iOS runtime only)");
        ImGui::PopStyleColor();
#endif
    } else {
        ImGui::TextDisabled("(Not spoofed - using real ID)");
    }
    
    ImGui::Separator();
    
    // Enable/Disable toggle
    if (ImGui::Checkbox("Enable Device Spoofer", &is_enabled)) {
        DeviceIdSpoofer::set_enabled_for_next_launch(is_enabled);
        if (is_enabled && !is_active) {
            PushToast("Spoofer enabled - restart app to apply");
        } else if (!is_enabled) {
            PushToast("Spoofer will be disabled on next restart");
        }
    }
    
    if (!is_active && is_enabled) {
        ImGui::TextColored(ImGui::ColorConvertU32ToFloat4(ui::col::Yellow), "Restart required to activate");
    }
    
    // Generate new ID button
    if (ImGui::Button("Generate New Device ID", ImVec2(-1.0f, 0.0f))) {
        DeviceIdSpoofer::rotate_for_next_launch();
        DeviceIdSpoofer::set_enabled_for_next_launch(true);
        PushToast("New device ID generated - restart to unban");
    }
    
    if (ImGui::IsItemHovered()) {
        ImGui::SetTooltip("Creates a fresh device ID to bypass device bans.\nRequires app restart.");
    }
    
    ImGui::Spacing();
    ImGui::TextDisabled("Status: %s", DeviceIdSpoofer::status_message());
    ImGui::TextWrapped("Note: This spoofs the iOS IDFV sent to game servers. The game sees your spoofed ID, not your real hardware ID.");
}

void RenderSettingsTab() {
    auto& ctx = IosUIBridge::GetContext();
    auto* be = ctx.backend;
    float availW = ImGui::GetContentRegionAvail().x;
    int cols = (availW >= 480.0f) ? 2 : 1;

    ImGui::PushStyleVar(ImGuiStyleVar_CellPadding, ImVec2(5.0f, 4.0f));
    if (ImGui::BeginTable("##settings_grid", cols, ImGuiTableFlags_SizingStretchSame)) {
        ImGui::TableNextColumn();
        BeginCard("##settings_display", "DISPLAY", 2, true);
        float bw = std::max(ImGui::GetContentRegionAvail().x - 4.0f, 1.0f);

        if (ImGui::Button("Reset menu layout", ImVec2(bw, 32.0f))) {
            ctx.layout.menuPosX = -1.0f;
            ctx.layout.menuPosY = -1.0f;
            ctx.layout.menuWidth = -1.0f;
            ctx.layout.menuHeight = -1.0f;
            ctx.layout.uiScale = 1.0f;
        }

        ToggleSwitch("StreamerMode", &ctx.layout.hideRecording, nullptr, IM_COL32(175, 180, 195, 255));
        LabeledSlider("##menu_scale", "Text size", &ctx.layout.uiScale, 0.70f, 1.20f, "%.2fx");
        float maxMenuW = std::max(420.0f, ImGui::GetIO().DisplaySize.x - 16.0f);
        if (ctx.layout.menuWidth <= 0.0f) ctx.layout.menuWidth = std::min(828.0f, maxMenuW);
        LabeledSlider("##menu_width", "Menu width", &ctx.layout.menuWidth, 340.0f, maxMenuW, "%.0f px");
        float maxMenuH = std::max(280.0f, ImGui::GetIO().DisplaySize.y - 16.0f);
        if (ctx.layout.menuHeight <= 0.0f) ctx.layout.menuHeight = std::min(374.0f, maxMenuH);
        LabeledSlider("##menu_height", "Menu height", &ctx.layout.menuHeight, 240.0f, maxMenuH, "%.0f px");

        ImVec2 lp2 = ImGui::GetCursorScreenPos();
        ImGui::GetWindowDrawList()->AddLine(lp2, ImVec2(lp2.x + bw, lp2.y), IM_COL32(60, 68, 83, 180), 1.0f);
        ImGui::Dummy(ImVec2(bw, 1.0f));

        if (false) {
            ToggleSwitch("Feature Icons", &ctx.layout.showFeatureIcons, nullptr, IM_COL32(175, 180, 195, 255));
        }

        if (ImGui::Button("Reset floating positions", ImVec2(std::max(ImGui::GetContentRegionAvail().x - 4.0f, 1.0f), 30.0f))) {
            ctx.layout.islandPosX = -1.0f;
            ctx.layout.islandPosY = -1.0f;
            ctx.layout.flyDockX = -1.0f;
            ctx.layout.flyDockY = -1.0f;
            for (int i = 0; i < 4; ++i) {
                ctx.layout.featurePos[i][0] = -1.0f;
                ctx.layout.featurePos[i][1] = -1.0f;
            }
        }
        EndCard();

        ImGui::TableNextColumn();
        BeginCard("##settings_actions", "ACTIONS", 1, true);
        RenderDeviceSpooferControl();
        ImGui::Separator();
        ImGui::TextColored(ImGui::ColorConvertU32ToFloat4(ui::col::Green), "Status: Standalone Overlay Active");
        ImGui::TextColored(ImGui::ColorConvertU32ToFloat4(ui::col::TextDim), "Key Expires: %s", KeyAuth::GetRemainingTimeText());
        ImGui::Spacing();
        float bw2 = std::max(ImGui::GetContentRegionAvail().x - 4.0f, 1.0f);
        if (ImGui::Button("Save Settings Now", ImVec2(bw2, 32.0f))) {
            SaveSettings();
            PushToast("Settings saved successfully");
        }
        ImGui::Spacing();
        if (ImGui::Button("Reset Settings", ImVec2(bw2, 30.0f))) {
            ctx.esp = IosUIBridge::EspSettings{};
            ctx.aim = IosUIBridge::AimSettings{};
            if (be) be->ResetAllSettings();
            PushToast("Settings reset");
        }
        EndCard();

        ImGui::EndTable();
    }
    ImGui::PopStyleVar(1);
}

void RenderMainMenu() {
    auto& ctx = IosUIBridge::GetContext();
    auto& layout = ctx.layout;


    ImGuiStyle savedStyle = ImGui::GetStyle();
    ApplyTheme();

    ImGuiIO& io = ImGui::GetIO();
    float screenW = io.DisplaySize.x;
    float screenH = io.DisplaySize.y;
    float scale = std::clamp(layout.uiScale, 0.70f, 1.20f);

    float minW = std::min(340.0f, std::max(260.0f, screenW - 12.0f));
    float targetW = std::clamp(828.0f, minW, std::max(minW, screenW - 16.0f));
    float targetH = std::clamp(374.0f, 220.0f, std::max(220.0f, screenH - 16.0f));

    if (layout.menuWidth <= 0.0f) layout.menuWidth = targetW;
    if (layout.menuHeight <= 0.0f) layout.menuHeight = targetH;
    layout.menuWidth = std::clamp(layout.menuWidth, minW, std::max(minW, screenW - 12.0f));
    layout.menuHeight = std::clamp(layout.menuHeight, 180.0f, std::max(180.0f, screenH - 12.0f));

    if (layout.menuPosX < 0.0f || layout.menuPosY < 0.0f) {
        layout.menuPosX = (screenW - layout.menuWidth) * 0.5f;
        layout.menuPosY = (screenH - layout.menuHeight) * 0.5f;
    }
    layout.menuPosX = std::clamp(layout.menuPosX, 6.0f, std::max(6.0f, screenW - layout.menuWidth - 6.0f));
    layout.menuPosY = std::clamp(layout.menuPosY, 6.0f, std::max(6.0f, screenH - layout.menuHeight - 6.0f));

    ImGui::SetNextWindowPos(ImVec2(layout.menuPosX, layout.menuPosY), ImGuiCond_Always);
    ImGui::SetNextWindowSize(ImVec2(layout.menuWidth, layout.menuHeight), ImGuiCond_Always);

    ImGuiWindowFlags winFlags = ImGuiWindowFlags_NoTitleBar | ImGuiWindowFlags_NoResize |
                                ImGuiWindowFlags_NoCollapse | ImGuiWindowFlags_NoSavedSettings |
                                ImGuiWindowFlags_NoScrollbar | ImGuiWindowFlags_NoScrollWithMouse |
                                ImGuiWindowFlags_NoBringToFrontOnFocus | ImGuiWindowFlags_NoNavFocus;

    // Keep the menu in the Metal pass. A UIKit blur behind a transparent MTKView
    // can force expensive live compositing as soon as the gesture opens it.
    layout.menuBackdropActive = false;
    ImGui::PushStyleColor(ImGuiCol_WindowBg, ImGui::ColorConvertU32ToFloat4(ui::col::Window));
    if (ImGui::Begin("##0xposeidonMainWindow", nullptr, winFlags)) {
        ImGui::SetWindowFontScale(scale);
        ImVec2 wp = ImGui::GetWindowPos();
        ImVec2 ws = ImGui::GetWindowSize();
        layout.menuPosX = wp.x;
        layout.menuPosY = wp.y;
        layout.menuWidth = ws.x;
        layout.menuHeight = ws.y;
        layout.menuBackdropX = wp.x;
        layout.menuBackdropY = wp.y;
        layout.menuBackdropW = ws.x;
        layout.menuBackdropH = ws.y;

        ImDrawList* dl = ImGui::GetWindowDrawList();
        dl->AddRect(wp, ImVec2(wp.x + ws.x, wp.y + ws.y), ui::col::PanelBorder, 16.0f, 0, 1.0f);

        // Terminal-style title bar from ImGuiIosShell; feature content remains backend-backed below.
        ImVec2 headerPos = ImGui::GetCursorScreenPos();
        float availW = ImGui::GetContentRegionAvail().x;
        ImGui::Dummy(ImVec2(availW, 38.0f));

        dl->AddCircleFilled(ImVec2(headerPos.x + 12.0f, headerPos.y + 19.0f), 5.5f, ui::col::DotRed, 16);
        dl->AddCircleFilled(ImVec2(headerPos.x + 30.0f, headerPos.y + 19.0f), 5.5f, ui::col::DotYellow, 16);
        dl->AddCircleFilled(ImVec2(headerPos.x + 48.0f, headerPos.y + 19.0f), 5.5f, ui::col::DotGreen, 16);
        dl->AddText(ImGui::GetFont(), 12.0f, ImVec2(headerPos.x + 68.0f, headerPos.y + 12.0f),
                    ui::col::Text, "RosHairiki Dev@0xposeidon");
        float prefixW = ImGui::CalcTextSize("RosHairiki Dev@0xposeidon").x;
        if ((static_cast<int>(ImGui::GetTime() * 2.0) % 2) == 0) {
            float cx = headerPos.x + 68.0f + prefixW + 3.0f;
            dl->AddRectFilled(ImVec2(cx, headerPos.y + 12.0f), ImVec2(cx + 6.0f, headerPos.y + 24.0f), ui::col::Text);
        }
        dl->AddLine(ImVec2(wp.x, headerPos.y + 38.0f), ImVec2(wp.x + ws.x, headerPos.y + 38.0f), ui::col::Divider, 1.0f);

        // Top-right close circle button
        ImGui::SetCursorScreenPos(ImVec2(headerPos.x + availW - 36.0f, headerPos.y));
        if (ImGui::InvisibleButton("##CloseBtn", ImVec2(36.0f, 36.0f))) {
            layout.menuOpen = false;
        }
        bool closeHov = ImGui::IsItemHovered();
        ImVec2 closeCenter(headerPos.x + availW - 18.0f, headerPos.y + 18.0f);
        dl->AddCircleFilled(closeCenter, 14.0f, closeHov ? IM_COL32(220, 230, 245, 48) : IM_COL32(220, 230, 245, 22), 24);
        dl->AddLine(ImVec2(closeCenter.x - 4.5f, closeCenter.y - 4.5f), ImVec2(closeCenter.x + 4.5f, closeCenter.y + 4.5f), IM_COL32(188, 196, 210, 255), 1.4f);
        dl->AddLine(ImVec2(closeCenter.x + 4.5f, closeCenter.y - 4.5f), ImVec2(closeCenter.x - 4.5f, closeCenter.y + 4.5f), IM_COL32(188, 196, 210, 255), 1.4f);

        // Drag header region
        ImVec2 mPos = io.MousePos;
        bool inHeader = (mPos.x >= wp.x + 4.0f && mPos.x <= wp.x + ws.x - 44.0f &&
                         mPos.y >= wp.y + 4.0f && mPos.y <= wp.y + 46.0f);
        ImVec2 winPosTmp = wp;
        HandleWindowDrag(ws, inHeader, true, &winPosTmp, screenW, screenH, true);
        layout.menuPosX = winPosTmp.x;
        layout.menuPosY = winPosTmp.y;

        const float footerH = 26.0f;
        if (!KeyAuth::IsAuthorized()) {
            ImGui::SetCursorScreenPos(ImVec2(headerPos.x + 16.0f, headerPos.y + 56.0f));
            ImGui::BeginGroup();
            ImGui::PushItemWidth(std::max(availW - 32.0f, 120.0f));
            static char sKeyBuf[128] = "";
            ui::SectionLabel("0XPOSEIDON LICENSE");
            ui::TextField("##key_input", "License Key", sKeyBuf, sizeof(sKeyBuf), "Enter key...", false);
            ui::Gap(8.0f);
            float fullW = std::max(availW - 32.0f, 120.0f);
            float pasteW = 96.0f;
            float actW = std::max(fullW - pasteW - 8.0f, 80.0f);
            if (ui::Button("##paste_key", "Paste", ui::ButtonStyle::Secondary, ui::Icon::Plus, pasteW)) {
#ifdef __OBJC__
                NSString* clip = [UIPasteboard generalPasteboard].string;
                if (clip && clip.length > 0) {
                    NSString* trimmed = [clip stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]];
                    std::snprintf(sKeyBuf, sizeof(sKeyBuf), "%s", [trimmed UTF8String]);
                }
#endif
            }
            ImGui::SameLine(0.0f, 8.0f);
            if (!KeyAuth::IsBusy()) {
                if (ui::Button("##activate_btn", "Activate Key", ui::ButtonStyle::Primary, ui::Icon::Shield, actW)) {
                    KeyAuth::Activate(sKeyBuf);
                }
            } else {
                ui::Button("##activate_busy", "Verifying...", ui::ButtonStyle::Secondary, ui::Icon::Pulse, actW);
            }
            ui::Gap(10.0f);
            ImGui::TextColored(ImGui::ColorConvertU32ToFloat4(ui::col::TextDim), "Status: %s", KeyAuth::GetStatusMessage());
            ImGui::TextColored(ImGui::ColorConvertU32ToFloat4(ui::col::TextFaint), "HWID: %s", KeyAuth::GetDeviceId());
            ImGui::Separator();
            RenderDeviceSpooferControl();
            ImGui::PopItemWidth();
            ImGui::EndGroup();
        } else {
        // ImGuiIosShell navigation rail. Each entry still dispatches to the
        // production feature page, so the redesign does not drop behavior.
        const bool compactRail = availW < 380.0f;
        const float railW = compactRail ? 52.0f : 136.0f;
        const float bodyTop = headerPos.y + 44.0f;
        const float bodyH = std::max(ImGui::GetContentRegionAvail().y - footerH - 8.0f, 80.0f);
        dl->AddLine(ImVec2(headerPos.x + railW + 4.0f, bodyTop), ImVec2(headerPos.x + railW + 4.0f, bodyTop + bodyH), ui::col::Divider, 1.0f);

        layout.activeTab = std::clamp(layout.activeTab, 0, 4);
        static const char* kRailLabels[5] = {"ESP", "Aimbot", "Memory", "Loot", "Settings"};
        static const char* kRailIds[5] = {"nav_esp", "nav_aim", "nav_mem", "nav_loot", "nav_cfg"};
        static const ui::Icon kRailIcons[5] = {ui::Icon::Monitor, ui::Icon::Shield, ui::Icon::Chip, ui::Icon::Plus, ui::Icon::Gear};
        ImGui::PushItemWidth(railW - 8.0f);
        for (int i = 0; i < 5; ++i) {
            ImGui::SetCursorScreenPos(ImVec2(headerPos.x + 2.0f, bodyTop + 6.0f + i * 40.0f));
            if (ui::NavItem(kRailIds[i], kRailLabels[i], kRailIcons[i], layout.activeTab == i, compactRail)) {
                layout.activeTab = i;
            }
        }
        ImGui::PopItemWidth();

        ImGui::SetCursorScreenPos(ImVec2(headerPos.x + railW + 14.0f, bodyTop));
        ImVec2 contentSize(std::max(availW - railW - 18.0f, 80.0f), bodyH);
        static float sTabScrollY = 0.0f;
        static bool sTabScrolling = false;
        ImGui::PushID(layout.activeTab);
        if (ImGui::BeginChild("##ShellFeatureContent", contentSize, false, ImGuiWindowFlags_AlwaysVerticalScrollbar)) {
            HandleFingerScroll(&sTabScrollY, &sTabScrolling,
                !ImGui::IsPopupOpen(nullptr, ImGuiPopupFlags_AnyPopupId | ImGuiPopupFlags_AnyPopupLevel));
            switch (layout.activeTab) {
                case 0: RenderEspTab(); break;
                case 1: RenderAimTab(); break;
                case 2: RenderMemoryTab(); break;
                case 3: RenderVisualGunTab(); break;
                case 4: RenderSettingsTab(); break;
            }
        }
        ImGui::EndChild();
        ImGui::PopID();
        }

        // Bottom footer + 3-line resize grip
        const float fy = wp.y + ws.y - footerH;
        const float fcy = fy + footerH * 0.5f;
        dl->AddLine(ImVec2(wp.x, fy), ImVec2(wp.x + ws.x, fy), ui::col::Divider, 1.0f);
        dl->AddCircleFilled(ImVec2(wp.x + 16.0f, fcy), 3.5f, ui::col::Green, 12);
        dl->AddText(ImGui::GetFont(), 10.5f, ImVec2(wp.x + 26.0f, fcy - 5.5f), ui::col::TextDim, "READY");
        char fpsBuf[32];
        std::snprintf(fpsBuf, sizeof(fpsBuf), "%.1f FPS", io.Framerate);
        float fpsW = ImGui::CalcTextSize(fpsBuf).x;
        dl->AddText(ImGui::GetFont(), 10.5f, ImVec2(wp.x + ws.x - 24.0f - fpsW, fcy - 5.5f), ui::col::TextFaint, fpsBuf);
        ImVec2 br(wp.x + ws.x - 6.0f, wp.y + ws.y - 6.0f);
        ImU32 gripCol = ui::col::TextFaint;
        dl->AddLine(ImVec2(br.x - 4.0f, br.y), ImVec2(br.x, br.y - 4.0f), gripCol, 1.5f);
        dl->AddLine(ImVec2(br.x - 8.0f, br.y), ImVec2(br.x, br.y - 8.0f), gripCol, 1.5f);
        dl->AddLine(ImVec2(br.x - 12.0f, br.y), ImVec2(br.x, br.y - 12.0f), gripCol, 1.5f);
    }
    ImGui::End();
    ImGui::PopStyleColor();

    ImGui::GetStyle() = savedStyle;
}

void RenderDynamicIsland(ImDrawList* draw, ImVec2 displaySize, int players, int bots) {
    if (!draw || !KeyAuth::IsAuthorized()) return;
    auto& ctx = IosUIBridge::GetContext();
    auto& layout = ctx.layout;

    double now = ImGui::GetTime();
    bool hasToast = !ctx.toastText.empty() && ((now - ctx.toastStartTime) < 1.15);

    char pBuf[16], bBuf[16];
    std::snprintf(pBuf, sizeof(pBuf), "%d", players);
    std::snprintf(bBuf, sizeof(bBuf), "%d", bots);

    ImFont* font = ImGui::GetFont();
    ImVec2 pSz = font->CalcTextSizeA(13.5f, FLT_MAX, 0.0f, pBuf);
    ImVec2 bSz = font->CalcTextSizeA(13.5f, FLT_MAX, 0.0f, bBuf);
    ImVec2 toastSz = hasToast ? font->CalcTextSizeA(11.0f, FLT_MAX, 0.0f, ctx.toastText.c_str()) : ImVec2(0, 0);

    float pillW = hasToast ? std::max(146.0f, toastSz.x + 28.0f) : std::max(114.0f, 52.0f + pSz.x + bSz.x);
    float pillH = 30.0f;
    ImVec2 origin = GetIslandPos(pillW, pillH, displaySize.x, displaySize.y);
    ImVec2 endPt(origin.x + pillW, origin.y + pillH);

    layout.hubBackdropActive = true;
    layout.hubBackdropX = origin.x;
    layout.hubBackdropY = origin.y;
    layout.hubBackdropW = pillW;
    layout.hubBackdropH = pillH;

    draw->AddRectFilled(ImVec2(origin.x, origin.y + 2.0f), ImVec2(endPt.x, endPt.y + 2.0f), 0x66000000, 8.0f);
    draw->AddRectFilled(origin, endPt, ui::col::Window, 8.0f);
    draw->AddRect(origin, endPt, ui::col::PanelBorder, 8.0f, 0, 1.0f);

    if (hasToast) {
        draw->PushClipRect(ImVec2(origin.x + 8.0f, origin.y), ImVec2(endPt.x - 8.0f, endPt.y), true);
        draw->AddText(font, 11.0f,
                      ImVec2(origin.x + (pillW - toastSz.x) * 0.5f, origin.y + (pillH - toastSz.y) * 0.5f),
                      IM_COL32(245, 245, 250, 255),
                      ctx.toastText.c_str());
        draw->PopClipRect();
    } else {
        float midX = origin.x + pillW * 0.5f;
        float midY = origin.y + pillH * 0.5f;
        draw->AddLine(ImVec2(midX, midY - 6.0f), ImVec2(midX, midY + 6.0f), ui::col::Divider, 1.0f);

        ui::DrawIcon(draw, ui::Icon::Bars, ImVec2(origin.x + 18.0f, midY), 14.0f, ui::col::Text);
        draw->AddText(font, 13.5f, ImVec2(origin.x + 29.0f, midY - pSz.y * 0.5f), ui::col::Text, pBuf);

        ui::DrawIcon(draw, ui::Icon::Pulse, ImVec2(midX + 14.0f, midY), 14.0f, ui::col::Green);
        draw->AddText(font, 13.5f, ImVec2(midX + 25.0f, midY - bSz.y * 0.5f), ui::col::TextDim, bBuf);
    }
}

void RenderEdgeArrow(ImDrawList* draw, ImVec2 displaySize, float angleRad, bool isBot, float distMeters) {
    if (!draw || displaySize.x < 32.0f || displaySize.y < 32.0f || !std::isfinite(angleRad)) return;
    float cx = displaySize.x * 0.5f;
    float cy = displaySize.y * 0.5f;
    // Camera yaw is zero ahead; screen coordinates point up with negative Y.
    float cs = std::sin(angleRad);
    float sn = -std::cos(angleRad);

    char dBuf[24];
    std::snprintf(dBuf, sizeof(dBuf), "%.0fm", distMeters);
    ImFont* font = ImGui::GetFont();
    ImVec2 txtSz = font->CalcTextSizeA(9.5f, FLT_MAX, 0.0f, dBuf);

    float pillW = txtSz.x + 10.0f;
    float pillH = 16.0f;
    const float baseOffset = std::abs(cs) * pillW * 0.5f + std::abs(sn) * pillH * 0.5f + 3.0f;
    const float tipOffset = baseOffset + 9.0f;
    const float wing = 4.5f;
    const float halfW = std::max(pillW * 0.5f,
        std::max(std::abs(cs) * tipOffset, std::abs(cs) * baseOffset + std::abs(sn) * wing)) + 1.0f;
    const float halfH = std::max(pillH * 0.5f,
        std::max(std::abs(sn) * tipOffset, std::abs(sn) * baseOffset + std::abs(cs) * wing)) + 1.0f;

    float minX = halfW + 6.0f;
    float maxX = displaySize.x - halfW - 6.0f;
    float minY = halfH + 6.0f;
    float maxY = displaySize.y - halfH - 6.0f;
    if (maxX <= minX || maxY <= minY) return;

    // Ray-box intersection to clamp badge directly against screen borders
    float t = 10000.0f;
    if (std::abs(cs) > 1e-4f) {
        float tx = (cs > 0.0f) ? (maxX - cx) / cs : (minX - cx) / cs;
        if (tx > 0.0f) t = std::min(t, tx);
    }
    if (std::abs(sn) > 1e-4f) {
        float ty = (sn > 0.0f) ? (maxY - cy) / sn : (minY - cy) / sn;
        if (ty > 0.0f) t = std::min(t, ty);
    }

    ImVec2 center(cx + cs * t, cy + sn * t);
    center.x = std::clamp(center.x, minX, maxX);
    center.y = std::clamp(center.y, minY, maxY);

    const ImU32 accent = EspDraw::PlayerColor(isBot, true, false);

    // Keep the pointer outside the badge, including wide distance labels.
    ImVec2 bMin(center.x - pillW * 0.5f, center.y - pillH * 0.5f);
    ImVec2 bMax(center.x + pillW * 0.5f, center.y + pillH * 0.5f);
    draw->AddRectFilled(bMin, bMax, IM_COL32(8, 15, 25, 235), 2.5f);
    draw->AddRect(bMin, bMax, EspDraw::Alpha(accent, 235), 2.5f, 0, 1.0f);
    const ImVec2 tip(center.x + cs * tipOffset, center.y + sn * tipOffset);
    const ImVec2 p1(center.x + cs * baseOffset - sn * wing, center.y + sn * baseOffset + cs * wing);
    const ImVec2 p2(center.x + cs * baseOffset + sn * wing, center.y + sn * baseOffset - cs * wing);
    draw->AddTriangleFilled(tip, p1, p2, accent);
    draw->AddTriangle(tip, p1, p2, IM_COL32(5, 10, 17, 235), 1.4f);

    // Crisp pure white text
    draw->AddText(font, 9.5f, ImVec2(bMin.x + 5.0f, bMin.y + 3.0f), IM_COL32(245, 249, 255, 255), dBuf);
}

void RenderEspOverlay(ImDrawList* draw, ImVec2 displaySize) {
    if (!KeyAuth::IsAuthorized()) return;
    if (!draw || !std::isfinite(displaySize.x) || !std::isfinite(displaySize.y) ||
            displaySize.x < 32.0f || displaySize.y < 32.0f) return;
    auto& ctx = IosUIBridge::GetContext();
    const auto& esp = ctx.esp;
    const auto& aim = ctx.aim;
    const EspDraw::Frame animation(ImGui::GetTime());
    ImFont* font = ImGui::GetFont();

    if (ctx.visualGun.enabled && ctx.backend) {
        for (const auto& row : ctx.backend->GetLootEntries(false)) {
            if (row.category < 0 || row.category > 2 || !ctx.visualGun.categories[row.category] || row.distance > ctx.visualGun.rangeMeters) continue;
            if (!std::isfinite(row.distance) || !std::isfinite(row.x) || !std::isfinite(row.y)) continue;
            const auto& selected = ctx.visualGun.selected[row.category];
            if (std::find(selected.begin(), selected.end(), row.id) == selected.end()) continue;
            char suffix[48];
            if (row.count > 1) std::snprintf(suffix, sizeof(suffix), "x%d  %.0fm", row.count, row.distance);
            else std::snprintf(suffix, sizeof(suffix), "%.0fm", row.distance);
            const float fontSize = 9.0f;
            const float suffixWidth = font->CalcTextSizeA(fontSize, FLT_MAX, 0.0f, suffix).x;
            const float nameWidth = std::min(font->CalcTextSizeA(fontSize, FLT_MAX, 0.0f, row.label.c_str()).x,
                                             std::max(0.0f, std::min(94.0f, displaySize.x - suffixWidth - 25.0f)));
            const float width = nameWidth + suffixWidth + 17.0f;
            const float height = 14.0f;
            const float x = std::clamp(row.x * displaySize.x - width * 0.5f,
                                       3.0f, std::max(3.0f, displaySize.x - width - 3.0f));
            const float y = std::clamp(row.y * displaySize.y, 3.0f, displaySize.y - height - 3.0f);
            const ImU32 accent = EspDraw::LootColor(row.category);
            const float offset = static_cast<float>(row.id % 97) / 97.0f;
            EspDraw::Badge(draw, ImVec2(x, y), ImVec2(x + width, y + height), accent, animation, offset);
            draw->AddRectFilled(ImVec2(x + 3.0f, y + 4.0f), ImVec2(x + 4.5f, y + height - 4.0f), accent, 0.5f);
            const ImVec4 nameClip(x + 7.0f, y, x + 7.0f + nameWidth, y + height);
            draw->AddText(font, fontSize, ImVec2(x + 7.0f, y + 2.0f), IM_COL32(237, 244, 252, 245),
                          row.label.c_str(), nullptr, 0.0f, &nameClip);
            draw->AddText(font, fontSize, ImVec2(x + 11.0f + nameWidth, y + 2.0f), accent, suffix);
        }
    }

    if (esp.masterEsp && ctx.backend) {
        static const int kBonePairs[][2] = {
            {0, 1}, {1, 2}, {2, 3}, {1, 4}, {4, 5}, {5, 6},
            {1, 7}, {7, 8}, {8, 9}, {3, 10}, {10, 11}, {11, 12},
            {3, 13}, {13, 14}, {14, 15}
        };

        struct EspLabel {
            const IosUIBridge::OverlayEntity* entity;
            ImU32 accent;
        };
        // Draw on the UI thread; retain scratch capacity across frames.
        static std::vector<EspLabel> labels;
        labels.clear();

        const auto& ents = ctx.backend->GetEntities();
        labels.reserve(ents.size());
        for (const auto& e : ents) {
            if (!std::isfinite(e.distanceMeters) || e.distanceMeters > esp.espRangeMeters) continue;
            if (esp.hideBots && e.isBot) continue;

            const ImU32 col = EspDraw::PlayerColor(e.isBot, e.visible, e.isKnocked);
            ImVec2 lineOrigin(displaySize.x * 0.5f, 26.0f);
            if (esp.snaplineOrigin == 0) lineOrigin.y = 0.0f;
            else if (esp.snaplineOrigin == 1) lineOrigin.y = displaySize.y * 0.5f;
            else if (esp.snaplineOrigin == 2) lineOrigin.y = displaySize.y;
            if (!e.onScreen) {
                if (esp.snaplines && std::isfinite(e.offscreenAngleRad)) {
                    EspDraw::Stroke(draw, lineOrigin, EspDraw::EdgePoint(displaySize, e.offscreenAngleRad),
                                    EspDraw::Alpha(col, 245), 1.5f);
                }
                if (esp.edgeArrows) {
                    RenderEdgeArrow(draw, displaySize, e.offscreenAngleRad, e.isBot, e.distanceMeters);
                }
                continue;
            }
            if (!std::isfinite(e.minX) || !std::isfinite(e.maxX) || !std::isfinite(e.minY) || !std::isfinite(e.maxY) ||
                    e.maxX <= e.minX || e.maxY <= e.minY) continue;

            // A bright center and dark outline remain legible on terrain.
            if (esp.snaplines) {
                EspDraw::Stroke(draw, lineOrigin, ImVec2((e.minX + e.maxX) * 0.5f, e.minY),
                                EspDraw::Alpha(col, 245), 1.5f);
            }

            // A dark outer stroke keeps the box readable on bright terrain.
            if (esp.boxes) {
                if (esp.boxStyle == 1) { // Corner brackets
                    float w = e.maxX - e.minX;
                    float h = e.maxY - e.minY;
                    float cw = std::max(w * 0.25f, 4.0f);
                    float ch = std::max(h * 0.20f, 4.0f);
                    auto corner = [&](ImVec2 a, ImVec2 b, ImVec2 c) {
                        draw->AddLine(a, b, IM_COL32(8, 14, 20, 190), 2.4f);
                        draw->AddLine(a, c, IM_COL32(8, 14, 20, 190), 2.4f);
                        draw->AddLine(a, b, EspDraw::Alpha(col, animation.borderAlpha + 85), 1.15f);
                        draw->AddLine(a, c, EspDraw::Alpha(col, animation.borderAlpha + 85), 1.15f);
                    };
                    corner(ImVec2(e.minX, e.minY), ImVec2(e.minX + cw, e.minY), ImVec2(e.minX, e.minY + ch));
                    corner(ImVec2(e.maxX, e.minY), ImVec2(e.maxX - cw, e.minY), ImVec2(e.maxX, e.minY + ch));
                    corner(ImVec2(e.minX, e.maxY), ImVec2(e.minX + cw, e.maxY), ImVec2(e.minX, e.maxY - ch));
                    corner(ImVec2(e.maxX, e.maxY), ImVec2(e.maxX - cw, e.maxY), ImVec2(e.maxX, e.maxY - ch));
                } else if (esp.boxStyle == 2) { // 3D box
                    float w = e.maxX - e.minX;
                    float h = e.maxY - e.minY;
                    float dx = w * 0.22f;
                    float dy = -h * 0.12f;
                    ImVec2 f0(e.minX, e.minY), f1(e.maxX, e.minY), f2(e.maxX, e.maxY), f3(e.minX, e.maxY);
                    ImVec2 b0(f0.x + dx, f0.y + dy), b1(f1.x + dx, f1.y + dy), b2(f2.x + dx, f2.y + dy), b3(f3.x + dx, f3.y + dy);
                    draw->AddLine(f0, b0, col, 1.1f); draw->AddLine(f1, b1, col, 1.1f);
                    draw->AddLine(f2, b2, col, 1.1f); draw->AddLine(f3, b3, col, 1.1f);
                    draw->AddLine(b0, b1, col, 1.1f); draw->AddLine(b1, b2, col, 1.1f);
                    draw->AddLine(b2, b3, col, 1.1f); draw->AddLine(b3, b0, col, 1.1f);
                    draw->AddLine(f0, f1, col, 1.1f); draw->AddLine(f1, f2, col, 1.1f);
                    draw->AddLine(f2, f3, col, 1.1f); draw->AddLine(f3, f0, col, 1.1f);
                } else { // Standard 2D Box
                    ImVec2 lo(e.minX, e.minY), hi(e.maxX, e.maxY);
                    draw->AddRect(lo, hi, IM_COL32(8, 14, 20, 175), 2.5f, 0, 2.4f);
                    EspDraw::Border(draw, lo, hi, col, animation,
                                    static_cast<float>(e.playerId % 97) / 97.0f);
                }
            }

            // White bones with a dark outline preserve contrast in every palette.
            if (esp.xray) {
                ImU32 xrayCol;
                if (esp.xrayRgb) {
                    float r = 1.0f, g = 1.0f, b = 1.0f;
                    ImGui::ColorConvertHSVtoRGB(std::fmod(static_cast<float>(ImGui::GetTime()) * 0.35f, 1.0f), 0.90f, 1.0f, r, g, b);
                    xrayCol = ImGui::ColorConvertFloat4ToU32(ImVec4(r, g, b, esp.xrayColor[3]));
                } else {
                    xrayCol = ImGui::ColorConvertFloat4ToU32(ImVec4(esp.xrayColor[0], esp.xrayColor[1], esp.xrayColor[2], esp.xrayColor[3]));
                }
                const float limbW = std::clamp((e.maxY - e.minY) * 0.085f, 3.0f, 12.0f);
                for (const auto& pair : kBonePairs) {
                    const bool isLeg = (pair[0] >= 9 || pair[1] >= 9);
                    const bool drawLimb = (esp.xrayPart == 0) || (esp.xrayPart == 2 && !isLeg) || (esp.xrayPart == 3 && isLeg);
                    if (drawLimb && e.boneValid[pair[0]] && e.boneValid[pair[1]]) {
                        draw->AddLine(
                            ImVec2(e.bonePos[pair[0]][0], e.bonePos[pair[0]][1]),
                            ImVec2(e.bonePos[pair[1]][0], e.bonePos[pair[1]][1]),
                            xrayCol, limbW);
                    }
                }
                if ((esp.xrayPart == 0 || esp.xrayPart == 1) && e.boneValid[0]) {
                    float hr = std::clamp((e.maxY - e.minY) * 0.075f, 3.5f, 9.0f);
                    draw->AddCircleFilled(ImVec2(e.bonePos[0][0], e.bonePos[0][1]), hr, xrayCol, 16);
                }
            }
            if (esp.skeleton) {
                for (const auto& pair : kBonePairs) {
                    if (e.boneValid[pair[0]] && e.boneValid[pair[1]]) {
                        EspDraw::Stroke(draw,
                            ImVec2(e.bonePos[pair[0]][0], e.bonePos[pair[0]][1]),
                            ImVec2(e.bonePos[pair[1]][0], e.bonePos[pair[1]][1]),
                            IM_COL32(242, 249, 255, 250), 1.4f);
                    }
                }
                if (e.boneValid[0]) {
                    float hr = std::clamp((e.maxY - e.minY) * 0.06f, 2.5f, 6.0f);
                    const ImVec2 head(e.bonePos[0][0], e.bonePos[0][1]);
                    draw->AddCircle(head, hr, IM_COL32(5, 10, 17, 215), 16, 3.2f);
                    draw->AddCircle(head, hr, IM_COL32(242, 249, 255, 250), 16, 1.4f);
                }
            }

            // Health bar
            if (esp.health && e.maxHealth > 0.0f) {
                float frac = std::clamp(e.health / e.maxHealth, 0.0f, 1.0f);
                float h = e.maxY - e.minY;
                ImVec2 hbMin(e.minX - 4.0f, e.minY);
                ImVec2 hbMax(e.minX - 2.0f, e.maxY);
                draw->AddRectFilled(hbMin, hbMax, IM_COL32(10, 12, 16, 180));
                ImU32 hCol = frac > 0.5f ? IM_COL32(34, 197, 94, 255) : IM_COL32(255, 195, 45, 255);
                draw->AddRectFilled(ImVec2(hbMin.x, e.maxY - h * frac), hbMax, hCol);
            }

            if ((esp.name && !e.name.empty()) || esp.distance) labels.push_back({&e, col});
        }

        // Anchor compact labels to their boxes; crowded labels yield to closer players.
        std::sort(labels.begin(), labels.end(), [](const EspLabel& a, const EspLabel& b) {
            if (a.entity->distanceMeters != b.entity->distanceMeters)
                return a.entity->distanceMeters < b.entity->distanceMeters;
            return a.entity->playerId < b.entity->playerId;
        });
        static std::vector<ImVec4> occupied;
        occupied.clear();
        occupied.reserve(labels.size());
        for (const EspLabel& item : labels) {
            const auto& e = *item.entity;
            const float nameSize = 8.5f;
            const float distanceSize = 8.0f;
            char distanceText[24] = {};
            if (esp.distance) std::snprintf(distanceText, sizeof(distanceText), "%.0fm", e.distanceMeters);
            const bool showName = esp.name && !e.name.empty();
            const float nameWidth = showName ? std::min(font->CalcTextSizeA(nameSize, FLT_MAX, 0.0f, e.name.c_str()).x, 80.0f) : 0.0f;
            const float distanceWidth = esp.distance ? font->CalcTextSizeA(distanceSize, FLT_MAX, 0.0f, distanceText).x : 0.0f;
            const float width = 10.0f + nameWidth + (showName && esp.distance ? 4.0f : 0.0f) + distanceWidth;
            const float height = 13.0f;
            const float x = std::clamp((e.minX + e.maxX - width) * 0.5f, 3.0f, std::max(3.0f, displaySize.x - width - 3.0f));
            const float above = e.minY - height - 3.0f;
            const float below = e.maxY + 3.0f;
            float y = 0.0f;
            bool placed = false;
            for (float candidate : {above, below}) {
                if (candidate < 3.0f || candidate + height > displaySize.y - 3.0f) continue;
                bool overlaps = false;
                for (const ImVec4& used : occupied) {
                    if (x < used.z + 3.0f && x + width + 3.0f > used.x && candidate < used.w + 3.0f && candidate + height + 3.0f > used.y) {
                        overlaps = true;
                        break;
                    }
                }
                if (!overlaps) { y = candidate; placed = true; break; }
            }
            if (!placed) continue;
            occupied.emplace_back(x, y, x + width, y + height);
            const ImVec2 min(x, y), max(x + width, y + height);
            draw->AddRectFilled(min, max, IM_COL32(11, 11, 13, 255), 6.0f);
            draw->AddRect(min, max, IM_COL32(38, 38, 43, 255), 6.0f, 0, 1.0f);
            draw->AddRectFilled(ImVec2(x + 2.5f, y + 3.5f), ImVec2(x + 4.5f, y + height - 3.5f), item.accent, 1.0f);
            float textX = x + 6.0f;
            if (showName) {
                const ImVec4 nameClip(textX, y, textX + nameWidth, y + height);
                draw->AddText(font, nameSize, ImVec2(textX, y + 2.0f), IM_COL32(237, 244, 252, 245),
                              e.name.c_str(), nullptr, 0.0f, &nameClip);
                textX += nameWidth + 4.0f;
            }
            if (esp.distance) {
                draw->AddText(font, distanceSize, ImVec2(textX, y + 2.0f), item.accent, distanceText);
            }
        }
    }

    if (ctx.layout.crosshair) {
        ImVec2 c(displaySize.x * 0.5f, displaySize.y * 0.5f);
        ImU32 crossCol = IM_COL32(255, 45, 65, 230);
        draw->AddLine(ImVec2(c.x - 7.0f, c.y), ImVec2(c.x + 7.0f, c.y), crossCol, 1.5f);
        draw->AddLine(ImVec2(c.x, c.y - 7.0f), ImVec2(c.x, c.y + 7.0f), crossCol, 1.5f);
    }

    if (aim.showFovCircle) {
        Aimbot::DrawFovCircle(draw, ImVec2(displaySize.x * 0.5f, displaySize.y * 0.5f));
    }
    if (aim.showAimLine && ctx.backend) {
        const auto target = ctx.backend->GetAimLineTarget();
        if (target.active && std::isfinite(target.x) && std::isfinite(target.y) &&
                displaySize.x > 24.0f && displaySize.y > 24.0f) {
            const ImVec2 center(displaySize.x * 0.5f, displaySize.y * 0.5f);
            ImVec2 point(target.x * displaySize.x, target.y * displaySize.y);
            if (!target.onScreen) {
                const float dx = point.x - center.x, dy = point.y - center.y;
                const float sx = std::fabs(dx) > 0.001f ? (center.x - 12.0f) / std::fabs(dx) : FLT_MAX;
                const float sy = std::fabs(dy) > 0.001f ? (center.y - 12.0f) / std::fabs(dy) : FLT_MAX;
                const float scale = std::min(sx, sy);
                if (scale == FLT_MAX) return;
                point = ImVec2(center.x + dx * scale, center.y + dy * scale);
            }
            const ImU32 green = IM_COL32(65, 255, 95, 245);
            draw->AddLine(center, point, IM_COL32(0, 24, 4, 150), 3.0f);
            draw->AddLine(center, point, green, 1.5f);
            draw->AddCircleFilled(center, 4.5f, green, 16);
            draw->AddCircle(point, 4.0f, green, 16, 1.2f);
        }
    }
}

static ImRect FlyDockRect(float width, float height) {
    const auto& layout = IosUIBridge::GetContext().layout;
    const float travelX = std::max(0.0f, width - 184.0f);
    const float travelY = std::max(0.0f, height - 84.0f);
    const float x = std::isfinite(layout.flyDockX) && layout.flyDockX >= 0.0f
        ? std::clamp(layout.flyDockX, 0.0f, 1.0f) : 0.12f;
    const float y = std::isfinite(layout.flyDockY) && layout.flyDockY >= 0.0f
        ? std::clamp(layout.flyDockY, 0.0f, 1.0f) : 0.30f;
    const ImVec2 pos(8.0f + travelX * x, 8.0f + travelY * y);
    return ImRect(pos, ImVec2(pos.x + 168.0f, pos.y + 68.0f));
}

static ImRect FlyControlRect(int index, float width, float height) {
    const ImVec2 pos = FlyDockRect(width, height).Min;
    if (index == 3) return ImRect(ImVec2(pos.x + 66.0f, pos.y + 6.0f),
                                  ImVec2(pos.x + 102.0f, pos.y + 62.0f));
    const ImVec2 start(pos.x + 6.0f + index * 100.0f, pos.y + 6.0f);
    return ImRect(start, ImVec2(start.x + 56.0f, start.y + 56.0f));
}

void RenderFloatingHUD() {
    if (!KeyAuth::IsAuthorized()) return;
    auto& ctx = IosUIBridge::GetContext();
    auto& layout = ctx.layout;
    ImGuiIO& io = ImGui::GetIO();
    ImDrawList* fg = ImGui::GetForegroundDrawList();
    float w = io.DisplaySize.x;
    float h = io.DisplaySize.y;

    if (ctx.backend && ctx.backend->GetFlyEnabled() && !layout.menuOpen) {
        const ImRect dock = FlyDockRect(w, h);
        fg->AddRectFilled(ImVec2(dock.Min.x - 2, dock.Min.y + 4),
                          ImVec2(dock.Max.x + 2, dock.Max.y + 8), IM_COL32(0, 0, 0, 50), 38.0f);
        fg->AddRectFilled(dock.Min, dock.Max, IM_COL32(15, 23, 40, 205), 34.0f);
        fg->AddRect(dock.Min, dock.Max, IM_COL32(164, 198, 237, 78), 34.0f, 0, 1.0f);
        const ImRect handle = FlyControlRect(3, w, h);
        for (int row = 0; row < 3; ++row) for (int col = 0; col < 2; ++col)
            fg->AddCircleFilled(ImVec2(handle.GetCenter().x - 3.5f + col * 7,
                                       handle.GetCenter().y - 7 + row * 7),
                                1.5f, IM_COL32(164, 184, 212, gDraggedHudKind == 33 ? 255 : 150), 10);
        for (int i = 0; i < 2; ++i) {
            const ImRect rect = FlyControlRect(i, w, h);
            const bool held = gDraggedHudKind == 30 + i &&
                rect.Contains(io.MousePos) && !gDragMoved;
            const ImVec2 center = rect.GetCenter();
            const ImU32 accent = i == 0 ? IM_COL32(101, 211, 255, held ? 255 : 170)
                                        : IM_COL32(176, 156, 255, held ? 255 : 170);
            fg->AddCircleFilled(center, 28.0f, i == 0 ? IM_COL32(36, 102, 144, held ? 235 : 95)
                                                                  : IM_COL32(91, 66, 157, held ? 235 : 95), 64);
            fg->AddCircle(center, 27.5f, accent, 64, held ? 2.0f : 1.0f);
            fg->AddCircle(ImVec2(center.x, center.y - 0.5f), 24.0f, IM_COL32(225, 238, 255, held ? 50 : 20), 64, 1.0f);
            const float sign = i == 0 ? -1.0f : 1.0f;
            const ImVec2 tip(center.x, center.y + sign * 10.0f);
            const ImU32 ink = IM_COL32(240, 247, 255, 255);
            fg->AddLine(ImVec2(center.x, center.y - sign * 10.0f), tip, ink, 2.8f);
            fg->AddLine(ImVec2(center.x - 8, center.y + sign * 2), tip, ink, 2.8f);
            fg->AddLine(ImVec2(center.x + 8, center.y + sign * 2), tip, ink, 2.8f);
        }
    } else if (ctx.backend) {
        ctx.backend->SetFlyVerticalInput(0.0f);
    }

    // Quick Feature Icon pills
    if (false && layout.showFeatureIcons && !layout.menuOpen) {
        static const int kFeatIcons[2] = {9, 10};
        static const char* kFeatLabels[2] = {"Fast Move", "No Fall"};
        static const ImU32 kFeatColors[2] = {
            IM_COL32(70, 221, 225, 255),
            IM_COL32(135, 237, 190, 255),
        };
        ImFont* font = ImGui::GetFont();
        for (int i = 0; i < 2; ++i) {
            bool active = false;
            bool pending = false;
            if (ctx.backend) {
                if (i == 0) {
                    auto st = ctx.backend->GetMemoryFeatureStatus(IosUIBridge::MemoryFeature::SpeedHack);
                    active = st.enabled; pending = st.pending;
                } else {
                    auto st = ctx.backend->GetMemoryFeatureStatus(IosUIBridge::MemoryFeature::NoFallDamage);
                    active = st.enabled; pending = st.pending;
                }
            }
            ImVec2 pos = GetFeatureIconPos(i, w, h);
            ImVec2 maxPt(pos.x + 94.0f, pos.y + 30.0f);
            DrawBadgeBox(fg, pos, maxPt, active, kFeatColors[i]);
            DrawVectorIcon(fg, kFeatIcons[i], ImVec2(pos.x + 15.0f, pos.y + 15.0f), kFeatColors[i], 16.0f);
            fg->AddText(font, 10.5f, ImVec2(pos.x + 28.0f, pos.y + 10.0f), IM_COL32(228, 240, 248, 255), kFeatLabels[i]);
            ImU32 dotCol = pending ? IM_COL32(255, 198, 107, 255) : (active ? kFeatColors[i] : IM_COL32(91, 109, 129, 180));
            fg->AddCircleFilled(ImVec2(maxPt.x - 8.0f, pos.y + 8.0f), 2.5f, dotCol, 16);
        }
    }
}

void RenderFrame() {
    KeyAuth::Init();
    auto& ctx = IosUIBridge::GetContext();
    auto& layout = ctx.layout;
    ImGuiIO& io = ImGui::GetIO();

    static bool gSettingsLoaded = false;
    if (!gSettingsLoaded) {
        gSettingsLoaded = true;
        LoadSettings();
    }

    static bool sPrevMenuOpen = false;
    if (sPrevMenuOpen && !layout.menuOpen) {
        SaveSettings();
    }
    sPrevMenuOpen = layout.menuOpen;

    layout.menuBackdropActive = false;
    layout.hubBackdropActive = false;

    if (!layout.menuOpen) {
        ImGui::SetNextWindowPos(ImVec2(12.0f, 72.0f), ImGuiCond_Always);
        ImGui::SetNextWindowSize(ImVec2(92.0f, 38.0f), ImGuiCond_Always);
        ImGui::SetNextWindowBgAlpha(0.72f);
        if (ImGui::Begin("##PreloginMenuLauncher", nullptr,
                         ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoMove |
                         ImGuiWindowFlags_NoSavedSettings | ImGuiWindowFlags_NoScrollbar)) {
            if (ImGui::Button("Menu", ImVec2(-1.0f, -1.0f))) layout.menuOpen = true;
        }
        ImGui::End();
    }

    if (layout.menuOpen) {
        RenderMainMenu();
    }

    RenderEspOverlay(ImGui::GetBackgroundDrawList(), io.DisplaySize);

    int players = 0, bots = 0;
    if (ctx.backend) {
        for (const auto& e : ctx.backend->GetEntities()) {
            if (e.isBot) ++bots;
            else ++players;
        }
    }
    if (ctx.esp.playerCount) {
        RenderDynamicIsland(ImGui::GetForegroundDrawList(), io.DisplaySize, players, bots);
    }
    RenderFloatingHUD();
}

bool IsPointInMenuOrFloatingHUD(float x, float y, float viewW, float viewH) {
    const auto& ctx = IosUIBridge::GetContext();
    const auto& layout = ctx.layout;

    if (!layout.menuOpen && x >= 12.0f && x <= 104.0f &&
        y >= 72.0f && y <= 110.0f) return true;

    if (ctx.backend && ctx.backend->GetFlyEnabled() && !layout.menuOpen) {
        for (int i : {0, 1, 3}) {
            if (FlyControlRect(i, viewW, viewH).Contains(ImVec2(x, y))) return true;
        }
    }

    // A combo may extend beyond the main panel. Route its touches (and the
    // outside tap that dismisses it) to ImGui rather than to the game.
    if (layout.menuOpen && ImGui::IsPopupOpen(nullptr,
            ImGuiPopupFlags_AnyPopupId | ImGuiPopupFlags_AnyPopupLevel)) {
        return true;
    }

    if (layout.menuOpen &&
        x >= layout.menuPosX && x <= layout.menuPosX + layout.menuWidth &&
        y >= layout.menuPosY && y <= layout.menuPosY + layout.menuHeight) {
        return true;
    }

    if (false && layout.showFeatureIcons && !layout.menuOpen) {
        for (int i = 0; i < 2; ++i) {
            if (RectContains(GetFeatureIconPos(i, viewW, viewH), 94.0f, 30.0f, x, y)) return true;
        }
    }

    if (ctx.esp.playerCount && GetIslandTouchRect(viewW, viewH).Contains(ImVec2(x, y))) {
        return true;
    }

    return false;
}

void OnTouchBegan(float x, float y, float viewW, float viewH) {
    auto& ctx = IosUIBridge::GetContext();
    auto& layout = ctx.layout;
    gDraggedHudKind = -1;
    gDragMoved = false;
    gDragTouchStart = ImVec2(x, y);

    if (ctx.backend && ctx.backend->GetFlyEnabled() && !layout.menuOpen) {
        for (int i : {0, 1, 3}) {
            if (!FlyControlRect(i, viewW, viewH).Contains(ImVec2(x, y))) continue;
            if (i == 3) {
                gDraggedHudKind = 33;
                gDragOrigPos = FlyDockRect(viewW, viewH).Min;
                ctx.backend->SetFlyVerticalInput(0.0f);
            }
            else {
                gDraggedHudKind = 30 + i;
                ctx.backend->SetFlyVerticalInput(i == 0 ? 1.0f : -1.0f);
            }
            return;
        }
    }

    if (false && layout.showFeatureIcons && !layout.menuOpen) {
        for (int i = 0; i < 2; ++i) {
            ImVec2 fp = GetFeatureIconPos(i, viewW, viewH);
            if (RectContains(fp, 94.0f, 30.0f, x, y)) { gDraggedHudKind = 10 + i; gDragOrigPos = fp; return; }
        }
    }

    if (ctx.esp.playerCount) {
        const ImRect island = GetIslandTouchRect(viewW, viewH);
        if (island.Contains(ImVec2(x, y))) { gDraggedHudKind = 1; gDragOrigPos = island.Min; }
    }
}

void OnTouchMoved(float x, float y, float viewW, float viewH) {
    if (gDraggedHudKind >= 30 && gDraggedHudKind <= 33) {
        auto& ctx = IosUIBridge::GetContext();
        if (!ctx.backend || !ctx.backend->GetFlyEnabled() || ctx.layout.menuOpen) {
            if (ctx.backend) ctx.backend->SetFlyVerticalInput(0.0f);
            gDraggedHudKind = -1;
            gDragMoved = false;
            return;
        }
    }
    if (gDraggedHudKind == 33) {
        auto& ctx = IosUIBridge::GetContext();
        if (ctx.backend) ctx.backend->SetFlyVerticalInput(0.0f);
        const float dx = x - gDragTouchStart.x, dy = y - gDragTouchStart.y;
        if (dx * dx + dy * dy > 36.0f) gDragMoved = true;
        if (gDragMoved) {
            ctx.layout.flyDockX = std::clamp((gDragOrigPos.x + dx - 8.0f) / std::max(1.0f, viewW - 184.0f), 0.0f, 1.0f);
            ctx.layout.flyDockY = std::clamp((gDragOrigPos.y + dy - 8.0f) / std::max(1.0f, viewH - 84.0f), 0.0f, 1.0f);
        }
        return;
    }
    if (gDraggedHudKind == 30 || gDraggedHudKind == 31) {
        auto* be = IosUIBridge::GetContext().backend;
        const int index = gDraggedHudKind - 30;
        if (be) be->SetFlyVerticalInput(FlyControlRect(index, viewW, viewH).Contains(ImVec2(x, y))
                                       ? (index == 0 ? 1.0f : -1.0f) : 0.0f);
        return;
    }
    if (gDraggedHudKind < 0) return;

    float dx = x - gDragTouchStart.x;
    float dy = y - gDragTouchStart.y;
    // Require 14pt travel before switching from tap to drag so finger taps always toggle pills
    if (!gDragMoved && (dx * dx + dy * dy) > 196.0f) {
        gDragMoved = true;
    }
    if (!gDragMoved) return;

    const float w = gDraggedHudKind == 1 ? GetIslandTouchRect(viewW, viewH).GetWidth() : 94.0f;
    const float h = 30.0f;

    auto& layout = IosUIBridge::GetContext().layout;
    float nx = std::clamp(gDragOrigPos.x + dx, 4.0f, std::max(4.0f, viewW - w - 4.0f));
    float ny = std::clamp(gDragOrigPos.y + dy, 4.0f, std::max(4.0f, viewH - h - 4.0f));

    if (gDraggedHudKind == 1) { layout.islandPosX = nx; layout.islandPosY = ny; }
    else if (gDraggedHudKind >= 10 && gDraggedHudKind <= 11) {
        int i = gDraggedHudKind - 10;
        layout.featurePos[i][0] = nx; layout.featurePos[i][1] = ny;
    }
}

void OnTouchEnded(float x, float y, float viewW, float viewH) {
    (void)x; (void)y; (void)viewW; (void)viewH;
    auto& ctx = IosUIBridge::GetContext();
    auto* be = ctx.backend;
    if (be) be->SetFlyVerticalInput(0.0f);

    if (gDraggedHudKind >= 0 && !gDragMoved) {
        if (gDraggedHudKind >= 10 && gDraggedHudKind <= 11 && be) {
            int idx = gDraggedHudKind - 10;
            if (idx == 0) {
                bool nxt = !be->GetMemoryFeatureStatus(IosUIBridge::MemoryFeature::SpeedHack).enabled;
                be->RequestMemoryFeature(IosUIBridge::MemoryFeature::SpeedHack, nxt, ctx.layout.speedMultiplier);
                PushToast(nxt ? "Fast Move ON" : "Fast Move OFF");
            } else {
                bool nxt = !be->GetMemoryFeatureStatus(IosUIBridge::MemoryFeature::NoFallDamage).enabled;
                be->RequestMemoryFeature(IosUIBridge::MemoryFeature::NoFallDamage, nxt, 1.0f);
                PushToast(nxt ? "No Fall ON" : "No Fall OFF");
            }
            SaveSettings();
        }
    } else if (gDragMoved) {
        SaveSettings();
    }
    gDraggedHudKind = -1;
    gDragMoved = false;
}

void OnTouchCancelled() {
    if (auto* be = IosUIBridge::GetContext().backend) be->SetFlyVerticalInput(0.0f);
    if (gDraggedHudKind == 33 && gDragMoved) SaveSettings();
    gDraggedHudKind = -1;
    gDragMoved = false;
}

} // namespace IosUI
