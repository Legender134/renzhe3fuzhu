"""Discard expired analysis, preserving the no-replay spending boundary."""
from types import SimpleNamespace
import pytest
from ninja_daily.budget import BudgetLedger,resolve_resource_plan
from ninja_daily.shop_wind import WindHammerShopFlow
from ninja_daily.visual_flow import FlowStopped,StalePreAction
from test_shop_flow import Session,JournalSink,hit
from test_shop_wind import OPTIONS

def setup(*,slow=1,blocked=False,uncertain=False):
    clock=[0.];calls=[0]
    session=Session([{'shop_enter'}],fail_click_at=0 if uncertain else None)
    ledger=BudgetLedger({'coins':6000},plan=resolve_resource_plan(OPTIONS))
    def reco(name,image):
        if name=='玩法_shop_wind_navigation_guard':
            calls[0]+=1
            if calls[0]<=slow:clock[0]+=2
            return hit(name) if blocked and calls[0]>1 else SimpleNamespace(hit=False)
        return hit(name) if name=='玩法_shop_enter' else SimpleNamespace(hit=False)
    flow=WindHammerShopFlow(session,reco,ledger=ledger,journal=JournalSink([]),pause=lambda:None)
    flow.f.now=lambda:clock[0]
    return flow,session,ledger,calls

def test_stale_first_analysis_recaptures_without_reserving_or_replaying():
    flow,session,ledger,calls=setup()
    assert flow.act('shop_enter')
    assert len(session.calls)==1 and flow.f.frame_epoch==2 and calls[0]==2
    assert not ledger.snapshot()['actions']
    assert flow.f.evidence[0]['kind']=='shop_stale_preaction'

def test_new_invitation_after_stale_analysis_stops_instead_of_using_old_proof():
    flow,session,ledger,calls=setup(blocked=True)
    with pytest.raises(FlowStopped,match='弹窗或邀请'):flow.act('shop_enter')
    assert calls[0]==2 and not session.calls and not ledger.snapshot()['actions']

def test_permanently_slow_analysis_is_bounded_and_cannot_reserve():
    flow,session,ledger,calls=setup(slow=20)
    with pytest.raises(StalePreAction):flow.act('shop_enter',reserve=lambda:ledger.reserve('shop','coins',6000))
    assert calls[0]==3 and not session.calls and not ledger.snapshot()['actions']

def test_uncertain_gesture_is_never_recaptured_or_replayed():
    flow,session,ledger,calls=setup(slow=0,uncertain=True)
    with pytest.raises(RuntimeError,match='动作结果不确定'):flow.act('shop_enter')
    assert calls[0]==1 and len(session.calls)==1 and flow.f.frame_epoch==1

def test_stale_after_durable_reservation_is_not_a_retry_permission():
    flow,session,ledger,calls=setup(slow=0)
    def reserve():
        ledger.reserve('shop','coins',6000)
        flow.f.now=lambda:3.
    with pytest.raises(RuntimeError,match='截图已过期'):flow.act('shop_enter',reserve=reserve)
    assert calls[0]==1 and not session.calls and ledger.snapshot()['reserved']['coins']==6000

@pytest.mark.parametrize('blocked,typed',[(True,True),(False,False)])
def test_purchase_requires_nonblocked_frame_and_complete_typed_target_before_reservation(blocked,typed):
    flow,session,ledger,_=setup(slow=0)
    def reco(name,image):
        return hit(name) if ((name=='玩法_shop_wind_purchase_guard' and blocked)
            or (name=='玩法_shop_wind_purchase' and typed)) else SimpleNamespace(hit=False)
    flow.f.recognize=reco
    with pytest.raises(FlowStopped):
        flow.act('shop_wind_purchase',reserve=lambda:ledger.reserve('shop','coins',6000))
    assert not session.calls and not ledger.snapshot()['actions']
