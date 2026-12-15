#include "ESPRenderer.h"
#include "imgui.h"

#include <algorithm>
#include <cfloat>
#include <cmath>
#include <cstdio>

namespace Poseidon {

static constexpr ImU32 kColEnemyVis     = IM_COL32(255, 72, 72, 255);
static constexpr ImU32 kColEnemyHidden  = IM_COL32(255, 190, 50, 255);
static constexpr ImU32 kColBot          = IM_COL32(90, 200, 255, 255);
static constexpr ImU32 kColKnocked      = IM_COL32(180, 180, 180, 220);
static constexpr ImU32 kColAimLine      = IM_COL32(110, 172, 255, 230);
static constexpr ImU32 kColFov          = 0xB4412DEB;
static constexpr ImU32 kColCrosshair    = IM_COL32(255, 0, 0, 255);

static constexpr int kSkelPairs[][2] = {
    {0, 1}, {1, 2}, {2, 3},
    {1, 4}, {4, 6}, {6, 8},
    {1, 5}, {5, 7}, {7, 9},
    {3, 10}, {10, 12}, {12, 14},
    {3, 11}, {11, 13}, {13, 15},
};

static void DrawCornerBox(ImDrawList* dl, float x, float y, float w, float h, ImU32 col, float thickness) {
    const float cx = w * 0.25f;
    const float cy = h * 0.25f;
    dl->AddLine(ImVec2(x, y), ImVec2(x + cx, y), col, thickness);
    dl->AddLine(ImVec2(x, y), ImVec2(x, y + cy), col, thickness);
    dl->AddLine(ImVec2(x + w, y), ImVec2(x + w - cx, y), col, thickness);
    dl->AddLine(ImVec2(x + w, y), ImVec2(x + w, y + cy), col, thickness);
    dl->AddLine(ImVec2(x, y + h), ImVec2(x + cx, y + h), col, thickness);
    dl->AddLine(ImVec2(x, y + h), ImVec2(x, y + h - cy), col, thickness);
    dl->AddLine(ImVec2(x + w, y + h), ImVec2(x + w - cx, y + h), col, thickness);
    dl->AddLine(ImVec2(x + w, y + h), ImVec2(x + w, y + h - cy), col, thickness);
}

void RenderScreenCrosshair(float screenW, float screenH, ImDrawList* drawList) {
    if (!drawList) return;
    const float cx = screenW * 0.5f;
    const float cy = screenH * 0.5f;
    drawList->AddLine(ImVec2(cx - 7.0f, cy), ImVec2(cx + 7.0f, cy), kColCrosshair, 1.5f);
    drawList->AddLine(ImVec2(cx, cy - 7.0f), ImVec2(cx, cy + 7.0f), kColCrosshair, 1.5f);
}

void RenderFOVCircle(float centerX, float centerY, ImDrawList* drawList, const CheatConfig& cfg) {
    if (!drawList || !cfg.aimShowFovCircle) return;
    if (!cfg.aimMaster && !cfg.aimSilent && !cfg.aimSilent360) return;
    drawList->AddCircle(ImVec2(centerX, centerY), cfg.aimFovRadius, kColFov, 64, 1.2f);
}

void RenderESPOverlay(float screenW, float screenH, ImDrawList* drawList,
                      const EspSnapshot& snap, const CheatConfig& cfg) {
    if (!drawList || screenW <= 0.0f || screenH <= 0.0f) return;

    const float cx = screenW * 0.5f;
    const float cy = screenH * 0.5f;
    float bestAimDist = cfg.aimFovRadius;
    ImVec2 bestAimPt(0.0f, 0.0f);
    bool hasAimTarget = false;

    if (cfg.espMaster || cfg.aimShowLine) {
        int enemyCount = 0;
        int botCount = 0;

        ImVec2 lineStart(cx, 0.0f);
        switch (static_cast<LineOrigin>(cfg.espLineOrigin)) {
            case LineOrigin::Top:         lineStart = ImVec2(cx, 0.0f); break;
            case LineOrigin::Crosshair:   lineStart = ImVec2(cx, cy); break;
            case LineOrigin::Bottom:      lineStart = ImVec2(cx, screenH); break;
            case LineOrigin::FloatingBar: lineStart = ImVec2(cx, std::clamp(cfg.espLineHeight, 20.0f, screenH - 20.0f)); break;
        }

        for (const auto& e : snap.entities) {
            if (!e.isEnemy) continue;
            if (cfg.espHideBots && e.isBot) continue;
            if (cfg.espRange > 0.0f && (e.distance * 0.1f) > cfg.espRange) continue;

            if (e.isBot) botCount++;
            else enemyCount++;

            if (cfg.aimShowLine && e.onScreen && (cfg.aimMaster || cfg.aimSilent || cfg.aimSilent360)) {
                if ((!cfg.aimIgnoreKnocked || !e.isKnocked) && (!cfg.aimVisibleCheck || e.isVisible)) {
                    const float dx = e.headX - cx;
                    const float dy = e.headY - cy;
                    const float d = std::sqrt(dx * dx + dy * dy);
                    if (d <= bestAimDist) {
                        bestAimDist = d;
                        bestAimPt = ImVec2(e.headX, e.headY);
                        hasAimTarget = true;
                    }
                }
            }

            if (!cfg.espMaster) continue;

            ImU32 col = e.isKnocked ? kColKnocked
                      : e.isBot     ? kColBot
                      : e.isVisible ? kColEnemyVis
                                    : kColEnemyHidden;

            if (!e.onScreen) {
                if (cfg.espEdgeArrows) {
                    const float s = std::sin(e.offscreenAngleRad);
                    const float c = std::cos(e.offscreenAngleRad);
                    const float rx = screenW * 0.42f;
                    const float ry = screenH * 0.42f;
                    ImVec2 tip(cx + s * rx, cy - c * ry);
                    const float ang = std::atan2(tip.y - cy, tip.x - cx);
                    ImVec2 p1(tip.x - std::cos(ang - 0.45f) * 14.0f,
                              tip.y - std::sin(ang - 0.45f) * 14.0f);
                    ImVec2 p2(tip.x - std::cos(ang + 0.45f) * 14.0f,
                              tip.y - std::sin(ang + 0.45f) * 14.0f);
                    drawList->AddTriangleFilled(tip, p1, p2, col);
                }
                continue;
            }

            float boxH = std::max(14.0f, std::fabs(e.footY - e.headY));
            float boxW = boxH * 0.55f;
            float centerX = (e.headX + e.footX) * 0.5f;
            float boxX = centerX - boxW * 0.5f;
            float boxY = std::min(e.headY, e.footY);

            if (cfg.espLines) {
                drawList->AddLine(lineStart, ImVec2(centerX, boxY), col, 1.0f);
            }

            if (cfg.espShowBox) {
                if (cfg.espBoxStyle == static_cast<int>(BoxStyle::CornerBox)) {
                    DrawCornerBox(drawList, boxX, boxY, boxW, boxH, col, 1.5f);
                } else {
                    drawList->AddRect(ImVec2(boxX, boxY), ImVec2(boxX + boxW, boxY + boxH), col, 0.0f, 0, 1.5f);
                }
            }

            if (cfg.espSkeleton && e.bones.size() >= 16) {
                for (const auto& pair : kSkelPairs) {
                    const auto& a = e.bones[pair[0]];
                    const auto& b = e.bones[pair[1]];
                    if (a.valid && b.valid) {
                        drawList->AddLine(ImVec2(a.x, a.y), ImVec2(b.x, b.y), IM_COL32(255, 255, 255, 225), 1.3f);
                    }
                }
            }

            if (cfg.espHealthBar && e.maxHp > 0) {
                float frac = std::clamp(static_cast<float>(e.hp) / static_cast<float>(e.maxHp), 0.0f, 1.0f);
                float barX = boxX - 6.0f;
                drawList->AddRectFilled(ImVec2(barX, boxY), ImVec2(barX + 3.0f, boxY + boxH), IM_COL32(0, 0, 0, 160));
                ImU32 hpCol = IM_COL32(static_cast<int>((1.0f - frac) * 255),
                                       static_cast<int>(frac * 255), 40, 255);
                drawList->AddRectFilled(ImVec2(barX, boxY + boxH * (1.0f - frac)),
                                        ImVec2(barX + 3.0f, boxY + boxH), hpCol);
            }

            if (cfg.espPlayerName || cfg.espDistance) {
                char label[96];
                float meters = e.distance * 0.1f;
                const char* displayName = e.isBot ? "AI" : (e.name.empty() ? "Enemy" : e.name.c_str());
                if (cfg.espPlayerName && cfg.espDistance) {
                    std::snprintf(label, sizeof(label), "%s  %.0fm", displayName, meters);
                } else if (cfg.espPlayerName) {
                    std::snprintf(label, sizeof(label), "%s", displayName);
                } else {
                    std::snprintf(label, sizeof(label), "%.0fm", meters);
                }
                ImVec2 ts = ImGui::CalcTextSize(label);
                ImVec2 pos(boxX + (boxW - ts.x) * 0.5f, boxY - ts.y - 4.0f);
                drawList->AddText(ImVec2(pos.x + 1.0f, pos.y + 1.0f), IM_COL32(0, 0, 0, 220), label);
                drawList->AddText(pos, IM_COL32(255, 255, 255, 255), label);
            }
        }

        if (cfg.espMaster && cfg.espEnemyCount && (enemyCount > 0 || botCount > 0)) {
            char countBuf[64];
            std::snprintf(countBuf, sizeof(countBuf), "ENEMIES: %d  |  AI: %d", enemyCount, botCount);
            ImVec2 ts = ImGui::CalcTextSize(countBuf);
            float padX = 12.0f, padY = 6.0f;
            float x0 = (screenW - ts.x) * 0.5f - padX;
            float y0 = 18.0f;
            drawList->AddRectFilled(ImVec2(x0, y0), ImVec2(x0 + ts.x + padX * 2, y0 + ts.y + padY * 2),
                                    IM_COL32(15, 20, 30, 185), 8.0f);
            drawList->AddText(ImVec2(x0 + padX, y0 + padY), IM_COL32(255, 95, 95, 255), countBuf);
        }
    }

    if (cfg.aimShowLine && hasAimTarget) {
        drawList->AddLine(ImVec2(cx, cy), bestAimPt, kColAimLine, 1.4f);
        drawList->AddCircleFilled(bestAimPt, 3.0f, kColAimLine, 12);
    }

    if (cfg.settingsCrosshair) {
        RenderScreenCrosshair(screenW, screenH, drawList);
    }

    RenderFOVCircle(cx, cy, drawList, cfg);
}

} // namespace Poseidon
