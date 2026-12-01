#pragma once
#include <cstddef>

#include "imgui.h"

// Custom-drawn, touch-sized widgets. Every widget sizes itself to ImGui::CalcItemWidth(), so the
// layout code controls column width with PushItemWidth(). All label text must be ASCII.

namespace ui {

enum class Icon { Shield, Monitor, Gear, Chip, Pulse, Terminal, Plus, Bars };
enum class ButtonStyle { Primary, Secondary };

void DrawIcon(ImDrawList* dl, Icon icon, ImVec2 center, float size, ImU32 color);

ImU32 LerpColor(ImU32 a, ImU32 b, float t);
ImU32 WithAlpha(ImU32 color, float alpha01);
// Frame-rate independent ease toward target; state is stored per ImGui window under id.
float Animate(ImGuiID id, float target, float ratePerSecond);

void SpacedText(ImDrawList* dl, ImVec2 pos, ImU32 color, const char* asciiText, float spacing);
float SpacedTextWidth(const char* asciiText, float spacing);

void Gap(float height);
void SectionLabel(const char* asciiText);

bool CheckRow(const char* id, const char* title, const char* subtitle, bool* value);
bool SliderPercent(const char* id, const char* label, float* value01);
bool Button(const char* id, const char* text, ButtonStyle style, Icon icon, float width);
bool NavItem(const char* id, const char* label, Icon icon, bool selected, bool compact);
void StatCard(const char* id, Icon icon, const char* label, const char* value);
bool TextField(const char* id, const char* caption, char* buffer, std::size_t capacity,
               const char* hint, bool password);
void FrameGraph(const float* samplesOldestFirst, int count, float height);

}  // namespace ui
