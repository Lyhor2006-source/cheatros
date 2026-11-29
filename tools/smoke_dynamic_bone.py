"""Verify nearest projected body-part selection in camera and silent aim."""
import ast
import runpy
from pathlib import Path
from types import SimpleNamespace as Obj

scope = runpy.run_path(str(Path(__file__).with_name('smoke_aim.py')))
env, config, player, enemy = scope['env'], scope['config'], scope['player'], scope['enemy']
tree = ast.parse(scope['source'].read_text())
extra = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == '_pb_silent']
exec(compile(ast.Module(body=extra,type_ignores=[]),str(scope['source']),'exec'),env)
class Vec:
    def __init__(self,x,y,z): self.x,self.y,self.z=x,y,z
env['_PB_FRAME_W2S'] = lambda p: (p.x,p.y)
env['_pb_head_pos'] = lambda e,*args: e.bones['head']
env['_PB_NRS'] = dict(sil=True)
env['_PB_SIL'] = dict(t=None,tv=0,n=0)
config.extend([0]*(52-len(config)))
config[0] = 1; config[1] = 0; config[4] = 40; config[7] = 3
config[13:15] = [0,0]; config[46] = 100
player.getViewPos = lambda: Vec(0,0,0)

for expected, ys in [('head',(50,80,110)),('chest',(20,50,80)),('pelvis',(-10,20,50))]:
    enemy.bones = dict(zip(('head','chest','pelvis'), [Vec(50,y,100) for y in ys]))
    candidate = (enemy,(50,100),(50,ys[0]),False,True,Vec(50,0,100),100)
    point, screen, index = env['_pb_choose_bone'](enemy,candidate[1],candidate[2],candidate[5],config)
    assert ('head','chest','pelvis')[index] == expected and point is enemy.bones[expected]
    env['_pb_aim'](player,[candidate])
    assert env['_PB_TRG']['line'][1] == (point.x,point.y,point.z)
    config[13] = 1
    env['_pb_silent'](player,[candidate],[])
    assert env['_PB_SIL']['t'] == (point.x,point.y,point.z)
    config[13] = 0

# Fixed body-part options remain fixed even when the crosshair is elsewhere.
for index,key in enumerate(('head','chest','pelvis')):
    config[7] = index
    point,screen,chosen = env['_pb_choose_bone'](enemy,(50,100),(50,-10),Vec(50,0,100),config)
    assert chosen == index and point is enemy.bones[key]
print('dynamic crosshair: nearest head/chest/pelvis in camera and silent modes; fixed options preserved')
