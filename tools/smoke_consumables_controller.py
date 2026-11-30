"""Synthetic mechanics tests only; no target execution or healing claim."""
import ast
import json
import pathlib
import sys
import types
import unittest

PAYLOAD = pathlib.Path(__file__).resolve().parents[1] / 'payload' / 'RosPayload.py'
TREE = ast.parse(PAYLOAD.read_text())
NODES = [node for node in TREE.body if
    isinstance(node, ast.FunctionDef) and node.name.startswith('_pb_uc_') and
    not node.name.startswith('_pb_uc_cat') and node.name != '_pb_uc_item' or
    isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and
        target.id == '_PB_UC_TEST' for target in node.targets)]
CONTROLLER = compile(ast.Module(body=NODES, type_ignores=[]), str(PAYLOAD), 'exec')
FULL_HELPERS = compile(ast.Module(body=[node for node in TREE.body if
    isinstance(node, ast.FunctionDef) and node.name.startswith('_pb_uc_') or
    isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and
        target.id in ('_PB_UC_TEST', '_PB_UC_NATIVE_TYPES', '_PB_UC_NATIVE_VERSION')
        for target in node.targets)], type_ignores=[]), str(PAYLOAD), 'exec')
SENTINEL = object()


class DtsItemProxy:
    def __init__(self, host, itemID, number, info):
        self.host, self.itemID, self.number, self.info = host, itemID, number, info

    def useItemRequest(self):
        self.host.uses.append((self.itemID, self.number, self.info))
        if self.host.error is not None:
            raise self.host.error
        if self.host.behavior:
            return self.host.behavior(self.itemID, self.number, self.info)
        return SENTINEL


class Package:
    def __init__(self):
        self.itemList = {101: {'stack': {'number': 2}}, 102: {'b': {'number': 3}}}
        self.calls = []

    def doDelFoldedItem(self, itemID, number):
        self.calls.append((itemID, number))
        return SENTINEL


class Player:
    def __init__(self):
        self.spaceID, self.hp, self.maxHp, self.boost = 7, 25, 100, 5
        self.dtsItemPackage = Package()
        self.uses, self.callbacks = [], []
        self.error, self.behavior = None, None
        self.curSingPropInfo = object()

    def doUseProp(self, itemID, number, info=None):
        return DtsItemProxy(self, itemID, number, info).useItemRequest()

    def onPropSingFinishServer(self, itemID, number):
        self.callbacks.append(('finish', itemID, number))
        return self.doUseProp(itemID, number, self.curSingPropInfo)

    def onPropSingInterrupt(self, itemID):
        self.callbacks.append(('interrupt', itemID))
        return SENTINEL

    def onDelDtsFoldedItem(self, itemID, cnt):
        self.callbacks.append(('delete', itemID, cnt))
        return self.dtsItemPackage.doDelFoldedItem(itemID, cnt)


class World:
    def __init__(self, player):
        self.current = player

    def player(self):
        return self.current


def setup():
    env = {}
    exec(CONTROLLER, env)
    player = Player()
    world = World(player)
    env['BigWorld'] = world
    env['_pb_uc_item'] = lambda item_id: {'id': item_id, 'name': 'Synthetic medicine',
        'type': {101: 'InstantMedicine', 102: 'GentleMedicine', 103: 'BoostRecover'}.get(item_id, 'Other'),
        'supported': item_id in (101, 102, 103)}
    env['_pb_uc_catalog_tick'] = lambda me: {'status': 'synthetic catalog', 'ids': list(me.dtsItemPackage.itemList)}
    cfg = [0.0] * 53
    cfg[52] = 1.0
    return env, player, world, cfg


class ExperimentalControllerTests(unittest.TestCase):
    def test_integrated_catalog_gates_real_item_kinds_and_preserves_single_use(self):
        kinds = {101: 'GentleMedicine', 102: 'InstantMedicine', 108: 'GentleMedicine',
                 2200002: 'SecretTreasureAddCoin', 306: 'AutoRoyaleGentleMedicine',
                 90050: 'HormoneMedicine'}
        rows = {key: types.SimpleNamespace(NAME='Native %s' % key,
            PROP_TYPE=type(kind, (), {})()) for key, kind in kinds.items()}
        properties = types.SimpleNamespace(getBattleGroundPropData=rows.get,
            iterBattleGroundPropData=lambda: iter(rows.items()))
        names = ('dts_utils', 'common.dts_utils', 'shared', 'common.shared',
                 'shared.legacyProperties', 'legacyProperties', 'BigWorld')
        previous = {name: sys.modules.pop(name) for name in names if name in sys.modules}
        try:
            sys.modules['dts_utils'] = types.SimpleNamespace(properties=properties,
                MEDICINE_CODE=(101, 102, 108, 2200002))
            env = {}
            exec(FULL_HELPERS, env)
            player = Player()
            env['BigWorld'] = World(player)
            cfg = [0.0] * 53
            cfg[52] = 1.0
            env['_pb_uc_tick'](player, cfg)
            for item in kinds:
                self.assertIs(player.doUseProp(item, 1), SENTINEL)
            self.assertEqual([row[:2] for row in player.uses],
                [(101, 0), (102, 0), (108, 0), (2200002, 1), (306, 1), (90050, 1)])
            self.assertEqual(env['_PB_UC_TEST']['serial'], 3)
            env['_pb_uc_restore']()
            self.assertNotIn('doUseProp', player.__dict__)
        finally:
            for name in names:
                sys.modules.pop(name, None)
            sys.modules.update(previous)

    def test_arming_does_not_use_or_mutate_inventory(self):
        env, player, _, cfg = setup()
        before = json.dumps(player.dtsItemPackage.itemList, sort_keys=True)
        env['_pb_uc_tick'](player, cfg)
        self.assertTrue(env['_PB_UC_TEST']['enabled'])
        self.assertEqual(player.uses, [])
        self.assertEqual(before, json.dumps(player.dtsItemPackage.itemList, sort_keys=True))
        self.assertEqual((player.hp, player.boost), (25, 5))
        self.assertEqual(len(env['_PB_UC_TEST']['record']['hooks']), 5)

    def test_positional_and_keyword_forwarding_once_and_return_identity(self):
        env, player, _, cfg = setup()
        env['_pb_uc_tick'](player, cfg)
        marker = {'same': object()}
        self.assertIs(player.doUseProp(101, 2, marker), SENTINEL)
        self.assertIs(player.doUseProp(itemID=102, number=1, info=marker), SENTINEL)
        self.assertIs(player.doUseProp(103, number=1, info=marker), SENTINEL)
        self.assertEqual([(x[0], x[1]) for x in player.uses], [(101, 0), (102, 0), (103, 0)])
        self.assertTrue(all(x[2] is marker for x in player.uses))
        attempts = env['_PB_UC_TEST']['attempts']
        self.assertEqual([x['original_amount'] for x in attempts], [2, 1, 1])
        self.assertTrue(all(x['transmitted_amount'] == 0 and x['verified'] is False for x in attempts))

    def test_unsupported_and_invalid_input_keep_original_contract(self):
        env, player, _, cfg = setup()
        env['_pb_uc_tick'](player, cfg)
        for item, amount in ((108, 1), (90050, 1), (101, 0), (101, -1), (101, True), (101, 1.0)):
            self.assertIs(player.doUseProp(item, amount), SENTINEL)
            self.assertEqual(player.uses[-1][:2], (item, amount))
        with self.assertRaises(TypeError):
            player.doUseProp(101, 1, number=1)
        with self.assertRaises(TypeError):
            player.doUseProp(101)
        self.assertEqual(env['_PB_UC_TEST']['attempts'], [])
        env['_pb_uc_item'] = lambda item: {'id': item, 'type': 'InstantMedicine', 'supported': False}
        player.doUseProp(101, 1)
        self.assertEqual(player.uses[-1][1], 1)

    def test_original_exception_identity_and_no_retry(self):
        env, player, _, cfg = setup()
        env['_pb_uc_tick'](player, cfg)
        error = RuntimeError('synthetic rejection')
        player.error = error
        with self.assertRaises(RuntimeError) as caught:
            player.doUseProp(101, 1)
        self.assertIs(caught.exception, error)
        self.assertEqual(len(player.uses), 1)
        self.assertEqual(player.uses[0][1], 0)
        self.assertEqual(env['_PB_UC_TEST']['attempts'][0]['exception_class'], 'RuntimeError')

    def test_observers_preserve_native_arguments_and_return_identity(self):
        env, player, _, cfg = setup()
        env['_pb_uc_tick'](player, cfg)
        self.assertIs(player.onPropSingFinishServer(101, 2), SENTINEL)
        self.assertEqual(player.callbacks[-1], ('finish', 101, 2))
        self.assertEqual(player.uses[-1][:2], (101, 0))
        self.assertIs(player.uses[-1][2], player.curSingPropInfo)
        self.assertIs(player.onPropSingInterrupt(itemID=101), SENTINEL)
        self.assertIs(player.onDelDtsFoldedItem(itemID=101, cnt=2), SENTINEL)
        self.assertEqual(player.dtsItemPackage.calls, [(101, 2)])
        self.assertEqual(len(player.uses), 1)
        names = [x.get('data', {}).get('method') for x in env['_PB_UC_TEST']['events']]
        self.assertTrue(all(x in names for x in ('onPropSingFinishServer', 'onPropSingInterrupt', 'onDelDtsFoldedItem', 'doDelFoldedItem')))

    def test_unrelated_deletion_callbacks_forward_without_report_noise(self):
        env, player, _, cfg = setup()
        env['_pb_uc_tick'](player, cfg)
        count = len(env['_PB_UC_TEST']['events'])
        self.assertIs(player.onDelDtsFoldedItem(90050, 3), SENTINEL)
        self.assertEqual(player.dtsItemPackage.calls, [(90050, 3)])
        self.assertEqual(player.callbacks[-1], ('delete', 90050, 3))
        self.assertEqual(len(env['_PB_UC_TEST']['events']), count)

    def test_disable_restores_preexisting_instance_binding(self):
        env, player, _, cfg = setup()
        previous = player.doUseProp
        player.doUseProp = previous
        env['_pb_uc_tick'](player, cfg)
        stale = player.doUseProp
        cfg[52] = 0
        env['_pb_uc_tick'](player, cfg)
        self.assertIs(player.__dict__['doUseProp'], previous)
        self.assertNotIn('onPropSingInterrupt', player.__dict__)
        self.assertIs(stale(101, 1), SENTINEL)
        self.assertEqual(player.uses[-1][1], 1)

    def test_scene_and_package_changes_restore_owned_wrappers(self):
        env, player, _, cfg = setup()
        env['_pb_uc_tick'](player, cfg)
        old_record = env['_PB_UC_TEST']['record']
        old_package = player.dtsItemPackage
        stale = player.doUseProp
        player.spaceID += 1
        player.dtsItemPackage = Package()
        env['_pb_uc_tick'](player, cfg)
        self.assertIsNot(env['_PB_UC_TEST']['record'], old_record)
        self.assertNotIn('doDelFoldedItem', old_package.__dict__)
        stale(101, 1)
        self.assertEqual(player.uses[-1][1], 1)
        player.doUseProp(101, 1)
        self.assertEqual(player.uses[-1][1], 0)

    def test_external_wrapper_is_not_overwritten_on_restore(self):
        env, player, _, cfg = setup()
        env['_pb_uc_tick'](player, cfg)
        external = lambda *args, **kwargs: 'external'
        player.doUseProp = external
        self.assertTrue(env['_pb_uc_restore']())
        self.assertIs(player.doUseProp, external)

    def test_contract_guard_rejects_different_signature_and_names(self):
        for replacement in (lambda self, itemID, number: None,
                            lambda self, itemID, number, info=None: None):
            env, player, _, cfg = setup()
            player.doUseProp = replacement.__get__(player, type(player))
            env['_pb_uc_tick'](player, cfg)
            self.assertFalse(env['_PB_UC_TEST']['enabled'])
            self.assertNotIn('onPropSingInterrupt', player.__dict__)

    def test_partial_install_rolls_back_without_class_mutation(self):
        class LockedPackage(Package):
            def __setattr__(self, name, value):
                if name == 'doDelFoldedItem':
                    raise TypeError('synthetic read-only method')
                object.__setattr__(self, name, value)
        env, player, _, cfg = setup()
        player.dtsItemPackage = LockedPackage()
        env['_pb_uc_tick'](player, cfg)
        self.assertFalse(env['_PB_UC_TEST']['enabled'])
        self.assertNotIn('doUseProp', player.__dict__)
        self.assertNotIn('onPropSingFinishServer', player.__dict__)
        self.assertEqual(player.uses, [])

    def test_late_samples_are_reads_without_use_retries(self):
        env, player, _, cfg = setup()
        clock = [0.0]
        env['_pb_uc_clock'] = lambda: clock[0]
        env['_pb_uc_tick'](player, cfg)
        player.doUseProp(101, 1)
        for point in (1.0, 3.0, 8.0, 20.0):
            clock[0] = point
            env['_pb_uc_tick'](player, cfg)
        self.assertEqual(len(player.uses), 1)
        attempt = env['_PB_UC_TEST']['attempts'][0]
        self.assertEqual(len(attempt['observations']), 3)
        self.assertEqual((attempt['pre']['hp'], attempt['post']['hp']), (25, 25))
        self.assertEqual((attempt['pre']['count'], attempt['post']['count']), (2, 2))
        self.assertEqual(player.dtsItemPackage.calls, [])

    def test_bounded_json_report_does_not_claim_acceptance(self):
        env, player, _, cfg = setup()
        env['_pb_uc_tick'](player, cfg)
        for _ in range(40):
            player.doUseProp(101, 1)
            player.onPropSingInterrupt(101)
        report = env['_pb_uc_report']()
        json.dumps(report, allow_nan=False)
        self.assertEqual(len(report['attempts']), 16)
        self.assertEqual(len(report['events']), 128)
        self.assertEqual(report['attempt_count'], 40)
        self.assertTrue(report['experimental'])
        self.assertFalse(report['verified'])
        self.assertIn('EXPERIMENTAL', env['_pb_uc_status']())
        self.assertEqual(len(player.uses), 40)
        self.assertEqual((player.hp, player.boost, player.dtsItemPackage.itemList[101]['stack']['number']), (25, 5, 2))

    def test_report_is_detached_and_reload_keeps_owned_wrapper_state(self):
        env, player, _, cfg = setup()
        env['_pb_uc_tick'](player, cfg)
        player.doUseProp(101, 1)
        record = env['_PB_UC_TEST']['record']
        report = env['_pb_uc_report']()
        report['attempts'][0]['pre']['hp'] = 999
        report['events'].clear()
        self.assertEqual(env['_PB_UC_TEST']['attempts'][0]['pre']['hp'], 25)
        self.assertTrue(env['_PB_UC_TEST']['events'])
        exec(CONTROLLER, env)
        self.assertIs(env['_PB_UC_TEST']['record'], record)
        env['_pb_uc_tick'](player, cfg)
        player.doUseProp(101, 1)
        self.assertEqual(len(player.uses), 2)
        self.assertTrue(all(x[1] == 0 for x in player.uses))
        self.assertTrue(env['_pb_uc_restore']())
        self.assertNotIn('doUseProp', player.__dict__)

    def test_nested_original_game_use_keeps_its_original_amount(self):
        env, player, _, cfg = setup()
        env['_pb_uc_tick'](player, cfg)
        def nested(item, amount, info):
            if item == 101:
                return player.doUseProp(102, 1, info)
            return SENTINEL
        player.behavior = nested
        self.assertIs(player.doUseProp(101, 1), SENTINEL)
        self.assertEqual([(x[0], x[1]) for x in player.uses], [(101, 0), (102, 1)])
        self.assertEqual(len(env['_PB_UC_TEST']['attempts']), 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
