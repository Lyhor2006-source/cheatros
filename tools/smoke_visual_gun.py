"""Exercise the production read-only loot collector with native-shaped objects."""
import ast
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import patch

source = Path(__file__).resolve().parents[1] / 'payload' / 'RosPayload.py'
tree = ast.parse(source.read_text())
names = {'_pb_loot_value', '_pb_loot_kind', '_pb_loot_record', '_pb_loot_healer_ammo', '_pb_visual_gun', '_pb_aim_screen'}
env = {'unicode': str}
exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names], type_ignores=[]), str(source), 'exec'), env)
class GroundItem:
    def __init__(self, eid, item, x=100, **kwargs):
        self.id=eid; self.itemID=item; self.position=Obj(x=x, y=0, z=0)
        self.__dict__.update(kwargs)
class PlayerAvatar(GroundItem): pass
class Props:
    def __init__(self): self.reads=0
    def getBattleGroundPropData(self, item):
        self.reads+=1
        return {
            1002: Obj(NAME='AKM', PROP_TYPE=71),
            1006: Obj(NAME='AWM', PROP_TYPE=71),
            1102: Obj(NAME='7.62mm', PROP_TYPE=13),
            3107: Obj(NAME='4x Scope', PROP_TYPE=94),
            3108: Obj(NAME='Extended Magazine', PROP_TYPE=94),
            20006: Obj(NAME='Actual engine name', PROP_TYPE=71),
        }.get(item)

props=Props()
enums=Obj(DtsPropType=Obj(WEAPON=71, BULLET=13, WEAPON_COMPONENT=94))
entities={1: GroundItem(1,1002), 2: GroundItem(2,1006), 3: GroundItem(3,1102,number=40),
          4: GroundItem(4,3107), 5: GroundItem(5,3108), 6: GroundItem(6,1002,ownerID=33),
          7: PlayerAvatar(7,1002), 8: GroundItem(8,99999), 9: GroundItem(9,20006)}
me=Obj(spaceID=700,position=Obj(x=0,y=0,z=0))
c=[0.0]*53;c[8:10]=[800,400]
clock=[1.0]
with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules, {'legacyProperties':props,'dts_const':enums}), patch('time.monotonic',lambda:clock[0]):
    env['_RYOMENX_DIR']=directory
    cfg=Path(directory)/'visual_gun_cfg.txt'
    def tick(project=lambda p:(.4,.5)):
        return env['_pb_visual_gun'](me,entities,project,c)
    cfg.write_text('1 200\n1\n1\n1\n')
    original = {key: dict(vars(entity)) for key, entity in entities.items()}
    rows=tick()
    assert len(rows)==8 and all(row.startswith('C\t') for row in rows) # Empty never means all.
    assert 'C\t0\t1011\tHealer Gun' in rows and 'C\t1\t99999902\tHealer Ammo' in rows
    assert any('Actual engine name' in row for row in rows)
    assert not any(row.split('\t')[2]=='99999' for row in rows)
    reads=props.reads
    cfg.write_text('1 200\n1 1002\n1 1102\n1 3107\n')
    rows=tick();loot=[row.split('\t') for row in rows if row.startswith('L\t')]
    assert len(loot)==3 and {int(row[2]) for row in loot}=={1002,1102,3107}
    assert props.reads==reads # Metadata scan is throttled.
    ammo=next(row for row in loot if row[2]=='1102')
    assert ammo[6]=='40' and ammo[5]=='10.0'
    assert original == {key: dict(vars(entity)) for key, entity in entities.items()}
    cfg.write_text('0 200\n1 1002\n1 1102\n1 3107\n')
    assert not any(row.startswith('L\t') for row in tick())
    cfg.write_text('1 200\n0 1002\n1 1102\n1 3107\n')
    assert len([row for row in tick() if row.startswith('L\t')])==2
    cfg.write_text('1 200\n1 1002\n0\n0\n')
    entities[1].position.x=3000
    assert not any(row.startswith('L\t') for row in tick())
    entities[1].position.x=100
    for project in (lambda p:None, lambda p:(-1,.5), lambda p:(float('nan'),.5)):
        assert not any(row.startswith('L\t') for row in tick(project))
    del entities[1]
    assert not any(row.startswith('L\t') for row in tick()) # Despawn clears before rescan.
    cfg.write_text('broken')
    assert not any(row.startswith('L\t') for row in tick())
    me.spaceID=701;entities.clear();clock[0]+=.6
    assert tick()==['C\t0\t1011\tHealer Gun','C\t1\t99999902\tHealer Ammo'] # Only pinned choices survive a scene change.

    # A localized/unknown ammo label is identified by the native gun-to-ammo
    # resolver. The family choice uses a UI key, never a fabricated game ID.
    ammo_id=45123
    calls=[]
    def resolve(gun):
        calls.append(gun)
        if gun==1011:return ammo_id
        raise KeyError(gun)
    with patch.dict(sys.modules, {'dts_utils':Obj(getDtsGunBullet=resolve)}):
        entities.update({10:GroundItem(10,1011),11:GroundItem(11,ammo_id,number=8)})
        cfg.write_text('1 200\n1 1011\n1 99999902\n0\n')
        clock[0]+=.6
        rows=tick();loot=[row.split('\t') for row in rows if row.startswith('L\t')]
        assert len(loot)==2
        assert next(row for row in loot if row[1]=='1')[2:3]==['99999902']
        assert next(row for row in loot if row[1]=='1')[6:]==['8','Healer Ammo']
        assert any(row[-1]=='Healer Gun' and row[2]=='1011' for row in loot)
        assert calls==[1011]
        cfg.write_text('1 200\n0\n1 45123\n0\n')
        assert len([row for row in tick() if row.startswith('L\t1\t45123\t')])==1
    clock[0]+=.6;cfg.write_text('1 200\n0\n1 99999902\n0\n')
    assert not any(row.startswith('L\t') for row in tick()) # Missing resolver cannot invent ammo IDs.
    assert env['_pb_loot_kind']('healer ammo')==1 and env['_pb_loot_kind']('shenshang')==0
print('visual gun: native labels/enums, category-specific selection, empty/off, counts/range, despawn/scene cleanup and projection rejection passed')
print('healer catalog: pinned choices, observed gun 1011, native ammo resolution, exact/family selection and unavailable resolver passed')
