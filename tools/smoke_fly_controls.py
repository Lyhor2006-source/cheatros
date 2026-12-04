# Python 3 / ROS v146 iOS UI / C++17 and Dear ImGui 1.85 / NeoX-BigWorld.
"""Compile production flight touch routing and check held-input release paths."""
import argparse
import ast
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--imgui', type=Path, required=True)
parser.add_argument('--output-dir', type=Path, required=True)
args = parser.parse_args()
args.output_dir.mkdir(parents=True, exist_ok=True)
tree = ast.parse((ROOT / 'tools/smoke_esp_offscreen.py').read_text())
backend = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
               and any(isinstance(t, ast.Name) and t.id == 'BACKEND' for t in n.targets))
backend = backend.replace('bool GetFlyEnabled() override { return false; }',
                         'bool fly=true; float vertical=0; bool GetFlyEnabled() override { return fly; }')
backend = backend.replace('void SetFlyEnabled(bool) override {}',
                         'void SetFlyEnabled(bool value) override { fly=value; if(!value) vertical=0; }\n'
                         'void SetFlyVerticalInput(float value) override { vertical=value; }')
ui = (ROOT / 'src/IosUI.mm').read_text()
def function(signature):
    start = ui.index(signature)
    return ui[start:ui.index('\n}', start) + 2]

source = r'''
#include "IosUI.h"
#include "imgui_internal.h"
#include <algorithm>
#include <cassert>
#include <cmath>
#include <iostream>
namespace IosUIBridge { UiContext& GetContext() { static UiContext value; return value; } }
'''
source += backend + r'''
namespace IosUI {
int gDraggedHudKind=-1; bool gDragMoved=false;
ImVec2 gDragTouchStart, gDragOrigPos;
int saves=0;
void SaveSettings() { ++saves; }
void PushToast(const char*) {}
ImVec2 GetFeatureIconPos(int,float,float) { return ImVec2(-100,-100); }
ImRect GetIslandTouchRect(float,float) { return ImRect(ImVec2(-100,-100),ImVec2(-90,-90)); }
'''
for signature in ('static bool RectContains(', 'static ImRect FlyDockRect(', 'static ImRect FlyControlRect(',
                  'bool IsPointInMenuOrFloatingHUD(', 'void OnTouchBegan(',
                  'void OnTouchMoved(', 'void OnTouchEnded(', 'void OnTouchCancelled('):
    source += function(signature) + '\n'
source += r'''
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
        auto p=IosUI::FlyControlRect(2,size.x,size.y).GetCenter();
        IosUI::OnTouchBegan(p.x,p.y,size.x,size.y); assert(!backend.fly && backend.vertical==0);
        assert(!IosUI::IsPointInMenuOrFloatingHUD(p.x,p.y,size.x,size.y));
        IosUI::OnTouchEnded(p.x,p.y,size.x,size.y);
        backend.fly=true; ctx.layout.menuOpen=true;
        p=IosUI::FlyControlRect(0,size.x,size.y).GetCenter();
        IosUI::OnTouchBegan(p.x,p.y,size.x,size.y); assert(backend.vertical==0);
    }
    ImGui::DestroyContext();
    std::cout << "Fly controls: drag, saved position, edge clamps, hold/release/cancel and OFF passed in three viewports\n";
}
'''
cpp = args.output_dir / 'fly_controls.cpp'
cpp.write_text(source)
compiler = os.environ.get('CXX') or shutil.which('c++') or shutil.which('g++')
if not compiler:
    raise SystemExit('A C++17 compiler is required')
binary = args.output_dir / ('fly_controls.exe' if os.name == 'nt' else 'fly_controls')
subprocess.run([compiler, '-std=c++17', '-O2', '-I' + str(ROOT / 'include'),
                '-I' + str(args.imgui), str(cpp)] + [str(args.imgui / name) for name in
                ('imgui.cpp', 'imgui_draw.cpp', 'imgui_tables.cpp', 'imgui_widgets.cpp')] + [str(ROOT / 'src/ui/Theme.cpp'), str(ROOT / 'src/ui/Widgets.cpp')]
               + ['-o', str(binary)], check=True)
subprocess.run([str(binary.resolve())], check=True)
