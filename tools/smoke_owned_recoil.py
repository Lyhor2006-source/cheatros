"""Typed owned recoil controls, restoration, swaps, and unsupported owners."""
import ast
from pathlib import Path
from types import SimpleNamespace as Obj

source = Path(__file__).resolve().parents[1] / 'payload' / 'RosPayload.py'
tree = ast.parse(source.read_text())
names = {'_pb_recoil_zero', '_pb_recoil_restore', '_pb_recoil_owned', '_pb_recoil_tick'}
functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]


class Quaternion:
    def __init__(self,x,y,z,w):
        self.x,self.y,self.z,self.w=x,y,z,w


class Camera:
    def __init__(self):
        self.recoil_factor=1.0
        self.calls=0

    def getRecoilQuat(self):
        self.calls+=1
        return Quaternion(0.1,0.2,0.3,0.9)


class GetterOnly:
    def __init__(self):
        self.calls=0

    def getWeaponRecoilVector(self):
        return (0.1,0.2,0.3)

    def getRecoilAngle(self):
        self.calls+=1
        return (0.5,-0.25)


camera=Camera()
remote=Camera()
evaluator=GetterOnly()
rail=Obj(evaluator=evaluator)
player=Obj(camCtrlComp=camera,dtsCurRailID=20003)
current=[player]
slot=[0]
config=[0]*48
config[47]=1
state=dict(record=None,enabled=False,active=False,detail='OFF')
env=dict(_PB_RECOIL=state,BigWorld=Obj(player=lambda: current[0]),
         _pb_ar_active_slot=lambda me: slot[0],
         _pb_ar_probe=lambda me: ((slot[0],1003,me.dtsCurRailID),1,30,[],[rail],1003,Obj()))
exec(compile(ast.Module(body=functions,type_ignores=[]),str(source),'exec'),env)
tick=env['_pb_recoil_tick']
tick(player,config)
assert camera.recoil_factor==0 and remote.recoil_factor==1
first=camera.getRecoilQuat()
second=camera.getRecoilQuat()
assert first is not second and (first.x,first.y,first.z,first.w)==(0,0,0,1)
assert camera.calls==2  # Native function still executes.
assert remote.getRecoilQuat().x==0.1
assert evaluator.getRecoilAngle()==(0,0) and evaluator.calls==1
assert evaluator.getWeaponRecoilVector()==(0,0,0)
old_evaluator=evaluator
rail.evaluator=GetterOnly()
state['record']['discovered']=-1e9
tick(player,config)
assert 'getRecoilAngle' not in vars(old_evaluator)
assert old_evaluator.getRecoilAngle()==(0.5,-0.25)
assert rail.evaluator.getRecoilAngle()==(0,0)
# Do not clobber a later engine change when disabling.
camera.recoil_factor=1.5
config[47]=0
tick(player,config)
assert camera.recoil_factor==1.5 and 'getRecoilQuat' not in vars(camera)
assert 'getRecoilAngle' not in vars(evaluator)
# Re-enable and restore our own zero value normally.
config[47]=1
tick(player,config)
assert camera.recoil_factor==0
player.dtsCurRailID=20004
assert camera.getRecoilQuat().x==0.1  # Old-weapon callback delegates immediately.
tick(player,config)
assert camera.getRecoilQuat().x==0
config[47]=0
tick(player,config)
assert camera.recoil_factor==1.5
# Unsupported or read-only controls leave the owner unchanged and report waiting.
class ReadOnly:
    @property
    def recoil_factor(self):
        return 1.0
player.camCtrlComp=ReadOnly()
rail.evaluator=Obj()
config[47]=1
tick(player,config)
assert player.camCtrlComp.recoil_factor==1 and not state['active']
assert 'Waiting' in state['detail']
for value in (True, float('nan'), {'x':1}, 'recoil'):
    result,supported=env['_pb_recoil_zero'](value)
    assert not supported and result is value
config[47]=0
tick(player,config)
assert state['record'] is None
print('owned recoil: typed factors/getters, original execution, fresh quaternion results, restoration, swaps and unsupported owners passed')
