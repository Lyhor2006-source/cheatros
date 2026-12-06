// C++17; smoke_scope_controls.cpp; portable; scope update/restore regression.
#include "ScopeControls.h"
#include <cassert>
#include <iostream>
#include <limits>

int main() {
    uint32_t value = 1280;
    bool readable = true, writable = true;
    ScopeControls::Controller<uint32_t> scope(
        [&](uintptr_t address, uint32_t& out) { if (!readable || address != 1) return false; out = value; return true; },
        [&](uintptr_t address, uint32_t next) { if (!writable || address != 1) return false; value = next; return true; });
    assert(scope.apply({1, 1, 2}, 1280, ScopeControls::scope_id(0)) == 1);
    assert(value == 1271 && scope.count() == 1);
    const uint32_t expected[] = {1271, 1273, 1274, 1275};
    for (int option = 0; option < 4; ++option) {
        assert(scope.update(ScopeControls::scope_id(static_cast<float>(option))) == 1);
        assert(value == expected[option]);
    }
    assert(scope.restore() == 1 && value == 1280 && scope.count() == 0);
    assert(scope.apply({1}, 1280, 1275) == 1);
    value = 999; // Another owner must not be overwritten by a setting change.
    assert(scope.update(1271) == 0 && scope.count() == 0 && value == 999);
    assert(scope.apply({1}, 1280, 1275) == 0);
    value = 1280;
    assert(scope.apply({1}, 1280, 1273) == 1);
    writable = false;
    assert(scope.update(1274) == 0 && value == 1273);
    assert(scope.restore() == 0 && scope.count() == 1);
    writable = true; readable = false;
    assert(scope.restore() == 0 && scope.count() == 1);
    readable = true;
    assert(scope.restore() == 1 && value == 1280);
    assert(scope.apply({1}, 1280, 1274) == 1);
    value = 222;
    assert(scope.restore() == 0 && value == 222 && scope.count() == 0);

    double height = 19.4;
    ScopeControls::Controller<double> elevation(
        [&](uintptr_t, double& out) { out = height; return true; },
        [&](uintptr_t, double next) { height = next; return true; });
    assert(elevation.apply({3}, 19.4, ScopeControls::height(95)) == 1 && height == 95);
    assert(elevation.update(ScopeControls::height(50)) == 1 && height == 50);
    assert(elevation.restore() == 1 && height == 19.4);
    assert(ScopeControls::scope_id(-5) == 1271 && ScopeControls::scope_id(100) == 1275);
    assert(ScopeControls::scope_id(std::numeric_limits<float>::quiet_NaN()) == 1271);
    assert(ScopeControls::height(-1) == 19.4f && ScopeControls::height(1000) == 95.0f);
    assert(ScopeControls::height(std::numeric_limits<float>::infinity()) == 19.4f);
    std::cout << "Scope controls: choices, live updates, original restoration, ownership, failures and bounds passed\n";
}
