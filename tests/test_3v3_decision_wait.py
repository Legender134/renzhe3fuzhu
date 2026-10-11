"""A complete same-map decision panel is bounded, initial and read-only."""
import pytest
from test_duel_modes import make
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped


def setup():
    s,f,_,j,_=make('3v3');s.scene='decision';s.deadline=200
    ready=s.ready
    def bounded(gesture=False):
        ready(gesture)
        if s.clock>=s.deadline:raise FlowStopped('session deadline')
    s.ready=bounded
    s.scenes['decision']={'3v3_decision_wait','map_暗之狱'}
    pause=f.pause
    def advance():
        pause()
        if s.scene=='decision' and s.clock>=35:s.scene='run'
    f.pause=advance
    return s,f,j


def test_complete_initial_same_map_waits_then_uses_fresh_hud():
    s,f,j=setup()
    BattleFlow(f).run('3v3',seconds=100,map_name='暗之狱')
    assert s.clock>=35 and s.calls==[('run','jump')]
    assert len(j.receipts)==1 and s.deadline==200


@pytest.mark.parametrize('problem',['missing_panel','wrong_map','no_scope','unknown_scope'])
def test_incomplete_or_unbound_panel_never_extends_entry(problem):
    s,f,j=setup();scope='暗之狱'
    if problem=='missing_panel':s.scenes['decision'].remove('3v3_decision_wait')
    elif problem=='wrong_map':s.scenes['decision'].remove('map_暗之狱');s.scenes['decision'].add('map_鸦之巢')
    elif problem=='no_scope':scope=None
    else:scope='未知地图'
    with pytest.raises(FlowStopped):BattleFlow(f).run('3v3',seconds=100,map_name=scope)
    assert s.clock<20 and not s.calls and not j.receipts


def test_persistent_decision_does_not_renew_total_entry_window():
    s,f,j=setup();f.pause=s.pause
    with pytest.raises(FlowStopped):BattleFlow(f).run('3v3',seconds=100,map_name='暗之狱')
    assert 75<=s.clock<76 and not s.calls and not j.receipts and s.deadline==200


@pytest.mark.parametrize('hazard',['pause_dialog','unknown_dialog','friend_overlay','revive'])
def test_danger_keeps_priority_over_complete_decision(hazard):
    s,f,j=setup();s.scenes['decision'].add(hazard)
    with pytest.raises(FlowStopped):BattleFlow(f).run('3v3',seconds=100,map_name='暗之狱')
    assert not s.calls and not j.receipts


def test_panel_after_proved_battle_cannot_restore_entry_wait():
    s,f,j=setup();s.scene='run';s.transitions[('run','jump')]='decision'
    with pytest.raises(FlowStopped):BattleFlow(f).run('3v3',seconds=100,map_name='暗之狱')
    assert s.calls==[('run','jump')] and not j.receipts and s.clock<8


def test_session_limit_keeps_priority_over_decision():
    s,f,j=setup();s.deadline=2
    with pytest.raises(FlowStopped):BattleFlow(f).run('3v3',seconds=100,map_name='暗之狱')
    assert s.clock<3 and not s.calls and not j.receipts
