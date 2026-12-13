"""Exercise gameplay admission and ESP/action dispatch outside BattleGround classes."""
import ast
import time
from pathlib import Path
from types import SimpleNamespace as Obj

source=Path(__file__).resolve().parents[1]/'payload'/'RosPayload.py'
tree=ast.parse(source.read_text())
names={'_pb_local_entity','_pb_flag','_pb_world_position','_pb_gameplay_player','_pb_combat_entity','_pb_runtime_context','_pb_esp','_pb_esp_projection_xy','_pb_esp_projection_units'}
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
class FreeParadiseAvatar(RostopiaPlayAvatar): pass
class LobbyPreviewAvatar(RostopiaPlayAvatar): pass
class TrainingDummy:
    id=2;nickname='Training target';hp=100;isAlive=True;model=Obj();position=Vec(5,0,100)
class PickupItem(TrainingDummy): pass
class BattleGroundPlayer(RostopiaPlayAvatar): pass
class BattleGroundLobbyPlayer(RostopiaPlayAvatar): pass

published={};actions=[];callbacks=[];empty=[];scale_calls=[];scale_restores=[]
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
env.update(_pb_enemy_scale=lambda me, entities, cfg:scale_calls.append((me, entities, cfg)),
           _pb_rf_config=lambda:config, _pb_es_restore=lambda:scale_restores.append(True))
exec(compile(ast.Module(body=functions,type_ignores=[]),str(source),'exec'),env)
for cls in (RostopiaPlayAvatar,RostopiaEditAvatar,GenericPlayableAvatar,FreeParadiseAvatar,BattleGroundPlayer):
    player=cls();dummy=TrainingDummy();pickup=PickupItem();pickup.id=3
    env['BigWorld']=Obj(player=lambda:player,entities={1:player,2:dummy,3:pickup},
                        callback=lambda *args:callbacks.append(args))
    published.clear();actions.clear();empty.clear();scale_calls.clear()
    assert env['_pb_gameplay_player'](player)
    env['_pb_esp'](1)
    assert actions and actions[0][0] is player and not empty
    assert scale_calls and dummy in scale_calls[0][1] and pickup in scale_calls[0][1]
    assert len(actions[0][1])==1 and actions[0][1][0][0] is dummy
    assert len(published['esp'].splitlines())==2
    assert len(published['esp'].splitlines()[0].split())==22
    print('runtime dispatch passed:',cls.__name__)
# Aim's bot filter cannot prevent model scaling from seeing the entity.
config[25]=1;dummy.nickname='Bot';actions.clear();scale_calls.clear()
env['_pb_esp'](1)
assert dummy in scale_calls[0][1] and not actions[0][2]
config[25]=0;dummy.nickname='Training target'
# Scaling errors must not abort unrelated ESP/action dispatch.
def scale_failure(*args): raise RuntimeError('native model unavailable')
env['_pb_enemy_scale']=scale_failure;actions.clear()
env['_pb_esp'](1)
assert actions and scale_restores
env['_pb_enemy_scale']=lambda *args:None
assert not env['_pb_gameplay_player'](LobbyPreviewAvatar())
assert not env['_pb_gameplay_player'](BattleGroundLobbyPlayer())
assert not env['_pb_gameplay_player'](Obj(position=Vec(),camCtrlComp=Obj()))
assert not env['_pb_gameplay_player'](Obj(position=Vec(float('nan'),0,0)))
assert not env['_pb_combat_entity'](PickupItem())
assert env['_pb_combat_entity'](TrainingDummy())

# Editor has a world camera but no gun: allow non-weapon features to dispatch.
editor=RostopiaEditAvatar();del editor.dtsCurWeapon;del editor.dtsWeaponMagazineBullets
assert env['_pb_gameplay_player'](editor)
paradise=FreeParadiseAvatar();del paradise.dtsCurWeapon;del paradise.dtsWeaponMagazineBullets
assert env['_pb_gameplay_player'](paradise)
print('Rostopia: Play/Edit runtime dispatch, training entities, generic avatar, editor camera, lobby/invalid-object rejection passed')

# Run real collection, not just a class-name predicate: vehicles, duplicate
# local wrappers and same-name passengers must be separated before ESP/aim.
class BattleGroundCar(TrainingDummy): pass
class BattleGroundBicycle(TrainingDummy): pass
class BattleGroundTruck(TrainingDummy): pass
class BattleGroundVehicle(TrainingDummy): pass
class UnnamedChassis(BattleGroundVehicle): pass
player=RostopiaPlayAvatar();player.roleID=987;player.vehicleEntID=44
vehicles=[]
for index,cls in enumerate((BattleGroundCar,BattleGroundBicycle,BattleGroundTruck,UnnamedChassis),40):
    vehicle=cls();vehicle.id=index;vehicle.nickname='Local name';vehicles.append(vehicle)
marked=TrainingDummy();marked.id=46;marked.isVehicle=lambda:True;vehicles.append(marked)
local_alias=TrainingDummy();local_alias.id='1'
rider_alias=TrainingDummy();rider_alias.id=18;rider_alias.roleID='987'
passenger=TrainingDummy();passenger.id=19;passenger.nickname='Local name';passenger.vehicleEntID=44
env['BigWorld']=Obj(player=lambda:player,
    entities={entity.id:entity for entity in [player,local_alias,rider_alias,passenger]+vehicles},
    callback=lambda *args:callbacks.append(args))
published.clear();actions.clear()
env['_pb_esp'](1)
assert len(published['esp'].splitlines())==2, published.get('esp')
assert len(actions[0][1])==1 and actions[0][1][0][0] is passenger
for vehicle in vehicles:
    assert not env['_pb_combat_entity'](vehicle),type(vehicle).__name__
assert env['_pb_combat_entity'](passenger)  # Riding does not make a player a vehicle.
print('ESP collection: cars/bicycles/trucks/inherited vehicles/native markers excluded, local rider aliases rejected, same-name passenger retained')
