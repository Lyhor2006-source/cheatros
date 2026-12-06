"""Production healer camera aimlock: full strength, FOV and native projectile isolation."""
import ast
import math
import sys
import time
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import patch
source=Path(__file__).resolve().parents[1]/'payload'/'RosPayload.py'
tree=ast.parse(source.read_text())
names={'_pb_healer_point','_pb_healer_visible','_pb_healer_active','_pb_healer_equipped','_pb_healer_gun',
       '_pb_healer_select','_pb_healer_lock','_pb_aim_weapon_key','_pb_local_entity','_pb_loot_value','_pb_loot_kind',
       '_pb_aim','_pb_silent','_pb_nrs_tick','_pb_flag','_pb_aim_trigger','_pb_aim_screen',
       '_pb_enemy','_pb_team_id','_pb_squad_member','_pb_wounded','_pb_trackable',
       '_pb_target_mode','_pb_target_match','_pb_target_session','_pb_target_silent_active',
       '_pb_wray','_pb_silgen','_pb_ray_result','_pb_ray_pack','_pb_ray_changed','_pb_origin',
       '_pb_redir','_pb_isvec','_pb_aim_line_preview','_pb_aim_line_frame','_pb_actions'}
class Vec:
    def __init__(self,x=0,y=0,z=0):self.x,self.y,self.z=x,y,z
config=[0.0]*53
config[1]=3;config[2]=10;config[4]=30;config[8:11]=[100,100,5]
config[45:47]=[1,100];config[50]=1
rotations=[]
player=Obj(id=1,teamID=1,position=Vec(),dtsCurWeapon=2,dtsCurRailID=90050,
           dtsWeapon2={'weaponID':90050},dtsWeapon1={'weaponID':1012,'name':'MP7'},
           camCtrlComp=Obj(onRotateCameraFromUser=rotations.append,_rotate_factor_x=.2,_rotate_factor_y=.2),
           getViewPos=lambda:Vec(),getViewDirection=lambda:Vec(0,0,1))
state=dict(_PB_AIM={},_PB_HEAL={},_PB_TRG={},_PB_NRS={},_PB_SIL={},unicode=str,
           _pb_space=lambda:None,_pb_aimcfg=lambda:config,_pb_nrs_install=lambda:None,
           _PB_FRAME_W2S=lambda p:(.5+p.x/100,.5-p.y/100) if p.z>=0 else None,
           _pb_ar_active_slot=lambda me:me.dtsCurWeapon,
           _pb_ar_read=lambda obj,key:obj.get(key) if isinstance(obj,dict) else getattr(obj,key,None),
           _pb_boneworld=lambda e,key:e.chest,_pb_vis=lambda *_:True,
           _pb_health=lambda e:(e.hp,100),BigWorld=Obj(player=lambda:player))
exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names],type_ignores=[]),str(source),'exec'),state)
def teammate(eid=2,team=1,x=1,z=100,hp=50):
    return Obj(id=eid,teamID=team,position=Vec(x,0,z),chest=Vec(x,2,z),hp=hp,isAlive=True)
injured=teammate();downed=teammate(4,x=-1,hp=0);downed.isAlive=False;downed.isWounded=True
enemy=teammate(3,team=2)
def candidate(e=injured,visible=True,distance=500,knocked=False):
    return e,None,None,knocked,visible,e.position,distance,getattr(e,'hp',100),100
def frame(rows):
    rotations.clear();state['_pb_nrs_tick'](player)
    state['_pb_silent'](player,[],[],rows);state['_pb_aim'](player,[],[],rows)
    assert not state['_PB_NRS']['sil'] and state['_PB_SIL']['t'] is None
    return state['_PB_AIM'].get('target')
assert frame([candidate()])==injured.id
assert len(rotations)==1 and state['_PB_TRG']['rotated']==1
full=rotations[-1]
length=math.sqrt(1+4+10000)
assert math.isclose(full[0],math.degrees(math.atan2(1,100))/.2,rel_tol=1e-12)
assert math.isclose(full[1],-math.degrees(math.asin(2/length))/.2,rel_tol=1e-12)
assert state['_PB_TRG']['line']==(injured.id,(1,2,100),3)
assert state['_pb_aim_line_frame'](player,config,1,lambda p:(.51,.48))==(3,injured.id,.51,.48,1)
# Full lock is independent of the normal Aim Assist percentage, master, trigger
# and enemy silent/360/selected-target toggles.
for power in (10,30,40,100):
    config[4]=power;config[0]=config[13]=config[14]=config[47]=1
    config[48:50]=[enemy.id,999]
    assert frame([candidate()])==injured.id and rotations[-1]==full
assert frame([candidate(),candidate(downed,knocked=True)])==downed.id
for rows in ([],[candidate(enemy)],[candidate(visible=False)],[candidate(distance=1001)],
             [candidate(distance=float('nan'))],[candidate(player)]):
    assert frame(rows) is None and not rotations and state['_PB_TRG']['line'] is None
injured.chest.x=30
assert frame([candidate()]) is None
injured.chest.x=1;injured.chest.z=-100
assert frame([candidate()]) is None
injured.chest.z=100
with patch.dict(sys.modules,{'shoot_utils':Obj(isCanBeShot=lambda *_:False)}):
    assert frame([candidate()]) is None
assert frame([candidate()])==injured.id
# Native rays and lazy iterators are never redirected by healer aimlock.
native=(Vec(),Vec(0,0,1));wrapped=state['_pb_wray'](lambda self:native)
assert wrapped(Obj()) is native
assert next(state['_pb_wray'](lambda self:iter([native]))(Obj())) is native
# Even a legacy healer snapshot cannot enable the removed silent feature.
state['_PB_NRS']['sil']=True
state['_PB_SIL'].update(t=(1,2,100),tv=1,entity=injured,player=player,healer=True,
                       weapon_key=state['_pb_aim_weapon_key'](player),ts=time.monotonic())
assert wrapped(Obj()) is native
# Toggle off and rail-transition cases cannot fall back to enemy aiming.
config[45]=0
assert frame([candidate()]) is None and not rotations
assert state['_pb_aim_line_frame'](player,config,1,lambda p:(.51,.48))[0]==0
config[45]=1;player.slot2CurRailID={2:12345}
assert frame([candidate()]) is None
player.__dict__.pop('slot2CurRailID')
assert frame([candidate()])==injured.id
# Switching to a regular gun restores enemy silent modes but invalidates the
# previous healer line immediately, before camera processing runs again.
player.dtsCurWeapon=1
assert state['_pb_aim_line_frame'](player,config,1,lambda p:None)[0]==0
state['_pb_nrs_tick'](player);assert state['_PB_NRS']['sil']
# Confirmed healer identity remains independent of metadata names.
player.dtsCurWeapon=2
assert state['_pb_healer_equipped'](player)
# UI retina pixels and normalized coordinates share the same FOV boundary.
config[16:22]=[300,300,0,0,300,300]
state['_PB_FRAME_W2S']=lambda p:(180,150)
assert frame([candidate()])==injured.id
state['_PB_FRAME_W2S']=lambda p:(181,150)
assert frame([candidate()]) is None
print('healer camera lock: 100-percent correction, FOV/visibility/team filters, matching line, independent toggles, native shots, legacy silent rejection and swap isolation passed')

state['_PB_FRAME_W2S']=lambda point:(.51,.48)
assert frame([candidate()])==injured.id
class ReadOnlyPosition:
    def __init__(self):self.x=self.y=self.z=0
player.position=ReadOnlyPosition()
with patch.dict(sys.modules,{'Math':Obj(Vector3=Vec)}):
    assert state['_pb_aim_line_frame'](player,config,1,lambda point:(.51,.48))==(3,injured.id,.51,.48,1)
print('healer camera line: native vector fallback for a read-only position wrapper passed')
