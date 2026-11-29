"""Slot-trigger lifecycle and native bag readback, with no synthetic counter writes."""
import ast
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import patch

source = Path(__file__).resolve().parents[1] / 'payload' / 'RosPayload.py'
tree = ast.parse(source.read_text())
functions = [n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in
             {'_pb_increase_ammo', '_pb_inc_trace_call', '_pb_inc_inventory_snapshot', '_pb_inc_trace_report'}]
class Magazine:
    def __init__(self, bag_gain=True):
        self.bullet_count=5; self.ammo_box_bullet_count=10; self.magazine_capacity=30
        self._bag=Obj(ammo=10)
        self.fills=0; self.refreshes=0; self.bag_gain=bag_gain; self.rejected=False
        self.on_refresh=None
    def refreshPackageBulletCount(self):
        self.refreshes+=1
        self.ammo_box_bullet_count=self._bag.ammo
        if self.on_refresh: self.on_refresh()
    def fillUpMagazineAndAmmoBox(self):
        self.fills+=1
        if self.rejected: return False
        self.bullet_count=self.magazine_capacity
        self.ammo_box_bullet_count+=90
        if self.bag_gain: self._bag.ammo+=90

def fixture():
    config=[0.0]*53; config[52]=1
    player=Obj(id=1); slot=[0]; clock=[1.0]; loading=[False]
    mags=[Magazine(),Magazine()]
    state=dict(enabled=False,owner=None,last_slot=None,pending=None,detail='OFF')
    def probe(me):
        if slot[0] not in (0,1): return (None,None,None,None,None,0,None)
        mag=mags[slot[0]]
        gun=getattr(mag,'weapon_id',1003)
        return ((slot[0],gun,20003,id(mag),id(mag)),mag.bullet_count,30,[],[mag],gun,mag)
    env=dict(_PB_INC=state,_PB_GUN_SLOTS=(0,1),_pb_ar_active_slot=lambda me:slot[0],
             _pb_ar_probe=probe,_pb_ar_is_reloading=lambda *args:loading[0])
    env['unicode']=str
    exec(compile(ast.Module(body=functions,type_ignores=[]),str(source),'exec'),env)
    tick=lambda:env['_pb_increase_ammo'](player,config)
    def settle():
        tick(); clock[0]+=.1; tick()
    return config,player,slot,clock,loading,mags,state,tick,settle

for bag_gain in (True,False):
    config,player,slot,clock,loading,mags,state,tick,settle=fixture()
    mags[1].bag_gain=bag_gain
    with patch('time.monotonic',lambda:clock[0]):
        tick(); assert sum(m.fills for m in mags)==0  # Enable only arms the feature.
        slot[0]=1; settle()
        assert mags[1].fills==1 and mags[0].fills==0 and mags[1].bullet_count==30
        assert state['detail'].startswith('Applied') == bag_gain
        assert mags[1].ammo_box_bullet_count == (100 if bag_gain else 10)
        for _ in range(100): clock[0]+=.1; tick()
        assert mags[1].fills==1  # Not an every-frame infinite-ammo hook.
        config[52]=0; tick(); slot[0]=0; settle()
        assert mags[0].fills==0 and mags[1].bullet_count==30  # Disable stops future fills.

config,player,slot,clock,loading,mags,state,tick,settle=fixture()
with patch('time.monotonic',lambda:clock[0]):
    tick(); slot[0]=1; tick(); slot[0]=0; clock[0]+=.1; tick()
    assert sum(m.fills for m in mags)==0  # Cancelled swap.
    config[44]=1; slot[0]=1; settle()
    assert sum(m.fills for m in mags)==0 and mags[1].refreshes==0  # Unlimited Ammo untouched.
    config[44]=0; tick(); assert mags[1].fills==0
    slot[0]=0; loading[0]=True; settle()
    assert mags[0].fills==0
    loading[0]=False; settle(); assert mags[0].fills==0  # No repeated retry during reload.
    slot[0]=1; mags[1].rejected=True; settle()
    assert mags[1].fills==1 and 'not accepted' in state['detail']
    settle(); assert mags[1].fills==1
    slot[0]=0; mags[0].on_refresh=lambda:slot.__setitem__(0,1); settle()
    assert mags[0].fills==0 and 'Weapon changed' in state['detail']

config,player,slot,clock,loading,mags,state,tick,settle=fixture()
with patch('time.monotonic',lambda:clock[0]):
    slot[0]=None; tick(); slot[0]=0; settle()
    assert sum(m.fills for m in mags)==0  # First valid weapon is a baseline, not a swap.
    slot[0]=1; mags[1].refreshPackageBulletCount=lambda:None; settle()
    assert mags[1].fills==0 and 'contract' in state['detail']
print('increase ammo: slot-only native fill, settled ownership, real bag readback, cancellation, reload/Unlimited isolation and rejected methods passed')

# A single-gun player can select fists and return to the same slot. Previously
# the non-gun selection was discarded and this stayed Armed forever.
config,player,slot,clock,loading,mags,state,tick,settle=fixture()
with patch('time.monotonic',lambda:clock[0]):
    tick(); slot[0]=3; settle()
    assert sum(m.fills for m in mags)==0
    slot[0]=0; settle()
    assert mags[0].fills==1
    settle(); assert mags[0].fills==1
    slot[0]=None; tick(); slot[0]=0; settle()
    assert mags[0].fills==1  # Unknown transition is not a real holster.
    mags[0].weapon_id=1013; settle()
    assert mags[0].fills==2  # Different gun, same slot.
    mags[0]=Magazine(); mags[0].weapon_id=1013; settle()
    assert mags[0].fills==0  # Object recreation alone is not another grant.
    config[44]=1; slot[0]=3; settle(); slot[0]=0; settle()
    config[44]=0; settle()
    assert mags[0].fills==0  # No deferred grant from Unlimited Ammo transitions.
print('single-gun holster/re-equip, same-slot weapon replacement, transient slot and object recreation regressions passed')

# Reproduce the phone report: reserve is read through BigWorld.getDtsItemCnt,
# fill writes local counters only, and sync resolves the slot through _bag.
class ReportedMagazine:
    def __init__(self, slot, bag):
        self.slot=slot; self._bag=bag; self.railData=Obj(BULLET_ID=22003)
        self.bullet_count=2; self.magazine_capacity=5; self.ammo_box_capacity=500
        self.ammo_box_bullet_count=0; self.enable_ammo=True; self.fills=0; self.refreshes=0
        self.fill_args=[]; self.local_only_fills=0
    def refreshPackageBulletCount(self):
        self.refreshes+=1
        self.ammo_box_bullet_count=BigWorld.player().getDtsItemCnt(self.railData.BULLET_ID)
    def fillUpMagazineAndAmmoBox(self):
        self.local_only_fills+=1
        self.bullet_count=self.magazine_capacity
        if self.enable_ammo: self.ammo_box_bullet_count=self.ammo_box_capacity
    def fillUpMagazine(self,count):
        self.fills+=1; self.fill_args.append(count)
        self.bullet_count+=count
        self.recycleOverFlowBullet()
        self.syncBullet()
    def recycleOverFlowBullet(self):
        if self.bullet_count>self.magazine_capacity:
            BigWorld.player().cell.requestRecycleBullet(self.railData.BULLET_ID,self.bullet_count-self.magazine_capacity)
            self.bullet_count=self.magazine_capacity
            self.syncBullet()
    def syncBullet(self):
        slot=self._bag.getWeaponIdxByMagazine(self)
        if slot is not None:
            BigWorld.player().cell.syncDtsWeaponMagazineBullet(slot,self.bullet_count)

for delayed_gain in (False,True):
    config,player,slot,clock,loading,mags,state,tick,settle=fixture()
    inventory={22003:0}; sync_calls=[]; recycle_calls=[]
    player.getDtsItemCnt=lambda item_id:inventory.get(item_id,0)
    player.cell=Obj(syncDtsWeaponMagazineBullet=lambda index,count:sync_calls.append((index,count)),
                    requestRecycleBullet=lambda item_id,count:recycle_calls.append((item_id,count)))
    BigWorld=Obj(player=lambda:player)
    bag=Obj(getWeaponIdxByMagazine=lambda mag:mag.slot)
    mags[:]=[ReportedMagazine(0,bag),ReportedMagazine(1,bag)]
    with patch('time.monotonic',lambda:clock[0]):
        tick();slot[0]=1;settle()
        assert mags[1].fills==1 and sync_calls==[(1,5),(1,5)]
        assert recycle_calls==[(22003,10)] and mags[1].fill_args==[13] and mags[1].local_only_fills==0
        assert mags[1].ammo_box_bullet_count==0 and not state['detail'].startswith('Applied')
        assert len(state['observations'])==1
        if delayed_gain: inventory[22003]=10
        clock[0]+=.2;tick()
        if delayed_gain:
            assert state['detail'].startswith('Applied') and not state['observations']
        else:
            clock[0]+=2;tick()
            assert 'bag reserve unchanged (0)' in state['detail'] and not state['observations']
        assert sync_calls==[(1,5),(1,5)] and mags[1].fills==1 and recycle_calls==[(22003,10)]
        report_function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_pb_ammo_method_report')
        namespace={}
        exec(compile(ast.Module(body=[report_function],type_ignores=[]),str(source),'exec'),namespace)
        before=(mags[1].fills,mags[1].refreshes,len(sync_calls))
        report='\n'.join(namespace['_pb_ammo_method_report'](mags[1],player))
        assert 'PLAYER.getDtsItemCnt' in report and 'recycleBullet' in report
        assert before==(mags[1].fills,mags[1].refreshes,len(sync_calls))
print('phone report regression: DTS-backed refresh without _bag, owned native sync, delayed reserve readback, no fake bag gain, read-only diagnostics passed')

# Capacity comes from the current native magazine, not a shotgun constant or
# cached previous weapon. Every completed swap can add again after the mag is full.
for capacity, ammo_id in ((5,22003),(30,22004),(1,22101),(45,22004),(100,22008)):
    config,player,slot,clock,loading,mags,state,tick,settle=fixture()
    inventory={ammo_id:10}; recycle_calls=[]; sync_calls=[]
    player.getDtsItemCnt=lambda item_id:inventory.get(item_id,0)
    def recycle(item_id,count):
        recycle_calls.append((item_id,count))
        inventory[item_id]=inventory.get(item_id,0)+count
    player.cell=Obj(syncDtsWeaponMagazineBullet=lambda index,count:sync_calls.append((index,count)),requestRecycleBullet=recycle)
    BigWorld=Obj(player=lambda:player)
    bag=Obj(getWeaponIdxByMagazine=lambda mag:mag.slot)
    mags[:]=[ReportedMagazine(0,bag),ReportedMagazine(1,bag)]
    for mag in mags:
        mag.magazine_capacity=capacity;mag.bullet_count=max(0,capacity-1);mag.railData.BULLET_ID=ammo_id
    with patch('time.monotonic',lambda:clock[0]):
        tick()
        for completed_swaps,new_slot in enumerate((1,0,1,0),1):
            slot[0]=new_slot;settle()
            assert inventory[ammo_id]==10+completed_swaps*(2*capacity)
            assert mags[new_slot].bullet_count==capacity
            assert mags[new_slot].ammo_box_bullet_count==inventory[ammo_id]
            assert recycle_calls[-1]==(ammo_id,2*capacity) and state['detail'].startswith('Applied')
        assert len(recycle_calls)==4
    print('per-weapon reserve accumulation passed: capacity',capacity,'gain per swap',2*capacity)

# If the native recycle call throws before clamping, do not leave an oversized
# local magazine or resend the request on subsequent frames.
config,player,slot,clock,loading,mags,state,tick,settle=fixture()
player.getDtsItemCnt=lambda item_id:0
def reject_recycle(*args): raise RuntimeError('native rejection')
player.cell=Obj(syncDtsWeaponMagazineBullet=lambda *args:None,requestRecycleBullet=reject_recycle)
BigWorld=Obj(player=lambda:player)
bag=Obj(getWeaponIdxByMagazine=lambda mag:mag.slot)
mags[:]=[ReportedMagazine(0,bag),ReportedMagazine(1,bag)]
with patch('time.monotonic',lambda:clock[0]):
    tick();slot[0]=1;settle()
    assert mags[1].bullet_count==2 and mags[1].fills==1 and 'failed' in state['detail']
    for _ in range(10): clock[0]+=.1;tick()
    assert mags[1].fills==1
print('native overflow rejection: temporary count restored, no automatic resend passed')
