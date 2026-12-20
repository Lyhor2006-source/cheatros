#pragma once

#include "CheatConfig.h"
#include <memory>
#include <string>

namespace Poseidon {

class PythonBridge {
public:
    static PythonBridge& Instance();

    void Start();
    void Stop();

    void UpdateScreenMetrics(float width, float height, float scaleX, float scaleY);

    std::shared_ptr<const EspSnapshot> GetLatestSnapshot() const;
    std::shared_ptr<const LootSnapshot> GetLatestLoot() const;

    std::string GetStatus() const;

private:
    PythonBridge() = default;
    void WorkerLoop();
    bool BootstrapSupportScript();
    void WriteAimConfig(const CheatConfig& cfg, float screenW, float screenH, float scaleX, float scaleY);
    void ReadSurfaceData(float screenW, float screenH, float scaleX, float scaleY);
    void ReadLootData(float screenW, float screenH, float scaleX, float scaleY);

    std::string workDir_;
    bool running_ = false;
    bool injected_ = false;
    float screenW_ = 0.0f;
    float screenH_ = 0.0f;
    float scaleX_ = 1.0f;
    float scaleY_ = 1.0f;
    std::shared_ptr<const EspSnapshot> latestSnap_;
    std::shared_ptr<const LootSnapshot> latestLoot_;
    std::string status_ = "Idle";
};

} // namespace Poseidon
