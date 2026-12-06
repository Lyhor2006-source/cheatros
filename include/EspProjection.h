#pragma once

#include "IosUIBridge.h"
#include <algorithm>
#include <cmath>
#include <utility>

namespace EspProjection {

// Coordinate space is declared once per frame. Magnitude cannot identify the
// space of a single point: normalized coordinates can be far outside [0, 1].
inline std::pair<float, float> Map(float x, float y, float width, float height,
                                 float scale, int units) {
    if (units == 1 || (units == 0 && std::fabs(x) <= 2.0f && std::fabs(y) <= 2.0f))
        return {x * width, y * height};
    return {x / std::max(1.0f, scale), y / std::max(1.0f, scale)};
}

inline void Apply(IosUIBridge::OverlayEntity& entity, float fsx, float fsy,
                  float hsx, float hsy, int projected, float px, float py, float pz,
                  const float* view, float width, float height, float scale, int units) {
    const float dx = px - view[3], dy = py - view[4], dz = pz - view[5];
    const float direction2 = view[6]*view[6] + view[7]*view[7] + view[8]*view[8];
    const float depth = dx*view[6] + dy*view[7] + dz*view[8];
    const bool directionKnown = std::isfinite(direction2) && direction2 > 0.000001f &&
                                std::isfinite(depth);
    const bool front = !directionKnown || depth > 0.0f;
    const float yaw = std::atan2(view[6], view[8]);
    entity.offscreenAngleRad = std::atan2(dx, dz) - yaw;

    const auto feet = Map(fsx, fsy, width, height, scale, units);
    const auto head = Map(hsx, hsy, width, height, scale, units);
    const float boxHeight = std::max(8.0f, std::fabs(feet.second - head.second));
    const float center = (feet.first + head.first) * 0.5f;
    entity.minX = center - boxHeight * 0.28f;
    entity.maxX = center + boxHeight * 0.28f;
    entity.minY = std::min(head.second, feet.second);
    entity.maxY = std::max(head.second, feet.second);
    entity.headX = head.first;
    entity.headY = head.second;
    const bool finiteProjection = std::isfinite(fsx) && std::isfinite(fsy) &&
        std::isfinite(hsx) && std::isfinite(hsy) && std::fabs(fsx) < 99990.0f &&
        std::fabs(fsy) < 99990.0f && std::fabs(hsx) < 99990.0f && std::fabs(hsy) < 99990.0f;
    entity.onScreen = projected != 0 && front && finiteProjection &&
        std::isfinite(center) && std::isfinite(entity.minY) && std::isfinite(entity.maxY) &&
        center >= 0.0f && center <= width && entity.maxY >= 0.0f && entity.minY <= height &&
        boxHeight <= height * 2.0f;
    if (!entity.onScreen && projected != 0 && front && finiteProjection) {
        // Preserve vertical exits for valid points in front. Mirrored rear
        // projections must never override the world-space rear bearing.
        entity.offscreenAngleRad = std::atan2(center - width * 0.5f,
            height * 0.5f - (feet.second + head.second) * 0.5f);
    }
}

} // namespace EspProjection
