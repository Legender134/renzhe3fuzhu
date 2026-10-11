"""Phone choice, durable one-purchase limit and uncertain gesture behavior."""
from types import SimpleNamespace
import pytest
from ninja_daily.budget import BudgetLedger,resolve_resource_plan
from ninja_daily.journal import Journal
from ninja_daily.shop_wind import WindHammerShopFlow
from test_shop_flow import Session,JournalSink,hit
from test_flow_diagnostics import callback_resource

OPTIONS={'shop':{'购买方式':'风锤 ×3（6000忍币）','最多购买件数':'1'}}

def test_wind_phone_choice_has_closed_sku_and_exact_callback():
    from ninja_daily.policy import prepare_task
    from test_shop_flow import ROOT
    plan=resolve_resource_plan(OPTIONS)
    assert plan['shop']==('coins',6000,1,'shop_wind_hammer',None)
    item=prepare_task(ROOT/'vendor/mr3a','shop',OPTIONS['shop'],{'coins':6000},plan)
    assert item['state']=='ready'
    assert item['overrides'][item['entry']]['action']['param']=={
        'custom_action':'WindHammerShopFlow','custom_action_param':{
            'task':'shop','sku':'shop_wind_hammer','currency':'coins','price':6000,'quantity':3}}
    assert prepare_task(ROOT/'vendor/mr3a','shop',OPTIONS['shop'],{'coins':5999},plan)['state']=='skipped'

@pytest.mark.parametrize('change',[{'sku':'unknown'},{'price':5999},{'quantity':2},{'currency':'jade'}])
def test_wind_callback_rejects_changed_sku_price_quantity_or_currency(callback_resource,change):
    from ninja_daily.callbacks import register_callbacks
    from test_shop_flow import ROOT
    resource=callback_resource;session=Session([{'shop_enter'}])
    ledger=BudgetLedger({'coins':6000},plan=resolve_resource_plan(OPTIONS))
    retained=register_callbacks(resource,session,ROOT/'vendor/mr3a',ledger=ledger,journal=JournalSink([]))
    params={'task':'shop','sku':'shop_wind_hammer','currency':'coins','price':6000,'quantity':3,**change}
    import json
    argv=SimpleNamespace(custom_action_param=json.dumps(params))
    result=resource.actions['WindHammerShopFlow'].run(SimpleNamespace(),argv)
    assert not result.success and not session.calls and retained
    assert not ledger.snapshot()['actions']

def test_wind_and_d_book_share_durable_daily_purchase_limit(tmp_path):
    j=Journal(tmp_path);run=j.start_run({'tasks':['shop'],'options':OPTIONS})
    j.reserve(run['run_id'],'shop','coins',6000,{'coins':6000})
    restored=Journal(tmp_path)
    second=restored.start_run({'tasks':['shop'],'options':{'shop':{'购买方式':'D级悬赏奖册 ×1（3000忍币）'}}})
    with pytest.raises(ValueError,match='商店授权次数'):
        restored.available(second['run_id'],'shop','coins',3000,{'coins':9000})

@pytest.mark.parametrize('uncertain',[False,True])
def test_only_one_purchase_preserves_reservation_and_owned_before_dismissal(uncertain):
    frames=[{'shop_enter'},{'shop_page','shop_mystery_tab'},
        {'shop_mystery_page','shop_wind_card_5','shop_wind_open_5'},
        {'shop_wind_dialog','shop_wind_purchase'},
        {'shop_wind_reward','shop_wind_reward_close'},
        {'shop_mystery_page','shop_wind_soldout_5','shop_back'},{'shop_home'}]
    events=[];session=Session(frames,fail_click_at=3 if uncertain else None)
    ledger=BudgetLedger({'coins':6000},plan=resolve_resource_plan(OPTIONS),
        reserve_callback=lambda *a:events.append(('reserve',*a)))
    def reco(name,image):
        node=name.removeprefix('玩法_')
        return hit(node) if node in image else SimpleNamespace(hit=False,box=None)
    f=WindHammerShopFlow(session,reco,ledger=ledger,journal=JournalSink(events),pause=lambda:None)
    if uncertain:
        with pytest.raises(RuntimeError,match='动作结果不确定'):f.run()
        result=None
    else:result=f.run()
    assert ledger.snapshot()['reserved']['coins']==6000
    assert len(ledger.snapshot()['actions'])==1
    if not uncertain:assert result['state']=='completed'
    if uncertain:assert not any(e[0]=='receipt' for e in events)
    else:assert events[0][0]=='reserve' and events[1][0]=='receipt'
    with pytest.raises(Exception,match='禁止重入'):f.run()
