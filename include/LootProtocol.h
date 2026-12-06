#pragma once
#include "IosUIBridge.h"
#include <cmath>
#include <sstream>

namespace LootProtocol {
inline bool Parse(const std::string& line, IosUIBridge::LootEntry& row, bool& catalog) {
    if (line.size() > 512 || line.size() < 4 || line[1] != '\t') return false;
    catalog = line[0] == 'C';
    if (!catalog && line[0] != 'L') return false;
    std::istringstream in(line.substr(2));
    if (!(in >> row.category >> row.id) || row.category < 0 || row.category > 2 || row.id <= 0 || row.id > 100000000) return false;
    if (!catalog && (!(in >> row.x >> row.y >> row.distance >> row.count) ||
        !std::isfinite(row.x) || !std::isfinite(row.y) || !std::isfinite(row.distance) ||
        row.x < 0 || row.x > 1 || row.y < 0 || row.y > 1 ||
        row.distance < 0 || row.distance > 3000 || row.count < 1 || row.count > 1000000)) return false;
    if (in.get() != '\t' || !std::getline(in, row.label) || row.label.empty() || row.label.size() > 192) return false;
    for (unsigned char c : row.label) if (c < 32 || c == 127) return false;
    return true;
}
}
