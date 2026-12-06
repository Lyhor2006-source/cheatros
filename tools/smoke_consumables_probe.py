"""Verify that the actual consumable probe never uses or modifies inventory."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace as Obj

source=Path(__file__).resolve().parents[1]/'payload'/'RosPayload.py'
tree=ast.parse(source.read_text())
env={'unicode':str}
exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_pb_probe_consumables'],type_ignores=[]),str(source),'exec'),env)
calls=[]
class DtsItemProxy:
    def __init__(self,player,itemID,number,info):calls.append('constructed');raise AssertionError('proxy must not run')
    def checkUsable(self):calls.append('checked');raise AssertionError('check must not run')
class Cell:
    def requestUseItem(self,*args):calls.append('rpc');raise AssertionError('RPC must not run')
    def finishUseItem(self,*args):calls.append('rpc');raise AssertionError('RPC must not run')
class Package:
    def __init__(self):self.itemList={7101:{'private-stack-uuid':{'number':3,'info':'private-info'}}}
    def updateItemNumber(self,itemId,uuid,number):calls.append('remove');raise AssertionError('mutation must not run')
    def getItemCnt(self,itemID):calls.append('getter');raise AssertionError('getter must not run')
class Player:
    def __init__(self):
        self.spaceID=700;self.cell=Cell();self.dtsItemPackage=Package();self.hp=30;self.maxHp=100;self.curSingItemID=0
    def useProp(self,itemID,number,info=None):
        proxy=DtsItemProxy(self,itemID,number,info)
        if proxy.checkUsable():self.startPropSing(3,itemID,number)
    def startPropSing(self,seconds,itemID,number):
        def finish():self.doUseProp(itemID,number)
        return finish
    def doUseProp(self,itemID,number):self.cell.requestUseItem(itemID,number)
    @property
    def useDangerous(self):calls.append('property');raise AssertionError('descriptor must not run')

player=Player()
def probe():
    text=env['_pb_probe_consumables'](player)
    assert len(text)<56032
    return json.loads(text[text.index('{'):])
report=probe()
labels={row['method']:row for row in report['catalog']['methods']}
assert {'PLAYER.useProp','PLAYER.doUseProp','PLAYER.startPropSing','DtsItemProxy.__init__','DtsItemProxy.checkUsable','PACKAGE.updateItemNumber'}<=labels.keys()
assert any(isinstance(c,dict) and c['name']=='finish' for c in labels['PLAYER.startPropSing']['constants'])
assert 'requestUseItem' in labels['PLAYER.doUseProp']['refs']
assert 'requestUseItem' in report['catalog']['cell_names']
assert report['observations'][-1]['state']['items']=={'7101':3}
assert not calls
assert 'private-stack-uuid' not in json.dumps(report) and 'private-info' not in json.dumps(report)
assert len(probe()['observations'])==1 # An unchanged sample is not a use event.
player.curSingItemID=7101;probe()
player.dtsItemPackage.itemList[7101]['private-stack-uuid']['number']=2;player.hp=70
report=probe();assert len(report['observations'])==3
assert report['observations'][-1]['state']['hp']==70
assert report['observations'][-1]['state']['items']=={'7101':2} and not calls
player.spaceID=701;assert len(probe()['observations'])==1
for i in range(30):player.hp=i;probe()
assert len(probe()['observations'])==12
# Force report trimming using a large captured metadata row, without touching
# the target or mutating the cached evidence retained for subsequent copies.
state=env['_PB_CONSUMABLES'];state['catalog']['methods'].append({'method':'large','code':'f'*60000})
report=probe();assert report['size_limited'] and len(state['catalog']['methods'][-1]['code'])==60000
assert report['omitted']['methods'] > 0
assert not calls and 'server acceptance' in report['limitation']
DeepPlayer=Player
for layer in range(40):
    DeepPlayer=type('Layer%d'%layer,(DeepPlayer,),{'healNoise%d'%layer:lambda self:None})
player=DeepPlayer()
report=probe()
labels={row['method'] for row in report['catalog']['methods']}
assert {'PLAYER.useProp','PLAYER.doUseProp','PLAYER.startPropSing','PACKAGE.updateItemNumber'}<=labels
assert not calls
# Stress the combined native catalog and request history, as copied by the UI.
# Neither the cached catalog nor the retained controller evidence may be trimmed.
native = {'items': [{'id': i, 'name': '\u4e2d' * 96, 'type': 'GentleMedicine'} for i in range(128)],
          'scan': {'status': 'complete'}, 'items_total': 128}
experiment = {'events': [{'data': 'x' * 800} for _ in range(128)],
              'attempts': [{'detail': 'y' * 1000} for _ in range(16)],
              'catalog': native, 'verified': False}
before_native, before_experiment = json.dumps(native), json.dumps(experiment)
env['_pb_uc_catalog_tick'] = lambda me: native
env['_pb_uc_report'] = lambda: json.loads(json.dumps(experiment))
report = probe()
assert report['size_limited'] and 'catalog' not in report['experiment']
assert sum(report['omitted'].values()) > 0
assert report['native_items']['items_reported'] == len(report['native_items']['items'])
assert report['native_items']['items_truncated'] == 128-len(report['native_items']['items'])
assert json.dumps(native) == before_native and json.dumps(experiment) == before_experiment
native['scan']['unexpected'] = 'z' * 100000
report = probe()
assert report['size_limited'] and len(json.dumps(report)) < 56000
assert report['omitted']['all_details']
assert len(native['scan']['unexpected']) == 100000 and not calls
print('consumables probe: exact use/proxy/completion metadata, nested callbacks, sampled counts/HP, zero gameplay calls, descriptor/privacy isolation, scene reset and bounded valid JSON passed')
