"""Native collision/swim control lifecycle; no game/server behavior is simulated."""
import ast,sys
from pathlib import Path
from types import SimpleNamespace as Obj
source=Path(__file__).resolve().parents[1]/'payload/RosPayload.py'
names={'_pb_pass_context','_pb_pass_restore','_pb_pass_tick'}
functions=[n for n in ast.parse(source.read_text()).body if isinstance(n,ast.FunctionDef) and n.name in names]
sys.modules['libclaudia']=Obj()
sys.modules['libclaudia.Enumerations']=Obj(PhysicsMask=Obj(GROUP_TERRAIN=1))
sys.modules['const']=Obj(PlayerPose=Obj(STAND=1,SQUAT=2,CRAWL=3))
class Character:
    def __init__(self): self.filter=65535;self.gravity=9.8
class Player:
    def __init__(self):
        self.spaceID=1;self.checkSwimmingTid=7;self.isSwimming=True;self.isHoldBreathing=True
        self.move=Obj(character=Character(),chInScene=True)
        self.starts=self.checks=self.exits=self.breath_stops=0
    def GetComponent(self,name): assert name=='MoveUnit';return self.move
    def swimStartCheck(self): self.starts+=1;self.checkSwimmingTid=7
    def swimProceedStartCheck(self): self.starts+=1;self.checkSwimmingTid=8
    def checkPlayerInWater(self,*args): self.checks+=1;return 'native-water-result'
    def activeSwim(self): self.swimStartCheck()
    def deActiveSwim(self):
        self.exits+=1;self.checkSwimmingTid=0
        if self.isSwimming:
            self.isSwimming=False
            # The native exit normally rearms detection; the installed gate must suppress it.
            self.swimStartCheck()
    def stopHoldBreathCountDown(self): self.breath_stops+=1;self.isHoldBreathing=False

def setup():
 p=Player();cfg=[0]*64;state={'wall':None,'water':None,'status_at':0,'detail':''};current=[p];fresh=[True]
 env=dict(_PB_PASS_STATE=state,_pb_gameplay_player=lambda me:me is not None,
          BigWorld=Obj(player=lambda:current[0]),_pb_rf_config=lambda:cfg if fresh[0] else None,
          _pb_publish=lambda *args:None,_RYOMENX_DIR='test')
 exec(compile(ast.Module(body=functions,type_ignores=[]),str(source),'exec'),env)
 return p,cfg,state,current,fresh,env
for walls,water in ((0,0),(1,0),(0,1),(1,1)):
 p,c,s,current,fresh,e=setup();c[62:64]=[walls,water]
 e['_pb_pass_tick'](p,c)
 assert p.move.character.filter==(1 if walls else 65535)
 assert p.move.character.gravity==9.8
 if water:
  assert not p.isSwimming and p.checkSwimmingTid==0 and p.breath_stops==1
  assert p.checkPlayerInWater()==None and p.checks==0
  p.activeSwim();assert p.checkSwimmingTid==0
 for _ in range(20):e['_pb_pass_tick'](p,c)
 c[62:64]=[0,0];e['_pb_pass_tick'](p,c)
 assert p.move.character.filter==65535 and s['water'] is None and s['wall'] is None
 assert p.checkPlayerInWater()=='native-water-result'
 if water: assert p.checkSwimmingTid==7 and p.starts==1
 print('Pass-through toggles passed:',walls,water)
for transition in ('stale','vehicle','scene','character','player'):
 p,c,s,current,fresh,e=setup();c[62:64]=[1,1];e['_pb_pass_tick'](p,c);old=p.move.character
 if transition=='stale': fresh[0]=False;e['_pb_pass_tick'](p,None)
 if transition=='vehicle': p.inLandVehicle=True;e['_pb_pass_tick'](p,c)
 if transition=='scene':p.spaceID=2;c[62:64]=[0,0];e['_pb_pass_tick'](p,c)
 if transition=='character':p.move.character=Character();e['_pb_pass_tick'](p,c)
 if transition=='player':current[0]=None;e['_pb_pass_tick'](None,c)
 assert old.filter==65535
 if transition!='character': assert not s['wall'] and not s['water']
# Delegation must happen immediately on stale config, before the next tick.
p,c,s,current,fresh,e=setup();c[63]=1;e['_pb_pass_tick'](p,c);fresh[0]=False
assert p.checkPlayerInWater()=='native-water-result'
# External method/filter ownership survives disable; native reset is a new baseline.
p,c,s,current,fresh,e=setup();c[62:64]=[1,1];e['_pb_pass_tick'](p,c)
replacement=lambda:123;p.checkPlayerInWater=replacement;p.move.character.filter=1234
c[62:64]=[0,0];e['_pb_pass_tick'](p,c)
assert p.checkPlayerInWater is replacement and p.move.character.filter==1234
p,c,s,current,fresh,e=setup();c[62]=1;e['_pb_pass_tick'](p,c)
p.move.character.filter=321;e['_pb_pass_tick'](p,c);assert p.move.character.filter==1
c[62]=0;e['_pb_pass_tick'](p,c);assert p.move.character.filter==321
# A build lacking native swim APIs must not claim success or leave a wall mutation.
p,c,s,current,fresh,e=setup();p.deActiveSwim=None;c[62:64]=[1,1];e['_pb_pass_tick'](p,c)
assert 'unavailable' in s['detail'] and p.move.character.filter==65535
print('Pass-through: native masks, swim exit/restart, heartbeat, vehicles, scene/body changes and external ownership passed')

p,c,s,current,fresh,e=setup()
c[56]=1
e['_pb_pass_tick'](p,c)
assert p.move.character.filter==65534 and s['wall']['mode']=='ground'
c[62]=1
e['_pb_pass_tick'](p,c)
assert p.move.character.filter==65534
c[56]=0
e['_pb_pass_tick'](p,c)
assert p.move.character.filter==1 and s['wall']['original']==65535
c[62]=0
e['_pb_pass_tick'](p,c)
assert p.move.character.filter==65535 and s['wall'] is None
c[56]=1
e['_pb_pass_tick'](p,c)
assert p.move.character.filter==65534
e['_pb_pass_tick'](p,None)
assert p.move.character.filter==65535
print('Fly terrain collision: ground exclusion, wall coexistence and restoration passed')
