#include "ui/Widgets.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <string>

#include "imgui_internal.h"
#include "ui/FrameStats.h"
#include "ui/Theme.h"

namespace ui {

namespace {

constexpr float kPi = 3.14159265358979f;
constexpr float kLabelSpacing = 1.4f;

inline float Clamp01(float v) { return v < 0.f ? 0.f : (v > 1.f ? 1.f : v); }

void TextAt(ImDrawList* dl, ImFont* font, ImVec2 pos, ImU32 color, const char* text) {
    ImGui::PushFont(font);
    dl->AddText(ImGui::GetFont(), ImGui::GetFontSize(), pos, color, text);
    ImGui::PopFont();
}

float TextWidth(ImFont* font, const char* text) {
    ImGui::PushFont(font);
    const float w = ImGui::CalcTextSize(text).x;
    ImGui::PopFont();
    return w;
}

float FontHeight(ImFont* font) {
    ImGui::PushFont(font);
    const float h = ImGui::GetFontSize();
    ImGui::PopFont();
    return h;
}

}  // namespace

// ---------------------------------------------------------------------------------------------
// helpers

ImU32 LerpColor(ImU32 a, ImU32 b, float t) {
    const ImVec4 ca = ImGui::ColorConvertU32ToFloat4(a);
    const ImVec4 cb = ImGui::ColorConvertU32ToFloat4(b);
    t = Clamp01(t);
    return ImGui::ColorConvertFloat4ToU32(ImVec4(ca.x + (cb.x - ca.x) * t, ca.y + (cb.y - ca.y) * t,
                                                 ca.z + (cb.z - ca.z) * t, ca.w + (cb.w - ca.w) * t));
}

ImU32 WithAlpha(ImU32 color, float alpha01) {
    const float a = Clamp01(alpha01) * static_cast<float>((color >> IM_COL32_A_SHIFT) & 0xFF);
    return (color & ~IM_COL32_A_MASK) | (static_cast<ImU32>(a + 0.5f) << IM_COL32_A_SHIFT);
}

float Animate(ImGuiID id, float target, float ratePerSecond) {
    float& v = *ImGui::GetStateStorage()->GetFloatRef(id, target);
    const float k = 1.f - std::exp(-ratePerSecond * ImGui::GetIO().DeltaTime);
    v += (target - v) * k;
    return v;
}

float SpacedTextWidth(const char* text, float spacing) {
    float w = 0.f;
    int n = 0;
    for (const char* p = text; *p != '\0'; ++p, ++n) w += ImGui::CalcTextSize(p, p + 1).x + spacing;
    return n > 0 ? w - spacing : 0.f;
}

void SpacedText(ImDrawList* dl, ImVec2 pos, ImU32 color, const char* text, float spacing) {
    ImFont* font = ImGui::GetFont();
    const float size = ImGui::GetFontSize();
    for (const char* p = text; *p != '\0'; ++p) {
        dl->AddText(font, size, pos, color, p, p + 1);
        pos.x += ImGui::CalcTextSize(p, p + 1).x + spacing;
    }
}

void Gap(float height) { ImGui::Dummy(ImVec2(1.f, height)); }

// ---------------------------------------------------------------------------------------------
// icons (stroke primitives, so no icon font has to ship)

void DrawIcon(ImDrawList* dl, Icon icon, ImVec2 c, float s, ImU32 col) {
    const float t = std::max(1.2f, s * 0.09f);
    switch (icon) {
        case Icon::Shield: {
            const float w = s * 0.38f, h = s * 0.5f;
            dl->PathClear();
            dl->PathLineTo(ImVec2(c.x, c.y - h));
            dl->PathLineTo(ImVec2(c.x + w, c.y - h * 0.6f));
            dl->PathLineTo(ImVec2(c.x + w, c.y + h * 0.1f));
            dl->PathBezierCubicCurveTo(ImVec2(c.x + w, c.y + h * 0.6f), ImVec2(c.x + w * 0.4f, c.y + h * 0.85f),
                                       ImVec2(c.x, c.y + h));
            dl->PathBezierCubicCurveTo(ImVec2(c.x - w * 0.4f, c.y + h * 0.85f), ImVec2(c.x - w, c.y + h * 0.6f),
                                       ImVec2(c.x - w, c.y + h * 0.1f));
            dl->PathLineTo(ImVec2(c.x - w, c.y - h * 0.6f));
            dl->PathStroke(col, ImDrawFlags_Closed, t);
            break;
        }
        case Icon::Monitor: {
            dl->AddRect(ImVec2(c.x - s * 0.5f, c.y - s * 0.42f), ImVec2(c.x + s * 0.5f, c.y + s * 0.18f), col, 2.5f, 0, t);
            dl->AddLine(ImVec2(c.x, c.y + s * 0.18f), ImVec2(c.x, c.y + s * 0.4f), col, t);
            dl->AddLine(ImVec2(c.x - s * 0.22f, c.y + s * 0.42f), ImVec2(c.x + s * 0.22f, c.y + s * 0.42f), col, t);
            break;
        }
        case Icon::Gear: {
            dl->AddCircle(c, s * 0.17f, col, 16, t);
            dl->AddCircle(c, s * 0.33f, col, 20, t);
            for (int i = 0; i < 8; ++i) {
                const float a = static_cast<float>(i) * kPi * 0.25f;
                const ImVec2 d(std::cos(a), std::sin(a));
                dl->AddLine(ImVec2(c.x + d.x * s * 0.33f, c.y + d.y * s * 0.33f),
                            ImVec2(c.x + d.x * s * 0.48f, c.y + d.y * s * 0.48f), col, t);
            }
            break;
        }
        case Icon::Chip: {
            dl->AddRect(ImVec2(c.x - s * 0.28f, c.y - s * 0.28f), ImVec2(c.x + s * 0.28f, c.y + s * 0.28f), col, 3.f, 0, t);
            dl->AddRect(ImVec2(c.x - s * 0.11f, c.y - s * 0.11f), ImVec2(c.x + s * 0.11f, c.y + s * 0.11f), col, 1.f, 0, t);
            for (int i = -1; i <= 1; ++i) {
                const float o = static_cast<float>(i) * s * 0.18f;
                dl->AddLine(ImVec2(c.x + o, c.y - s * 0.28f), ImVec2(c.x + o, c.y - s * 0.45f), col, t);
                dl->AddLine(ImVec2(c.x + o, c.y + s * 0.28f), ImVec2(c.x + o, c.y + s * 0.45f), col, t);
                dl->AddLine(ImVec2(c.x - s * 0.28f, c.y + o), ImVec2(c.x - s * 0.45f, c.y + o), col, t);
                dl->AddLine(ImVec2(c.x + s * 0.28f, c.y + o), ImVec2(c.x + s * 0.45f, c.y + o), col, t);
            }
            break;
        }
        case Icon::Pulse: {
            dl->PathClear();
            dl->PathLineTo(ImVec2(c.x - s * 0.5f, c.y));
            dl->PathLineTo(ImVec2(c.x - s * 0.2f, c.y));
            dl->PathLineTo(ImVec2(c.x - s * 0.1f, c.y - s * 0.4f));
            dl->PathLineTo(ImVec2(c.x + s * 0.1f, c.y + s * 0.4f));
            dl->PathLineTo(ImVec2(c.x + s * 0.2f, c.y));
            dl->PathLineTo(ImVec2(c.x + s * 0.5f, c.y));
            dl->PathStroke(col, 0, t);
            break;
        }
        case Icon::Terminal: {
            dl->PathClear();
            dl->PathLineTo(ImVec2(c.x - s * 0.4f, c.y - s * 0.28f));
            dl->PathLineTo(ImVec2(c.x - s * 0.1f, c.y));
            dl->PathLineTo(ImVec2(c.x - s * 0.4f, c.y + s * 0.28f));
            dl->PathStroke(col, 0, t);
            dl->AddLine(ImVec2(c.x + s * 0.02f, c.y + s * 0.3f), ImVec2(c.x + s * 0.42f, c.y + s * 0.3f), col, t);
            break;
        }
        case Icon::Plus: {
            dl->AddLine(ImVec2(c.x - s * 0.35f, c.y), ImVec2(c.x + s * 0.35f, c.y), col, t);
            dl->AddLine(ImVec2(c.x, c.y - s * 0.35f), ImVec2(c.x, c.y + s * 0.35f), col, t);
            break;
        }
        case Icon::Bars: {
            dl->AddLine(ImVec2(c.x - s * 0.3f, c.y + s * 0.3f), ImVec2(c.x - s * 0.3f, c.y - s * 0.05f), col, t);
            dl->AddLine(ImVec2(c.x, c.y + s * 0.3f), ImVec2(c.x, c.y - s * 0.35f), col, t);
            dl->AddLine(ImVec2(c.x + s * 0.3f, c.y + s * 0.3f), ImVec2(c.x + s * 0.3f, c.y - s * 0.18f), col, t);
            break;
        }
    }
}

// ---------------------------------------------------------------------------------------------
// section label: short white bar + spaced uppercase text

void SectionLabel(const char* text) {
    const Fonts& f = GetFonts();
    ImDrawList* dl = ImGui::GetWindowDrawList();
    const ImVec2 p = ImGui::GetCursorScreenPos();
    const float w = ImGui::CalcItemWidth();

    ImGui::PushFont(f.label);
    const float h = ImGui::GetFontSize();
    const float barH = h * 1.05f;
    dl->AddRectFilled(ImVec2(p.x, p.y + (h - barH) * 0.5f), ImVec2(p.x + 3.f, p.y + (h + barH) * 0.5f),
                      col::Text, 1.5f);

    std::string upper(text);
    for (char& ch : upper) ch = static_cast<char>(std::toupper(static_cast<unsigned char>(ch)));
    SpacedText(dl, ImVec2(p.x + 13.f, p.y), col::TextDim, upper.c_str(), kLabelSpacing);
    ImGui::PopFont();

    ImGui::Dummy(ImVec2(w, h + 2.f));
}

// ---------------------------------------------------------------------------------------------
// check row

bool CheckRow(const char* id, const char* title, const char* subtitle, bool* value) {
    const Fonts& f = GetFonts();
    ImGui::PushID(id);
    ImDrawList* dl = ImGui::GetWindowDrawList();
    const float w = ImGui::CalcItemWidth();
    const float h = 46.f;
    const ImVec2 p = ImGui::GetCursorScreenPos();

    const bool clicked = ImGui::InvisibleButton("##row", ImVec2(w, h));
    const bool held = ImGui::IsItemActive();
    if (clicked) *value = !*value;

    const float t = Animate(ImGui::GetID("##anim"), *value ? 1.f : 0.f, 18.f);
    const float box = 22.f;
    const float inset = held ? 1.5f : 0.f;
    const ImVec2 b0(p.x + inset, p.y + 2.f + inset);
    const ImVec2 b1(p.x + box - inset, p.y + 2.f + box - inset);
    dl->AddRectFilled(b0, b1, LerpColor(col::CheckOff, col::Accent, t), 6.f);

    if (t > 0.03f) {
        const ImU32 tick = WithAlpha(col::Text, t);
        dl->PathClear();
        dl->PathLineTo(ImVec2(p.x + 6.2f, p.y + 2.f + 11.6f));
        dl->PathLineTo(ImVec2(p.x + 9.8f, p.y + 2.f + 15.2f));
        dl->PathLineTo(ImVec2(p.x + 16.2f, p.y + 2.f + 7.6f));
        dl->PathStroke(tick, 0, 2.2f);
    }

    const float tx = p.x + box + 12.f;
    TextAt(dl, f.bodyBold, ImVec2(tx, p.y), col::Text, title);
    TextAt(dl, f.caption, ImVec2(tx, p.y + FontHeight(f.bodyBold) + 3.f), col::TextDim, subtitle);

    ImGui::PopID();
    return clicked;
}

// ---------------------------------------------------------------------------------------------
// slider (0..1, shown as percent, 1% steps)

bool SliderPercent(const char* id, const char* label, float* value01) {
    const Fonts& f = GetFonts();
    ImGui::PushID(id);
    ImDrawList* dl = ImGui::GetWindowDrawList();
    const float w = ImGui::CalcItemWidth();
    const ImVec2 head = ImGui::GetCursorScreenPos();

    char valueText[16];
    std::snprintf(valueText, sizeof valueText, "%d%%", static_cast<int>(std::lround(Clamp01(*value01) * 100.f)));
    TextAt(dl, f.caption, head, col::TextDim, label);
    const float vw = TextWidth(f.bodyBold, valueText);
    TextAt(dl, f.bodyBold, ImVec2(head.x + w - vw, head.y - 1.f), col::Text, valueText);
    ImGui::Dummy(ImVec2(w, FontHeight(f.caption) + 4.f));

    const float h = 36.f;
    const float knobR = 10.f;
    const ImVec2 tp = ImGui::GetCursorScreenPos();
    ImGui::InvisibleButton("##track", ImVec2(w, h));
    const bool active = ImGui::IsItemActive();
    bool changed = false;

    if (active) {
        const float x0 = tp.x + knobR;
        const float x1 = tp.x + w - knobR;
        float nv = Clamp01((ImGui::GetIO().MousePos.x - x0) / (x1 - x0));
        nv = std::round(nv * 100.f) / 100.f;
        if (nv != *value01) {
            *value01 = nv;
            changed = true;
        }
        Frame().out.lockScroll = true;
    }

    const float x0 = tp.x + knobR;
    const float x1 = tp.x + w - knobR;
    const float kx = x0 + (x1 - x0) * Clamp01(*value01);
    const float my = tp.y + h * 0.5f;
    const float grow = Animate(ImGui::GetID("##grow"), active ? 1.f : 0.f, 22.f);
    const float r = knobR + 1.5f * grow;

    dl->AddRectFilled(ImVec2(tp.x, my - 2.f), ImVec2(tp.x + w, my + 2.f), col::Track, 2.f);
    dl->AddRectFilled(ImVec2(tp.x, my - 2.f), ImVec2(kx, my + 2.f), col::TrackFill, 2.f);
    dl->AddCircleFilled(ImVec2(kx, my + 1.f), r + 2.f, IM_COL32(0, 0, 0, 90), 28);
    dl->AddCircleFilled(ImVec2(kx, my), r, col::Knob, 28);

    ImGui::PopID();
    return changed;
}

// ---------------------------------------------------------------------------------------------
// buttons

bool Button(const char* id, const char* text, ButtonStyle style, Icon icon, float width) {
    const Fonts& f = GetFonts();
    ImGui::PushID(id);
    ImDrawList* dl = ImGui::GetWindowDrawList();
    const float w = width > 0.f ? width : ImGui::CalcItemWidth();
    const float h = 42.f;
    const ImVec2 p = ImGui::GetCursorScreenPos();

    const bool clicked = ImGui::InvisibleButton("##btn", ImVec2(w, h));
    const bool held = ImGui::IsItemActive();
    const float press = Animate(ImGui::GetID("##press"), held ? 1.f : 0.f, 30.f);

    const bool primary = style == ButtonStyle::Primary;
    const ImU32 bg = primary ? LerpColor(col::BtnPrimary, col::BtnPrimaryDown, press)
                             : LerpColor(col::BtnSecondary, col::BtnSecondaryDown, press);
    const ImU32 fg = primary ? col::BtnPrimaryText : col::Text;
    const float inset = press * 1.5f;
    const ImVec2 a(p.x + inset, p.y + inset);
    const ImVec2 b(p.x + w - inset, p.y + h - inset);
    dl->AddRectFilled(a, b, bg, 12.f);
    if (!primary) dl->AddRect(a, b, col::BtnSecondaryEdge, 12.f, 0, 1.f);

    const float iconSize = 15.f;
    const float gap = 8.f;
    const float tw = TextWidth(f.bodyBold, text);
    const float total = iconSize + gap + tw;
    const float sx = p.x + (w - total) * 0.5f;
    const float cy = p.y + h * 0.5f;
    DrawIcon(dl, icon, ImVec2(sx + iconSize * 0.5f, cy), iconSize, fg);
    TextAt(dl, f.bodyBold, ImVec2(sx + iconSize + gap, cy - FontHeight(f.bodyBold) * 0.5f), fg, text);

    ImGui::PopID();
    return clicked;
}

bool NavItem(const char* id, const char* label, Icon icon, bool selected, bool compact) {
    const Fonts& f = GetFonts();
    ImGui::PushID(id);
    ImDrawList* dl = ImGui::GetWindowDrawList();
    const float w = ImGui::CalcItemWidth();
    const float h = 38.f;
    const ImVec2 p = ImGui::GetCursorScreenPos();
    const ImVec2 q(p.x + w, p.y + h);

    const bool clicked = ImGui::InvisibleButton("##nav", ImVec2(w, h));
    const bool held = ImGui::IsItemActive();
    const float sel = Animate(ImGui::GetID("##sel"), selected ? 1.f : 0.f, 16.f);

    const float bgAlpha = std::max(sel, held ? 0.6f : 0.f);
    if (bgAlpha > 0.01f) dl->AddRectFilled(p, q, WithAlpha(col::NavSelectedBg, bgAlpha), 12.f);
    if (sel > 0.01f) dl->AddRect(p, q, WithAlpha(col::NavSelectedBorder, sel), 12.f, 0, 1.f);

    const ImU32 fg = LerpColor(col::TextDim, col::Text, sel);
    const float cy = p.y + h * 0.5f;
    if (compact) {
        DrawIcon(dl, icon, ImVec2(p.x + w * 0.5f, cy), 16.f, fg);
    } else {
        DrawIcon(dl, icon, ImVec2(p.x + 22.f, cy), 16.f, fg);
        TextAt(dl, f.bodyBold, ImVec2(p.x + 42.f, cy - FontHeight(f.bodyBold) * 0.5f), fg, label);
        if (sel > 0.01f) {
            const ImU32 chev = WithAlpha(col::TextFaint, sel);
            dl->PathClear();
            dl->PathLineTo(ImVec2(q.x - 17.f, cy - 4.f));
            dl->PathLineTo(ImVec2(q.x - 13.f, cy));
            dl->PathLineTo(ImVec2(q.x - 17.f, cy + 4.f));
            dl->PathStroke(chev, 0, 1.5f);
        }
    }
    ImGui::PopID();
    return clicked;
}

// ---------------------------------------------------------------------------------------------
// stat card

void StatCard(const char* id, Icon icon, const char* label, const char* value) {
    const Fonts& f = GetFonts();
    ImGui::PushID(id);
    ImDrawList* dl = ImGui::GetWindowDrawList();
    const float w = ImGui::CalcItemWidth();
    const float h = 56.f;
    const ImVec2 p = ImGui::GetCursorScreenPos();
    const ImVec2 q(p.x + w, p.y + h);
    ImGui::Dummy(ImVec2(w, h));

    dl->AddRectFilled(p, q, col::CardBg, 14.f);
    dl->AddRect(p, q, col::CardBorder, 14.f, 0, 1.f);

    const ImVec2 t0(p.x + 10.f, p.y + 10.f);
    const ImVec2 t1(t0.x + 36.f, t0.y + 36.f);
    dl->AddRectFilled(t0, t1, col::NavSelectedBg, 10.f);
    dl->AddRect(t0, t1, col::CardBorder, 10.f, 0, 1.f);
    DrawIcon(dl, icon, ImVec2((t0.x + t1.x) * 0.5f, (t0.y + t1.y) * 0.5f), 16.f, col::Text);

    std::string upper(label);
    for (char& ch : upper) ch = static_cast<char>(std::toupper(static_cast<unsigned char>(ch)));
    dl->PushClipRect(p, q, true);
    ImGui::PushFont(f.label);
    SpacedText(dl, ImVec2(p.x + 56.f, p.y + 11.f), col::TextDim, upper.c_str(), 1.0f);
    ImGui::PopFont();
    TextAt(dl, f.bodyBold, ImVec2(p.x + 56.f, p.y + 11.f + FontHeight(f.label) + 3.f), col::Text, value);
    dl->PopClipRect();

    ImGui::PopID();
}

// ---------------------------------------------------------------------------------------------
// text field (system keyboard is driven by the platform layer through io.WantTextInput)

bool TextField(const char* id, const char* caption, char* buffer, std::size_t capacity,
               const char* hint, bool password) {
    const Fonts& f = GetFonts();
    ImGui::PushID(id);

    ImGui::PushFont(f.caption);
    ImGui::PushStyleColor(ImGuiCol_Text, col::TextDim);
    ImGui::TextUnformatted(caption);
    ImGui::PopStyleColor();
    ImGui::PopFont();
    Gap(6.f);

    const bool focused = ImGui::GetActiveID() == ImGui::GetID("##in");

    ImGui::PushFont(f.body);
    ImGui::PushStyleVar(ImGuiStyleVar_FramePadding, ImVec2(14.f, 15.f));
    ImGui::PushStyleVar(ImGuiStyleVar_FrameRounding, 10.f);
    ImGui::PushStyleVar(ImGuiStyleVar_FrameBorderSize, 1.f);
    ImGui::PushStyleColor(ImGuiCol_FrameBg, col::InputBg);
    ImGui::PushStyleColor(ImGuiCol_Border, focused ? col::InputBorderFocus : col::InputBorder);

    const ImGuiInputTextFlags flags = password ? ImGuiInputTextFlags_Password : ImGuiInputTextFlags_None;
    const bool changed = ImGui::InputTextWithHint("##in", hint, buffer, capacity, flags);
    const bool active = ImGui::IsItemActive();

    ImGui::PopStyleColor(2);
    ImGui::PopStyleVar(3);
    ImGui::PopFont();

    if (active) {
        Frame().out.lockScroll = true;
        if (Frame().in.keyboardHeight > 0.f) ImGui::SetScrollHereY(0.6f);
    }

    ImGui::PopID();
    return changed;
}

// ---------------------------------------------------------------------------------------------
// frame-time graph and console card

void FrameGraph(const float* samples, int count, float height) {
    const Fonts& f = GetFonts();
    ImDrawList* dl = ImGui::GetWindowDrawList();
    const float w = ImGui::CalcItemWidth();
    const ImVec2 p = ImGui::GetCursorScreenPos();
    const ImVec2 q(p.x + w, p.y + height);
    ImGui::Dummy(ImVec2(w, height));

    dl->AddRectFilled(p, q, col::CardBg, 14.f);
    dl->AddRect(p, q, col::CardBorder, 14.f, 0, 1.f);

    const FrameStats st = ComputeFrameStats(samples, count);
    char head[96];
    std::snprintf(head, sizeof head, "AVG %.1f   MIN %.1f   MAX %.1f  MS", st.avg, st.min, st.max);
    ImGui::PushFont(f.label);
    SpacedText(dl, ImVec2(p.x + 14.f, p.y + 10.f), col::TextDim, head, 0.6f);
    ImGui::PopFont();

    const ImVec2 a(p.x + 14.f, p.y + 34.f);
    const ImVec2 b(q.x - 14.f, q.y - 12.f);
    const float yMax = std::max(20.f, st.max * 1.15f);
    auto yFor = [&](float ms) { return b.y - (b.y - a.y) * Clamp01(ms / yMax); };

    const float guides[2] = {8.3f, 16.7f};
    const char* guideText[2] = {"8.3", "16.7"};
    for (int g = 0; g < 2; ++g) {
        const float y = yFor(guides[g]);
        for (float x = a.x; x < b.x; x += 8.f) dl->AddLine(ImVec2(x, y), ImVec2(std::min(x + 3.f, b.x), y), col::Divider, 1.f);
        TextAt(dl, f.caption, ImVec2(b.x - TextWidth(f.caption, guideText[g]), y - FontHeight(f.caption) - 1.f),
               col::TextFaint, guideText[g]);
    }

    if (count >= 2 && samples != nullptr) {
        dl->PathClear();
        const float stepX = (b.x - a.x) / static_cast<float>(count - 1);
        for (int i = 0; i < count; ++i) {
            const float v = std::isfinite(samples[i]) && samples[i] >= 0.f ? samples[i] : 0.f;
            dl->PathLineTo(ImVec2(a.x + stepX * static_cast<float>(i), yFor(v)));
        }
        dl->PathStroke(col::Text, 0, 1.6f);
    }
}

}  // namespace ui
