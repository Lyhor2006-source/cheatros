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
static constexpr ImU32 kColAimLine      = IM_COL32(48, 245, 92, 255);
static constexpr ImU32 kColAimOutline   = IM_COL32(0, 0, 0, 185);
static constexpr ImU32 kColFov          = 0xB4412DEB;
static constexpr ImU32 kColCrosshair    = IM_COL32(255, 0, 0, 255);

static ImU32 TeamAccentColor(int teamId, bool isBot, bool isKnocked) {
    if (isKnocked) return kColKnocked;
    if (isBot) return kColBot;
    static constexpr ImU32 kPalette[] = {
        IM_COL32(168, 128, 255, 255), // violet
        IM_COL32(255, 92, 108, 255),  // coral red
        IM_COL32(96, 188, 255, 255),  // sky blue
        IM_COL32(255, 178, 72, 255),  // amber
        IM_COL32(92, 232, 168, 255),  // mint
        IM_COL32(255, 118, 214, 255), // pink
        IM_COL32(154, 226, 86, 255),  // lime
        IM_COL32(255, 134, 88, 255),  // tangerine
    };
    const unsigned idx = static_cast<unsigned>(teamId < 0 ? -teamId : teamId) % (sizeof(kPalette) / sizeof(kPalette[0]));
    return kPalette[idx];
}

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
                const ImU32 boxCol = TeamAccentColor(e.teamId, e.isBot, e.isKnocked);
                if (cfg.espBoxStyle == static_cast<int>(BoxStyle::CornerBox)) {
                    DrawCornerBox(drawList, boxX, boxY, boxW, boxH, IM_COL32(0, 0, 0, 180), 3.0f);
                    DrawCornerBox(drawList, boxX, boxY, boxW, boxH, boxCol, 1.6f);
                } else {
                    drawList->AddRect(ImVec2(boxX, boxY), ImVec2(boxX + boxW, boxY + boxH), IM_COL32(0, 0, 0, 175), 5.0f, 0, 3.0f);
                    drawList->AddRect(ImVec2(boxX, boxY), ImVec2(boxX + boxW, boxY + boxH), boxCol, 5.0f, 0, 1.5f);
                }
            }

            if (cfg.espSkeleton && e.bones.size() >= 16) {
                for (const auto& pair : kSkelPairs) {
                    const auto& a = e.bones[pair[0]];
                    const auto& b = e.bones[pair[1]];
                    if (a.valid && b.valid) {
                        drawList->AddLine(ImVec2(a.x, a.y), ImVec2(b.x, b.y), IM_COL32(0, 0, 0, 210), 3.6f);
                        drawList->AddLine(ImVec2(a.x, a.y), ImVec2(b.x, b.y), IM_COL32(255, 255, 255, 255), 1.8f);
                    }
                }
                if (e.bones[0].valid) {
                    const float headR = std::clamp(boxH * 0.11f, 3.5f, 10.0f);
                    const ImVec2 hp(e.bones[0].x, e.bones[0].y);
                    drawList->AddCircle(hp, headR, IM_COL32(0, 0, 0, 220), 20, 3.8f);
                    drawList->AddCircle(hp, headR, IM_COL32(255, 255, 255, 255), 20, 1.8f);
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
                const float meters = e.distance * 0.1f;
                const char* displayName = e.isBot ? "AI" : (e.name.empty() ? "Enemy" : e.name.c_str());
                char distBuf[24];
                std::snprintf(distBuf, sizeof(distBuf), "%.0fm", meters);

                const ImU32 accent = TeamAccentColor(e.teamId, e.isBot, e.isKnocked);
                const ImVec2 nameSz = cfg.espPlayerName ? ImGui::CalcTextSize(displayName) : ImVec2(0.0f, 0.0f);
                const ImVec2 distSz = cfg.espDistance ? ImGui::CalcTextSize(distBuf) : ImVec2(0.0f, 0.0f);
                const float textH = std::max(nameSz.y, distSz.y);
                const float gap = (cfg.espPlayerName && cfg.espDistance) ? 7.0f : 0.0f;
                const float barW = 3.0f;
                const float barGap = 6.0f;
                const float padX = 7.0f;
                const float padY = 4.0f;
                const float pillW = padX + barW + barGap + nameSz.x + gap + distSz.x + padX;
                const float pillH = textH + padY * 2.0f;
                const float px = centerX - pillW * 0.5f;
                const float py = boxY - pillH - 6.0f;

                drawList->AddRectFilled(ImVec2(px, py), ImVec2(px + pillW, py + pillH), IM_COL32(14, 15, 20, 215), 7.0f);
                drawList->AddRect(ImVec2(px, py), ImVec2(px + pillW, py + pillH), IM_COL32(255, 255, 255, 26), 7.0f, 0, 1.0f);

                // Left team-colored accent bar
                drawList->AddRectFilled(ImVec2(px + padX, py + padY + 1.0f),
                                        ImVec2(px + padX + barW, py + pillH - padY - 1.0f),
                                        accent, 1.5f);

                float tx = px + padX + barW + barGap;
                const float ty = py + (pillH - textH) * 0.5f;
                if (cfg.espPlayerName) {
                    drawList->AddText(ImVec2(tx, ty), IM_COL32(244, 246, 250, 255), displayName);
                    tx += nameSz.x + gap;
                }
                if (cfg.espDistance) {
                    drawList->AddText(ImVec2(tx, ty), accent, distBuf);
                }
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
        drawList->AddLine(ImVec2(cx, cy), bestAimPt, kColAimOutline, 3.8f);
        drawList->AddLine(ImVec2(cx, cy), bestAimPt, kColAimLine, 2.0f);
        drawList->AddCircleFilled(ImVec2(cx, cy), 5.0f, kColAimLine, 16);
        drawList->AddCircle(bestAimPt, 5.5f, kColAimOutline, 16, 3.2f);
        drawList->AddCircle(bestAimPt, 5.5f, kColAimLine, 16, 1.8f);
    }

    if (cfg.settingsCrosshair) {
        RenderScreenCrosshair(screenW, screenH, drawList);
    }

    RenderFOVCircle(cx, cy, drawList, cfg);
}

} // namespace Poseidon
