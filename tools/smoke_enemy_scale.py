"""Native transform scale regression, including ownership and model replacement."""
import ast
from pathlib import Path
from types import SimpleNamespace as Obj
source = Path(__file__).resolve().parents[1] / 'payload/RosPayload.py'
names = {'_pb_es_components', '_pb_es_equal', '_pb_es_write', '_pb_es_restore', '_pb_enemy_scale'}
functions = [n for n in ast.parse(source.read_text()).body if isinstance(n, ast.FunctionDef) and n.name in names]
class Vector:
    def __init__(self, x, y, z): self.x, self.y, self.z = x, y, z
class Transform:
    def __init__(self, values=(1,1,1)):
        self.values = tuple(values)
        self.reject = self.unavailable = False
    @property
    def localScale(self):
        if self.unavailable: raise RuntimeError('temporarily unavailable')
        return Vector(*self.values)
    @localScale.setter
    def localScale(self, value):
        assert type(value) is Vector
        if self.unavailable: raise RuntimeError('temporarily unavailable')
        if not self.reject: self.values = (value.x, value.y, value.z)
class Proxy:
    def __init__(self, native): self.native = native
    @property
    def localScale(self): return self.native.localScale
    @localScale.setter
    def localScale(self, value): self.native.localScale = value
class GameObject:
    def __init__(self, transform): self.native = transform; self.churn = False
    @property
    def transform(self): return Proxy(self.native) if self.churn else self.native

def entity(key, relation=1, values=(1,1,1), combat=True):
    return Obj(id=key, relation=relation, combat=combat, gameObject=GameObject(Transform(values)))
player = Obj(spaceID=1, playable=True)
state = dict(records={}, scene=None, status_at=0)
reports = []
env = dict(_PB_ES_STATE=state, _RYOMENX_DIR='test',
    _pb_gameplay_player=lambda me: me is not None and me.playable,
    _pb_combat_entity=lambda e: e.combat,
    _pb_enemy=lambda me,e: e.relation,
    _pb_publish=lambda path,text: reports.append(text))
exec(compile(ast.Module(body=functions,type_ignores=[]), str(source),'exec'), env)
cfg=[0]*61;cfg[59],cfg[60]=1,3
scale=env['_pb_enemy_scale']; restore=env['_pb_es_restore']
foe=entity(2, values=(2,.5,1.5)); friend=entity(3,relation=0); unknown=entity(4,relation=-1); pickup=entity(5,combat=False)
items=[foe,friend,unknown,pickup]
scale(player,items,cfg)
assert foe.gameObject.native.values == (6,1.5,4.5)
assert all(e.gameObject.native.values == (1,1,1) for e in items[1:])
for _ in range(100): scale(player,items,cfg)
assert foe.gameObject.native.values == (6,1.5,4.5)
# Fresh proxy objects must not multiply an already-scaled native transform.
foe.gameObject.churn=True
for _ in range(20): scale(player,items,cfg)
assert foe.gameObject.native.values == (6,1.5,4.5)
cfg[60]=5;scale(player,items,cfg)
assert foe.gameObject.native.values == (10,2.5,7.5)
cfg[59]=0;scale(player,[],cfg)
assert foe.gameObject.native.values == (2,.5,1.5) and not state['records']
# Model replacement restores the retired model and scales the new one.
cfg[59],cfg[60]=1,2;foe.gameObject.churn=False
scale(player,[foe],cfg);old=foe.gameObject.native
foe.gameObject=GameObject(Transform((.5,.5,.5)))
scale(player,[foe],cfg)
assert old.values == (2,.5,1.5) and foe.gameObject.native.values == (1,1,1)
# Native model-scale changes establish a new baseline, not a forced unit scale.
foe.gameObject.native.values=(3,3,3);scale(player,[foe],cfg)
assert foe.gameObject.native.values == (6,6,6)
scale(player,[],cfg)
assert foe.gameObject.native.values == (3,3,3) and not state['records']
scale(player,[foe],cfg)
foe.gameObject.native.values=(4,4,4)
restore()
assert foe.gameObject.native.values == (4,4,4)
# Team changes, expired heartbeat and scene transitions restore originals.
for reason in ('team','expired','scene','lobby','nan'):
 foe.relation=1;player.playable=True;cfg[60]=2
 scale(player,[foe],cfg)
 assert foe.gameObject.native.values == (8,8,8)
 if reason=='team': foe.relation=0;scale(player,[foe],cfg)
 if reason=='expired': scale(player,[foe],None)
 if reason=='scene': player.spaceID+=1;scale(player,[],cfg)
 if reason=='lobby': player.playable=False;scale(player,[foe],cfg)
 if reason=='nan': cfg[60]=float('nan');scale(player,[foe],cfg)
 assert foe.gameObject.native.values == (4,4,4) and not state['records']
player.playable=True;foe.relation=1;cfg[60]=2
foe.gameObject.native.reject=True;state['status_at']=0
scale(player,[foe],cfg)
assert not state['records'] and 'applied 0' in reports[-1] and 'failed 1' in reports[-1]
foe.gameObject.native.reject=False;scale(player,[foe],cfg)
foe.gameObject.native.unavailable=True;restore()
assert state['records']
foe.gameObject.native.unavailable=False;restore()
assert not state['records'] and foe.gameObject.native.values == (4,4,4)
print('Enemy Scale: native localScale, no compounding, proxy churn, original restore, team/scene changes, heartbeat and rejected writes passed')
