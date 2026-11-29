"""Exercise gameplay admission and ESP/action dispatch outside BattleGround classes."""
import ast
import time
from pathlib import Path
from types import SimpleNamespace as Obj

source=Path(__file__).resolve().parents[1]/'payload'/'RosPayload.py'
tree=ast.parse(source.read_text())
names={'_pb_world_position','_pb_gameplay_player','_pb_combat_entity','_pb_runtime_context','_pb_esp'}
functions=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
class Vec:
    def __init__(self,x=0,y=0,z=0): self.x,self.y,self.z=x,y,z
class RostopiaSpace: pass
class RostopiaPlayAvatar:
    def __init__(self):
        self.id=1;self.position=Vec();self.camCtrlComp=Obj();self.space=RostopiaSpace()
        self.dtsCurWeapon=0;self.dtsWeaponMagazineBullets=[0]*10
    def getViewPos(self): return self.position
    def getViewDirection(self): return Vec(0,0,1)
class RostopiaEditAvatar(RostopiaPlayAvatar): pass
class GenericPlayableAvatar(RostopiaPlayAvatar): pass
class LobbyPreviewAvatar(RostopiaPlayAvatar): pass
class TrainingDummy:
    id=2;nickname='Training target';hp=100;isAlive=True;model=Obj();position=Vec(5,0,100)
class PickupItem(TrainingDummy): pass
class BattleGroundPlayer(RostopiaPlayAvatar): pass
class BattleGroundLobbyPlayer(RostopiaPlayAvatar): pass

published={};actions=[];callbacks=[];empty=[]
config=[0.0]*53;config[8:11]=[100,100,250]
env=dict(unicode=str,_RYOMENX_DIR='runtime',_PB_GEN=1,_PB_PATH='esp',_PB_STAT='stat',_PB_T=0,
         _PB_BMAP={},_PB_SKEL=[],_PB_BS={'s':None},_PB_TRG={'aim':0},_PB_SIL={'t':None},
         _PB_EMPTY=False,_PB_DIAG_TS=time.time(),_pb_publish=lambda path,text:published.__setitem__(path,text),
         _pb_aimcfg=lambda:config,_pb_w2s_get=lambda:(1,lambda p:(.5,.6-p.y*.01)),
         _pb_cam_pos=lambda me:me.position,_pb_head_pos=lambda e,*args:Vec(e.position.x,18,e.position.z),
         _pb_trackable=lambda e:e.isAlive,_pb_vis=lambda *args:1,_pb_health=lambda e:(100,100),
         _pb_wounded=lambda e:False,_pb_team_id=lambda e:2,_pb_enemy=lambda me,e:1,
         _pb_weapon_kind=lambda e:4,_pb_actions=lambda *args:actions.append(args),
         _pb_aim_line_frame=lambda *args:(0,0,0,0,0),_pb_target_session=lambda me:123,
         _pb_empty=lambda:empty.append(True))
exec(compile(ast.Module(body=functions,type_ignores=[]),str(source),'exec'),env)
for cls in (RostopiaPlayAvatar,RostopiaEditAvatar,GenericPlayableAvatar,BattleGroundPlayer,BattleGroundLobbyPlayer):
    player=cls();dummy=TrainingDummy();pickup=PickupItem();pickup.id=3
    env['BigWorld']=Obj(player=lambda:player,entities={1:player,2:dummy,3:pickup},
                        callback=lambda *args:callbacks.append(args))
    published.clear();actions.clear();empty.clear()
    assert env['_pb_gameplay_player'](player)
    env['_pb_esp'](1)
    assert actions and actions[0][0] is player and not empty
    assert len(actions[0][1])==1 and actions[0][1][0][0] is dummy
    assert len(published['esp'].splitlines())==2
    assert len(published['esp'].splitlines()[0].split())==20
    print('runtime dispatch passed:',cls.__name__)
assert not env['_pb_gameplay_player'](LobbyPreviewAvatar())
assert not env['_pb_gameplay_player'](Obj(position=Vec(),camCtrlComp=Obj()))
assert not env['_pb_gameplay_player'](Obj(position=Vec(float('nan'),0,0)))
assert not env['_pb_combat_entity'](PickupItem())
assert env['_pb_combat_entity'](TrainingDummy())

# Editor has a world camera but no gun: allow non-weapon features to dispatch.
editor=RostopiaEditAvatar();del editor.dtsCurWeapon;del editor.dtsWeaponMagazineBullets
assert env['_pb_gameplay_player'](editor)
print('Rostopia: Play/Edit runtime dispatch, training entities, generic avatar, editor camera, lobby/invalid-object rejection passed')
