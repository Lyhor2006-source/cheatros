#include "CheatConfig.h"
#include <cassert>
#include <cstdio>
#include <sstream>

static double slot(const Poseidon::CheatConfig& cfg, int index) {
    std::istringstream stream(cfg.serializeAimCfg(400, 300, 1, 1, 1797372000.125));
    double value = 0;
    for (int i = 0; i <= index; ++i) assert(stream >> value);
    return value;
}

int main() {
    Poseidon::CheatConfig cfg;
    assert(slot(cfg, 79) == 0.0);
    cfg.grenadeWarning = true;
    assert(slot(cfg, 79) == 1.0);
    cfg.grenadeWarning = false;
    assert(slot(cfg, 79) == 0.0);
    std::puts("Grenade warning config slot 79 round-trips cleanly");
}
