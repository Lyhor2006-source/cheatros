"""Isolated instant reload: real reserve, synchronous transfer, lifecycle."""
import ast
from pathlib import Path
from types import SimpleNamespace as Obj
source = Path(__file__).resolve().parents[1] / 'payload' / 'RosPayload.py'
names = {'_pb_nr_enabled', '_pb_nr_local_ammo', '_pb_ar_restore_local_ammo', '_pb_auto_reload'}
functions = [n for n in ast.parse(source.read_text()).body if isinstance(n, ast.FunctionDef) and n.name in names]
class Magazine:
    def __init__(self, capacity, reserve):
        self.bullet_count = self.magazine_capacity = capacity
        self.ammo_box_bullet_count = reserve
    def decBulletFromMagazine(self):
        assert self.bullet_count > 0
        self.bullet_count -= 1
        return self.bullet_count
    def getCountOfBulletToReload(self):
        return min(self.ammo_box_bullet_count, self.magazine_capacity - self.bullet_count)
    def addBulletToMagazine(self, count=None):
        amount = self.getCountOfBulletToReload()
        if count is not None: amount = min(amount, count)
        self.bullet_count += amount
        self.ammo_box_bullet_count -= amount
    def isAmmoBoxEmpty(self):
        return self.ammo_box_bullet_count == 0
for capacity in (30, 5, 1):
  for legacy_flag in (False, True):
    mag = Magazine(capacity, capacity * 2 + 1)
    player = Obj()
    selected, current_player = [mag], [player]
    fresh, loading = [True], [False]
    config = [0] * 56
    config[55], config[44] = 1, int(legacy_flag)
    state, requests = {}, []
    def probe(me):
        m = selected[0]
        return ((0, 1003, 20003), m.bullet_count, m.magazine_capacity, [], [], 1003, m)
    env = dict(_PB_AR_STATE=state, _pb_ar_probe=probe,
        BigWorld=Obj(player=lambda: current_player[0]),
        _pb_rf_config=lambda: config if fresh[0] else None,
        _pb_ar_install_ws_hooks=lambda: None,
        _pb_ar_is_reloading=lambda *args: loading[0],
        _pb_ar_trigger_reload=lambda *args: requests.append('reload') or True)
    exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), 'exec'), env)
    tick = lambda: env['_pb_auto_reload'](player, config)
    tick()
    total = mag.bullet_count + mag.ammo_box_bullet_count
    for shot in range(total):
        assert mag.bullet_count > 0
        assert mag.decBulletFromMagazine() == mag.bullet_count
        assert mag.bullet_count + mag.ammo_box_bullet_count == total - shot - 1
        if shot < total - 1: assert mag.bullet_count > 0
    assert mag.bullet_count == mag.ammo_box_bullet_count == 0
    for _ in range(20): tick()
    assert not requests
    mag.ammo_box_bullet_count = 1
    tick()
    assert mag.bullet_count == 1 and mag.ammo_box_bullet_count == 0
    for condition in ('stale', 'player', 'selection', 'reloading'):
        mag.bullet_count, mag.ammo_box_bullet_count = 1, capacity
        fresh[0] = condition != 'stale'
        current_player[0] = None if condition == 'player' else player
        selected[0] = Magazine(capacity, 0) if condition == 'selection' else mag
        loading[0] = condition == 'reloading'
        mag.decBulletFromMagazine()
        assert mag.bullet_count == 0 and mag.ammo_box_bullet_count == capacity
    fresh[0], current_player[0], selected[0], loading[0] = True, player, mag, False
    config[55] = config[44] = 0
    tick()
    assert 'decBulletFromMagazine' not in vars(mag)
    assert mag.ammo_box_bullet_count == capacity
    config[55] = 1
    tick()
    assert mag.bullet_count == capacity and mag.ammo_box_bullet_count == 0
    replacement = lambda: 123
    mag.decBulletFromMagazine = replacement
    config[55] = 0
    tick()
    assert mag.decBulletFromMagazine is replacement
    print('Instant reload passed: capacity=%d reserved44=%s' % (capacity, legacy_flag))

# Removed config field 44 alone cannot install ammo hooks or request reload.
config[55], config[44] = 0, 1
tick()
assert not state.get('local_ammo') and not requests
