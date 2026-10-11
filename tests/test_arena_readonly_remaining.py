"""Suspending arena gestures leaves the original recognized battle window."""
import pytest

from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped
from test_arena_result_flow import make


def case(schedule):
    s,f,receipts=make('combat')
    s.deadline=600.;s.stales=0;s.readonly_started=None;s.readonly_frames=[]
    s.scenes['gray']={'arena_surface'}
    ready=s.ready;capture=s.capture;click=s.click
    def guarded_ready(gesture=False):
        ready(gesture)
        if gesture and s.calls and s.stales<3:
            s.stales+=1;s.clock+=1.75
    def take():
        if s.stales>=3:
            if s.readonly_started is None:s.readonly_started=s.clock
            s.scene=schedule(s,s.clock-s.readonly_started)
            s.readonly_frames.append((s.clock,s.scene))
        return capture()
    def jump(x,y):
        assert s.readonly_started is None,'suspended controls cannot resume'
        value=click(x,y);s.scene='combat';return value
    s.ready=guarded_ready;s.capture=take;s.click=jump
    return s,f,receipts


def evidence(f):
    values=[item for item in f.evidence if item.get('kind')=='controls_suspended']
    assert len(values)==1 and values[0]['actions_after_suspend']==0
    return values[0]


@pytest.mark.parametrize('gray_seconds',[0,130])
def test_suspended_arena_reaches_natural_final_after_120_seconds_without_more_controls(gray_seconds):
    def schedule(s,elapsed):
        return 'gray' if elapsed<gray_seconds else 'combat' if elapsed<170 else 'final'
    s,f,r=case(schedule)
    BattleFlow(f).run('arena',seconds=300)
    assert s.stales==3 and s.calls==[('combat','jump')]
    assert s.clock-s.readonly_started>=170 and len(s.readonly_frames)>400
    assert [scene for _,scene in s.readonly_frames[-2:]]==['final','final']
    assert len(r)==1 and r[0]['label']=='settlement'
    e=evidence(f)
    assert e['deadline']==300 and e['settlement_confirmed'] and e['outcome']=='settlement'
    assert s.deadline==600 and not f.battle_active and f.frame_consumed and not f.cache


@pytest.mark.parametrize('seconds,session_end',[(240,600),(600,210)])
def test_permanent_gray_suspension_stops_at_original_battle_or_session_end(seconds,session_end):
    s,f,r=case(lambda s,elapsed:'gray');s.deadline=session_end
    with pytest.raises((FlowStopped,RuntimeError)):BattleFlow(f).run('arena',seconds=seconds)
    limit=min(seconds,session_end);e=evidence(f)
    assert limit<=s.clock<limit+.5 and e['deadline']==limit
    assert s.calls==[('combat','jump')] and not r and s.deadline==session_end
    assert not e['settlement_confirmed'] and e['outcome']=='stopped'


def test_loading_after_long_readonly_gray_keeps_its_own_45_second_timeout():
    loading=[None]
    def schedule(s,elapsed):
        if elapsed<60:return 'gray'
        if loading[0] is None:loading[0]=s.clock
        return 'loading'
    s,f,r=case(schedule)
    with pytest.raises(FlowStopped,match='过场等待超时'):BattleFlow(f).run('arena',seconds=300)
    assert loading[0] is not None and 45<=s.clock-loading[0]<45.5
    assert s.calls==[('combat','jump')] and not r and s.deadline==600
    evidence(f)


def test_cancellation_after_long_readonly_gray_still_stops_without_receipt():
    def schedule(s,elapsed):
        if elapsed>=60:s.cancel=True
        return 'gray'
    s,f,r=case(schedule)
    with pytest.raises(RuntimeError,match='cancelled'):BattleFlow(f).run('arena',seconds=300)
    assert 60<=s.clock-s.readonly_started<60.5 and not r and s.calls==[('combat','jump')]
    assert s.deadline==600 and evidence(f)['outcome']=='stopped'


def test_separate_unknown_animations_around_known_arena_frames_reach_settlement_readonly():
    def schedule(s,elapsed):
        if elapsed < 1.2:return 'unknown'
        if elapsed < 5.2:return 'gray'
        if elapsed < 7.2:return 'unknown'
        return 'final'
    s,f,r=case(schedule)
    BattleFlow(f).run('arena',seconds=300)
    assert s.calls==[('combat','jump')] and len(r)==1
    assert r[0]['label']=='settlement' and evidence(f)['settlement_confirmed']


def test_one_continuous_unknown_animation_keeps_its_fixed_three_second_limit():
    s,f,r=case(lambda s,elapsed:'unknown')
    with pytest.raises(FlowStopped,match='未知画面超过短等待'):BattleFlow(f).run('arena',seconds=300)
    assert 3<=s.clock-s.readonly_started<4 and not r and s.calls==[('combat','jump')]
    evidence(f)


@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop'])
def test_gray_after_suspension_preserves_each_danger_priority(danger):
    s,f,r=case(lambda s,elapsed:'gray');s.scenes['gray'].add(danger)
    with pytest.raises(FlowStopped):BattleFlow(f).run('arena',seconds=300)
    assert len(s.readonly_frames)==1 and not r and s.calls==[('combat','jump')]
    assert not evidence(f)['settlement_confirmed']


def test_readonly_poll_budget_matches_short_remaining_battle_when_clock_stops():
    s,f,r=case(lambda s,elapsed:'gray');pause=f.pause
    f.pause=lambda:pause() if s.readonly_started is None else None
    with pytest.raises(FlowStopped,match='只读轮询上限'):BattleFlow(f).run('arena',seconds=30)
    assert 50<len(s.readonly_frames)<=90 and s.clock==s.readonly_started
    assert s.calls==[('combat','jump')] and not r and evidence(f)['deadline']==30


@pytest.mark.parametrize('scene,limit',[('combat',120),('gray',45)])
def test_without_this_runs_hud_the_old_local_readonly_caps_remain(scene,limit):
    s,f,r=make(scene);s.deadline=600;s.scenes['gray']={'arena_surface'};b=BattleFlow(f)
    with pytest.raises((FlowStopped,RuntimeError)):
        b._readonly_settlement('arena',300,lambda:b.priority('arena'),{},3,
                               RuntimeError('stale'),battle_seen=False)
    assert limit<=s.clock<limit+.5 and not s.calls and not r and s.deadline==600
    assert evidence(f)['deadline']==120
