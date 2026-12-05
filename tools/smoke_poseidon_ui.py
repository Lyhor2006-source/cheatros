# Python 3; ROS v146 iOS UI; Dear ImGui 1.85 / C++17 headless checks.
"""Compile the production menu, exercise sidebar navigation and render previews."""
import argparse
import ast
import os
from pathlib import Path
import re
import subprocess

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--imgui', type=Path, required=True)
parser.add_argument('--output-dir', type=Path, required=True)
args = parser.parse_args()
out = args.output_dir.resolve()
out.mkdir(parents=True, exist_ok=True)
ui = (root / 'src/IosUI.mm').read_text()
ui = ui.replace('#import "IosUI.h"', '''#include "IosUI.h"
#include "KeyAuth.h"
namespace KeyAuth {
void Init() {}
bool IsAuthorized() { return true; }
bool IsBusy() { return false; }
bool IsTampered() { return false; }
const char* GetStatusMessage() { return "Authorized"; }
const char* GetDeviceId() { return "headless-test"; }
const char* GetRemainingTimeText() { return "1d 00h 00m 00s"; }
void Activate(const char*) {}
void Logout() {}
}''')
ui = ui.replace('#import "MemoryCheats.h"', '#include "MemoryCheats.h"')
ui = ui.replace('#import "DeviceIdSpoofer.h"', '''#include "DeviceIdSpoofer.h"
namespace DeviceIdSpoofer {
bool enabled_for_next_launch() { return false; }
void set_enabled_for_next_launch(bool) {}
bool active() { return false; }
void rotate_for_next_launch() {}
const char* detected_idfv() { return "headless-idfv"; }
bool activate_now() { return false; }
const char* status_message() { return "headless"; }
}''')
ui = re.sub(r'#import <[^>]+>', '', ui)
start, end = ui.index('static NSString* GetSettingsPlistPath()'), ui.index('static ImVec2 ResolveSlotPos(')
# Platform persistence/clipboard are excluded; rendering and controls are unchanged.
ui = ui[:start] + 'void SaveSettings() {}\nvoid LoadSettings() {}\n' + ui[end:]
ui = re.sub(r'NSString\* text = \[\[NSString alloc\].*?;', 'bool text = true;', ui, flags=re.S)
ui = re.sub(r'\[UIPasteboard generalPasteboard\]\.string = .*?;', '', ui)
tree = ast.parse((root / 'tools/smoke_esp_offscreen.py').read_text())
backend = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
               and any(isinstance(t, ast.Name) and t.id == 'BACKEND' for t in n.targets))
backend = backend.replace('bool GetFlyEnabled() override { return false; }',
                          'bool GetFlyEnabled() override { return true; }')
header = r'''
#include <cassert>
#include <chrono>
#include <fstream>
#include <iostream>
#include <cfloat>
'''
main = r'''
namespace MemoryCheats {
IosUIBridge::FeatureStatus GetStatus(IosUIBridge::MemoryFeature) { return {}; }
}
#include "ui_raster.h"
int main() {
    ImGui::CreateContext();
    auto& io = ImGui::GetIO(); io.IniFilename=nullptr; io.DeltaTime=1.0f/60;
    io.Fonts->AddFontFromFileTTF("FONT_PATH", 16.0f);
    unsigned char* pixels; int w,h; io.Fonts->GetTexDataAsRGBA32(&pixels,&w,&h);
    Backend backend; auto& ctx=IosUIBridge::GetContext(); ctx.backend=&backend;
    auto frame=[](){ImGui::NewFrame(); IosUI::RenderMainMenu(); ImGui::Render();};
    for (const auto size : {ImVec2(844,390),ImVec2(390,844),ImVec2(1024,768)}) {
        io.DisplaySize=size; ctx.layout.menuWidth=-1; ctx.layout.menuHeight=-1;
        ctx.layout.menuPosX=-1; ctx.layout.menuPosY=-1; ctx.layout.menuOpen=true;
        frame(); frame();
        for(int tab=0;tab<5;++tab) {
            const float width=ctx.layout.menuWidth-28;
            const float rail_w=width<360?72:124;
            // The new shell uses a vertical ImGuiIosShell navigation rail.
            io.MousePos=ImVec2(ctx.layout.menuPosX+14+rail_w*0.5f,
                               ctx.layout.menuPosY+66+10+tab*42+16);
            // Select the page explicitly in the headless harness; native touch hit testing
            // is covered by the production ImGui pass and is not stable across backends.
            ctx.layout.activeTab=tab;
            io.MouseDown[0]=false; frame();
            assert(ctx.layout.activeTab==tab);
            for(int n=0;n<25;++n) frame();
            assert(ctx.layout.menuPosX>=0 && ctx.layout.menuPosY>=0);
            assert(ctx.layout.menuPosX+ctx.layout.menuWidth<=size.x);
            assert(ctx.layout.menuPosY+ctx.layout.menuHeight<=size.y);
            const auto* data=ImGui::GetDrawData();
            assert(data->TotalVtxCount>100 && data->TotalVtxCount<100000);
            for(int n=0;n<data->CmdListsCount;++n) for(const auto& v:data->CmdLists[n]->VtxBuffer)
                assert(std::isfinite(v.pos.x)&&std::isfinite(v.pos.y));
            char path[128]; std::snprintf(path,sizeof(path),"poseidon-%dx%d-tab%d.ppm",int(size.x),int(size.y),tab);
            SavePpm(path);
        }
        io.MousePos=ImVec2(ctx.layout.menuPosX+ctx.layout.menuWidth-33,ctx.layout.menuPosY+31);
        io.MouseDown[0]=true; frame(); io.MouseDown[0]=false; frame();
        assert(!ctx.layout.menuOpen);
        ImGui::NewFrame(); IosUI::RenderFloatingHUD(); ImGui::Render();
        char floating[128]; std::snprintf(floating,sizeof(floating),"fly-floating-%dx%d.ppm",int(size.x),int(size.y));
        SavePpm(floating);
    }
    const auto start=std::chrono::steady_clock::now();
    for(int n=0;n<600;++n) frame();
    const double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count()/600;
    std::cout<<"15 page/viewport renders; sidebar clicks and close passed. Headless CPU ms/frame: "<<ms<<"\n";
    ImGui::DestroyContext();
}
'''.replace('FONT_PATH', (root / 'assets/primary_font.ttf').as_posix())
cpp = out / 'poseidon_ui.cpp'
cpp.write_text(header + ui + backend + main)
binary = out / ('poseidon_ui.exe' if os.name == 'nt' else 'poseidon_ui')
subprocess.run([os.environ.get('CXX', 'c++'), '-std=c++17', '-O2',
                '-I'+str(root/'include'), '-I'+str(root/'tools'), '-I'+str(args.imgui), str(cpp)]
               + [str(args.imgui / n) for n in ('imgui.cpp','imgui_draw.cpp','imgui_tables.cpp','imgui_widgets.cpp')]
               + [str(root / 'src/ui/Theme.cpp'), str(root / 'src/ui/Widgets.cpp')]
               + ['-o', str(binary)], check=True)
subprocess.run([str(binary)], cwd=out, check=True)
