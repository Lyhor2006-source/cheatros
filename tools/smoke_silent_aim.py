"""Independent silent distance, 360 selection, trigger modes and ray output."""
import ast
from pathlib import Path
from types import SimpleNamespace as Obj

source = Path(__file__).resolve().parents[1] / 'payload' / 'RosPayload.py'
tree = ast.parse(source.read_text())
names = {'_pb_aim_weapon_key', '_pb_local_entity', '_pb_silent', '_pb_aim_trigger', '_pb_flag', '_pb_wray', '_pb_silgen',
         '_pb_origin', '_pb_redir', '_pb_isvec', '_pb_ray_pack', '_pb_ray_changed', '_pb_ray_result', '_pb_nrs_install',
         '_pb_target_mode', '_pb_target_match', '_pb_target_session', '_pb_target_silent_active', '_pb_choose_bone'}
functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]


class Vec:
    def __init__(self, x, y, z):
        self.x, self.y, self.z = x, y, z


config = [0.0] * 47
config[2] = 60
config[5] = config[6] = 1
config[8:11] = [100, 100, 5]  # Normal aim range is deliberately only five metres.
config[13] = 1
config[46] = 100
camera = Obj(_gunSightOpened=False)
rail = Obj(_isFiring=False)
player = Obj(camCtrlComp=camera, getViewPos=lambda: Vec(0,0,0))
enemy = Obj(team=1)
friend = Obj(team=0)
visible = [True]
env = dict(_PB_NRS=dict(sil=True), _PB_SIL=dict(t=None,tv=0,n=0), _PB_TRG={}, _PB_HEAL={}, _pb_ar_active_slot=lambda me:0,
           _pb_aimcfg=lambda: config, _pb_healer_active=lambda *args: False, _pb_healer_equipped=lambda *args: False,
           _pb_ar_probe=lambda me: ((0,42,1),1,30,[],[rail],42,Obj()),
           _pb_enemy=lambda me,e: e.team, _pb_vis=lambda *args: visible[0],
           _pb_aim_screen=lambda point,*args: point,
           _pb_head_pos=lambda e,*args: Vec(1,2,100),
           _pb_boneworld=lambda e,bone: Vec(1,2,100))
exec(compile(ast.Module(body=functions,type_ignores=[]),str(source),'exec'),env)
silent = env['_pb_silent']
def candidate(e=enemy, distance=500, knocked=False, screen=(52,30)):
    return e,(screen[0],60),screen,knocked,True,Vec(0,0,100),distance

silent(player,[candidate()],[])
assert env['_PB_SIL']['t']==(1,2,100)  # Works independently of camera aim and its range.
wrapped = env['_pb_wray'](lambda self: iter([(Vec(0,0,0),Vec(0,0,1))]))
origin,direction = list(wrapped(Obj()))[0]
assert (origin.x,origin.y,origin.z)==(0,0,0)
assert direction.x>0 and direction.y>0
assert abs(direction.x**2+direction.y**2+direction.z**2-1)<1e-12
for rows in ([candidate(distance=1001)], [candidate(friend)], [candidate(knocked=True)]):
    silent(player,rows,[])
    assert env['_PB_SIL']['t'] is None
visible[0] = False
silent(player,[candidate()],[])
assert env['_PB_SIL']['t'] is None
visible[0] = True
for mode in range(4):
    config[1] = mode
    for scoped in (False,True):
        for firing in (False,True):
            camera._gunSightOpened = scoped
            rail._isFiring = firing
            silent(player,[candidate()],[])
            assert (env['_PB_SIL']['t'] is not None)==[True,scoped,firing and not scoped,firing or scoped][mode]
config[1] = 0
silent(player,[candidate(screen=(500,30))],[])
assert env['_PB_SIL']['t'] is None
config[13] = 0
config[14] = 1
silent(player,[],[(enemy,False,True,Vec(0,0,-100),500)])
assert env['_PB_SIL']['t'] is not None  # 360 targets need no on-screen projection.
silent(player,[],[(enemy,False,True,Vec(0,0,-100),1001)])
assert env['_PB_SIL']['t'] is None
config[14] = 0
silent(player,[candidate()],[])
assert env['_PB_SIL']['t'] is None
print('silent aim: independent range/toggle, 360 offscreen targets, all triggers, visibility/team filtering and unit ray redirection passed')

# Native callers can index a tuple/list return; never replace it with a generator.
import time
import sys
from collections import namedtuple
env['_PB_NRS']['sil']=True
env['_PB_SIL'].update(t=(1,2,3),cam=(0,0,0),ts=getattr(time,'monotonic',time.time)())
Ray=namedtuple('Ray','origin endpoint')
for native in ([Vec(0,0,0),Vec(0,0,10)],
               (Vec(0,0,0),Vec(0,0,10)),
               Ray(Vec(0,0,0),Vec(0,0,10))):
    result=env['_pb_wray'](lambda self,native=native:native)(Obj())
    assert type(result) is type(native)
    assert result[0] is native[0] and result[1].x>0 and result[1].y>0
    assert native[1].x==0  # Native vectors are not mutated in place.
env['_PB_SIL']['cam']=(1,0,0)
result=env['_pb_wray'](lambda self:(Vec(1,0,0),Vec(1,0,10)))(Obj())
assert (result[0].x,result[0].y,result[0].z)==(1,0,0)
assert result[1].y>0  # An origin whose magnitude is one remains an origin.
env['_PB_SIL']['cam']=(0,0,0)
result=list(env['_pb_wray'](lambda self:iter([Vec(0,0,0),Vec(0,0,10)]))(Obj()))
assert result[1].x>0 and result[1].y>0
native=(Vec(0,0,0),Vec(0,0,10))
env['_PB_SIL']['ts']=getattr(time,'monotonic',time.time)()-1
assert env['_pb_wray'](lambda self:native)(Obj()) is native
env['_PB_SIL']['ts']=getattr(time,'monotonic',time.time)()
# Install every loaded evaluator, including a later-loaded override, once.
class EvaluatorA:
    def getRayTrajectory(self):
        return [Vec(0,0,0),Vec(0,0,10)]
class EvaluatorB:
    def getRayTrajectory(self):
        return (Vec(0,0,0),Vec(0,0,10))
modules=('weapon.silent_smoke_a','weapon.silent_smoke_b')
previous={name:sys.modules.get(name) for name in modules}
try:
    sys.modules[modules[0]]=Obj(__name__=modules[0],MechanicalEvaluator=EvaluatorA)
    env['_pb_nrs_install']()
    first=EvaluatorA.getRayTrajectory
    assert first._pb_silent_wrapped
    sys.modules[modules[1]]=Obj(__name__=modules[1],AlternateSampler=EvaluatorB)
    env['_pb_nrs_install']()
    assert EvaluatorA.getRayTrajectory is first
    assert EvaluatorB.getRayTrajectory._pb_silent_wrapped
    assert isinstance(EvaluatorA().getRayTrajectory(),list)
    assert isinstance(EvaluatorB().getRayTrajectory(),tuple)
    assert EvaluatorA().getRayTrajectory()[1].x>0
finally:
    for name,value in previous.items():
        if value is None:
            sys.modules.pop(name,None)
        else:
            sys.modules[name]=value
print('ray regression: native container types, short endpoints, unit-position origins, vector streams, expiry and late evaluator classes passed')
