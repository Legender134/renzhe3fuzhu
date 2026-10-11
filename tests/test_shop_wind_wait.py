"""Read-only rendering grace cannot authorize a gesture or a purchase."""
from types import SimpleNamespace
import pytest
from ninja_daily.budget import BudgetLedger,resolve_resource_plan
from ninja_daily.shop_wind import WindHammerShopFlow
from ninja_daily.visual_flow import FlowStopped
from test_shop_flow import Session,JournalSink,hit
from test_shop_wind import OPTIONS

@pytest.mark.parametrize('next_frame',['complete','partial','guard','cancelled','changed'])
def test_incomplete_first_tab_frame_waits_for_new_full_identity(next_frame):
    clock=[0.];s=Session([{'shop_page','shop_mystery_tab'}],capture_changes={(0,1):{'partial'}})
    if next_frame=='partial':s.frames=[{'partial'}]
    elif next_frame=='guard':s.frames=[{'shop_page','shop_mystery_tab','shop_wind_navigation_guard'}]
    elif next_frame=='changed':s.capture_changes[(0,3)]={'partial'}
    ledger=BudgetLedger({'coins':6000},plan=resolve_resource_plan(OPTIONS))
    def reco(name,image):return hit(name) if name.removeprefix('玩法_') in image else SimpleNamespace(hit=False)
    def pause():
        clock[0]+=.4
        if next_frame=='cancelled':s.failure='cancelled'
    f=WindHammerShopFlow(s,reco,ledger=ledger,journal=JournalSink([]),pause=pause)
    f.f.now=lambda:clock[0]
    if next_frame=='cancelled':
        with pytest.raises(RuntimeError,match='cancelled'):f.wait('shop_page')
    elif next_frame in ('partial','guard'):
        with pytest.raises(FlowStopped):f.wait('shop_page')
    else:
        f.wait('shop_page')
        if next_frame=='changed':
            with pytest.raises(FlowStopped):f.act('shop_mystery_tab')
        else:assert f.act('shop_mystery_tab')
    assert len(s.calls)==int(next_frame=='complete')
    assert not ledger.snapshot()['actions'] and s.capture_counts[0]<=8

def test_known_loading_keeps_original_deadline_and_does_not_extend_unknown_grace():
    s=Session([{'loading'}]);clock=[0.]
    ledger=BudgetLedger({'coins':6000},plan=resolve_resource_plan(OPTIONS))
    def reco(name,image):return hit(name) if name.removeprefix('玩法_') in image else SimpleNamespace(hit=False)
    f=WindHammerShopFlow(s,reco,ledger=ledger,journal=JournalSink([]),pause=lambda:clock.__setitem__(0,clock[0]+.4))
    f.f.now=lambda:clock[0]
    with pytest.raises(FlowStopped):f.wait('shop_page',seconds=1)
    assert clock[0]<=1.6 and not s.calls and not ledger.snapshot()['actions']
