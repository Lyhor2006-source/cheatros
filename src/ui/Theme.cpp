#include "ui/Theme.h"

#include <cstdio>

namespace ui {

namespace {

Fonts g_fonts;

bool FileReadable(const char* path) {
    if (path == nullptr || path[0] == '\0') return false;
    std::FILE* fp = std::fopen(path, "rb");
    if (fp == nullptr) return false;
    std::fclose(fp);
    return true;
}

ImVec4 V(ImU32 c) { return ImGui::ColorConvertU32ToFloat4(c); }

}  // namespace

Fonts& GetFonts() { return g_fonts; }

void LoadFonts(ImGuiIO& io, float pixelScale, const char* regularTtfPath, const char* boldTtfPath) {
    const float s = pixelScale >= 1.f ? pixelScale : 1.f;
    io.FontGlobalScale = 1.f / s;

    const bool haveRegular = FileReadable(regularTtfPath);
    const bool haveBold = FileReadable(boldTtfPath);

    auto make = [&](const char* path, bool have, float px) -> ImFont* {
        if (have) {
            ImFontConfig cfg;
            cfg.OversampleH = 1;
            cfg.OversampleV = 1;
            cfg.PixelSnapH = false;
            if (ImFont* f = io.Fonts->AddFontFromFileTTF(path, px * s, &cfg)) return f;
        }
        ImFontConfig cfg;
        cfg.SizePixels = px * s;
        return io.Fonts->AddFontDefault(&cfg);
    };

    g_fonts.body = make(regularTtfPath, haveRegular, 13.f);
    g_fonts.bodyBold = make(boldTtfPath, haveBold, 13.f);
    g_fonts.label = make(boldTtfPath, haveBold, 10.5f);
    g_fonts.caption = make(regularTtfPath, haveRegular, 11.f);
    g_fonts.custom = haveRegular && haveBold;
    io.FontDefault = g_fonts.body;
}

void ApplyStyle() {
    ImGuiStyle& s = ImGui::GetStyle();
    s = ImGuiStyle();

    s.WindowPadding = ImVec2(0.f, 0.f);
    s.FramePadding = ImVec2(14.f, 15.f);
    s.ItemSpacing = ImVec2(0.f, 0.f);
    s.ItemInnerSpacing = ImVec2(8.f, 0.f);
    s.TouchExtraPadding = ImVec2(4.f, 4.f);

    s.WindowRounding = 18.f;
    s.ChildRounding = 0.f;
    s.FrameRounding = 10.f;
    s.ScrollbarRounding = 2.f;
    s.ScrollbarSize = 4.f;

    s.WindowBorderSize = 1.f;
    s.ChildBorderSize = 0.f;
    s.FrameBorderSize = 1.f;

    s.AntiAliasedLines = true;
    s.AntiAliasedFill = true;

    ImVec4* c = s.Colors;
    c[ImGuiCol_Text] = V(col::Text);
    c[ImGuiCol_TextDisabled] = V(col::TextFaint);
    c[ImGuiCol_WindowBg] = V(col::Window);
    c[ImGuiCol_ChildBg] = ImVec4(0.f, 0.f, 0.f, 0.f);
    c[ImGuiCol_PopupBg] = V(col::CardBg);
    c[ImGuiCol_Border] = V(col::PanelBorder);
    c[ImGuiCol_BorderShadow] = ImVec4(0.f, 0.f, 0.f, 0.f);
    c[ImGuiCol_FrameBg] = V(col::InputBg);
    c[ImGuiCol_FrameBgHovered] = V(col::InputBg);
    c[ImGuiCol_FrameBgActive] = V(col::InputBg);
    c[ImGuiCol_ScrollbarBg] = ImVec4(0.f, 0.f, 0.f, 0.f);
    c[ImGuiCol_ScrollbarGrab] = ImVec4(0.30f, 0.30f, 0.33f, 0.85f);
    c[ImGuiCol_ScrollbarGrabHovered] = ImVec4(0.40f, 0.40f, 0.44f, 1.f);
    c[ImGuiCol_ScrollbarGrabActive] = ImVec4(0.50f, 0.50f, 0.55f, 1.f);
    c[ImGuiCol_TextSelectedBg] = ImVec4(0.f, 0.48f, 1.f, 0.40f);
}

}  // namespace ui
