#pragma once

#include "imgui.h"
#include <algorithm>
#include <cmath>

namespace IosUI {
namespace EspDraw {

struct Frame {
    float phase;
    int borderAlpha;

    explicit Frame(double seconds) {
        // One animation clock per frame, independent of the display refresh rate.
        phase = static_cast<float>(std::fmod(seconds * 0.18, 1.0));
        borderAlpha = static_cast<int>(95.0 + 30.0 * (0.5 + 0.5 * std::sin(seconds * 1.8)));
    }
};

inline ImU32 Alpha(ImU32 color, int alpha) {
    return (color & ~IM_COL32_A_MASK) | (static_cast<ImU32>(alpha) << IM_COL32_A_SHIFT);
}

inline ImU32 PlayerColor(bool bot, bool visible, bool knocked) {
    if (knocked) return IM_COL32(255, 192, 107, 245);
    if (bot) return IM_COL32(103, 227, 190, 245);
    return visible ? IM_COL32(255, 126, 150, 245) : IM_COL32(173, 155, 246, 230);
}

inline ImU32 LootColor(int category) {
    static const ImU32 colors[] = {
        IM_COL32(255, 201, 121, 245),
        IM_COL32(103, 227, 190, 245),
        IM_COL32(125, 190, 255, 245)
    };
    return colors[std::clamp(category, 0, 2)];
}

inline void Stroke(ImDrawList* draw, ImVec2 a, ImVec2 b, ImU32 color, float width) {
    draw->AddLine(a, b, IM_COL32(5, 10, 17, 215), width + 1.8f);
    draw->AddLine(a, b, color, width);
}

inline ImVec2 EdgePoint(ImVec2 size, float angle, float inset = 18.0f) {
    const ImVec2 center(size.x * 0.5f, size.y * 0.5f);
    const float dx = std::sin(angle), dy = -std::cos(angle);
    const float tx = std::fabs(dx) > 0.0001f ? std::max(0.0f, center.x - inset) / std::fabs(dx) : 1e10f;
    const float ty = std::fabs(dy) > 0.0001f ? std::max(0.0f, center.y - inset) / std::fabs(dy) : 1e10f;
    const float t = std::min(tx, ty);
    return ImVec2(center.x + dx * t, center.y + dy * t);
}

inline void Border(ImDrawList* draw, ImVec2 lo, ImVec2 hi, ImU32 accent,
                   const Frame& frame, float offset = 0.0f, float rounding = 2.5f) {
    const float width = hi.x - lo.x, height = hi.y - lo.y;
    if (!(width > 0.0f && height > 0.0f)) return;
    draw->AddRect(lo, hi, Alpha(accent, frame.borderAlpha), rounding, 0, 0.8f);

    // A short traveling highlight adds at most five straight segments.
    // No glow passes, textures, per-item clocks, or per-item trigonometry.
    const float perimeter = 2.0f * (width + height);
    float phase = frame.phase + offset;
    phase -= std::floor(phase);
    float start = phase * perimeter;
    float remaining = std::min(22.0f, perimeter * 0.12f);
    for (int segment = 0; segment < 5 && remaining > 0.001f; ++segment) {
        ImVec2 a, b;
        float available;
        if (start < width) {
            a = ImVec2(lo.x + start, lo.y);
            available = width - start;
            const float length = std::min(remaining, available);
            b = ImVec2(a.x + length, a.y);
        } else if (start < width + height) {
            a = ImVec2(hi.x, lo.y + start - width);
            available = width + height - start;
            const float length = std::min(remaining, available);
            b = ImVec2(a.x, a.y + length);
        } else if (start < 2.0f * width + height) {
            a = ImVec2(hi.x - (start - width - height), hi.y);
            available = 2.0f * width + height - start;
            const float length = std::min(remaining, available);
            b = ImVec2(a.x - length, a.y);
        } else {
            a = ImVec2(lo.x, hi.y - (start - 2.0f * width - height));
            available = perimeter - start;
            const float length = std::min(remaining, available);
            b = ImVec2(a.x, a.y - length);
        }
        const float length = std::min(remaining, available);
        if (length > 0.001f) draw->AddLine(a, b, Alpha(accent, 225), 1.0f);
        remaining -= length;
        start += length;
        if (start >= perimeter) start = 0.0f;
    }
}

inline void Badge(ImDrawList* draw, ImVec2 lo, ImVec2 hi, ImU32 accent,
                  const Frame& frame, float offset = 0.0f) {
    draw->AddRectFilled(lo, hi, IM_COL32(8, 15, 25, 192), 2.5f);
    Border(draw, lo, hi, accent, frame, offset);
}

} // namespace EspDraw
} // namespace IosUI
