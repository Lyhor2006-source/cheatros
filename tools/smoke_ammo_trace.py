"""Validate diagnostic ownership, real getter arguments and profiler restoration."""
import ast
import json
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import patch

scope=runpy.run_path(str(Path(__file__).with_name('smoke_increase_ammo.py')))
source=scope['source'];tree=ast.parse(source.read_text())
names={'_pb_increase_ammo','_pb_inc_trace_call','_pb_inc_inventory_snapshot','_pb_inc_trace_report'}
env={'unicode':str,'_PB_INC':{},'_PB_GUN_SLOTS':(0,1,2)}
exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names],type_ignores=[]),str(source),'exec'),env)
class Package:
    def __init__(self):self.itemList={22003:{'stack':{'number':1}},22004:{'stack':{'number':0}},90050:{'stack':{'number':1}}}
    def getItemCnt(self,itemID):return sum(row['number'] for row in self.itemList.get(itemID,{}).values())
class Cell:
    def __init__(self,package):self.package=package;self.recycle_calls=[];self.sync_calls=[]
    def requestRecycleBullet(self,item_id,count):
        self.recycle_calls.append((item_id,count))
        self.package.itemList[item_id]['stack']['number']+=count
    def syncDtsWeaponMagazineBullet(self,slot,count):self.sync_calls.append((slot,count))
class Player:
    def __init__(self):self.dtsItemPackage=Package();self.cell=Cell(self.dtsItemPackage)
    def getDtsItemCnt(self,itemID):return self.dtsItemPackage.getItemCnt(itemID)
player=Player();slot=[0];clock=[1.0];state=env['_PB_INC'];config=[0.0]*53;config[52]=1
bag=Obj(getWeaponIdxByMagazine=lambda mag:mag.slot)
Magazine=scope['ReportedMagazine']
Magazine.refreshPackageBulletCount.__globals__['BigWorld']=Obj(player=lambda:player)
mags=[Magazine(i,bag) for i in range(3)]
for mag,capacity,ammo_id in zip(mags,(5,30,1),(22003,22004,90050)):
    mag.magazine_capacity=capacity;mag.bullet_count=0;mag.railData.BULLET_ID=ammo_id
def probe(me):
    mag=mags[slot[0]];gun=90050 if slot[0]==2 else 1003
    return ((slot[0],gun,20003,id(mag),id(mag)),mag.bullet_count,mag.magazine_capacity,[],[mag],gun,mag)
env.update(_pb_ar_active_slot=lambda me:slot[0],_pb_ar_probe=probe,_pb_ar_is_reloading=lambda *args:False)
before_profile=sys.getprofile()
with patch('time.monotonic',lambda:clock[0]):
    env['_pb_increase_ammo'](player,config)
    for active in (1,2,0):
        slot[0]=active;env['_pb_increase_ammo'](player,config);clock[0]+=.1;env['_pb_increase_ammo'](player,config)
assert sys.getprofile() is before_profile
assert state['slot_results']['0']['before']['capacity']==5 and state['slot_results']['0']['requested_gain']==10
assert state['slot_results']['2']['weapon']==90050 and state['slot_results']['2']['requested_gain']==2
record=state['slot_results']['0']
assert record['ammo_ids']==[22003]
calls=[row for row in record['events'] if row['method']=='requestRecycleBullet' and row['event']=='call']
assert len(calls)==1 and calls[0]['locals']=={'item_id':22003,'count':10}
assert record['inventory_before']['items']['22003']['stack']['number']==1
assert record['inventory_after']['items']['22003']['stack']['number']==11
text=env['_pb_inc_trace_report']()
assert 'no network packet or server acknowledgement capture' in text
data=json.loads(text[text.index('{'):]);assert len(data['slot_results'])==3

# Profiling stays local to the synchronous diagnostic call and is restored on errors.
try:
    env['_pb_inc_trace_call'](player,mags[0],{},'failure',lambda:(_ for _ in ()).throw(RuntimeError('test')))
except RuntimeError:pass
else:raise AssertionError('native exception was swallowed')
assert sys.getprofile() is before_profile
def existing_profiler(*args):pass
sys.setprofile(existing_profiler)
try:
    skipped={}
    assert env['_pb_inc_trace_call'](player,mags[0],skipped,'read',lambda:42)==42
    assert sys.getprofile() is existing_profiler and 'trace_limit' in skipped
finally:sys.setprofile(before_profile)
class UnavailableInventory:
    @property
    def dtsItemPackage(self):raise RuntimeError('scene transitioning')
    @property
    def cell(self):raise RuntimeError('scene transitioning')
assert env['_pb_inc_trace_call'](UnavailableInventory(),mags[0],{},'read',lambda:42)==42
assert sys.getprofile() is before_profile
assert env['_pb_inc_inventory_snapshot'](UnavailableInventory(),{})['package_type']=='<unavailable>'
print('ammo trace: all slots retained, real ammo ID/count arguments, bounded inventory snapshots, exception/profiler restoration and evidence limits passed')
