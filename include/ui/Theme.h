#pragma once
#include "imgui.h"

namespace ui {

namespace col {
inline constexpr ImU32 Window            = IM_COL32(11, 11, 13, 255);
inline constexpr ImU32 PanelBorder       = IM_COL32(38, 38, 43, 255);
inline constexpr ImU32 Divider           = IM_COL32(28, 28, 32, 255);
inline constexpr ImU32 CardBg            = IM_COL32(15, 15, 17, 255);
inline constexpr ImU32 CardBorder        = IM_COL32(34, 34, 38, 255);
inline constexpr ImU32 NavSelectedBg     = IM_COL32(22, 22, 25, 255);
inline constexpr ImU32 NavSelectedBorder = IM_COL32(42, 42, 47, 255);

inline constexpr ImU32 Text      = IM_COL32(245, 245, 247, 255);
inline constexpr ImU32 TextDim   = IM_COL32(142, 142, 149, 255);
inline constexpr ImU32 TextFaint = IM_COL32(88, 88, 95, 255);

inline constexpr ImU32 Accent = IM_COL32(245, 245, 247, 255);
inline constexpr ImU32 Green  = IM_COL32(48, 209, 88, 255);
inline constexpr ImU32 Amber  = IM_COL32(255, 189, 46, 255);
inline constexpr ImU32 Yellow = IM_COL32(255, 204, 0, 255);

inline constexpr ImU32 DotRed    = IM_COL32(255, 95, 87, 255);
inline constexpr ImU32 DotYellow = IM_COL32(254, 188, 46, 255);
inline constexpr ImU32 DotGreen  = IM_COL32(40, 200, 64, 255);

inline constexpr ImU32 CheckOff      = IM_COL32(250, 250, 252, 255);
inline constexpr ImU32 Track         = IM_COL32(30, 30, 34, 255);
inline constexpr ImU32 TrackFill     = IM_COL32(64, 64, 71, 255);
inline constexpr ImU32 Knob          = IM_COL32(250, 250, 252, 255);

inline constexpr ImU32 BtnPrimary       = IM_COL32(250, 250, 252, 255);
inline constexpr ImU32 BtnPrimaryDown   = IM_COL32(200, 200, 206, 255);
inline constexpr ImU32 BtnPrimaryText   = IM_COL32(10, 10, 12, 255);
inline constexpr ImU32 BtnSecondary     = IM_COL32(28, 28, 32, 255);
inline constexpr ImU32 BtnSecondaryDown = IM_COL32(42, 42, 48, 255);
inline constexpr ImU32 BtnSecondaryEdge = IM_COL32(46, 46, 52, 255);

inline constexpr ImU32 InputBg          = IM_COL32(9, 9, 10, 255);
inline constexpr ImU32 InputBorder      = IM_COL32(36, 36, 41, 255);
inline constexpr ImU32 InputBorderFocus = IM_COL32(112, 112, 122, 255);
}  // namespace col

struct Fonts {
    ImFont* body = nullptr;       // 13 pt regular
    ImFont* bodyBold = nullptr;   // 13 pt bold
    ImFont* label = nullptr;      // 10.5 pt bold, used for spaced uppercase labels
    ImFont* caption = nullptr;    // 11 pt regular
    bool custom = false;          // true when both TTFs loaded, false when the ImGui fallback is in use
};

Fonts& GetFonts();

// Must run before the first ImGui::NewFrame(). pixelScale is the display's framebuffer scale
// (3.0 on most iPhones): glyphs are rasterised at size * pixelScale and drawn at 1 / pixelScale
// so text stays sharp. Null or unreadable paths fall back to ImGui's built-in font.
void LoadFonts(ImGuiIO& io, float pixelScale, const char* regularTtfPath, const char* boldTtfPath);

void ApplyStyle();

}  // namespace ui
