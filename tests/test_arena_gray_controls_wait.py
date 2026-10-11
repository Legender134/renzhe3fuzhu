"""A known arena surface can stay read-only until white controls return."""
from pathlib import Path
import sys

import pytest

ROOT=next(parent for parent in Path(__file__).resolve().parents
          if (parent/'app/src/main/python/ninja_daily/combat.py').is_file())
sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'app/src/main/python')]
from test_arena_result_flow import make
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped


def case(after='white',gray_seconds=50):
    session,flow,receipts=make('combat')
    session.scenes['gray']={'arena_surface','weapon_left_ready'}
    session.scenes['loading']={'loading'}
    captures=[];calls=[];gray_start=[None];loading_start=[None]
    capture=session.capture
    def take():
        captures.append((session.clock,session.scene))
        return capture()
    def click(x,y):
        session.ready(True)
        assert session.scene=='combat','grey controls cannot authorize any gesture'
        assert (x,y)==(1125,625),'only original jump is available in the full HUD fixture'
        calls.append((session.clock,session.scene,'jump'))
        if len(calls)==1:
            session.scene='gray';gray_start[0]=session.clock
        else:session.scene='final'
        return True
    def pause():
        session.clock+=.4
        if session.scene=='gray' and gray_start[0] is not None and session.clock-gray_start[0]>=gray_seconds:
            session.scene='combat' if after=='white' else after
            if after=='loading':loading_start[0]=session.clock
    session.capture=take;session.click=click;flow.pause=pause
    return session,flow,receipts,captures,calls,gray_start,loading_start


def test_long_gray_runner_stays_readonly_then_white_hud_resumes_original_fresh_action():
    s,f,r,frames,calls,gray,_=case()
    BattleFlow(f).run('arena',seconds=100)
    assert len(calls)==2 and calls[1][0]-gray[0]>=50
    assert all(scene=='combat' for _,scene,_ in calls)
    assert len([row for row in frames if row[1]=='gray'])>110
    assert [scene for _,scene in frames[-2:]]==['final','final'] and len(r)==1
    assert r[0]['label']=='settlement' and s.deadline==100
    assert not f.battle_active and not f.cache and not f.details and f.frame_consumed


def test_long_gray_runner_can_reach_natural_final_without_an_extra_action():
    s,f,r,frames,calls,gray,_=case(after='final')
    BattleFlow(f).run('arena',seconds=100)
    assert len(calls)==1 and len(r)==1
    assert frames[-2][0]-gray[0]>=50 and [scene for _,scene in frames[-2:]]==['final','final']
    assert not any(scene=='gray' for _,scene,_ in calls)


@pytest.mark.parametrize('seconds,session_end',[(70,100),(100,65)])
def test_persistent_gray_state_keeps_original_battle_and_session_limits(seconds,session_end):
    s,f,r,frames,calls,_,_=case(gray_seconds=500)
    s.deadline=session_end
    with pytest.raises((FlowStopped,RuntimeError)):
        BattleFlow(f).run('arena',seconds=seconds)
    limit=min(seconds,session_end)
    assert limit<=s.clock<limit+.5 and len(calls)==1 and not r
    assert s.deadline==session_end


def test_persistent_gray_state_also_keeps_original_finite_poll_limit():
    s,f,r,frames,calls,_,_=case(gray_seconds=500)
    f.pause=lambda:None
    with pytest.raises(FlowStopped,match='轮询上限'):
        BattleFlow(f).run('arena',seconds=10)
    assert len(frames)==int(10/.35)+1 and len(calls)==1 and not r and s.clock==0


def test_initial_gray_surface_does_not_establish_this_runs_battle_hud():
    s,f,r,frames,calls,_,_=case(gray_seconds=500)
    s.scene='gray'
    with pytest.raises(FlowStopped,match='过场或对手结束等待超时'):
        BattleFlow(f).run('arena',seconds=100)
    assert 45<=s.clock<45.5 and not calls and not r


def test_loading_after_prolonged_gray_surface_has_its_own_unchanged_45_second_limit():
    s,f,r,frames,calls,_,loading=case(after='loading')
    s.deadline=150
    with pytest.raises(FlowStopped,match='过场或对手结束等待超时'):
        BattleFlow(f).run('arena',seconds=140)
    assert loading[0] is not None and loading[0]>=50
    assert 45<=s.clock-loading[0]<45.5 and len(calls)==1 and not r and s.deadline==150


@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop'])
def test_known_gray_surface_never_waives_original_danger_priority(danger):
    s,f,r,frames,calls,_,_=case(gray_seconds=500)
    s.scenes['gray'].add(danger)
    with pytest.raises(FlowStopped):BattleFlow(f).run('arena',seconds=100)
    assert len(calls)==1 and s.clock<1 and not r


def test_lost_surface_after_established_battle_remains_unknown_and_stops():
    s,f,r,frames,calls,_,_=case(after='unknown',gray_seconds=50)
    with pytest.raises(FlowStopped,match='战斗页面未知'):
        BattleFlow(f).run('arena',seconds=100)
    unknown_at=next(t for t,scene in frames if scene=='unknown')
    assert 6<=s.clock-unknown_at<6.5 and len(calls)==1 and not r


def test_cancellation_during_gray_wait_stops_before_any_further_action():
    s,f,r,frames,calls,_,_=case(gray_seconds=500)
    pause=f.pause
    def cancel():
        pause()
        if s.clock>=2:s.cancel=True
    f.pause=cancel
    with pytest.raises(RuntimeError,match='cancelled'):
        BattleFlow(f).run('arena',seconds=100)
    assert len(calls)==1 and not r and 2<=s.clock<2.5
