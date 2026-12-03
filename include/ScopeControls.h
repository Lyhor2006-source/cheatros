// C++17; ScopeControls.h; iOS/portable tests; ROS v146 scope settings.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <functional>
#include <vector>

namespace ScopeControls {
inline uint32_t scope_id(float selection) {
    constexpr uint32_t ids[] = {1271, 1273, 1274, 1275};
    const int index = std::isfinite(selection) ? static_cast<int>(std::clamp(selection, 0.0f, 3.0f)) : 0;
    return ids[index];
}
inline float height(float value) {
    return std::isfinite(value) ? std::clamp(value, 19.4f, 95.0f) : 19.4f;
}

template <typename T> class Controller {
public:
    using Read = std::function<bool(uintptr_t, T&)>;
    using Write = std::function<bool(uintptr_t, T)>;
    Controller(Read read, Write write) : read_(read), write_(write) {}
    size_t count() const { return entries_.size(); }
    size_t apply(const std::vector<uintptr_t>& addresses, T original, T value) {
        size_t applied = 0;
        for (auto address : addresses) {
            if (std::any_of(entries_.begin(), entries_.end(), [address](const Entry& e) { return e.address == address; })) continue;
            T current{};
            if (!read_(address, current) || current != original) continue;
            if (!write_(address, value)) continue;
            // Retain ownership even if readback fails, so disable can retry.
            entries_.push_back({address, original, value});
            if (read_(address, current) && current == value) ++applied;
        }
        return applied;
    }
    size_t update(T value) {
        size_t applied = 0;
        for (auto it = entries_.begin(); it != entries_.end();) {
            T current{};
            if (!read_(it->address, current)) { ++it; continue; }
            if (current != it->applied) { it = entries_.erase(it); continue; }
            if (write_(it->address, value)) {
                it->applied = value;
                if (read_(it->address, current) && current == value) ++applied;
            }
            ++it;
        }
        return applied;
    }
    size_t restore() {
        size_t restored = 0;
        for (auto it = entries_.begin(); it != entries_.end();) {
            T current{};
            if (!read_(it->address, current)) { ++it; continue; }
            if (current != it->applied) { it = entries_.erase(it); continue; }
            if (write_(it->address, it->original) && read_(it->address, current) && current == it->original) {
                ++restored;
                it = entries_.erase(it);
            } else { ++it; }
        }
        return restored;
    }
private:
    struct Entry { uintptr_t address; T original; T applied; };
    Read read_;
    Write write_;
    std::vector<Entry> entries_;
};
}
