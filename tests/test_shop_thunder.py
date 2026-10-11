"""Thunder is a separate closed phone choice, never a Wind substitution."""
from types import SimpleNamespace
import pytest
from ninja_daily.budget import BudgetLedger,resolve_resource_plan
from ninja_daily.policy import prepare_task
from ninja_daily.shop_wind import WindHammerShopFlow
from ninja_daily.visual_flow import FlowStopped
from test_shop_flow import ROOT,Session,JournalSink,hit
from test_flow_diagnostics import callback_resource

OPTIONS={'shop':{'购买方式':'雷锤 ×3（6000忍币）','最多购买件数':'1'}}

def test_thunder_phone_plan_and_callback_stay_closed():
    plan=resolve_resource_plan(OPTIONS)
    assert plan['shop']==('coins',6000,1,'shop_thunder_hammer',None)
    ledger=BudgetLedger({'coins':6000},plan=plan)
    assert ledger.task_plan('shop')==plan['shop']
    item=prepare_task(ROOT/'vendor/mr3a','shop',OPTIONS['shop'],{'coins':6000},plan)
    assert item['overrides'][item['entry']]['action']['param']['custom_action_param']=={
        'task':'shop','sku':'shop_thunder_hammer','currency':'coins','price':6000,'quantity':3}
    assert prepare_task(ROOT/'vendor/mr3a','shop',OPTIONS['shop'],{'coins':5999},plan)['state']=='skipped'

@pytest.mark.parametrize('mode',['normal','uncertain','wind_only','wrong_plan'])
def test_thunder_uses_only_its_own_full_identity_and_one_reservation(mode):
    prefix='shop_wind_' if mode=='wind_only' else 'shop_thunder_'
    frames=[{'shop_enter'},{'shop_page','shop_mystery_tab'},
        {'shop_mystery_page',prefix+'card_5',prefix+'open_5'},
        {prefix+'dialog',prefix+'purchase'},{prefix+'reward',prefix+'reward_close'},
        {'shop_mystery_page',prefix+'soldout_5','shop_back'},{'shop_home'}]
    if mode=='wind_only':frames=[*frames[:3],{'shop_home'}]
    events=[];session=Session(frames,fail_click_at=3 if mode=='uncertain' else None)
    options={'shop':{'购买方式':'风锤 ×3（6000忍币）'}} if mode=='wrong_plan' else OPTIONS
    ledger=BudgetLedger({'coins':6000},plan=resolve_resource_plan(options),
        reserve_callback=lambda *a:events.append(('reserve',*a)))
    def reco(name,image):return hit(name) if name.removeprefix('玩法_') in image else SimpleNamespace(hit=False)
    f=WindHammerShopFlow(session,reco,ledger=ledger,journal=JournalSink(events),pause=lambda:None,sku='shop_thunder_hammer')
    if mode=='wrong_plan':
        with pytest.raises(FlowStopped,match='计划不一致'):f.run()
        assert not session.calls and not ledger.snapshot()['actions']
    elif mode=='uncertain':
        with pytest.raises(RuntimeError,match='动作结果不确定'):f.run()
        assert ledger.snapshot()['reserved']['coins']==6000 and not any(e[0]=='receipt' for e in events)
    else:
        result=f.run()
        assert result['state']==('completed' if mode=='normal' else 'checked_unverified')
        assert ledger.snapshot()['reserved']['coins']==(6000 if mode=='normal' else 0)
        if mode=='normal':
            assert events[0][0]=='reserve' and events[1][0]=='receipt'
            assert result['evidence'][-1]['sku']=='shop_thunder_hammer'
        else:assert not events

def test_unknown_hammer_sku_never_captures_or_navigates():
    s=Session([{'shop_enter'}]);ledger=BudgetLedger({'coins':6000},plan=resolve_resource_plan(OPTIONS))
    with pytest.raises(FlowStopped):WindHammerShopFlow(s,None,ledger=ledger,journal=JournalSink([]),sku='shop_fire_hammer')
    assert not s.calls

@pytest.mark.parametrize('change',[{'sku':'shop_fire_hammer'},{'price':5999},{'quantity':2},{'currency':'jade'}])
def test_thunder_callback_rejects_unproved_parameters(callback_resource,change):
    import json
    from ninja_daily.callbacks import register_callbacks
    resource=callback_resource;s=Session([{'shop_enter'}])
    ledger=BudgetLedger({'coins':6000},plan=resolve_resource_plan(OPTIONS))
    retained=register_callbacks(resource,s,ROOT/'vendor/mr3a',ledger=ledger,journal=JournalSink([]))
    params={'task':'shop','sku':'shop_thunder_hammer','currency':'coins','price':6000,'quantity':3,**change}
    result=resource.actions['WindHammerShopFlow'].run(SimpleNamespace(),SimpleNamespace(custom_action_param=json.dumps(params)))
    assert not result.success and not s.calls and retained and not ledger.snapshot()['actions']
