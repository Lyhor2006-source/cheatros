"""Portable mechanics fixtures for the production consumables controller.

These server choices are synthetic test inputs, never claims about ROS server behavior.
The driver compiles actual payload helpers under Python3 and optionally Python2.
"""
from __future__ import print_function
import json
import sys
import types
import unittest

CONTROLLER = compile(_CONTROLLER_SOURCE, 'production-consumables-controller', 'exec')
FULL_HELPERS = compile(_FULL_HELPER_SOURCE, 'production-consumables-helpers', 'exec')
SENTINEL = object()


class Obj(object):
    def __init__(self, **kw): self.__dict__.update(kw)


class PropSingInfo(object):
    def __init__(self, itemID, num, secs, position, distance, finish, cancel):
        self.itemID, self.num, self.secs = itemID, num, secs
        self.finishCB, self.cancelCB = finish, cancel


infos = Obj(PropSingInfo=PropSingInfo)
PWEventEnum = Obj(TRIGGER_SINGING_START=10)


class DtsItemProxy(object):
    def __init__(self, host, itemID, number, info):
        self.host, self.itemID, self.number, self.info = host, itemID, number, info
    def useItemRequest(self):
        self.host.uses.append((self.itemID, self.number, self.info))
        if self.host.use_error is not None: raise self.host.use_error
        return SENTINEL


class Package(object):
    def __init__(self):
        self.itemList = {key: {'private-stack': {'number': 2}} for key in (101,102,103,108,306,90050,2200002)}
        self.calls = []
        self.error = None
    def doDelFoldedItem(self, itemID, number):
        self.calls.append((itemID, number))
        if self.error is not None: raise self.error
        if itemID in self.itemList:
            self.itemList[itemID]['private-stack']['number'] -= number
        return SENTINEL


class Server(object):
    def __init__(self, player): self.player, self.starts = player, []
    def onStartPropSing(self, itemID, number):
        self.starts.append((itemID,number))
        return SENTINEL
    def finish(self, itemID, number=0, heal=False):
        self.player.onDelDtsFoldedItem(itemID,number)
        if heal:
            self.player.hp += 20
            self.player.boostSpeedBuff = 10
        return self.player.onPropSingFinishServer(itemID,number)


class Machine(object):
    def __init__(self, player): self.player, self.triggers, self.infos = player, [], []
    def onTrigger(self, event, singInfo):
        self.triggers.append(event); self.infos.append(singInfo)
        self.player.base.onStartPropSing(singInfo.itemID,singInfo.num)
        if self.player.start_behavior is not None: self.player.start_behavior(singInfo)
        if self.player.start_error is not None: raise self.player.start_error
        return SENTINEL


class Player(object):
    def __init__(self):
        self.spaceID, self.hp, self.maxHp = 7, 25, 100
        self.boostSpeedBuff, self.curSingItemID = 0, 0
        self.position, self.curSingPropInfo = object(), {'marker': object()}
        self.dtsItemPackage = Package()
        self.base, self.machine = Server(self), Machine(self)
        self.uses, self.callbacks, self.eligibility = [], [], []
        self.start_error = self.use_error = self.start_behavior = self.finish_behavior = None
    def GetComponent(self, component): return self.machine
    def useProp(self,itemID,number,info=None):
        self.eligibility.append((itemID,number,info))
        self.curSingItemID, self.curSingPropInfo = itemID, info
        return self.startPropSing(4,itemID,number)
    def startPropSing(self,secs,itemID,number):
        singInfo=infos.PropSingInfo(itemID,number,secs,self.position,10,
            lambda:self.onPropSingFinish(itemID,number), lambda:self.onPropSingInterrupt(itemID))
        self.GetComponent('PlayerMachineMgr').onTrigger(PWEventEnum.TRIGGER_SINGING_START,singInfo)
        return SENTINEL
    def doUseProp(self,itemID,number,info=None):
        return DtsItemProxy(self,itemID,number,info).useItemRequest()
    def onPropSingFinishServer(self,itemID,number):
        self.callbacks.append(('finish',itemID,number))
        if self.finish_behavior is not None:self.finish_behavior()
        return self.doUseProp(itemID,number,self.curSingPropInfo)
    def onPropSingFinish(self,itemID,number):
        self.callbacks.append(('local_finish',itemID,number));return SENTINEL
    def onPropSingInterrupt(self,itemID):
        self.callbacks.append(('interrupt',itemID));return SENTINEL
    def onDelDtsFoldedItem(self,itemID,cnt):
        self.callbacks.append(('delete',itemID,cnt))
        return self.dtsItemPackage.doDelFoldedItem(itemID,cnt)


class World(object):
    def __init__(self, player): self.current=player
    def player(self): return self.current


def setup(player_class=Player):
    env={};exec(CONTROLLER,env)
    player=player_class();world=World(player);env['BigWorld']=world
    env['_pb_uc_item']=lambda item_id:{'id':item_id,'name':'Synthetic native medicine',
        'type':{101:'GentleMedicine',102:'InstantMedicine',103:'BoostRecover',108:'GentleMedicine'}.get(item_id,'Other'),
        'supported':item_id in (101,102,103,108)}
    env['_pb_uc_catalog_tick']=lambda me:{'status':'synthetic catalog'}
    clock=[0.0];env['_pb_uc_clock']=lambda:clock[0]
    cfg=[0.0]*53;cfg[52]=1.0
    env['_pb_uc_tick'](player,cfg)
    return env,player,world,cfg,clock


class ControllerTests(unittest.TestCase):
    def test_native_list_return_is_preserved_without_suppression(self):
        env,p,_,cfg,_=setup();env['_pb_uc_restore']()
        result=[]
        def delete(this,itemID,number):
            this.calls.append((itemID,number))
            this.itemList[itemID]['private-stack']['number']-=number
            return result
        p.dtsItemPackage.doDelFoldedItem=env['_pb_uc_bind'](delete,p.dtsItemPackage)
        env['_pb_uc_tick'](p,cfg);p.startPropSing(4,101,1)
        self.assertIs(p.onDelDtsFoldedItem(101,1),result)
        self.assertEqual(p.dtsItemPackage.calls,[(101,1)])
        self.assertEqual(p.dtsItemPackage.itemList[101]['private-stack']['number'],1)
        self.assertEqual(env['_PB_UC_TEST']['serial'],1)

    def test_timeout_retires_attempt_and_late_finish_cannot_revive_it(self):
        env,p,_,cfg,clock=setup();p.startPropSing(4,101,1)
        clock[0]=13;env['_pb_uc_tick'](p,cfg)
        record=env['_PB_UC_TEST']['record'];attempt=env['_PB_UC_TEST']['attempts'][0]
        self.assertEqual(record['pending'],[])
        p.base.finish(101,1)
        self.assertEqual(attempt['phase'],'no_finish_observed')
        self.assertNotIn('before_finish',attempt)
        self.assertEqual(record['samples'],[])
        self.assertEqual(p.uses[-1][1],1)

    def test_synchronous_finish_keeps_observation_phase_and_single_attempt(self):
        env,p,_,cfg,clock=setup()
        p.start_behavior=lambda info:p.base.finish(info.itemID,info.num,True)
        p.startPropSing(4,101,1)
        attempt=env['_PB_UC_TEST']['attempts'][0]
        self.assertEqual(attempt['phase'],'observing')
        self.assertEqual(env['_PB_UC_TEST']['serial'],1)
        self.assertEqual(p.uses[-1][1],1)
        for value in (1,3,8):clock[0]=value;env['_pb_uc_tick'](p,cfg)
        self.assertEqual(attempt['phase'],'observations_complete')
        self.assertEqual([row['after_finish'] for row in attempt['observations']],[1,3,8])

    def test_v3_migration_reports_diagnostic_mode(self):
        env,p,_,cfg,_=setup();old=env['_PB_UC_TEST']['record']
        env['_PB_UC_TEST']['version']=3;env['_pb_uc_tick'](p,cfg)
        self.assertIsNot(env['_PB_UC_TEST']['record'],old)
        report=env['_pb_uc_report']()
        self.assertEqual((report['version'],report['mode']),(4,'diagnostic_only'))
        self.assertFalse(report['unlimited_available'])
        self.assertFalse(report['verified'])

    def test_native_catalog_gates_observation_without_changing_requests(self):
        names=('dts_utils','common.dts_utils','shared','common.shared',
               'shared.legacyProperties','legacyProperties','BigWorld')
        previous={name:sys.modules.pop(name) for name in names if name in sys.modules}
        kinds={101:'GentleMedicine',102:'InstantMedicine',108:'GentleMedicine',
               306:'AutoRoyaleGentleMedicine',90050:'HormoneMedicine',2200002:'SecretTreasureAddCoin'}
        rows={key:Obj(NAME='Native %s'%key,PROP_TYPE=type(kind,(object,),{})()) for key,kind in kinds.items()}
        try:
            sys.modules['dts_utils']=Obj(properties=Obj(getBattleGroundPropData=rows.get,
                iterBattleGroundPropData=lambda:iter(rows.items())),MEDICINE_CODE=(101,102,108,2200002))
            env={};exec(FULL_HELPERS,env);p=Player();env['BigWorld']=World(p)
            cfg=[0.0]*53;cfg[52]=1;env['_pb_uc_tick'](p,cfg)
            for item in sorted(kinds):p.startPropSing(4,item,1)
            self.assertEqual(p.base.starts,[(item,1) for item in sorted(kinds)])
            self.assertEqual(env['_PB_UC_TEST']['serial'],3)
            self.assertEqual(p.uses,[])
            self.assertTrue(env['_pb_uc_restore']())
        finally:
            for name in names:sys.modules.pop(name,None)
            sys.modules.update(previous)

    def test_eligibility_and_first_start_quantity_unchanged(self):
        env,p,_,_,_=setup();before=json.dumps(p.dtsItemPackage.itemList,sort_keys=True)
        info={'native':object()}
        self.assertIs(p.useProp(101,1,info),SENTINEL)
        self.assertEqual(p.eligibility,[(101,1,info)])
        self.assertEqual(p.base.starts,[(101,1)])
        self.assertEqual((p.machine.infos[0].num,p.machine.infos[0].secs),(1,4))
        self.assertEqual(p.uses,[])
        self.assertEqual(before,json.dumps(p.dtsItemPackage.itemList,sort_keys=True))
        self.assertEqual(p.hp,25)
        attempt=env['_PB_UC_TEST']['attempts'][0]
        self.assertEqual((attempt['pre_start']['count'],attempt['post_start']['count']),(2,2))
        self.assertFalse(attempt['verified'])
        self.assertEqual(len(env['_PB_UC_TEST']['record']['hooks']),6)

    def test_positional_keyword_layout_and_duration_preserved(self):
        env,p,_,_,_=setup()
        calls=[lambda:p.startPropSing(2.25,101,2),
               lambda:p.startPropSing(secs=3.5,itemID=102,number=1),
               lambda:p.startPropSing(8,itemID=103,number=1),
               lambda:p.startPropSing(7,108,number=1)]
        for call in calls:self.assertIs(call(),SENTINEL)
        self.assertEqual(p.base.starts,[(101,2),(102,1),(103,1),(108,1)])
        self.assertEqual([i.secs for i in p.machine.infos],[2.25,3.5,8,7])

    def test_unsupported_invalid_and_unknown_inventory_keep_native_contract(self):
        env,p,_,_,_=setup()
        for item,amount in ((306,1),(90050,1),(2200002,1),(101,0),(101,-1),(101,True),(101,1.0)):
            p.startPropSing(4,item,amount);self.assertEqual(p.base.starts[-1],(item,amount))
        del p.dtsItemPackage.itemList[108]
        p.startPropSing(4,108,1);self.assertEqual(p.base.starts[-1],(108,1))
        self.assertEqual(env['_PB_UC_TEST']['serial'],0)
        with self.assertRaises(TypeError):p.startPropSing(4,101,1,number=1)
        with self.assertRaises(TypeError):p.startPropSing(4,101)
        with self.assertRaises(TypeError):p.startPropSing(4,101,1,info={})

    def test_native_start_exception_same_identity_no_retry(self):
        env,p,_,_,_=setup();error=RuntimeError('native start error');p.start_error=error
        with self.assertRaises(RuntimeError) as caught:p.startPropSing(4,101,1)
        self.assertIs(caught.exception,error)
        self.assertEqual(p.base.starts,[(101,1)])
        self.assertEqual(env['_PB_UC_TEST']['attempts'][0]['phase'],'start_raised')

    def test_recorded_delete_before_finish_order_remains_visible(self):
        env,p,_,_,clock=setup();p.startPropSing(4,101,1);clock[0]=4
        info=p.curSingPropInfo
        self.assertIs(p.base.finish(101,1,True),SENTINEL)
        a=env['_PB_UC_TEST']['attempts'][0]
        self.assertEqual((a['pre_start']['count'],a['before_finish']['count'],a['after_finish']['count']),(2,1,1))
        self.assertEqual(a['finish_quantity'],1)
        self.assertEqual(p.uses,[(101,1,info)])
        self.assertIn('count decreased',env['_pb_uc_status']())
        self.assertFalse(env['_pb_uc_report']()['verified'])
        events=env['_PB_UC_TEST']['events']
        delete=next(row for row in events if row['event']=='native_callback_after' and row.get('data',{}).get('method')=='doDelFoldedItem')
        self.assertEqual(delete['data']['attempt'],a['id'])

    def test_do_use_direct_and_finish_requests_never_change(self):
        env,p,_,_,_=setup();marker={u'\u1793':u'\u00e9'}
        self.assertIs(p.doUseProp(101,2,marker),SENTINEL)
        self.assertIs(p.doUseProp(itemID=102,number=1,info=marker),SENTINEL)
        self.assertEqual([(x[0],x[1]) for x in p.uses],[(101,2),(102,1)])
        self.assertTrue(all(x[2] is marker for x in p.uses))
        self.assertEqual(env['_pb_uc_safe'](marker),marker)
        self.assertEqual(env['_PB_UC_TEST']['serial'],0)
        json.dumps(env['_pb_uc_report'](),allow_nan=False)

    def test_unsupported_deletion_exception_forwards_exactly_once(self):
        env,p,_,_,_=setup();error=ValueError('native package failure');p.dtsItemPackage.error=error
        with self.assertRaises(ValueError) as caught:p.onDelDtsFoldedItem(90050,1)
        self.assertIs(caught.exception,error)
        self.assertEqual(p.dtsItemPackage.calls,[(90050,1)])

    def test_native_use_exception_identity_and_telemetry_failure_isolation(self):
        env,p,_,_,_=setup();error=RuntimeError('native use error');p.use_error=error
        with self.assertRaises(RuntimeError) as caught:p.doUseProp(101,1)
        self.assertIs(caught.exception,error);self.assertEqual(len(p.uses),1)
        class Broken(dict):
            def keys(self):raise ValueError('unreadable telemetry')
        p.use_error=None;marker=Broken()
        self.assertIs(p.doUseProp(101,1,marker),SENTINEL)
        self.assertIs(p.uses[-1][2],marker)
        self.assertEqual(env['_pb_uc_safe'](marker),'<unavailable>')

    def test_long_cast_samples_begin_after_finish_returns_and_keep_boost(self):
        env,p,_,cfg,clock=setup();p.startPropSing(20,101,1)
        for value in (1,3,8,19):clock[0]=value;env['_pb_uc_tick'](p,cfg)
        a=env['_PB_UC_TEST']['attempts'][0];self.assertEqual(a['observations'],[])
        clock[0]=20;p.finish_behavior=lambda:clock.__setitem__(0,40)
        p.base.finish(101,0,True)
        self.assertEqual((a['finish_enter_at'],a['finish_return_at']),(20,40))
        env['_pb_uc_tick'](p,cfg);self.assertEqual(a['observations'],[])
        for value in (41,43,48):clock[0]=value;env['_pb_uc_tick'](p,cfg)
        self.assertEqual([x['after_finish'] for x in a['observations']],[1,3,8])
        report=env['_pb_uc_report']();after=report['attempts'][0]['observations'][-1]['state']
        self.assertEqual(after['boost_fields']['boostSpeedBuff'],10)
        self.assertEqual((after['hp'],after['count']),(45,2))
        event=next(row for row in reversed(report['events']) if row['event']=='after_finish_observation')
        self.assertEqual(event['data']['sample']['state']['boost_fields']['boostSpeedBuff'],10)
        self.assertFalse(report['verified'])

    def test_missing_finish_times_out_without_retry_or_success_claim(self):
        env,p,_,cfg,clock=setup();p.startPropSing(4,101,1);clock[0]=13;env['_pb_uc_tick'](p,cfg)
        a=env['_PB_UC_TEST']['attempts'][0]
        self.assertEqual(a['phase'],'no_finish_observed')
        self.assertEqual(p.base.starts,[(101,1)]);self.assertEqual(p.uses,[])
        self.assertIn('no native finish',env['_pb_uc_status']())

    def test_cancel_preserves_native_argument_and_stops_samples(self):
        env,p,_,cfg,clock=setup();p.startPropSing(4,101,1)
        self.assertIs(p.onPropSingInterrupt(itemID=101),SENTINEL)
        clock[0]=20;env['_pb_uc_tick'](p,cfg)
        a=env['_PB_UC_TEST']['attempts'][0]
        self.assertEqual(a['phase'],'cancelled');self.assertEqual(a['observations'],[])
        self.assertEqual(p.callbacks[-1],('interrupt',101));self.assertEqual(p.uses,[])

    def test_overlapping_and_retired_same_item_callbacks_not_misattributed(self):
        env,p,_,cfg,clock=setup();p.startPropSing(4,101,1);clock[0]=4;p.base.finish(101,0)
        first=env['_PB_UC_TEST']['attempts'][0]
        p.startPropSing(4,101,1);second=env['_PB_UC_TEST']['attempts'][1]
        p.onPropSingFinishServer(101,0)
        self.assertNotIn('before_finish',second)
        self.assertEqual(second['phase'],'waiting_finish')
        for value in (5,7,12):clock[0]=value;env['_pb_uc_tick'](p,cfg)
        self.assertEqual(first['phase'],'observations_complete')
        p.onPropSingFinishServer(101,0);self.assertNotIn('before_finish',second)
        self.assertTrue(any(row.get('data',{}).get('correlation')=='ambiguous_same_item_history' for row in env['_PB_UC_TEST']['events']))

    def test_different_items_correlate_without_changing_finish_numbers(self):
        env,p,_,_,clock=setup();p.startPropSing(4,101,1);p.startPropSing(4,102,1);clock[0]=4
        p.base.finish(102,0);p.base.finish(101,0)
        self.assertEqual([a['finish_quantity'] for a in env['_PB_UC_TEST']['attempts']],[0,0])
        self.assertEqual([(a[0],a[1]) for a in p.uses],[(102,0),(101,0)])

    def test_already_started_cast_is_not_rewritten_when_enabled(self):
        env,p,_,cfg,_=setup();env['_pb_uc_restore']();p.startPropSing(4,101,1)
        p.curSingItemID=101;env['_pb_uc_tick'](p,cfg);p.base.finish(101,1)
        self.assertEqual(p.base.starts,[(101,1)]);self.assertEqual(p.uses[-1][1],1)
        self.assertEqual(env['_PB_UC_TEST']['serial'],0)

    def test_restore_preexisting_binding_and_stale_wrapper_native_forwarding(self):
        env,p,_,cfg,_=setup();env['_pb_uc_restore']();previous=p.startPropSing;p.startPropSing=previous
        env['_pb_uc_tick'](p,cfg);stale=p.startPropSing;p.startPropSing(4,101,1)
        cfg[52]=0;env['_pb_uc_tick'](p,cfg)
        self.assertIs(p.__dict__['startPropSing'],previous);self.assertNotIn('doUseProp',p.__dict__)
        self.assertEqual(env['_PB_UC_TEST']['attempts'][0]['phase'],'observation_stopped')
        stale(4,101,1);self.assertEqual(p.base.starts[-1],(101,1))

    def test_player_scene_package_and_external_wrapper_ownership(self):
        env,p,world,cfg,_=setup();old=p.dtsItemPackage;p.startPropSing(4,101,1)
        p.spaceID+=1;p.dtsItemPackage=Package();env['_pb_uc_tick'](p,cfg)
        self.assertNotIn('doDelFoldedItem',old.__dict__)
        external=lambda *a,**kw:'external';p.startPropSing=external
        env['_pb_uc_restore']();self.assertIs(p.startPropSing,external)
        other=Player();world.current=other;env['_pb_uc_tick'](other,cfg)
        self.assertTrue(env['_PB_UC_TEST']['enabled'])
        other.startPropSing(4,101,1);self.assertEqual(other.base.starts[-1],(101,1))

    def test_partial_install_restores_without_class_mutation(self):
        class Locked(Package):
            def __setattr__(self,name,value):
                if name=='doDelFoldedItem':raise TypeError('read only')
                object.__setattr__(self,name,value)
        env,p,_,cfg,_=setup();env['_pb_uc_restore']();p.dtsItemPackage=Locked()
        env['_pb_uc_tick'](p,cfg)
        self.assertFalse(env['_PB_UC_TEST']['enabled'])
        self.assertNotIn('startPropSing',p.__dict__);self.assertNotIn('doUseProp',p.__dict__)
        self.assertEqual(p.base.starts,[])

    def test_contract_guard_rejects_unknown_native_start(self):
        env,p,_,cfg,_=setup();env['_pb_uc_restore']()
        def replacement(self,secs,itemID,number):return SENTINEL
        p.startPropSing=env['_pb_uc_bind'](replacement,p);env['_pb_uc_tick'](p,cfg)
        self.assertFalse(env['_PB_UC_TEST']['enabled'])
        self.assertNotIn('doUseProp',p.__dict__)

    def test_reload_ownership_and_old_schema_migration(self):
        env,p,_,cfg,_=setup();record=env['_PB_UC_TEST']['record'];exec(CONTROLLER,env)
        env['_pb_uc_tick'](p,cfg);self.assertIs(env['_PB_UC_TEST']['record'],record)
        p.startPropSing(4,101,1);self.assertEqual(p.base.starts,[(101,1)])
        env['_PB_UC_TEST']['version']=1;env['_pb_uc_tick'](p,cfg)
        self.assertIsNot(env['_PB_UC_TEST']['record'],record)
        self.assertEqual(env['_PB_UC_TEST']['version'],4)
        self.assertEqual(len(env['_PB_UC_TEST']['record']['hooks']),6)

    def test_detached_reports_bounds_and_unknown_item_count(self):
        env,p,_,_,_=setup()
        for unused in range(40):
            p.startPropSing(4,101,1)
            p.onPropSingInterrupt(101)
        report=env['_pb_uc_report']();json.dumps(report,allow_nan=False)
        self.assertEqual((len(report['attempts']),len(report['events'])),(16,128))
        self.assertEqual(report['retention']['attempts_dropped'],24)
        self.assertGreater(report['retention']['events_dropped'],0)
        report['attempts'][0]['pre_start']['count']=999;report['events'][:]=[]
        self.assertEqual(env['_PB_UC_TEST']['attempts'][0]['pre_start']['count'],2)
        self.assertTrue(env['_PB_UC_TEST']['events'])
        snapshot=env['_pb_uc_snapshot'](p,p.dtsItemPackage,None)
        self.assertFalse(snapshot['count_complete']);self.assertIsNone(snapshot['count'])
        self.assertNotIn('private-stack',json.dumps(env['_pb_uc_report']()))
        self.assertNotIn('.clear(',_CONTROLLER_SOURCE)

    def test_classic_instance_method_binding(self):
        class Classic:pass
        for name in ('__init__','GetComponent','useProp','startPropSing','doUseProp','onPropSingFinishServer',
                     'onPropSingFinish','onPropSingInterrupt','onDelDtsFoldedItem'):
            function=getattr(Player,name)
            setattr(Classic,name,getattr(function,'im_func',function))
        env,p,_,_,_=setup(Classic);p.startPropSing(4,101,1)
        self.assertEqual(p.base.starts,[(101,1)]);self.assertTrue(env['_pb_uc_restore']())
