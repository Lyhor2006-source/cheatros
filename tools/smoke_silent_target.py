"""Exercise selected-player silent mode and camera fallback using payload functions."""
import ast
import time
from pathlib import Path
from types import SimpleNamespace as Obj

source = Path(__file__).resolve().parents[1] / 'payload' / 'RosPayload.py'
tree = ast.parse(source.read_text())
names = {'_pb_aim_weapon_key', '_pb_local_entity', '_pb_target_mode', '_pb_target_match', '_pb_target_session', '_pb_target_silent_active',
         '_pb_silent', '_pb_nrs_tick', '_pb_aim', '_pb_choose_bone', '_pb_aim_trigger', '_pb_flag',
         '_pb_wray', '_pb_silgen', '_pb_origin', '_pb_redir', '_pb_isvec', '_pb_ray_pack',
         '_pb_ray_changed', '_pb_ray_result', '_pb_trackable', '_pb_wounded', '_pb_empty'}
functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]

class Vec:
    def __init__(self, x, y, z): self.x, self.y, self.z = x, y, z

rotations = []
camera = Obj(_gunSightOpened=False, onRotateCameraFromUser=rotations.append)
rail = Obj(_isFiring=False)
player = Obj(id=1, position=Vec(0,0,0), camCtrlComp=camera, dtsCurRailID=20003,
             getViewPos=lambda: Vec(0,0,0), getViewDirection=lambda: Vec(0,0,1))
def enemy(entity_id, x, z):
    return Obj(id=entity_id, nickname='Same Name', team=1, isAlive=True, visible=True,
               position=Vec(x,0,z), head=Vec(x,2,z))
selected = enemy(20,20,-100)
other = enemy(21,1,10)  # Same name, different ID, nearer and on-screen.
friend = enemy(22,1,10); friend.team = 0
config = [0.0] * 50
config[:11] = [1,0,30,4,100,1,1,0,100,100,100]
config[13:15] = [1,1]  # This mode must override both global silent switches.
config[46:49] = [100,1,selected.id]
env = dict(_PB_TARGET_SESSION=dict(owner=None,token=0), _PB_NRS=dict(sil=False),
           _PB_SIL=dict(t=None,tv=0,n=0), _PB_TRG={}, _PB_AIM={}, _PB_HEAL={},
           _PB_EMPTY=False, _PB_PATH='unused', _pb_publish=lambda *args: None,
           _pb_aimcfg=lambda: config, _pb_healer_active=lambda *args: False, _pb_healer_equipped=lambda *args: False,
           _pb_nrs_install=lambda: None, _pb_ar_active_slot=lambda me: 0,
           _pb_ar_probe=lambda me: ((0,1003,20003),30,30,[],[rail],1003,Obj()),
           _pb_enemy=lambda me,e: e.team, _pb_vis=lambda me,e,*args: e.visible,
           _pb_healer_visible=lambda me,e,*args: e.visible, _pb_cam_pos=lambda me: me.position,
           _pb_aim_screen=lambda point,*args: point,
           _pb_head_pos=lambda e,*args: e.head, _pb_boneworld=lambda e,*args: e.head,
           BigWorld=Obj(player=lambda: player))
exec(compile(ast.Module(body=functions,type_ignores=[]),str(source),'exec'),env)
config[49] = env['_pb_target_session'](player)

def row(e=selected, distance=500, knocked=False, visible=True):
    return e,knocked,visible,e.position,distance

def frame(allc=()):
    rotations.clear()
    candidates = [(other,(50,60),(50,40),False,True,other.position,100)]
    env['_pb_nrs_tick'](player)
    env['_pb_silent'](player,candidates,list(allc))
    env['_pb_aim'](player,candidates,list(allc))
    return env['_PB_SIL']['t']

# Selection works behind the camera and ignores a closer player with the same name.
assert frame([row(other,100),row()]) == (20,2,-100)
assert not rotations
native = (Vec(0,0,0),Vec(0,0,1))
wrapped = env['_pb_wray'](lambda self: native)
assert wrapped(Obj())[1].x > 0

# Missing, occluded, knocked, excluded or out-of-range selection resumes camera aim.
for rows in ([],[row(other,100)],[row(distance=1001)],[row(knocked=True)],
             [row(visible=False)],[row(friend)]):
    assert frame(rows) is None
    assert rotations and env['_PB_AIM']['target'] == other.id
    assert wrapped(Obj()) is native
assert frame([row(distance=1000)]) is not None and not rotations
selected.visible = False  # A fresh visibility query overrides an old visible flag.
assert frame([row()]) is None and rotations
selected.visible = True

# All existing trigger combinations still apply to selected silent mode.
for mode in range(4):
    config[1] = mode
    for scoped in (False,True):
        for firing in (False,True):
            camera._gunSightOpened = scoped; rail._isFiring = firing
            assert (frame([row()]) is not None) == [True,scoped,firing and not scoped,firing or scoped][mode]
config[1] = 1; camera._gunSightOpened = True
assert frame([row()]) is not None
camera._gunSightOpened = False
assert wrapped(Obj()) is native  # Scope closed between target update and actual shot.
config[1] = 0

# Immediate selection changes invalidate the previous ray snapshot.
assert frame([row()]) is not None
delayed = env['_pb_wray'](lambda self: iter([native]))(Obj())
config[48] = other.id
assert wrapped(Obj()) is native
assert list(delayed)[0] is native  # Iterators cannot retain a cancelled selection.
assert frame([row(),row(other,100)]) == (1,2,10)
config[48] = 0
assert frame([row(),row(other,100)]) is None and rotations
config[48] = selected.id

# No selection is persisted into another match, even if entity IDs are reused.
old_session = config[49]
env['_pb_empty']()
assert env['_PB_SIL']['t'] is None
assert env['_pb_target_session'](player) > old_session
assert frame([row()]) is None and rotations
config[49] = env['_pb_target_session'](player)
assert frame([row()]) is not None

# A single shot can start after target acquisition but before the next frame.
config[1] = 4
rail._isFiring = False
assert frame([row()]) is None
assert env['_PB_SIL']['prepared']['entity'] is selected
assert wrapped(Obj()) is native
rail._isFiring = True
count = env['_PB_SIL']['n']
assert wrapped(Obj())[1].x > 0
assert wrapped(Obj())[1].x > 0
assert env['_PB_SIL']['n'] == count + 2
rail._isFiring = False
assert wrapped(Obj()) is native
rail._isFiring = True
env['_PB_SIL']['prepared']['ts'] -= 1
assert wrapped(Obj()) is native

def prepare_shot():
    rail._isFiring = False
    assert frame([row()]) is None
    assert env['_PB_SIL']['prepared'] is not None
    rail._isFiring = True

prepare_shot()
player.dtsCurRailID += 1
assert wrapped(Obj()) is native
player.dtsCurRailID -= 1
prepare_shot()
delayed = env['_pb_wray'](lambda self: iter([native]))(Obj())
config[48] = other.id
assert wrapped(Obj()) is native and list(delayed)[0] is native
config[48] = selected.id
prepare_shot()
config[49] += 1
assert wrapped(Obj()) is native
config[49] = env['_pb_target_session'](player)
prepare_shot()
config[47] = 0; config[13:15] = [0,0]
env['_pb_nrs_tick'](player)
assert env['_PB_SIL']['prepared'] is None and wrapped(Obj()) is native
config[47] = 1
prepare_shot()
env['_pb_empty']()
assert env['_PB_SIL']['prepared'] is None and wrapped(Obj()) is native
config[49] = env['_pb_target_session'](player)
config[1] = 0
print('silent target: inter-frame single shots redirect; release, expiry, weapon swap, selection, session and cleanup reject')

# Healer disables enemy silent modes and leaves shots native.
env['_pb_healer_active'] = lambda *args: True
env['_pb_healer_equipped'] = lambda *args: True
env['_pb_healer_select'] = lambda *args: None
env['_pb_nrs_tick'](player)
env['_pb_silent'](player,[],[row()])
assert not env['_PB_NRS']['sil'] and env['_PB_SIL']['t'] is None
env['_pb_healer_active'] = lambda *args: False
env['_pb_healer_equipped'] = lambda *args: False

# Turning the new mode off restores the existing global silent behavior.
config[47] = 0; config[13:15] = [0,1]
assert frame([row(other,100)]) == (1,2,10) and not rotations
config[13:15] = [0,0]
assert frame([row()]) is None and rotations
config[47] = 1; config[49] = 0
assert frame([row()]) is None and rotations
assert not env['_pb_target_silent_active'](player,config[:48])
print('silent target: ID selection, 360, global override, camera fallback, triggers, visibility, range, match reset and healer isolation passed')

# A world/mode transition can retain the same Python player instance.
first=env['_pb_target_session'](player)
player.spaceID=42
second=env['_pb_target_session'](player)
assert second>first and env['_pb_target_session'](player)==second
player.isEditMode=True
assert env['_pb_target_session'](player)>second
print('silent target: same-player world and Rostopia edit transitions invalidate old selection sessions')
