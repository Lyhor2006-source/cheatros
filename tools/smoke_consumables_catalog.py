"""Helper regression checks; never imports or executes the target payload.

Run with Python 3 against the production payload source. Only the native
catalog helper definitions and constants are extracted by AST. Fake metadata
cannot validate Python 2, iOS bindings, live catalog contents, or server effects.
"""
import ast
import json
from pathlib import Path
import sys
import types
import unittest


SOURCE = Path(__file__).resolve().parents[1] / 'payload' / 'RosPayload.py'
SOURCE_TEXT = SOURCE.read_text(encoding='utf-8-sig')
TREE = ast.parse(SOURCE_TEXT, str(SOURCE))
NODES = []
for node in TREE.body:
    if isinstance(node, ast.FunctionDef) and (node.name.startswith('_pb_uc_cat_') or
            node.name in ('_pb_uc_item', '_pb_uc_catalog_tick')):
        NODES.append(node)
    elif isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and
            target.id in ('_PB_UC_NATIVE_TYPES', '_PB_UC_NATIVE_VERSION')
            for target in node.targets):
        NODES.append(node)
HELPERS = compile(ast.fix_missing_locations(ast.Module(body=NODES, type_ignores=[])),
                  str(SOURCE), 'exec')
MODULE_NAMES = ('dts_utils', 'common.dts_utils', 'shared', 'common.shared',
                'shared.legacyProperties', 'legacyProperties', 'BigWorld')


class Clock:
    def __init__(self):
        self.value = 100.0
        self.step = 0.0

    def __call__(self):
        result = self.value
        self.value += self.step
        return result

    def advance(self, seconds=0.30):
        self.value += seconds


def metadata(type_name='InstantMedicine', name='Native medicine', **fields):
    prop = type(type_name, (), {})()
    prop.EFFECT = 20
    for key, value in fields.items():
        setattr(prop, key, value)
    return types.SimpleNamespace(PROP_TYPE=prop, NAME=name, SING_TIME=1.5)


class Properties:
    def __init__(self, rows=None, pairs=None):
        self.rows = rows or {}
        self.pairs = list(self.rows.items()) if pairs is None else pairs
        self.calls = []
        self.factory_calls = 0
        self.factory_failures = 0

    def getBattleGroundPropData(self, item_id):
        self.calls.append(item_id)
        return self.rows.get(item_id)

    def iterBattleGroundPropData(self):
        self.factory_calls += 1
        if self.factory_failures:
            self.factory_failures -= 1
            raise RuntimeError('fake factory failure')
        return iter(self.pairs)


class CatalogChecks(unittest.TestCase):
    def setUp(self):
        self.saved = {key: sys.modules.pop(key, None) for key in MODULE_NAMES}
        self.ns = {'__name__': 'isolated_catalog_helpers'}
        exec(HELPERS, self.ns)
        self.clock = Clock()
        self.ns['_pb_uc_cat_now'] = self.clock

    def tearDown(self):
        for key in MODULE_NAMES:
            sys.modules.pop(key, None)
            if self.saved[key] is not None:
                sys.modules[key] = self.saved[key]

    def install(self, properties, codes=()):
        sys.modules['dts_utils'] = types.SimpleNamespace(
            properties=properties, MEDICINE_CODE=codes)

    def player(self, ids=()):
        return types.SimpleNamespace(spaceID=7, dtsItemPackage=types.SimpleNamespace(
            itemList={item_id: {'UUID-secret': 'private-info'} for item_id in ids}))

    def tick(self, player):
        return self.ns['_pb_uc_catalog_tick'](player)

    def drain(self, player, count=30):
        for unused in range(count):
            report = self.tick(player)
            if report['scan']['complete']:
                return report
            self.clock.advance()
        self.fail('fake scan did not finish within bounded test ticks')

    def scoped_player(self, properties):
        proxy_namespace = {'properties': properties}
        exec('def __getattr__(self, name):\n    raise AssertionError("proxy called")',
             proxy_namespace)
        proxy = type('DtsItemProxy', (), {'__getattr__': proxy_namespace['__getattr__']})
        use_namespace = {'DtsItemProxy': proxy}
        exec('def doUseProp(self, item_id):\n    raise AssertionError("use called")',
             use_namespace)
        cls = type('Player', (), {'doUseProp': use_namespace['doUseProp']})
        me = cls()
        me.spaceID = 7
        me.dtsItemPackage = types.SimpleNamespace(itemList={777: {}})
        return me

    def test_expected_interfaces_and_python2_syntax_subset(self):
        self.assertTrue(callable(self.ns['_pb_uc_item']))
        self.assertTrue(callable(self.ns['_pb_uc_catalog_tick']))
        extracted = '\n'.join(ast.get_source_segment(SOURCE_TEXT, n) for n in NODES)
        self.assertTrue(extracted.isascii())
        self.assertFalse(any(isinstance(n, (ast.AsyncFunctionDef, ast.JoinedStr,
                                           ast.AnnAssign, ast.NamedExpr))
                             for node in NODES for n in ast.walk(node)))

    def test_only_exact_native_types_support_ids(self):
        p = Properties({101: metadata('PropTypeGun'), 999: metadata(),
                        1000: metadata('HormoneMedicine'),
                        1001: metadata('GentleMedicine'),
                        1002: metadata('BoostRecover')})
        self.install(p, [101])
        item = self.ns['_pb_uc_item']
        self.assertFalse(item(101)['supported'])
        self.assertTrue(item(999)['supported'])
        self.assertFalse(item(1000)['supported'])
        self.assertTrue(item(1001)['supported'])
        self.assertTrue(item(1002)['supported'])
        for invalid in (True, 0, -1, '999', None):
            self.assertEqual(item(invalid)['reason'], 'invalid_id')

    def test_priority_unknown_ids_privacy_and_json(self):
        p = Properties({12: metadata(), 33: metadata('PropTypeGun'),
                        44: metadata('BoostRecover')})
        self.install(p, [44])
        report = self.tick(self.player([12, 33, 99]))
        self.assertEqual(p.calls[:3], [12, 33, 99])
        self.assertEqual(p.calls[3], 44)
        self.assertEqual(report['unresolved_inventory_ids'], [99])
        self.assertEqual(report['inventory']['unsupported_ids'], [33])
        self.assertEqual([r['id'] for r in report['items']], [12, 44])
        encoded = json.dumps(report, allow_nan=False)
        self.assertNotIn('UUID-secret', encoded)
        self.assertNotIn('private-info', encoded)

    def test_metadata_sanitizes_nonfinite_and_control_text(self):
        record = metadata(name='A\x00B\nC\x7f' + 'Z' * 120,
                          EFFECT=float('nan'), BOOST=float('inf'), TIMES=True)
        self.install(Properties({77: record}))
        row = self.ns['_pb_uc_item'](77)
        self.assertEqual(len(row['name']), 96)
        self.assertTrue(row['name'].startswith('ABC'))
        self.assertNotIn('effect', row)
        self.assertNotIn('boost', row)
        self.assertNotIn('times', row)
        json.dumps(row, allow_nan=False)

    def test_fast_repeated_ticks_are_throttled(self):
        p = Properties({77: metadata()})
        self.install(p)
        me = self.player([77])
        first = self.tick(me)
        counts = (len(p.calls), p.factory_calls)
        for unused in range(100):
            self.assertIs(self.tick(me), first)
        self.assertEqual((len(p.calls), p.factory_calls), counts)

    def test_late_module_and_unresolved_metadata_retry(self):
        me = self.player([77])
        first = self.tick(me)
        self.assertEqual(first['scan']['status'], 'waiting_for_properties')
        p = Properties()
        self.install(p)
        self.clock.advance()
        self.assertEqual(self.tick(me)['unresolved_inventory_ids'], [77])
        p.rows[77] = metadata()
        self.clock.advance(1.1)
        report = self.tick(me)
        self.assertEqual(report['unresolved_inventory_ids'], [])
        self.assertEqual(report['items'][0]['id'], 77)

    def test_incremental_table_report_cap_and_direct_lookup(self):
        p = Properties({item_id: metadata() for item_id in range(1, 1001)})
        self.install(p)
        me = self.player()
        first = self.tick(me)
        self.assertEqual(first['scan']['entries_seen'], 256)
        self.assertFalse(first['scan']['complete'])
        self.clock.advance()
        report = self.drain(me)
        self.assertEqual(report['scan']['entries_seen'], 1000)
        self.assertEqual(report['items_total'], 1000)
        self.assertEqual(report['items_reported'], 128)
        self.assertEqual(report['items_truncated'], 872)
        self.assertTrue(self.ns['_pb_uc_item'](1000)['supported'])
        self.assertTrue(report['scan']['all_native_entries_covered'])

    def test_scope_globals_without_constructing_proxy_or_using_item(self):
        p = Properties({777: metadata()})
        me = self.scoped_player(p)
        report = self.tick(me)
        self.assertEqual(report['items'][0]['id'], 777)
        self.assertIn('DtsItemProxy.properties', report['scan']['metadata_provider'])

    def test_direct_lookup_before_tick_uses_readonly_player_accessor(self):
        me = self.scoped_player(Properties({777: metadata()}))
        sys.modules['BigWorld'] = types.SimpleNamespace(player=lambda: me)
        self.assertTrue(self.ns['_pb_uc_item'](777)['supported'])

    def test_owned_original_scope_and_replaced_wrapper_rejected(self):
        p = Properties({777: metadata()})
        me = self.scoped_player(p)
        original = me.doUseProp
        def wrapper(*args):
            raise AssertionError('wrapper invoked')
        me.doUseProp = wrapper
        self.ns['_PB_UC_TEST'] = {'record': {'player': me,
            'original_use': original, 'hooks': [(me, 'doUseProp', wrapper, False, None)]}}
        report = self.tick(me)
        self.assertEqual(report['items'][0]['id'], 777)
        me.doUseProp = lambda *args: None
        self.assertEqual(self.ns['_pb_uc_cat_scope'](me), [])
        self.ns['_PB_UC_TEST']['record']['player'] = object()
        me.doUseProp = wrapper
        self.assertEqual(self.ns['_pb_uc_cat_scope'](me), [])

    def test_empty_scope_retains_provider_until_player_or_scene_changes(self):
        p = Properties({777: metadata()})
        me = self.scoped_player(p)
        self.assertTrue(self.tick(me)['items'])
        me.doUseProp = lambda *args: None
        self.clock.advance()
        report = self.tick(me)
        self.assertTrue(report['items'])
        self.assertIn('DtsItemProxy.properties', report['scan']['metadata_provider'])
        me.spaceID += 1
        self.clock.advance()
        self.assertEqual(self.tick(me)['items'], [])

    def test_factory_retry_and_malformed_rows_do_not_claim_coverage(self):
        p = Properties({77: metadata()}, pairs=[('bad', metadata()),
            (77, metadata()), (88, None), 'bad-pair'])
        p.factory_failures = 1
        self.install(p)
        me = self.player()
        first = self.tick(me)
        self.assertEqual(first['scan']['status'], 'retrying')
        self.assertFalse(first['scan']['complete'])
        self.clock.advance(1.1)
        report = self.tick(me)
        self.assertTrue(report['scan']['complete'])
        self.assertEqual(report['scan']['invalid_entries'], 3)
        self.assertFalse(report['scan']['all_native_entries_covered'])
        self.assertEqual(report['scan']['iterator_attempts'], 2)

    def test_cooperative_deadline_stops_work_and_exposes_overrun(self):
        p = Properties({i: metadata() for i in range(1, 1001)})
        self.install(p)
        self.clock.step = 0.0005
        report = self.tick(self.player())
        self.assertLess(report['scan']['last_tick_entries'], 256)
        self.assertTrue(report['scan']['last_tick_budget_exceeded'])
        self.assertIn('not_preemptible', report['scan']['limits']['budget_mode'])

    def test_storage_and_inventory_bounds_are_honest(self):
        p = Properties({i: metadata() for i in range(1, 4101)})
        self.install(p)
        report = self.drain(self.player(), 30)
        self.assertEqual(report['items_total'], 4096)
        self.assertTrue(report['scan']['catalog_truncated'])
        self.assertFalse(report['scan']['all_native_entries_covered'])
        me = self.player(range(1, 4101))
        for unused in range(16):
            report = self.tick(me)
            self.clock.advance()
        self.assertEqual(report['inventory']['status'], 'truncated')
        self.assertFalse(report['inventory']['complete'])
        self.assertEqual(report['inventory']['ids_seen'], 4096)

    def test_seed_cache_cap_releases_only_seed_cache(self):
        state = self.ns['_pb_uc_cat_state']()
        state['seed_cache'] = {i: ({'resolved': False}, 0.0) for i in range(1, 8193)}
        state['supported'][99999] = {'id': 99999, 'supported': True}
        self.ns['_pb_uc_cat_seed'](state, 90000, 'fake', lambda i: metadata(), 100.0)
        self.assertEqual(len(state['seed_cache']), 1)
        self.assertIn(99999, state['supported'])
        self.assertIn(90000, state['supported'])


if __name__ == '__main__':
    print('AST-isolated helper checks:', SOURCE)
    unittest.main(verbosity=2)
