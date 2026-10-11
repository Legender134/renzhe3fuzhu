"""Settings close has one page proof, bounded pre-dispatch recapture only."""
from types import SimpleNamespace
import pytest
from ninja_daily.duel_modes import GameplayFlow
from ninja_daily.invite_settings import InvitationUI
from ninja_daily.visual_flow import FlowStopped,StalePreAction


def setup(costs,problem=None):
    clock=[0.];shots=[];reads=[];calls=[];scene=['settings']
    def ready(*args):
        if problem=='cancel':raise InterruptedError('stopped')
    def capture():shots.append(scene[0]);return scene[0]
    def reco(name,image):
        reads.append((len(shots),name))
        hit=(image=='settings' and name in ('玩法_dnd_close','玩法_dnd_page')) or (image=='home' and name=='玩法_home')
        if name=='玩法_dnd_page':clock[0]+=.9
        if name=='玩法_dnd_close':
            clock[0]+=costs[min(len(shots)-1,len(costs)-1)]
            if problem=='target':hit=False
        if problem=='overlay' and name=='玩法_arena_menu_dialog_guard':hit=True
        return SimpleNamespace(hit=hit,box=[1165,77,4,4] if hit else None)
    def click(*point):
        calls.append(point);scene[0]='home'
        return problem!='uncertain'
    s=SimpleNamespace(ready=ready,capture=capture,click=click,deadline=100,
                      block_gestures=lambda reason:None)
    f=GameplayFlow(s,reco,pause=lambda:None,now=lambda:clock[0]);ui=InvitationUI(f);ui.opened=True
    return ui,s,calls,shots,reads


def test_full_target_contains_page_without_duplicate_page_authorizer():
    ui,s,calls,shots,reads=setup([1.2])
    ui.close()
    assert calls==[(1167,79)] and ui.opened is False
    assert '玩法_dnd_page' not in [n for e,n in reads if e==1]
    assert {'玩法_pve_navigation_friend_overlay','玩法_arena_menu_dialog_guard','玩法_dnd_close'}<=set(n for e,n in reads if e==1)
    assert s.deadline==100


def test_only_stale_before_dispatch_is_recaptured():
    ui,s,calls,shots,reads=setup([1.8,.2])
    ui.close();assert calls==[(1167,79)] and shots[:2]==['settings','settings']
    assert s.deadline==100


@pytest.mark.parametrize('problem',['overlay','target','cancel','uncertain','persistent'])
def test_failed_close_never_replays_ack_or_uses_old_proof(problem):
    ui,s,calls,shots,reads=setup([1.8 if problem=='persistent' else .2],problem)
    with pytest.raises((FlowStopped,StalePreAction,RuntimeError,InterruptedError)):ui.close()
    assert len(calls)==(1 if problem=='uncertain' else 0) and ui.opened is True
    assert s.deadline==100


def test_cold_read_is_discarded_before_two_fresh_states_and_toggle(monkeypatch):
    from test_invitation_freshness import setup as toggle_setup
    ui,f,calls,shots=toggle_setup(monkeypatch,[3.01,.1,.1,.1,.1,.1])
    ui.set(True)
    assert len(shots)==6 and calls==[(883,313)]
    assert f.evidence[-1]['frame_age_ms']==100


def test_state_changed_after_stale_read_wins_without_toggle(monkeypatch):
    from test_invitation_freshness import setup as toggle_setup
    ui,f,calls,shots=toggle_setup(monkeypatch,[3.01,.1],change_at=2)
    ui.set(True)
    assert len(shots)==3 and not calls


def test_cancellation_after_cold_read_is_not_hidden(monkeypatch):
    from test_invitation_freshness import setup as toggle_setup
    ui,f,calls,shots=toggle_setup(monkeypatch,[3.01,.1])
    def ready(*a):
        if len(shots)>=1:raise InterruptedError('stopped')
    f.pause=lambda:ready()
    with pytest.raises(InterruptedError):ui.read()
    assert not calls and len(shots)==1
