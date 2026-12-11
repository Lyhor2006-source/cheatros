"""Exercise production ESP collection -> native parsing -> Dear ImGui rendering.

The fixture supplies game objects and projections. Production functions are
extracted from the payload/bridge/UI so the test cannot replace their logic.
Requires a C++17 compiler and a Dear ImGui v1.85 source directory.
"""
import argparse
import ast
import os
from pathlib import Path
import shutil
import subprocess
import time
from types import SimpleNamespace as Obj

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--imgui', required=True, type=Path)
parser.add_argument('--output-dir', required=True, type=Path)
args = parser.parse_args()
args.imgui = args.imgui.resolve()
args.output_dir = args.output_dir.resolve()
args.output_dir.mkdir(parents=True, exist_ok=True)
source = ROOT / 'payload/RosPayload.py'
tree = ast.parse(source.read_text())
functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and
             node.name in ('_pb_esp', '_pb_esp_projection_xy', '_pb_esp_projection_units', '_pb_model_xray')]
code = compile(ast.Module(body=functions, type_ignores=[]), str(source), 'exec')

class Vec:
    def __init__(self, x=0, y=0, z=0): self.x, self.y, self.z = x, y, z
class Player:
    id=1
    position=Vec()
    def getViewPos(self): return Vec(0, 10, 0)
    def getViewDirection(self): return Vec(0, 0, 1)
class Dummy:
    id=2
    nickname='Dummy'
    vehicleEntID=0
    shieldHp=maxShieldHp=0
    isRobot=False
    def __init__(self, rear): self.position=Vec(0, 0, -100 if rear else 100)
    def getViewPos(self): return Vec(0, 18, self.position.z)

cases = [
    ('front', False, 2, (1200, 900), (1200, 500), True, 0),
    ('rear_none', True, 2, None, None, False, 3),
    ('rear_mirrored', True, 2, (1200, 900), (1200, 500), False, 3),
    ('rear_nonfinite', True, 2, (float('nan'), 0), (0, float('inf')), False, 3),
    ('normalized_right', False, 1, (3.5, .8), (3.5, .3), False, 2),
    ('normalized_left', False, 1, (-3.5, .8), (-3.5, .3), False, 4),
    ('normalized_above', False, 1, (.5, -2.5), (.5, -3), False, 1),
    ('pixel_origin', False, 2, (1, 6), (1, 1), True, 0),
    ('occluded_front', False, 2, (1200, 900), (1200, 500), True, 0),
]
manifest=[]
for name, rear, units, feet, head, on, side in cases:
    me=Player(); dummy=Dummy(rear); published={}
    cfg=[0.0]*53; cfg[8:10]=[800,400];cfg[16:18]=[2400,1200]
    def project(point):
        if point.z > 900: return (.5,.5) if units==1 else (1200,600)
        return head if point.y>1 else feet
    env=dict(BigWorld=Obj(player=lambda:me, entities={1:me,2:dummy}, callback=lambda *a:None),
        _PB_GEN=1, _PB_T=0, _PB_BMAP={}, _PB_MODEL_XRAY={}, _PB_BS={'s':None}, _PB_SIL={'t':None},
        _PB_TRG={'aim':0}, _PB_SKEL=[], _PB_EMPTY=False, _PB_DIAG_TS=time.time(),
        _PB_PATH='esp', _PB_STAT='stat', _RYOMENX_DIR='runtime', _PBNotBattle=RuntimeError,
        _pb_publish=lambda path,text:published.__setitem__(path,text), _pb_runtime_context=lambda me:None,
        _pb_gameplay_player=lambda e:True, _pb_local_entity=lambda me,e:me is e,
        _pb_combat_entity=lambda e:e is dummy, _pb_trackable=lambda e:True,
        _pb_aimcfg=lambda:cfg, _pb_w2s_get=lambda:(3,project), _pb_cam_pos=lambda me:me.getViewPos(),
        _pb_head_pos=lambda e,*a:Vec(0,18,e.position.z), _pb_vis=lambda *a:0 if name=='occluded_front' else 1,
        _pb_health=lambda e:(100,100), _pb_wounded=lambda e:False, _pb_team_id=lambda e:2,
        _pb_enemy=lambda *a:1, _pb_weapon_kind=lambda e:0, _pb_actions=lambda *a:None,
        _pb_aim_line_frame=lambda *a:(0,0,0,0,0), _pb_target_session=lambda me:123,
        _pb_visual_gun=lambda *a:[], _pb_empty=lambda:published.__setitem__('esp','0'))
    exec(code,env)
    env['_pb_esp'](1)
    packet=published.get('esp','')
    assert packet.startswith('1 '), (name,published)
    assert len(packet.splitlines())==2 and packet.splitlines()[0].endswith('P1 %d'%units), (name,packet)
    assert 'nan' not in packet and 'inf' not in packet, (name,packet)
    assert int(packet.splitlines()[1].split()[4]) == (0 if feet is None or name=='rear_nonfinite' else 1)
    (args.output_dir/(name+'.txt')).write_text(packet)
    manifest.append('%s.txt %d %d'%(name,int(on),side))
(args.output_dir/'cases.txt').write_text('\n'.join(manifest))
print('Production collector: retained rear/missing/mirrored/nonfinite rows, coordinate units and occlusion passed',flush=True)

BACKEND = r'''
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
    bool GetFlyEnabled() override { return false; }
    void SetFlyEnabled(bool) override {}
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

'''

bridge = (ROOT/'src/IosGameBridge.mm').read_text()
start = bridge.index('    void ParseEspBuffer(')
end = bridge.index('\n    std::string baseDir_;', start)
parse = bridge[start:end].replace('static_cast<float>([UIScreen mainScreen].scale)', '3.0f')
parse = parse.replace('entities_', 'players').replace('lootEntries_', 'loot')
members = r'''
    std::vector<IosUIBridge::LootEntry> lootCatalog_;
    std::vector<IosUIBridge::PlayerTargetEntry> lockablePlayers_;
    IosUIBridge::AimLineTarget aimLineTarget_;
    std::chrono::steady_clock::time_point lastLootFrame_{}, lastAimLineFrame_{};
    uint64_t battleSession_=0;
    bool inBattle_=false;
    float localX_=0, localY_=0, localZ_=0;
'''
index = BACKEND.rindex('\n};')
backend = BACKEND[:index] + '\n' + members + parse + BACKEND[index:]
ui = (ROOT/'src/IosUI.mm').read_text()
start = ui.index('void RenderEdgeArrow(')
renderer = ui[start:ui.index('\nvoid RenderFloatingHUD()', start)]
header = r'''
#include "IosUI.h"
#include "EspDraw.h"
#include "EspProjection.h"
#include "LootProtocol.h"
#include "imgui_internal.h"
#include <algorithm>
#include <cassert>
#include <cfloat>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>
namespace IosUIBridge { UiContext& GetContext() { static UiContext ctx; return ctx; } }
namespace Aimbot { void DrawFovCircle(ImDrawList*,ImVec2) {} }
namespace KeyAuth { bool IsAuthorized() { return true; } }
'''
main = r'''
static int Draw() {
    ImGui::NewFrame();
    IosUI::RenderEspOverlay(ImGui::GetBackgroundDrawList(),ImVec2(800,400));
    ImGui::Render();
    const ImDrawData* data=ImGui::GetDrawData();
    for(int n=0;n<data->CmdListsCount;++n) {
        const ImDrawList* list=data->CmdLists[n];
        for(const auto& vertex:list->VtxBuffer)
            assert(std::isfinite(vertex.pos.x) && std::isfinite(vertex.pos.y));
        for(const auto& command:list->CmdBuffer) {
            assert(command.IdxOffset+command.ElemCount<=static_cast<unsigned>(list->IdxBuffer.Size));
            for(unsigned i=0;i<command.ElemCount;++i)
                assert(command.VtxOffset+list->IdxBuffer[command.IdxOffset+i]<static_cast<unsigned>(list->VtxBuffer.Size));
        }
    }
    return data->TotalVtxCount;
}
int main(int argc,char** argv) {
    assert(argc==2);
    ImGui::CreateContext();
    auto& io=ImGui::GetIO();io.IniFilename=nullptr;io.DisplaySize=ImVec2(800,400);io.DeltaTime=1.0f/60;
    unsigned char* pixels;int width,height;io.Fonts->GetTexDataAsRGBA32(&pixels,&width,&height);
    Backend backend;auto& ctx=IosUIBridge::GetContext();ctx.backend=&backend;
    ctx.esp.masterEsp=true;ctx.esp.hideBots=false;ctx.esp.espRangeMeters=1000;
    ctx.esp.boxes=ctx.esp.skeleton=ctx.esp.health=ctx.esp.name=ctx.esp.distance=false;
    ctx.layout.crosshair=false;ctx.aim.showFovCircle=false;ctx.aim.showAimLine=false;ctx.visualGun.enabled=false;
    std::ifstream cases(std::string(argv[1])+"/cases.txt");assert(cases);
    std::string file;int on,side,total=0;
    while(cases>>file>>on>>side) {
        std::ifstream input(std::string(argv[1])+"/"+file);assert(input);
        const std::string packet((std::istreambuf_iterator<char>(input)),std::istreambuf_iterator<char>());
        backend.ParseEspBuffer(packet,800,400);
        assert(backend.players.size()==1);
        auto& entity=backend.players[0];assert(entity.onScreen==bool(on));
        if(file=="occluded_front.txt")assert(!entity.visible);
        if(file=="pixel_origin.txt")assert(entity.headX<1.0f);
        if(!on) {
            const auto point=IosUI::EspDraw::EdgePoint(ImVec2(800,400),entity.offscreenAngleRad);
            if(side==1)assert(point.y<20);
            if(side==2)assert(point.x>780);
            if(side==3)assert(point.y>380);
            if(side==4)assert(point.x<20);
        }
        // Each toggle works independently; rear lines must not require arrows.
        ctx.esp.snaplines=true;ctx.esp.edgeArrows=false;
        for(int origin=0;origin<4;++origin){ctx.esp.snaplineOrigin=origin;assert(Draw()>0);}
        ctx.esp.snaplines=false;ctx.esp.edgeArrows=true;assert((Draw()>0)==!bool(on));
        ctx.esp.edgeArrows=false;assert(Draw()==0);
        ctx.esp.snaplines=true;ctx.esp.espRangeMeters=1;assert(Draw()==0);ctx.esp.espRangeMeters=1000;
        entity.isBot=true;ctx.esp.hideBots=true;assert(Draw()==0);ctx.esp.hideBots=false;
        ++total;
    }
    assert(total==9);ImGui::DestroyContext();
    std::cout<<total<<" collector -> production parser -> real ImGui cases passed: rear/missing/mirrored/nonfinite, normalized exits, pixels, occlusion, four origins, independent toggles and filters\n";
}
'''
cpp = args.output_dir/'esp_offscreen.cpp'
cpp.write_text(header+'\nnamespace IosUI {\n'+renderer+'\n}\n'+backend+main)
compiler = os.environ.get('CXX') or shutil.which('c++') or shutil.which('g++')
if not compiler:
    raise SystemExit('A C++17 compiler is required')
binary = args.output_dir/('esp_offscreen.exe' if os.name=='nt' else 'esp_offscreen')
command = [compiler, '-std=c++17', '-O2', '-I'+str(ROOT/'include'), '-I'+str(args.imgui),
           str(cpp)] + [str(args.imgui/name) for name in
           ('imgui.cpp','imgui_draw.cpp','imgui_tables.cpp','imgui_widgets.cpp')] + [str(ROOT/'src/ui/Theme.cpp'), str(ROOT/'src/ui/Widgets.cpp'), '-o',str(binary)]
subprocess.run(command,check=True)
subprocess.run([str(binary),str(args.output_dir)],check=True)
