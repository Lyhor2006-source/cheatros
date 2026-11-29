"""Slot-trigger lifecycle and native bag readback, with no synthetic counter writes."""
import ast
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import patch

source = Path(__file__).resolve().parents[1] / 'payload' / 'RosPayload.py'
tree = ast.parse(source.read_text())
function = next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_pb_increase_ammo')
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
        return ((slot[0],1003,20003,id(mag),id(mag)),mag.bullet_count,30,[],[mag],1003,mag)
    env=dict(_PB_INC=state,_PB_GUN_SLOTS=(0,1),_pb_ar_active_slot=lambda me:slot[0],
             _pb_ar_probe=probe,_pb_ar_is_reloading=lambda *args:loading[0])
    exec(compile(ast.Module(body=[function],type_ignores=[]),str(source),'exec'),env)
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
