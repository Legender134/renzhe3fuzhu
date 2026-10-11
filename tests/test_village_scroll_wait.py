"""A departing card is never a reason to repeat navigation or reserve rice."""
from types import SimpleNamespace
import pytest
from ninja_daily.resource_actions import ResourceFlow
from ninja_daily.budget import BudgetLedger
from test_gameplay_visuals import native,frame,in_native_context


@pytest.mark.parametrize('scene',['arrived','stayed','unknown','blocked','cancelled'])
def test_single_swipe_wait_is_bounded_readonly_and_cancellable(monkeypatch,scene):
    s=SimpleNamespace(clock=0.,calls=[],captures=0,cancel=False)
    def ready(*a):
        if s.cancel:raise RuntimeError('cancelled')
    def capture():
        s.captures+=1
        if scene=='cancelled' and s.captures==1:s.cancel=True
        return 'card' if scene=='arrived' and s.captures>=3 else scene
    s.ready=ready;s.capture=capture;s.block_gestures=lambda reason:None
    s.pause=lambda:setattr(s,'clock',s.clock+.4)
    def reco(node,image):
        hit=(node=='预算_enter_village' and image=='card' or
             node=='预算_hall_page' and image not in ('unknown',) or
             node=='玩法_pve_navigation_guard' and image=='blocked')
        return SimpleNamespace(hit=bool(hit),box=[10,10,10,10] if hit else None)
    ledger=BudgetLedger({'rice':10})
    f=ResourceFlow(s,ledger,reco,pause=s.pause)
    monkeypatch.setattr('ninja_daily.resource_actions.time.monotonic',lambda:s.clock)
    if scene=='arrived':assert f._wait_village_card()=='card' and s.captures==3
    else:
        with pytest.raises(RuntimeError):f._wait_village_card()
        assert s.captures<=12
    assert not s.calls and not ledger.snapshot()['actions'] and not f.evidence and not f.pending


def test_actual_partial_card_then_complete_target_keeps_original_proofs(native):
    partial=frame('oct02_r109_village_diagnostic.png');arrived=frame('oct02_r109_progress2.png')
    s=SimpleNamespace(captures=0)
    s.ready=lambda *a:None;s.block_gestures=lambda reason:pytest.fail(reason)
    def capture():
        s.captures+=1;return partial if s.captures<3 else arrived
    s.capture=capture
    def check(reco):
        assert reco('预算_hall_page',partial).hit and not reco('预算_enter_village',partial).hit
        assert reco('预算_enter_village',arrived).hit
        f=ResourceFlow(s,BudgetLedger({'rice':10}),reco,pause=lambda:None)
        assert f._wait_village_card() is arrived and s.captures==3
        assert not f.pending and not f.ledger.snapshot()['actions']
    in_native_context(native,partial,check)


def test_actual_gathering_invitation_recovery_returns_home_only(native):
    from ninja_daily.duel_modes import GameplayFlow
    hall=frame('oct02_r109_progress2.png');home=frame('duel_back_home.png')
    s=SimpleNamespace(calls=[],deadline=None,clock=0.)
    s.ready=lambda *a:None;s.capture=lambda:home if s.calls else hall
    s.pause=lambda:setattr(s,'clock',s.clock+.4)
    def click(x,y):
        assert x<125 and y<100;s.calls.append((x,y));return True
    s.click=click
    def check(reco):
        f=GameplayFlow(s,reco,pause=s.pause,now=lambda:s.clock)
        f.home('arena');assert f.hit('home') and f.starts==f.completed==0
    in_native_context(native,hall,check)
    assert len(s.calls)==1 and s.deadline is None
