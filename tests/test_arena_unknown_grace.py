"""Bounded unknown frames cannot authorize arena controls."""
from pathlib import Path
import sys

import pytest

ROOT=next(p for p in Path(__file__).resolve().parents
          if (p/'app/src/main/python/ninja_daily/combat.py').is_file())
sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'app/src/main/python')]
from test_arena_result_flow import make
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped


def case(duration=2.,after='combat'):
    s,f,receipts=make('combat')
    s.scenes['gray']={'arena_surface'}
    s.first_unknown=None;s.gray_start=None;s.frames=[]
    original_capture=s.capture
    def capture():
        s.ready()
        if s.scene=='unknown':
            if s.first_unknown is None:s.first_unknown=s.clock
            elif s.clock-s.first_unknown>=duration:
                s.scene=after
                if after=='gray':s.gray_start=s.clock
        s.frames.append((s.clock,s.scene))
        return original_capture()
    def click(x,y):
        s.ready(True)
        assert s.scene=='combat' and (x,y)==(1125,625)
        s.calls.append((s.clock,s.scene,'jump'))
        s.scene='unknown' if len(s.calls)==1 else 'final'
        return True
    def pause():
        s.clock+=.4
        if s.scene=='gray' and s.clock-s.gray_start>=2:s.scene='combat'
    s.capture=capture;s.click=click;f.pause=pause
    return s,f,receipts


@pytest.mark.parametrize('after',['combat','gray','final'])
def test_short_unknown_only_rechecks_until_complete_controls_or_real_final(after):
    s,f,r=case(after=after)
    BattleFlow(f).run('arena',seconds=20)
    assert len(s.calls)==(1 if after=='final' else 2)
    assert all(scene=='combat' for _,scene,_ in s.calls)
    assert len([x for x in s.frames if x[1]=='unknown'])>=4
    assert [scene for _,scene in s.frames[-2:]]==['final','final']
    assert len(r)==1 and r[0]['label']=='settlement' and s.deadline==100
    assert not f.cache and not f.details and f.frame_consumed


def test_continuous_unknown_expires_without_resetting_or_starting_a_late_capture():
    s,f,r=case(duration=100)
    with pytest.raises(FlowStopped):BattleFlow(f).run('arena',seconds=20)
    assert s.first_unknown+6<=s.clock<s.first_unknown+6.5
    assert all(t<s.first_unknown+6 for t,scene in s.frames if scene=='unknown')
    assert len(s.calls)==1 and not r and s.deadline==100


@pytest.mark.parametrize('slow_node',['玩法_arena_live_hud','玩法_arena_jump_ready'])
def test_recovered_hud_or_target_finishing_after_unknown_deadline_never_dispatches(slow_node):
    s,f,r=case();original=f.recognize;slow=[False]
    def recognize(name,image):
        result=original(name,image)
        if image=='combat' and s.first_unknown is not None and name==slow_node and not slow[0]:
            slow[0]=True;s.clock=s.first_unknown+6.1
        return result
    f.recognize=recognize
    with pytest.raises(FlowStopped):BattleFlow(f).run('arena',seconds=20)
    assert slow[0] and len(s.calls)==1 and not r


@pytest.mark.parametrize('scope',['battle','session','cancel'])
def test_unknown_wait_preserves_shorter_end_session_and_stop(scope):
    s,f,r=case(duration=100)
    if scope=='session':s.deadline=2
    elif scope=='cancel':
        pause=f.pause
        def cancel():
            pause()
            if s.clock>=2:s.cancel=True
        f.pause=cancel
    with pytest.raises((FlowStopped,RuntimeError)):
        BattleFlow(f).run('arena',seconds=2 if scope=='battle' else 20)
    assert 2<=s.clock<2.5 and len(s.calls)==1 and not r
    assert s.deadline==(2 if scope=='session' else 100)


@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop'])
def test_unknown_recheck_retains_each_original_danger_before_visible_hud(danger):
    s,f,r=case(duration=.8,after='danger')
    s.scenes['danger']={'hud','jump',danger}
    with pytest.raises(FlowStopped):BattleFlow(f).run('arena',seconds=20)
    assert len(s.calls)==1 and not r and s.clock<2


def test_unknown_without_current_run_hud_keeps_original_entry_grace():
    s,f,r=case(duration=100);s.scene='unknown'
    with pytest.raises(FlowStopped):BattleFlow(f).run('arena',seconds=20)
    assert 15<=s.clock<15.5 and not s.calls and not r


def test_non_arena_unknown_after_hud_keeps_original_immediate_stop():
    s,f,r=case(duration=100)
    with pytest.raises(FlowStopped):BattleFlow(f).run('weekly_prepare',seconds=20)
    assert s.clock<1 and len(s.calls)==1 and not r


def test_unknown_wait_keeps_original_poll_limit_when_time_does_not_advance():
    s,f,r=case(duration=100);f.pause=lambda:None
    with pytest.raises(FlowStopped,match='轮询上限'):BattleFlow(f).run('arena',seconds=10)
    assert len(s.frames)==int(10/.35)+1 and s.clock==0
    assert len(s.calls)==1 and not r


def test_four_second_arena_transition_recovers_only_after_complete_hud():
    s,f,r=case(duration=4.)
    BattleFlow(f).run('arena',seconds=20)
    assert len(s.calls)==2 and all(scene=='combat' for _,scene,_ in s.calls)
    assert s.calls[1][0]-s.first_unknown>=4
    assert len(r)==1 and s.deadline==100
