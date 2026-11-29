"""Exercise the production read-only loot collector with native-shaped objects."""
import ast
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import patch

source = Path(__file__).resolve().parents[1] / 'payload' / 'RosPayload.py'
tree = ast.parse(source.read_text())
names = {'_pb_healer_gun','_pb_loot_value', '_pb_loot_kind', '_pb_loot_record', '_pb_loot_healer_ammo', '_pb_loot_healer_mag_ammo', '_pb_visual_gun', '_pb_aim_screen'}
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
            1011: Obj(NAME='MP7', PROP_TYPE=71, MODEL='weapons/smg_mp7'),
            1101: Obj(NAME='9mm Ammo', PROP_TYPE=13),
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
    assert 'C\t0\t99999901\tHealer Gun' in rows and 'C\t1\t99999902\tHealer Ammo' in rows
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
    assert tick()==['C\t0\t99999901\tHealer Gun','C\t1\t99999902\tHealer Ammo'] # Only pinned choices survive a scene change.

    # A localized/unknown ammo label is identified by the native gun-to-ammo
    # resolver. The family choice uses a UI key, never a fabricated game ID.
    ammo_id=45123
    calls=[]
    def resolve(gun):
        calls.append(gun)
        if gun==4011:return ammo_id
        raise KeyError(gun)
    with patch.dict(sys.modules, {'dts_utils':Obj(getDtsGunBullet=resolve)}):
        entities.update({10:GroundItem(10,4011,name='Healer Gun'),11:GroundItem(11,ammo_id,number=8)})
        cfg.write_text('1 200\n1 99999901\n1 99999902\n0\n')
        clock[0]+=.6
        rows=tick();loot=[row.split('\t') for row in rows if row.startswith('L\t')]
        assert len(loot)==2
        assert next(row for row in loot if row[1]=='1')[2:3]==['99999902']
        assert next(row for row in loot if row[1]=='1')[6:]==['8','Healer Ammo']
        assert any(row[-1]=='Healer Gun' and row[2]=='99999901' for row in loot)
        assert 4011 in calls and 1011 not in calls
        cfg.write_text('1 200\n0\n1 45123\n0\n')
        assert len([row for row in tick() if row.startswith('L\t1\t45123\t')])==1
    clock[0]+=.6;cfg.write_text('1 200\n0\n1 99999902\n0\n')
    assert not any(row.startswith('L\t') for row in tick()) # Missing resolver cannot invent ammo IDs.
    assert env['_pb_loot_kind']('healer ammo')==1 and env['_pb_loot_kind']('shenshang')==0
    # Old 1011 healer selections now use a logical key; the actual MP7 and
    # ordinary SMG ammunition keep their native catalog labels and selections.
    entities.update({12:GroundItem(12,1011),13:GroundItem(13,1101)})
    with patch.dict(sys.modules, {'dts_utils':Obj(getDtsGunBullet=lambda gun:{4011:ammo_id,1011:1101}[gun])}):
        clock[0]+=.6;cfg.write_text('1 200\n1 99999901\n1 99999902\n0\n')
        rows=tick();loot=[row.split('\t') for row in rows if row.startswith('L\t')]
        assert len(loot)==2 and {row[-1] for row in loot}=={'Healer Gun','Healer Ammo'}
        assert 'C\t0\t1011\tMP7' in rows and 'C\t1\t1101\t9mm Ammo' in rows
        cfg.write_text('1 200\n1 1011\n1 1101\n0\n')
        loot=[row.split('\t') for row in tick() if row.startswith('L\t')]
        assert {row[-1] for row in loot}=={'MP7','9mm Ammo'}
        del entities[10]  # Picking up the gun must not hide its remaining ammo.
        clock[0]+=.6;cfg.write_text('1 200\n1 99999901\n1 99999902\n0\n')
        assert len([row for row in tick() if row.startswith('L\t1\t99999902\t')])==1
    # A shared/default native ammo result cannot highlight ordinary SMG ammo
    # through the healer-only family selection.
    with patch.dict(sys.modules, {'dts_utils':Obj(getDtsGunBullet=lambda gun:1101)}):
        clock[0]+=.6
        assert not any(row.startswith('L\t') for row in tick())
print('visual gun: native labels/enums, category-specific selection, empty/off, counts/range, despawn/scene cleanup and projection rejection passed')
print('healer catalog: pinned choices, native gun identity, native ammo resolution, exact/family selection and unavailable resolver passed')
print('healer/SMG regression: MP7 native catalog identity, exclusive gun/ammo filters, explicit SMG selection, ammo after gun pickup and shared-ammo rejection passed')

# Native metadata may be localized, with the model nested in a PyFixedDict.
record=env['_pb_loot_record'];identify=env['_pb_healer_gun']
with patch.dict(sys.modules, {'legacyProperties':Obj(getBattleGroundPropData=lambda item:Obj(NAME='localized'))}):
    nested=GroundItem(90,90411,itemData={'model':{'MODEL_PATH':'weapons/wp_healer.gim'}})
    assert identify(90411,nested) and record(nested)[0]==0
    assert not identify(1011,Obj(data=Obj(modelPath='weapons/smg_mp7'),name='Healer Gun'))
    me.dtsCurWeapon=0;me.dtsWeapon0={'weaponID':90411,'data':{'modelPath':'weapons/wp_healer'}}
    magazine=Obj(railData=Obj(BULLET_ID=22055))
    env.update(_pb_ar_active_slot=lambda player:0,
               _pb_ar_probe=lambda player:((0,90411,20055),0,1,[],[],90411,magazine))
    with patch.dict(sys.modules, {'legacyProperties':Obj(getBattleGroundPropData=lambda item:None,
                    getGunBulletData=lambda bullet:Obj(BATTLE_GROUND_PROP_ID=45055))}):
        assert env['_pb_loot_healer_mag_ammo'](me)=={45055}
        env['_pb_ar_probe']=lambda player:((1,90411,20055),0,1,[],[],90411,magazine)
        assert env['_pb_loot_healer_mag_ammo'](me)==set()
print('healer loot regression: nested native model identity, MP7 veto and current-slot magazine ammo mapping passed')

with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules, {
        'legacyProperties':Obj(getBattleGroundPropData=lambda item:None,
                               getGunBulletData=lambda bullet:Obj(BATTLE_GROUND_PROP_ID=45055)),
        'dts_utils':Obj()}):
    env['_RYOMENX_DIR']=directory
    env['_pb_ar_probe']=lambda player:((0,90411,20055),0,1,[],[],90411,magazine)
    me.spaceID=705
    entities.clear();entities.update({90:nested,91:GroundItem(91,45055,number=6)})
    Path(directory,'visual_gun_cfg.txt').write_text('1 200\n1 99999901\n1 99999902\n0\n')
    rows=env['_pb_visual_gun'](me,entities,lambda point:(.5,.5),c)
    loot=[row.split('\t') for row in rows if row.startswith('L\t')]
    assert {row[-1] for row in loot}=={'Healer Gun','Healer Ammo'}
    assert len(loot)==2 and next(row for row in loot if row[1]=='1')[6]=='6'
    env['_pb_ar_probe']=lambda player:((0,1002,20002),0,30,[],[],1002,magazine)
    assert env['_pb_loot_healer_mag_ammo'](me)==set()
print('healer ESP integration: nested gun plus native magazine ammo without dts_utils and same-slot ownership rejection passed')

# Use the exact gun identity observed on the user's phone, without depending
# on English property labels or the dts_utils resolver being available.
with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules, {
        'legacyProperties':Obj(getBattleGroundPropData=lambda item:None,
                               getGunBulletData=lambda bullet:Obj(BATTLE_GROUND_PROP_ID=45055)),
        'dts_utils':Obj()}):
    env['_RYOMENX_DIR']=directory
    me.spaceID=706;me.dtsCurWeapon=2;me.dtsWeapon2={'weaponID':90050}
    env['_pb_ar_active_slot']=lambda player:2
    env['_pb_ar_probe']=lambda player:((2,90050,90050),0,1,[],[],90050,magazine)
    entities.clear();entities.update({92:GroundItem(92,90050),93:GroundItem(93,45055,number=5)})
    Path(directory,'visual_gun_cfg.txt').write_text('1 200\n1 99999901\n1 99999902\n0\n')
    loot=[row.split('\t') for row in env['_pb_visual_gun'](me,entities,lambda point:(.5,.5),c) if row.startswith('L\t')]
    assert len(loot)==2 and {row[-1] for row in loot}=={'Healer Gun','Healer Ammo'}
    assert env['_pb_loot_record'](entities[92])[2]=='Healer Gun'
    assert next(row for row in loot if row[1]=='1')[6]=='5'
print('device healer loot regression: confirmed gun 90050 and native magazine ammo lookup passed')
