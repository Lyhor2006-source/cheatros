"""Exercise the production read-only loot collector with native-shaped objects."""
import ast
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import patch

source = Path(__file__).resolve().parents[1] / 'payload' / 'RosPayload.py'
tree = ast.parse(source.read_text())
names = {'_pb_healer_gun','_pb_awm_gun','_pb_loot_value', '_pb_loot_kind', '_pb_loot_ground', '_pb_loot_record', '_pb_loot_healer_ammo', '_pb_loot_healer_mag_ammo', '_pb_visual_gun', '_pb_aim_screen'}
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
    assert len(rows)==9 and all(row.startswith('C\t') for row in rows) # Empty never means all.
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
    assert tick()==['C\t0\t99999901\tHealer Gun','C\t0\t99999903\tAWM','C\t1\t99999902\tHealer Ammo'] # Only pinned choices survive a scene change.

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

# The range applies to all loaded pickups, independently of discovery order.
# A selected healer after thousands of ordinary pickups must not disappear
# behind the old 4096-entity/512-unfiltered-record cutoffs.
with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules, {'legacyProperties':props}):
    env['_RYOMENX_DIR']=directory
    me=Obj(spaceID=707,position=Obj(x=0,y=0,z=0))
    entities={i:GroundItem(i,1002) for i in range(1,4201)}
    healer=GroundItem(5000,90050,x=10000)
    entities[healer.id]=healer
    cfg=Path(directory,'visual_gun_cfg.txt')
    def loot_tick(project=lambda point:(.5,.5)):
        return [row.split('\t') for row in env['_pb_visual_gun'](me,entities,project,c)
                if row.startswith('L\t')]
    cfg.write_text('1 100\n1 99999901\n0\n0\n')
    assert loot_tick()==[]
    reads=props.reads
    cfg.write_text('1 1000\n1 99999901\n0\n0\n')
    assert loot_tick()[0][5:] == ['1000.0','1','Healer Gun']
    assert props.reads==reads  # Range changes do not wait for a metadata scan.
    healer.position.x=10001
    assert loot_tick()==[]
    me.position.x=1001
    assert loot_tick()[0][5]=='900.0'  # Live local position, not cached distance.

    # The native output limit is applied after filtering/projection and sorted
    # by live distance. Off-screen or unselected rows cannot exhaust it.
    me.spaceID=708;me.position.x=0
    entities={i:GroundItem(i,90050,x=(1201-i)*10) for i in range(1,1201)}
    clock[0]+=.6
    rows=loot_tick(lambda point:None if point.x<4000 else (.5,.5))
    assert len(rows)==512
    assert rows[0][5]=='400.0' and rows[-1][5]=='911.0'
    assert all(float(row[5])<=1000 for row in rows)
    cfg.write_text('1 nan\n1 99999901\n0\n0\n')
    assert loot_tick()==[]
print('weapon range regression: loaded healer at 1000m, full discovery, immediate range/movement updates, filtered nearest-512 output and invalid range rejection passed')

# A replicated pickup can remain in BigWorld.entities when attached to an
# enemy. Recheck ownership before each emitted row, without a metadata rescan.
with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules, {'legacyProperties':props}):
    env['_RYOMENX_DIR']=directory
    me=Obj(spaceID=709,position=Obj(x=0,y=0,z=0))
    healer=GroundItem(6000,90050,ownerID=0)
    same_gun=GroundItem(6001,90050)
    entities={6000:healer,6001:same_gun}
    Path(directory,'visual_gun_cfg.txt').write_text('1 1000\n1 99999901\n0\n0\n')
    def owned_tick():
        return [row for row in env['_pb_visual_gun'](me,entities,lambda point:(.5,.5),c)
                if row.startswith('L\t')]
    assert len(owned_tick())==2
    reads=props.reads
    original=dict(vars(healer))
    for fields in ({'carrierID':33}, {'ownerId':33}, {'ownerID':'33'},
                   {'owner':Obj(id=33)}, {'_owner':Obj(id=33)},
                   {'itemData':{'ownerID':0,'carrierID':33}},
                   {'model':Obj(owner=Obj(id=33))}, {'isPickedUp':True},
                   {'isEquipped':True}, {'isCarried':True},
                   {'isInInventory':True}, {'isDestroyed':True}, {'inWorld':False}):
        healer.__dict__.clear();healer.__dict__.update(original);healer.__dict__.update(fields)
        assert len(owned_tick())==1, fields
        assert env['_pb_loot_record'](healer) is None, fields
    healer.__dict__.clear();healer.__dict__.update(original)
    for empty in (None,False,0,-1,'0','-1',''):
        healer.ownerID=empty
        assert len(owned_tick())==2
    healer.model=Obj(owner=healer)
    assert len(owned_tick())==2  # A ground model's self-owner is not a carrier.
    healer.model.owner=Obj(id=healer.id)
    assert len(owned_tick())==2  # Native wrappers can share an entity identity.
    assert props.reads==reads  # Live rejection does not resolve metadata again.
    # Re-dropping the same entity restores its row; holding one healer never
    # hides a different ground healer with the same native item ID.
    healer.model.owner=Obj(id=33)
    assert len(owned_tick())==1
    healer.model.owner=healer
    assert len(owned_tick())==2
    del entities[6000]
    assert len(owned_tick())==1
print('held healer regression: immediate carrier/owner/attachment rejection, zero-alias masking, live pickup/drop/despawn transitions and distinct same-ID ground guns passed')

# AWM must be selectable before a ground instance loads. Resolve its family
# using actual native type/name/model evidence, never rail 20006 as a bag ID.
class PropTypeGun: pass
class PropTypeWildModeGun: pass
class PropTypeBullet: pass
class PropTypeWeaponComponent: pass
native = {
    45006: Obj(NAME='Localized sniper', PROP_TYPE=PropTypeGun(),
               MODEL='weapon/component/jjq/jjq/awm/awm_lod1.gim'),
    45007: Obj(NAME='Skin', PROP_TYPE=PropTypeWildModeGun(),
               MODEL='weapon/component/jjq/jjq/yiji_fenhong_awm/yiji_fenhong_awm_lod.gim'),
    45008: Obj(NAME='AWM\u5b50\u5f39', PROP_TYPE=PropTypeBullet()),
    45009: Obj(NAME='AWM Scope', PROP_TYPE=PropTypeWeaponComponent()),
    45010: Obj(NAME='AKM', PROP_TYPE=PropTypeGun()),
}
with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules, {
        'legacyProperties':None, 'dts_utils':Obj(properties=Obj(getBattleGroundPropData=native.get))}), patch('time.monotonic',lambda:clock[0]):
    env['_RYOMENX_DIR']=directory
    me=Obj(spaceID=710,position=Obj(x=0,y=0,z=0));entities={}
    cfg=Path(directory,'visual_gun_cfg.txt');cfg.write_text('1 1000\n1 99999903\n0\n0\n')
    def awm_tick():return env['_pb_visual_gun'](me,entities,lambda point:(.5,.5),c)
    assert 'C\t0\t99999903\tAWM' in awm_tick()
    assert not any(row.startswith('L\t') for row in awm_tick())
    entities.update({eid:GroundItem(eid,eid) for eid in native})
    clock[0]+=.6
    rows=awm_tick();loot=[row.split('\t') for row in rows if row.startswith('L\t')]
    assert len(loot)==2 and all(row[2]=='99999903' and row[-1]=='AWM' for row in loot)
    assert env['_pb_loot_record'](entities[45006])[0]==0 # /component/ is part of the whole-gun path.
    assert env['_pb_loot_record'](entities[45008])[0]==1
    assert not env['_pb_awm_gun'](45008,entities[45008])
    assert not env['_pb_awm_gun'](45009,entities[45009])
    entities[45006].carrierID=33
    assert len([row for row in awm_tick() if row.startswith('L\t')])==1
    cfg.write_text('1 1000\n1 45007\n0\n0\n')
    exact=[row.split('\t') for row in awm_tick() if row.startswith('L\t')]
    assert len(exact)==1 and exact[0][2]=='45007'
    assert not env['_pb_awm_gun'](20006,None) # A rail identity alone is not a verified gun mapping.
print('AWM regression: permanent family selector, native typed base/skin models, localized ammo and attachment rejection, pickup ownership and exact-ID selection passed')
