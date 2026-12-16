#include "CheatConfig.h"

#include <algorithm>
#include <iomanip>
#include <limits>
#include <locale>
#include <sstream>

namespace Poseidon {

std::string CheatConfig::serializeAimCfg(float screenW, float screenH, float scaleX, float scaleY, double nowEpochSec) const {
    const float fbW = screenW * std::max(scaleX, 1.0f);
    const float fbH = screenH * std::max(scaleY, 1.0f);

    double c[100] = {0.0};
    c[0]  = aimMaster ? 1.0 : 0.0;
    c[1]  = static_cast<double>(aimTriggerMode);
    c[2]  = static_cast<double>(aimFovRadius);
    c[3]  = aimLock ? 0.0 : static_cast<double>(aimSmoothness);
    c[4]  = aimLock ? 1.0 : static_cast<double>(aimPower);
    c[5]  = aimVisibleCheck ? 1.0 : 0.0;
    c[6]  = aimIgnoreKnocked ? 1.0 : 0.0;
    c[7]  = static_cast<double>(aimBoneMode);
    c[8]  = static_cast<double>(screenW);
    c[9]  = static_cast<double>(screenH);
    c[10] = static_cast<double>(aimDistance);
    c[11] = static_cast<double>((aimSilent || aimSilent360 || aimSilent360Target) ? std::max(10.0f, aimSilentDistance) : aimDistance);
    c[13] = aimSilent ? 1.0 : 0.0;
    c[14] = (aimSilent360 || aimSilent360Target) ? 1.0 : 0.0;
    // Framebuffer & viewport metrics [16..21] expected by _pb_aim_screen
    c[16] = static_cast<double>(fbW);
    c[17] = static_cast<double>(fbH);
    c[18] = 0.0;
    c[19] = 0.0;
    c[20] = static_cast<double>(fbW);
    c[21] = static_cast<double>(fbH);
    c[25] = espHideBots ? 1.0 : 0.0;
    c[26] = (espSkeleton || wantsProtectedXRay()) ? 1.0 : 0.0;
    c[42] = nowEpochSec;
    c[44] = espMaster ? 1.0 : 0.0;
    c[45] = static_cast<double>(aimDistance);
    c[46] = wantsProtectedXRay() ? static_cast<double>(espRange) : 600.0;
    c[47] = (aimSilent || aimSilent360 || aimSilent360Target) ? 1.0 : 0.0;
    c[48] = static_cast<double>(aimSilentTargetId);
    c[54] = 1.0;
    // Native shaders share the captured game surface. Hide mode always uses
    // the overlay, including before a screenshot or recording starts.
    c[68] = (espXRay && !settingsHideInRecordings) ? 1.0 : 0.0;
    c[69] = wantsProtectedXRay() ? 1.0 : 0.0;
    c[99] = 0.0;

    std::ostringstream oss;
    oss.imbue(std::locale::classic());
    // Epoch seconds and entity IDs must survive the text protocol exactly.
    oss << std::setprecision(std::numeric_limits<double>::max_digits10);
    for (int i = 0; i < 100; ++i) {
        if (i > 0) oss << ' ';
        oss << c[i];
    }
    return oss.str();
}

} // namespace Poseidon
