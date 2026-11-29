"""Exercise independent FOV-limited healer shots, matching lines and swap invalidation."""
import ast
import sys
import time
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import patch

source = Path(__file__).resolve().parents[1] / 'payload' / 'RosPayload.py'
tree = ast.parse(source.read_text())
names = {'_pb_healer_point', '_pb_healer_visible', '_pb_healer_active', '_pb_healer_equipped', '_pb_healer_gun',
         '_pb_healer_select', '_pb_aim_weapon_key', '_pb_local_entity', '_pb_loot_value', '_pb_loot_kind',
         '_pb_aim', '_pb_silent', '_pb_nrs_tick', '_pb_flag', '_pb_aim_trigger', '_pb_aim_screen',
         '_pb_enemy', '_pb_team_id', '_pb_squad_member', '_pb_wounded', '_pb_trackable',
         '_pb_target_mode', '_pb_target_match', '_pb_target_session', '_pb_target_silent_active',
         '_pb_wray', '_pb_silgen', '_pb_ray_result', '_pb_ray_pack', '_pb_ray_changed', '_pb_origin',
         '_pb_redir', '_pb_isvec', '_pb_aim_line_preview', '_pb_aim_line_frame', '_pb_actions'}
class Vec:
    def __init__(self, x=0, y=0, z=0): self.x,self.y,self.z=x,y,z
config = [0.0] * 53
config[1] = 3  # Enemy trigger mode does not gate healer assistance.
config[2] = 10  # Teammates must be inside the shared on-screen FOV.
config[8:11] = [100,100,5]
config[45:47] = [1,100]
config[50] = 1
rotations = []
player = Obj(id=1,teamID=1,position=Vec(),dtsCurWeapon=0,dtsCurRailID=20011,
             dtsWeapon0={'weaponID':1011,'name':'Healer Gun'},
             dtsWeapon1={'weaponID':1012,'name':'MP7'},
             camCtrlComp=Obj(onRotateCameraFromUser=rotations.append),
             getViewPos=lambda:Vec(),getViewDirection=lambda:Vec(0,0,1))
state = dict(_PB_AIM={},_PB_HEAL={},_PB_TRG={},_PB_NRS={},_PB_SIL={},unicode=str,
             _pb_space=lambda:None,_pb_aimcfg=lambda:config,_pb_nrs_install=lambda:None,
             _PB_FRAME_W2S=lambda point:(.5+point.x/100.0,.5-point.y/100.0) if point.z>=0 else None,
             _pb_ar_active_slot=lambda me:me.dtsCurWeapon,
             _pb_ar_read=lambda obj,key:obj.get(key) if isinstance(obj,dict) else getattr(obj,key,None),
             _pb_boneworld=lambda e,key:e.chest,_pb_vis=lambda *_:True,
             _pb_health=lambda e:(e.hp,100),BigWorld=Obj(player=lambda:player))
exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names],type_ignores=[]),str(source),'exec'),state)
def teammate(eid=2,team=1,x=1,z=100,hp=50):
    return Obj(id=eid,teamID=team,position=Vec(x,0,z),chest=Vec(x,2,z),hp=hp,isAlive=True)
injured=teammate();downed=teammate(4,x=-1,hp=0);downed.isAlive=False;downed.isWounded=True
enemy=teammate(3,team=2)
def candidate(entity=injured,visible=True,distance=500,knocked=False):
    return entity,None,None,knocked,visible,entity.position,distance,getattr(entity, 'hp', 100),100
def frame(rows):
    state['_pb_nrs_tick'](player)
    state['_pb_silent'](player,[],[],rows)
    state['_pb_aim'](player,[],[],rows)
    assert not rotations, 'Healer must never rotate the camera'
    return state['_PB_SIL'].get('entity')
assert frame([candidate()]) is injured
assert state['_PB_SIL']['healer'] and state['_PB_NRS']['sil']
assert config[13:15]==[0,0] and state['_PB_AIM']['target'] is None
assert state['_PB_TRG']['line'][2]==3
# A teammate behind the camera or outside FOV cannot receive a shot/line.
injured.position.z=injured.chest.z=-100
assert frame([candidate()]) is None
assert state['_pb_aim_line_frame'](player,config,1,lambda p:None,[],[],[candidate()])[0]==0
injured.position.z=injured.chest.z=100
injured.position.x=injured.chest.x=20
assert frame([candidate()]) is None
injured.position.x=injured.chest.x=1
assert frame([candidate()]) is injured
assert frame([candidate(),candidate(downed,knocked=True)]) is downed
for rows in ([],[candidate(enemy)],[candidate(visible=False)],[candidate(distance=1001)],
             [candidate(distance=float('nan'))],[candidate(player)]):
    assert frame(rows) is None
with patch.dict(sys.modules,{'shoot_utils':Obj(isCanBeShot=lambda *_:False)}):
    assert frame([candidate()]) is None
with patch.dict(sys.modules,{'shoot_utils':Obj(isCanBeShot=lambda *_:True)}):
    assert frame([candidate(visible=False)]) is injured
native=(Vec(),Vec(0,0,1))
wrapped=state['_pb_wray'](lambda self:native)
assert frame([candidate()]) is injured
assert wrapped(Obj())[1].x>0
# Swap before the next frame: stale rail and old slot data cannot retain healer.
player.dtsCurWeapon=1
assert state['_pb_aim_line_frame'](player,config,1,lambda p:None)[0]==0
assert wrapped(Obj()) is native
assert state['_PB_HEAL']['target'] is None and state['_PB_SIL']['t'] is None
assert frame([candidate()]) is None and not state['_PB_NRS']['sil']
# Same-slot replacement with an unchanged rail must also invalidate.
player.dtsCurWeapon=0
assert frame([candidate()]) is injured
player.dtsWeapon0={'weaponID':1012,'name':'MP7'}
assert wrapped(Obj()) is native
# Re-equipping, disabling healer and switching with a lazy native iterator.
player.dtsWeapon0={'weaponID':1011,'name':'Healer Gun'}
assert frame([candidate()]) is injured
lazy=state['_pb_wray'](lambda self:iter([native,native]))(Obj())
assert next(lazy)[1].x>0
player.dtsCurWeapon=1
assert next(lazy) is native
player.dtsCurWeapon=0
assert frame([candidate()]) is injured
# State cleanup runs even if action processing is within its throttle window.
player.dtsCurWeapon=1
state['_PB_ACTION_TS']=10.0
with patch('time.time',lambda:10.0):
    state['_pb_actions'](player,[],[],[candidate()])
assert state['_PB_SIL']['t'] is None and state['_PB_HEAL']['target'] is None
player.dtsCurWeapon=0
assert frame([candidate()]) is injured
config[45]=0
assert wrapped(Obj()) is native and frame([candidate()]) is None
config[45]=1
# Native MP7 metadata overrides an obsolete healer assumption for ID 1011.
with patch.dict(sys.modules,{'legacyProperties':Obj(getBattleGroundPropData=lambda wid:Obj(NAME='MP7',MODEL='weapons/smg_mp7'))}):
    assert not state['_pb_healer_active'](player,config)
# Missing metadata and ambiguous rail alone cannot assert healer identity.
player.dtsWeapon0={'weaponID':1011};player.dtsCurRailID=90050
assert not state['_pb_healer_active'](player,config)
player.dtsWeapon0={'weaponID':4011,'NAME':'localized name','MODEL':'weapons/wp_healer'}
assert state['_pb_healer_active'](player,config)
config[47:50]=[1,enemy.id,999]
assert frame([candidate()]) is injured  # Selected enemy cannot replace the healer target.
for roster in ([22],['22'],[Obj(id=22)],[{'id':'22'}],{'22':Obj()}):
    assert state['_pb_squad_member'](Obj(validBattleTeammates=roster),Obj(id=22))
print('healer: independent FOV-limited silent shots, matching teammate line, downed priority, visibility/range, no camera rotation, MP7 exclusion and immediate/lazy/same-slot swap resets passed')

# The native position wrapper may not be constructible from three floats.
# Drawing must still project the fresh healer target using native Math.Vector3.
player.dtsWeapon0={'weaponID':4011,'data':{'MODEL_PATH':'weapons/wp_healer'}}
config[45]=1;config[50:52]=[1,0]
assert frame([candidate()]) is injured
class ReadOnlyPosition:
    def __init__(self):self.x=self.y=self.z=0
player.position=ReadOnlyPosition()
state['_PB_NRS']['sil']=False
with patch.dict(sys.modules, {'Math':Obj(Vector3=Vec)}):
    result=state['_pb_aim_line_frame'](player,config,1,lambda point:(.6,.4))
    assert result==(3,injured.id,.6,.4,1)
player.dtsCurWeapon=1
assert state['_pb_aim_line_frame'](player,config,1,lambda point:(.6,.4))[0]==0
print('healer line regression: read-only position wrapper, native vector projection, fresh snapshot without hook gating and swap invalidation passed')

# Moving out of FOV clears both the selected ray target and the matching line;
# moving back in acquires it with enemy Master/Silent/360 all still disabled.
player.dtsCurWeapon=0;player.position=Vec()
config[0]=config[13]=config[14]=config[47]=0
assert frame([candidate()]) is injured
assert state['_PB_TRG']['line'][0]==injured.id
injured.chest.x=30
assert frame([candidate()]) is None
assert state['_pb_aim_line_frame'](player,config,1,lambda point:(.8,.5),[],[],[candidate()])[0]==0
assert wrapped(Obj()) is native
injured.chest.x=1
assert frame([candidate()]) is injured and state['_PB_TRG']['line'][0]==injured.id
assert wrapped(Obj())[1].x>0
# Framebuffer projection uses the same UI-pixel circle as normalized projection.
state['_PB_FRAME_W2S']=lambda point:(180,150)
config[16:22]=[300,300,0,0,300,300]
assert frame([candidate()]) is injured  # Exactly on the 10px FOV boundary.
state['_PB_FRAME_W2S']=lambda point:(181,150)
assert frame([candidate()]) is None
state['_PB_FRAME_W2S']=lambda point:(float('nan'),.5)
assert frame([candidate()]) is None
print('healer FOV: independent toggles, boundary/pixel scaling, exit/reentry, shot-line agreement and invalid/behind projection rejection passed')

# All enemy camera/silent/360/selected-target modes stay blocked on a healer,
# including when healer assistance is off or its rail is still transitioning.
state['_PB_FRAME_W2S']=lambda point:(.51,.48)
config[16:22]=[0]*6;config[0]=1;config[13]=config[14]=1;config[47]=1
config[48]=enemy.id;config[49]=999
player.dtsCurWeapon=0
config[45]=0
for pending in (False,True):
    if pending:player.slot2CurRailID={0:99999}
    else:player.__dict__.pop('slot2CurRailID',None)
    state['_pb_nrs_tick'](player)
    state['_pb_silent'](player,[],[(enemy,False,True,enemy.position,100)],[candidate()])
    state['_pb_aim'](player,[],[(enemy,False,True,enemy.position,100)],[candidate()])
    assert not state['_PB_NRS']['sil'] and state['_PB_SIL']['t'] is None and not rotations
    assert state['_pb_aim_line_frame'](player,config,1,lambda point:(.51,.48),[],[(enemy,False,True,enemy.position,100)],[candidate()])[0]==0
player.__dict__.pop('slot2CurRailID',None)
config[45]=1
assert frame([candidate()]) is injured and not rotations
assert state['_pb_aim_line_frame'](player,config,1,lambda point:(.51,.48))[0:2]==(3,injured.id)
# An ordinary gun still enables the user's normal enemy silent modes.
player.dtsCurWeapon=1
state['_pb_nrs_tick'](player)
assert state['_PB_NRS']['sil'] and not state['_pb_healer_equipped'](player)
print('healer role isolation: enemy Aim Assist/Silent/360/selected-target and enemy lines blocked on healer, assistance-off/rail-transition cases, ordinary-gun modes preserved')

# Camera-only enemy Aim Assist also stays off while holding a healer.
player.dtsCurWeapon=0;config[45]=0;config[13]=config[14]=config[47]=0;config[1]=0
state['_pb_aim'](player,[(enemy,(51,60),(51,40),False,True,enemy.position,100)],[],[candidate()])
assert state['_PB_AIM']['target'] is None and state['_PB_TRG']['line'] is None and not rotations
# Reject an old enemy snapshot immediately, before the next native tick.
config[13]=config[14]=1
state['_PB_NRS']['sil']=True
state['_PB_SIL'].update(t=(1,2,100),tv=1,entity=enemy,player=player,healer=False,
                        weapon_key=state['_pb_aim_weapon_key'](player),ts=time.monotonic())
assert wrapped(Obj()) is native
assert state['_pb_aim_line_frame'](player,config,1,lambda point:(.51,.48))[0]==0
print('healer enemy guard: camera-only mode and pre-tick stale enemy ray/line snapshots rejected')

# Exact on-phone reproduction: no English name/model in dtsWeapon2, native
# healer weapon and rail both 90050. This previously reported held=0.
player.dtsCurWeapon=2;player.dtsCurRailID=90050;player.dtsWeapon2={'weaponID':90050}
config[45]=1;config[0]=config[13]=config[14]=1;config[47]=0
state['_PB_FRAME_W2S']=lambda point:(.51,.48)
assert state['_pb_healer_equipped'](player) and state['_pb_healer_active'](player,config)
assert frame([candidate()]) is injured
assert state['_pb_aim_line_frame'](player,config,1,lambda point:(.51,.48))[0:2]==(3,injured.id)
assert not rotations
config[45]=0
assert frame([candidate()]) is None and not state['_PB_NRS']['sil']
assert state['_pb_aim_line_frame'](player,config,1,lambda point:(.51,.48))[0]==0
player.dtsCurWeapon=1
assert not state['_pb_healer_equipped'](player)
print('device healer identity regression: slot 2, weaponID/railID 90050, unnamed native record, teammate line and enemy exclusion passed')
