"""Freeze Magazine: real shots, stable reserves, optional instant reload."""
import ast
from pathlib import Path
from types import SimpleNamespace as Obj
root = Path(__file__).resolve().parents[1]
source = root / 'payload/RosPayload.py'
names = {'_pb_nr_enabled', '_pb_nr_local_ammo', '_pb_ar_local_ammo', '_pb_ar_restore_local_ammo', '_pb_auto_reload'}
functions = [n for n in ast.parse(source.read_text()).body if isinstance(n, ast.FunctionDef) and n.name in names]
class Magazine:
    def __init__(self, capacity, reserve):
        self.magazine_capacity = self.bullet_count = capacity
        self.ammo_box_bullet_count = reserve
        self.shots = self.native_transfers = self.syncs = 0
    def decBulletFromMagazine(self):
        self.shots += 1
        self.bullet_count = max(0, self.bullet_count - 1)
        return self.bullet_count
    def getCountOfBulletToReload(self):
        return min(self.ammo_box_bullet_count, self.magazine_capacity - self.bullet_count)
    def addBulletToMagazine(self, count=None):
        self.native_transfers += 1
        amount = self.getCountOfBulletToReload()
        if count is not None: amount = min(amount, count)
        self.ammo_box_bullet_count -= amount
        self.bullet_count += amount
        return self.bullet_count
    def syncBullet(self):
        self.syncs += 1
    def isAmmoBoxEmpty(self):
        return self.ammo_box_bullet_count == 0

def setup(capacity=30, reserve=60, instant=False):
    mag = Magazine(capacity, reserve)
    player = Obj(dtsWeaponMagazineBullets=[capacity, 77])
    cfg = [0] * 62
    cfg[61], cfg[55] = 1, int(instant)
    state, requests = {}, []
    controls = dict(player=player, magazine=mag, loading=False, fresh=True)
    def probe(me):
        m = controls['magazine']
        return ((0, 1003, 20003), m.bullet_count, m.magazine_capacity, [], [], 1003, m)
    def request(*args):
        requests.append(1)
        controls['loading'] = True
        return True
    env = dict(_PB_AR_STATE=state, _pb_ar_probe=probe,
        BigWorld=Obj(player=lambda: controls['player']),
        _pb_rf_config=lambda: cfg if controls['fresh'] else None,
        _pb_ar_install_ws_hooks=lambda: None,
        _pb_ar_is_reloading=lambda *args: controls['loading'],
        _pb_ar_trigger_reload=request)
    exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), 'exec'), env)
    def tick():
        env['_pb_auto_reload'](player, cfg)
        state['switch_until'] = 0
    tick()
    return mag, cfg, tick, controls, requests, player

for capacity in (30, 5, 1):
  for instant in (False, True):
    mag, cfg, tick, controls, requests, player = setup(capacity, 60, instant)
    for cycle in range(3):
        for remaining in range(capacity - 1, -1, -1):
            result = mag.decBulletFromMagazine()
            expected = capacity if instant and remaining == 0 else remaining
            assert result == mag.bullet_count == expected
            assert mag.ammo_box_bullet_count == 60
        if not instant:
            tick()
            assert controls['loading'] and mag.bullet_count == 0
            for _ in range(10): tick()
            assert mag.bullet_count == 0
            # Native reload callback remains responsible for the transfer.
            if capacity == 5:
                for count in range(1, 6):
                    assert mag.addBulletToMagazine(1) == count
            else:
                assert mag.addBulletToMagazine() == capacity
            controls['loading'] = False
            tick()
        assert mag.native_transfers == 0 and mag.ammo_box_bullet_count == 60
    assert mag.shots == capacity * 3
    assert len(requests) == (0 if instant else 3)
    # Pickups survive mode switches; disabling freeze resumes real consumption.
    mag.ammo_box_bullet_count = 90
    cfg[61], cfg[55] = 0, 1
    tick()
    for _ in range(capacity): mag.decBulletFromMagazine()
    assert mag.ammo_box_bullet_count == 90 - capacity
    print('Freeze Magazine passed: capacity=%d instant=%s' % (capacity, instant))

for reserve in (0, 7):
    mag, cfg, tick, controls, requests, player = setup(30, reserve, True)
    for _ in range(30): mag.decBulletFromMagazine()
    assert mag.bullet_count == reserve and mag.ammo_box_bullet_count == reserve

for condition in ('stale', 'player', 'selection', 'disabled'):
    mag, cfg, tick, controls, requests, player = setup()
    mag.bullet_count = 0
    if condition == 'stale': controls['fresh'] = False
    if condition == 'player': controls['player'] = None
    if condition == 'selection': controls['magazine'] = Magazine(30, 60)
    if condition == 'disabled': cfg[61] = 0
    assert mag.addBulletToMagazine() == 30
    assert mag.ammo_box_bullet_count == 30 and mag.native_transfers == 1
print('Freeze Magazine passed: partial/empty reserves, pickups, lifecycle, native fallback')
