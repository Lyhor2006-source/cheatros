
#include "IosUI.h"
#include "imgui_internal.h"
#include <algorithm>
#include <cassert>
#include <cmath>
#include <iostream>
namespace IosUIBridge { UiContext& GetContext() { static UiContext value; return value; } }

struct Backend final : IosUIBridge::IHostBackend {
    std::vector<IosUIBridge::OverlayEntity> players;
    std::vector<IosUIBridge::LootEntry> loot;
    void TickFrame(float,float,float) override {}
    const std::vector<IosUIBridge::OverlayEntity>& GetEntities() override { return players; }
    const std::vector<IosUIBridge::LootEntry>& GetLootEntries(bool) override { return loot; }
    void SetEngineEnabled(bool) override {}
    void SetIpadView(bool,float) override {}
    void ResetAllSettings() override {}
    IosUIBridge::FeatureStatus GetMemoryFeatureStatus(IosUIBridge::MemoryFeature) override { return {}; }
    bool RequestMemoryFeature(IosUIBridge::MemoryFeature,bool,float) override { return false; }
    void SetSpeedMultiplier(float) override {}
    const char* GetMemoryFeatureName(IosUIBridge::MemoryFeature) override { return ""; }
    bool fly=true; float vertical=0; bool GetFlyEnabled() override { return fly; }
    void SetFlyEnabled(bool value) override { fly=value; if(!value) vertical=0; }
void SetFlyVerticalInput(float value) override { vertical=value; }
    bool GetUndergroundEnabled() override { return false; }
    void SetUndergroundEnabled(bool) override {}
    bool GetPlaneFireEnabled() override { return false; }
    void SetPlaneFireEnabled(bool) override {}
    bool HasSavedLocation() override { return false; }
    bool ExecuteTeleportAction(const char*,const char*,int) override { return false; }
    std::vector<IosUIBridge::PickerItemEntry> GetTeleportItems() override { return {}; }
    std::string GetSelectedItemName() override { return {}; }
    void SelectTeleportItem(int) override {}
    bool GetMapTeleportEnabled() override { return false; }
    void SetMapTeleportEnabled(bool) override {}
    std::vector<IosUIBridge::PlayerTargetEntry> GetLockablePlayers() override { return {}; }
    uint64_t GetLockedPlayerId() override { return 0; }
    void SetLockedPlayerId(uint64_t) override {}
    bool IsLockActive(const char*) override { return false; }
    bool GetIgnoreBotsInLock() override { return false; }
    void SetIgnoreBotsInLock(bool) override {}
    int GetSelectedHandSlot() override { return 0; }
    bool IsHandOverrideEnabled() override { return false; }
    void DisableHandOverride() override {}
    bool SelectHandSlot(int) override { return false; }
    const char* GetHandSlotName(int) override { return ""; }
};


namespace IosUI {
int gDraggedHudKind=-1; bool gDragMoved=false;
ImVec2 gDragTouchStart, gDragOrigPos;
int saves=0;
void SaveSettings() { ++saves; }
void PushToast(const char*) {}
ImVec2 GetFeatureIconPos(int,float,float) { return ImVec2(-100,-100); }
ImRect GetIslandTouchRect(float,float) { return ImRect(ImVec2(-100,-100),ImVec2(-90,-90)); }
static bool RectContains(ImVec2 origin, float w, float h, float px, float py) {
    return px >= origin.x && px <= (origin.x + w) && py >= origin.y && py <= (origin.y + h);
}
static ImRect FlyDockRect(float width, float height) {
    const auto& layout = IosUIBridge::GetContext().layout;
    const float travelX = std::max(0.0f, width - 184.0f);
    const float travelY = std::max(0.0f, height - 84.0f);
    const float x = std::isfinite(layout.flyDockX) && layout.flyDockX >= 0.0f
        ? std::clamp(layout.flyDockX, 0.0f, 1.0f) : 0.12f;
    const float y = std::isfinite(layout.flyDockY) && layout.flyDockY >= 0.0f
        ? std::clamp(layout.flyDockY, 0.0f, 1.0f) : 0.30f;
    const ImVec2 pos(8.0f + travelX * x, 8.0f + travelY * y);
    return ImRect(pos, ImVec2(pos.x + 168.0f, pos.y + 68.0f));
}
static ImRect FlyControlRect(int index, float width, float height) {
    const ImVec2 pos = FlyDockRect(width, height).Min;
    if (index == 3) return ImRect(ImVec2(pos.x + 66.0f, pos.y + 6.0f),
                                  ImVec2(pos.x + 102.0f, pos.y + 62.0f));
    const ImVec2 start(pos.x + 6.0f + index * 100.0f, pos.y + 6.0f);
    return ImRect(start, ImVec2(start.x + 56.0f, start.y + 56.0f));
}
bool IsPointInMenuOrFloatingHUD(float x, float y, float viewW, float viewH) {
    const auto& ctx = IosUIBridge::GetContext();
    const auto& layout = ctx.layout;

    if (ctx.backend && ctx.backend->GetFlyEnabled() && !layout.menuOpen) {
        for (int i : {0, 1, 3}) {
            if (FlyControlRect(i, viewW, viewH).Contains(ImVec2(x, y))) return true;
        }
    }

    // A combo may extend beyond the main panel. Route its touches (and the
    // outside tap that dismisses it) to ImGui rather than to the game.
    if (layout.menuOpen && ImGui::IsPopupOpen(nullptr,
            ImGuiPopupFlags_AnyPopupId | ImGuiPopupFlags_AnyPopupLevel)) {
        return true;
    }

    if (layout.menuOpen &&
        x >= layout.menuPosX && x <= layout.menuPosX + layout.menuWidth &&
        y >= layout.menuPosY && y <= layout.menuPosY + layout.menuHeight) {
        return true;
    }

    if (false && layout.showFeatureIcons && !layout.menuOpen) {
        for (int i = 0; i < 2; ++i) {
            if (RectContains(GetFeatureIconPos(i, viewW, viewH), 94.0f, 30.0f, x, y)) return true;
        }
    }

    if (ctx.esp.playerCount && GetIslandTouchRect(viewW, viewH).Contains(ImVec2(x, y))) {
        return true;
    }

    return false;
}
void OnTouchBegan(float x, float y, float viewW, float viewH) {
    auto& ctx = IosUIBridge::GetContext();
    auto& layout = ctx.layout;
    gDraggedHudKind = -1;
    gDragMoved = false;
    gDragTouchStart = ImVec2(x, y);

    if (ctx.backend && ctx.backend->GetFlyEnabled() && !layout.menuOpen) {
        for (int i : {0, 1, 3}) {
            if (!FlyControlRect(i, viewW, viewH).Contains(ImVec2(x, y))) continue;
            if (i == 3) {
                gDraggedHudKind = 33;
                gDragOrigPos = FlyDockRect(viewW, viewH).Min;
                ctx.backend->SetFlyVerticalInput(0.0f);
            }
            else {
                gDraggedHudKind = 30 + i;
                ctx.backend->SetFlyVerticalInput(i == 0 ? 1.0f : -1.0f);
            }
            return;
        }
    }

    if (false && layout.showFeatureIcons && !layout.menuOpen) {
        for (int i = 0; i < 2; ++i) {
            ImVec2 fp = GetFeatureIconPos(i, viewW, viewH);
            if (RectContains(fp, 94.0f, 30.0f, x, y)) { gDraggedHudKind = 10 + i; gDragOrigPos = fp; return; }
        }
    }

    if (ctx.esp.playerCount) {
        const ImRect island = GetIslandTouchRect(viewW, viewH);
        if (island.Contains(ImVec2(x, y))) { gDraggedHudKind = 1; gDragOrigPos = island.Min; }
    }
}
void OnTouchMoved(float x, float y, float viewW, float viewH) {
    if (gDraggedHudKind >= 30 && gDraggedHudKind <= 33) {
        auto& ctx = IosUIBridge::GetContext();
        if (!ctx.backend || !ctx.backend->GetFlyEnabled() || ctx.layout.menuOpen) {
            if (ctx.backend) ctx.backend->SetFlyVerticalInput(0.0f);
            gDraggedHudKind = -1;
            gDragMoved = false;
            return;
        }
    }
    if (gDraggedHudKind == 33) {
        auto& ctx = IosUIBridge::GetContext();
        if (ctx.backend) ctx.backend->SetFlyVerticalInput(0.0f);
        const float dx = x - gDragTouchStart.x, dy = y - gDragTouchStart.y;
        if (dx * dx + dy * dy > 36.0f) gDragMoved = true;
        if (gDragMoved) {
            ctx.layout.flyDockX = std::clamp((gDragOrigPos.x + dx - 8.0f) / std::max(1.0f, viewW - 184.0f), 0.0f, 1.0f);
            ctx.layout.flyDockY = std::clamp((gDragOrigPos.y + dy - 8.0f) / std::max(1.0f, viewH - 84.0f), 0.0f, 1.0f);
        }
        return;
    }
    if (gDraggedHudKind == 30 || gDraggedHudKind == 31) {
        auto* be = IosUIBridge::GetContext().backend;
        const int index = gDraggedHudKind - 30;
        if (be) be->SetFlyVerticalInput(FlyControlRect(index, viewW, viewH).Contains(ImVec2(x, y))
                                       ? (index == 0 ? 1.0f : -1.0f) : 0.0f);
        return;
    }
    if (gDraggedHudKind < 0) return;

    float dx = x - gDragTouchStart.x;
    float dy = y - gDragTouchStart.y;
    // Require 14pt travel before switching from tap to drag so finger taps always toggle pills
    if (!gDragMoved && (dx * dx + dy * dy) > 196.0f) {
        gDragMoved = true;
    }
    if (!gDragMoved) return;

    const float w = gDraggedHudKind == 1 ? GetIslandTouchRect(viewW, viewH).GetWidth() : 94.0f;
    const float h = 30.0f;

    auto& layout = IosUIBridge::GetContext().layout;
    float nx = std::clamp(gDragOrigPos.x + dx, 4.0f, std::max(4.0f, viewW - w - 4.0f));
    float ny = std::clamp(gDragOrigPos.y + dy, 4.0f, std::max(4.0f, viewH - h - 4.0f));

    if (gDraggedHudKind == 1) { layout.islandPosX = nx; layout.islandPosY = ny; }
    else if (gDraggedHudKind >= 10 && gDraggedHudKind <= 11) {
        int i = gDraggedHudKind - 10;
        layout.featurePos[i][0] = nx; layout.featurePos[i][1] = ny;
    }
}
void OnTouchEnded(float x, float y, float viewW, float viewH) {
    (void)x; (void)y; (void)viewW; (void)viewH;
    auto& ctx = IosUIBridge::GetContext();
    auto* be = ctx.backend;
    if (be) be->SetFlyVerticalInput(0.0f);

    if (gDraggedHudKind >= 0 && !gDragMoved) {
        if (gDraggedHudKind >= 10 && gDraggedHudKind <= 11 && be) {
            int idx = gDraggedHudKind - 10;
            if (idx == 0) {
                bool nxt = !be->GetMemoryFeatureStatus(IosUIBridge::MemoryFeature::SpeedHack).enabled;
                be->RequestMemoryFeature(IosUIBridge::MemoryFeature::SpeedHack, nxt, ctx.layout.speedMultiplier);
                PushToast(nxt ? "Fast Move ON" : "Fast Move OFF");
            } else {
                bool nxt = !be->GetMemoryFeatureStatus(IosUIBridge::MemoryFeature::NoFallDamage).enabled;
                be->RequestMemoryFeature(IosUIBridge::MemoryFeature::NoFallDamage, nxt, 1.0f);
                PushToast(nxt ? "No Fall ON" : "No Fall OFF");
            }
            SaveSettings();
        }
    } else if (gDragMoved) {
        SaveSettings();
    }
    gDraggedHudKind = -1;
    gDragMoved = false;
}
void OnTouchCancelled() {
    if (auto* be = IosUIBridge::GetContext().backend) be->SetFlyVerticalInput(0.0f);
    if (gDraggedHudKind == 33 && gDragMoved) SaveSettings();
    gDraggedHudKind = -1;
    gDragMoved = false;
}

}
int main() {
    ImGui::CreateContext();
    Backend backend; auto& ctx=IosUIBridge::GetContext(); ctx.backend=&backend;
    ctx.esp.playerCount=false; ctx.layout.showFeatureIcons=false;
    for (const auto size : {ImVec2(844,390),ImVec2(390,844),ImVec2(1024,768)}) {
        backend.fly=true; ctx.layout.menuOpen=false;
        auto handle=IosUI::FlyControlRect(3,size.x,size.y).GetCenter();
        assert(IosUI::IsPointInMenuOrFloatingHUD(handle.x,handle.y,size.x,size.y));
        auto before=IosUI::FlyDockRect(size.x,size.y).Min;
        IosUI::OnTouchBegan(handle.x,handle.y,size.x,size.y);
        IosUI::OnTouchMoved(handle.x+40,handle.y+35,size.x,size.y);
        auto after=IosUI::FlyDockRect(size.x,size.y).Min;
        assert(after.x>before.x && after.y>before.y && backend.vertical==0);
        int saved=IosUI::saves;
        IosUI::OnTouchEnded(handle.x+40,handle.y+35,size.x,size.y);
        assert(IosUI::saves==saved+1);
        handle=IosUI::FlyControlRect(3,size.x,size.y).GetCenter();
        IosUI::OnTouchBegan(handle.x,handle.y,size.x,size.y);
        IosUI::OnTouchMoved(10000,10000,size.x,size.y);
        auto bounds=IosUI::FlyDockRect(size.x,size.y);
        assert(bounds.Max.x<=size.x-8 && bounds.Max.y<=size.y-8);
        IosUI::OnTouchMoved(-10000,-10000,size.x,size.y);
        assert(IosUI::FlyDockRect(size.x,size.y).Min.x>=8);
        IosUI::OnTouchCancelled();
        assert(backend.vertical==0 && IosUI::gDraggedHudKind==-1);
        ctx.layout.flyDockX=0.3f; ctx.layout.flyDockY=0.3f;
        for (int index=0;index<2;++index) {
            const auto p=IosUI::FlyControlRect(index,size.x,size.y).GetCenter();
            assert(IosUI::IsPointInMenuOrFloatingHUD(p.x,p.y,size.x,size.y));
            IosUI::OnTouchBegan(p.x,p.y,size.x,size.y);
            assert(backend.vertical==(index==0 ? 1 : -1));
            IosUI::OnTouchMoved(0,0,size.x,size.y); assert(backend.vertical==0);
            IosUI::OnTouchMoved(p.x,p.y,size.x,size.y); assert(backend.vertical!=0);
            IosUI::OnTouchEnded(p.x,p.y,size.x,size.y); assert(backend.vertical==0);
            IosUI::OnTouchBegan(p.x,p.y,size.x,size.y);
            IosUI::OnTouchCancelled(); assert(backend.vertical==0);
        }
        auto p=IosUI::FlyControlRect(0,size.x,size.y).GetCenter();
        backend.SetFlyEnabled(false);
        assert(!IosUI::IsPointInMenuOrFloatingHUD(p.x,p.y,size.x,size.y));
        IosUI::OnTouchEnded(p.x,p.y,size.x,size.y);
        backend.fly=true; ctx.layout.menuOpen=true;
        p=IosUI::FlyControlRect(0,size.x,size.y).GetCenter();
        IosUI::OnTouchBegan(p.x,p.y,size.x,size.y); assert(backend.vertical==0);
    }
    ImGui::DestroyContext();
    std::cout << "Fly controls: drag, saved position, edge clamps, hold/release/cancel and disabled gating passed in three viewports\n";
}
