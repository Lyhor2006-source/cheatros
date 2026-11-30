# Python 3; ROS 1.610637.617289; BigWorld Python 2 payload mechanics.
import ast
from pathlib import Path
from types import SimpleNamespace as Obj

source = Path(__file__).resolve().parents[1] / 'payload' / 'RosPayload.py'
names = {'_pb_nr_enabled', '_pb_ar_local_ammo', '_pb_ar_restore_local_ammo', '_pb_auto_reload'}
functions = [n for n in ast.parse(source.read_text()).body
             if isinstance(n, ast.FunctionDef) and n.name in names]


class Magazine:
    def __init__(self, capacity):
        self.bullet_count = self.magazine_capacity = capacity
        self.ammo_box_bullet_count = 0
        self.native_calls = 0

    def decBulletFromMagazine(self):
        self.native_calls += 1
        self.bullet_count = max(0, self.bullet_count - 1)
        return self.bullet_count

    def addBulletToMagazine(self, count=None):
        raise AssertionError('Unexpected native reserve transfer')

    def getCountOfBulletToReload(self):
        return 0

    def isAmmoBoxEmpty(self):
        return True


for capacity in (30, 5, 1):
    mag = Magazine(capacity)
    player = Obj(dtsWeaponMagazineBullets=[capacity, 77])
    selected, current_player = [mag], [player]
    config = [0] * 56
    config[55] = 1
    fresh = [True]
    calls = []
    state = dict(key=None, state='idle')

    def probe(me):
        m = selected[0]
        if m is None:
            return None
        return (0, 1003, 20003), m.bullet_count, m.magazine_capacity, [], [], 1003, m

    env = dict(_PB_AR_STATE=state, _pb_ar_probe=probe,
               BigWorld=Obj(player=lambda: current_player[0]),
               _pb_rf_config=lambda: config if fresh[0] else None,
               _pb_ar_install_ws_hooks=lambda: None,
               _pb_ar_is_reloading=lambda *args: False,
               _pb_ar_trigger_reload=lambda *args: calls.append('reload') or True)
    exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), 'exec'), env)
    tick = env['_pb_auto_reload']
    tick(player, config)
    for _ in range(300):
        assert mag.decBulletFromMagazine() == 0
        tick(player, config)
    assert mag.bullet_count == capacity and mag.native_calls == 0 and calls == []
    assert player.dtsWeaponMagazineBullets == [capacity, 77]

    # Expired UI heartbeat and player loss delegate to native consumption immediately.
    fresh[0] = False
    mag.decBulletFromMagazine()
    assert mag.bullet_count == capacity - 1 and mag.native_calls == 1
    fresh[0] = True
    current_player[0] = None
    mag.decBulletFromMagazine()
    assert mag.native_calls == 2
    current_player[0] = player

    # An empty magazine stays empty until a native reload transfer arrives.
    mag.bullet_count = 0
    mag.decBulletFromMagazine()
    assert mag.bullet_count == 0
    assert mag.addBulletToMagazine(1) == 1
    mag.decBulletFromMagazine()
    assert mag.bullet_count == 1

    # Turning No Reload off while Unlimited Ammo stays on resumes its old depletion.
    config[44], config[55] = 1, 0
    tick(player, config)
    mag.decBulletFromMagazine()
    assert mag.bullet_count == 0 and mag.native_calls == 2
    config[44], config[55] = 0, 1
    tick(player, config)
    mag.addBulletToMagazine()
    selected[0] = None
    tick(player, config)
    assert state.get('local_ammo') is None and mag.ammo_box_bullet_count == 0
    assert 'decBulletFromMagazine' not in vars(mag)

    # Preserve externally replaced bindings and real pickups on disable.
    selected[0] = mag
    tick(player, config)
    replacement = lambda: 123
    mag.decBulletFromMagazine = replacement
    mag.ammo_box_bullet_count = 999
    config[55] = 0
    tick(player, config)
    assert mag.decBulletFromMagazine is replacement
    assert mag.ammo_box_bullet_count == 999
    assert not state.get('local_ammo')
    print('No Reload passed: capacity', capacity)
