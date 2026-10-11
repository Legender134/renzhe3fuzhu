"""Slow read-only observations never authorize a later settings gesture."""
from types import SimpleNamespace

import pytest

from ninja_daily import invite_settings
from ninja_daily.duel_modes import GameplayFlow
from ninja_daily.visual_flow import FlowStopped, StalePreAction


def setup(monkeypatch, costs, *, danger_at=None, change_at=None, ack=True, applies=True):
    clock=[0.0]; calls=[]; captures=[]; state=[False]
    def capture():
        captures.append(len(captures)+1)
        if change_at==len(captures):state[0]=True
        return SimpleNamespace(ndim=0)
    def recognize(name,image):
        if name=='玩法_dnd_page':clock[0]+=costs[min(len(captures)-1,len(costs)-1)]
        hit=name in ('玩法_dnd_page','玩法_dnd_label')
        if name=='玩法_arena_menu_dialog_guard' and len(captures)==danger_at:hit=True
        return SimpleNamespace(hit=hit,box=[643,297,227,38] if hit else None,
                               filtered_results=[SimpleNamespace(text='屏蔽所有组队邀请')])
    def click(*point):
        calls.append(point)
        if applies:state[0]=not state[0]
        return ack
    session=SimpleNamespace(ready=lambda *a:None,capture=capture,click=click)
    flow=GameplayFlow(session,recognize,pause=lambda:None,now=lambda:clock[0])
    ui=invite_settings.InvitationUI(flow);ui.opened=True
    monkeypatch.setattr(invite_settings,'checkbox',lambda *a:(state[0],(883,313)))
    return ui,flow,calls,captures


def test_slow_reads_are_separate_from_fresh_toggle(monkeypatch):
    ui,flow,calls,captures=setup(monkeypatch,[2.2,2.2,.2,2.2,2.2])
    ui.set(True)
    assert len(captures)==5 and calls==[(883,313)]
    assert flow.evidence[-1]['success'] and flow.evidence[-1]['frame_age_ms']==200


def test_readonly_still_has_fixed_three_second_bound(monkeypatch):
    ui,_,calls,_=setup(monkeypatch,[3.01])
    with pytest.raises(FlowStopped,match='只读截图'):ui.set(True)
    assert not calls


def test_preaction_recaptures_without_dispatching_old_proof(monkeypatch):
    ui,_,calls,captures=setup(monkeypatch,[.1,.1,1.8,.2,.1,.1])
    ui.set(True)
    assert len(captures)==6 and calls==[(883,313)]


def test_persistent_slow_preaction_stops_after_three_attempts(monkeypatch):
    ui,_,calls,captures=setup(monkeypatch,[.1,.1,1.8])
    with pytest.raises(StalePreAction):ui.set(True)
    assert len(captures)==5 and not calls


@pytest.mark.parametrize('change',['danger','state'])
def test_new_observation_overrides_old_state(monkeypatch,change):
    ui,_,calls,captures=setup(monkeypatch,[.1,.1,1.8,.1],
                             **{('danger_at' if change=='danger' else 'change_at'):4})
    with pytest.raises(FlowStopped):ui.set(True)
    assert len(captures)==4 and not calls


@pytest.mark.parametrize('ack,applies',[(False,False),(False,True),(True,False)])
def test_toggle_is_never_replayed_after_dispatch(monkeypatch,ack,applies):
    ui,flow,calls,_=setup(monkeypatch,[.1],ack=ack,applies=applies)
    with pytest.raises(FlowStopped):ui.set(True)
    assert len(calls)==1 and flow.evidence[-1]['success'] is False


def test_cancellation_before_dispatch_is_not_retried(monkeypatch):
    ui,flow,calls,captures=setup(monkeypatch,[.1])
    def ready(*a):
        if len(captures)>=3:raise InterruptedError('stopped')
    flow.session.ready=ready
    with pytest.raises(InterruptedError):ui.set(True)
    assert len(captures)==3 and not calls


@pytest.mark.parametrize('outcome',['fresh','persistent','danger','uncertain'])
def test_scroll_recaptures_only_before_dispatch(monkeypatch,outcome):
    ui,flow,calls,captures=setup(monkeypatch,[1.8,1.8 if outcome=='persistent' else .1],
                                danger_at=2 if outcome=='danger' else None)
    def swipe(*args):calls.append(args);return outcome!='uncertain'
    flow.session.swipe=swipe
    if outcome=='fresh':ui.scroll()
    else:
        with pytest.raises((FlowStopped,StalePreAction)):ui.scroll()
    assert len(captures)==(3 if outcome=='persistent' else 2)
    assert calls==([(1120,420,1120,260,500)] if outcome in ('fresh','uncertain') else [])
