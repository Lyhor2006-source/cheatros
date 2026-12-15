#pragma once
#include "imgui.h"

namespace ui {

namespace col {
// Near-black charcoal with a faint cool tint in the top-left corner. One gradient quad, no overdraw layers.
inline constexpr ImU32 BgTopLeft     = IM_COL32(17, 20, 28, 255);
inline constexpr ImU32 BgTopRight    = IM_COL32(14, 14, 17, 255);
inline constexpr ImU32 BgBottomRight = IM_COL32(8, 8, 10, 255);
inline constexpr ImU32 BgBottomLeft  = IM_COL32(10, 10, 13, 255);

inline constexpr ImU32 Panel        = IM_COL32(22, 22, 25, 255);
inline constexpr ImU32 PanelBorder  = IM_COL32(255, 255, 255, 24);
inline constexpr ImU32 Row          = IM_COL32(32, 32, 36, 255);
inline constexpr ImU32 RowHeld      = IM_COL32(42, 42, 47, 255);
inline constexpr ImU32 RowBorder    = IM_COL32(255, 255, 255, 16);
inline constexpr ImU32 RowSel       = IM_COL32(24, 58, 100, 255);
inline constexpr ImU32 RowSelBorder = IM_COL32(64, 124, 200, 170);
inline constexpr ImU32 NavSel       = IM_COL32(38, 38, 43, 255);

inline constexpr ImU32 Accent       = IM_COL32(36, 128, 235, 255);
inline constexpr ImU32 AccentTrack  = IM_COL32(24, 42, 74, 255);
inline constexpr ImU32 AccentSoft   = IM_COL32(110, 172, 255, 255);
inline constexpr ImU32 SwitchOff    = IM_COL32(60, 60, 66, 255);
inline constexpr ImU32 Knob         = IM_COL32(176, 190, 214, 255);
inline constexpr ImU32 KnobOff      = IM_COL32(142, 144, 154, 255);

inline constexpr ImU32 Chip         = IM_COL32(13, 13, 15, 255);
inline constexpr ImU32 ChipBorder   = IM_COL32(255, 255, 255, 22);
inline constexpr ImU32 TileLight    = IM_COL32(150, 150, 156, 255);
inline constexpr ImU32 TileLightPill= IM_COL32(204, 204, 210, 255);
inline constexpr ImU32 TileDark     = IM_COL32(12, 12, 14, 255);
inline constexpr ImU32 TileSystem   = IM_COL32(18, 18, 20, 255);

inline constexpr ImU32 White     = IM_COL32(255, 255, 255, 255);
inline constexpr ImU32 Black     = IM_COL32(0, 0, 0, 255);
inline constexpr ImU32 Text      = IM_COL32(238, 240, 245, 255);
inline constexpr ImU32 TextDim   = IM_COL32(146, 149, 158, 255);
inline constexpr ImU32 TextFaint = IM_COL32(92, 94, 102, 255);
inline constexpr ImU32 TextOnLight = IM_COL32(34, 34, 38, 255);
}  // namespace col

struct Fonts {
    ImFont* title = nullptr;      // 17 pt bold, panel headings
    ImFont* body = nullptr;       // 15 pt regular, row titles and nav labels
    ImFont* bodyBold = nullptr;   // 15 pt bold, brand name and empty-state title
    ImFont* label = nullptr;      // 12 pt bold, value chips
    ImFont* caption = nullptr;    // 11 pt regular, row subtitles
    bool custom = false;          // true when both TTFs loaded, false when the ImGui fallback is in use
};

Fonts& GetFonts();

// Must run before the first ImGui::NewFrame(). pixelScale is the display's framebuffer scale
// (3.0 on most iPhones): glyphs are rasterised at size * pixelScale and drawn at 1 / pixelScale
// so text stays sharp. Null or unreadable paths fall back to ImGui's built-in font.
void LoadFonts(ImGuiIO& io, float pixelScale, const char* regularTtfPath, const char* boldTtfPath);

void ApplyStyle();

// Cheaper geometry for older or hot phones: no anti-aliased lines, coarser rounded corners.
// Safe to call every frame; it only touches the style when the setting changes.
void ApplyQuality(bool low);

}  // namespace ui
