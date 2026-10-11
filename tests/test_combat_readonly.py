"""Slow analysis may suspend controls, never fabricate a completed game."""
import pytest

from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped, GuardedVisualFlow
from test_duel_modes import Session, Journal


def case(after=('run', 'score'), task='weekly_prepare', first_ack=True):
    s=Session(); s.task=task; s.scene='run'; s.deadline=None; s.stales=0; s.readonly_captures=0
    s.scenes={'run':{'hud','jump','slide','weapon_left'}, 'score':{task+'_settlement'},
              'unknown':set(), 'loading':{'loading'},
              'relay':{'relay_selector','family_free_relay'},
              'shop':{'card_shop','card_shop_pass','hud','jump'},
              'death':{'death','death_skip','hud','jump'}}
    s.transitions={('run','jump'):'run',('run','slide'):'run',('run','weapon_left'):'run'}
    original_ready=s.ready; original_capture=s.capture
    def ready(gesture=False):
        original_ready(gesture)
        if s.deadline is not None and s.clock>=s.deadline:raise RuntimeError('运行时间预算已到')
        if gesture and (s.calls or not first_ack) and s.stales<3:
            s.stales+=1; s.clock+=1.75
    def capture():
        if s.stales>=3:
            s.readonly_captures+=1
            if callable(after):after(s)
            else:s.scene=after[min(s.readonly_captures-1,len(after)-1)]
        return original_capture()
    s.ready=ready; s.capture=capture; j=Journal()
    f=GuardedVisualFlow(s,s.recognize,journal=j,pause=s.pause,now=lambda:s.clock)
    return s,f,j


def suspended(f):
    values=[e for e in f.evidence if e.get('kind')=='controls_suspended']
    assert len(values)==1
    assert values[0]['actions_after_suspend']==0 and 'success' not in values[0]
    return values[0]


def test_three_stale_frames_after_an_ack_suspend_until_new_real_settlement():
    s,f,j=case()
    BattleFlow(f).run('weekly_prepare',seconds=180)
    assert s.calls==[('run','jump')] and s.stales==3
    assert s.readonly_captures==3 and j.receipts==[dict(task='weekly_prepare',image='score',label='settlement')]
    e=suspended(f)
    assert e['stale_attempts']==3 and e['acknowledged_actions_before']=={'jump':1}
    assert e['settlement_confirmed'] is True and e['outcome']=='settlement'
    assert not f.battle_active and s.deadline is None


def test_never_acknowledged_a_gesture_does_not_enter_readonly_recovery():
    s,f,j=case(first_ack=False)
    with pytest.raises(FlowStopped,match='过期'):BattleFlow(f).run('weekly_prepare')
    assert not s.calls and not j.receipts and s.readonly_captures==0
    assert not any(e.get('kind')=='controls_suspended' for e in f.evidence)


@pytest.mark.parametrize('scene',['shop','death'])
def test_suspend_never_uses_existing_shop_or_death_skip_actions(scene):
    s,f,j=case((scene,),task='arena')
    with pytest.raises(FlowStopped):BattleFlow(f).run('arena')
    assert s.calls==[('run','weapon_left')] and not j.receipts
    assert suspended(f)['settlement_confirmed'] is False


def test_explicit_free_family_relay_is_only_waited_out_when_suspended():
    s,f,j=case(('relay','relay','score'))
    BattleFlow(f).run('weekly_prepare')
    assert s.calls==[('run','jump')] and len(j.receipts)==1
    assert not any(e.get('kind')=='free_relay_attempt' for e in f.evidence)
    suspended(f)


@pytest.mark.parametrize('hazard',['pause_dialog','unknown_dialog','friend_overlay','revive','death','card_shop'])
@pytest.mark.parametrize('base',['run','relay','score'])
def test_any_coexisting_danger_after_suspension_cannot_authorize_or_save(hazard,base):
    s,f,j=case((base,));s.scenes[base].add(hazard)
    if base=='run':
        s.scenes['hazard']=set(s.scenes['run']);s.scenes['run'].remove(hazard)
        s,f,j=case(('hazard',));s.scenes['hazard']={'hud','jump',hazard}
    with pytest.raises(FlowStopped):BattleFlow(f).run('weekly_prepare')
    assert s.calls==[('run','jump')] and not j.receipts
    suspended(f)


@pytest.mark.parametrize('scene,limit',[('unknown',3),('relay',30),('loading',45),('run',120)])
def test_each_readonly_wait_has_an_unextendable_local_limit(scene,limit):
    s,f,j=case((scene,))
    with pytest.raises((FlowStopped,RuntimeError)):BattleFlow(f).run('weekly_prepare',seconds=300)
    e=suspended(f)
    assert limit<=s.clock-e['started_at']<limit+.5
    assert e['settlement_confirmed'] is False and not j.receipts
    assert s.calls==[('run','jump')] and s.deadline is None


@pytest.mark.parametrize('seconds,deadline',[(10,None),(180,9),(8,100)])
def test_original_battle_and_overall_deadlines_bound_the_readonly_wait(seconds,deadline):
    s,f,j=case(('run',));s.deadline=deadline
    with pytest.raises((FlowStopped,RuntimeError)):BattleFlow(f).run('weekly_prepare',seconds=seconds)
    e=suspended(f);end=min(seconds,deadline if deadline is not None else seconds)
    assert e['deadline']==end and end<=s.clock<end+.5
    assert not j.receipts and s.deadline==deadline


def test_unknown_hud_alternation_does_not_reset_unknown_timeout_or_resume():
    def after(s):s.scene='unknown' if s.readonly_captures%2 else 'run'
    s,f,j=case(after)
    with pytest.raises(FlowStopped):BattleFlow(f).run('weekly_prepare',seconds=180)
    e=suspended(f)
    assert 3<=s.clock-e['started_at']<4 and not j.receipts and len(s.calls)==1


@pytest.mark.parametrize('task',['bounty'])
def test_other_task_relay_still_stops_without_wait_or_gesture(task):
    s,f,j=case(('relay',),task=task)
    with pytest.raises(FlowStopped):BattleFlow(f).run(task)
    assert s.readonly_captures==1 and not j.receipts
    suspended(f)


def test_hud_after_readonly_relay_never_resumes_controls():
    s,f,j=case(('relay','run','score'))
    with pytest.raises(FlowStopped):BattleFlow(f).run('weekly_prepare')
    assert s.readonly_captures==2 and not j.receipts and len(s.calls)==1
    suspended(f)


@pytest.mark.parametrize('changed',['unknown','relay','shop','death','run'])
def test_settlement_requires_an_independent_current_safe_reproof(changed):
    s,f,j=case(('score',changed))
    with pytest.raises(FlowStopped):BattleFlow(f).run('weekly_prepare')
    assert s.readonly_captures==2 and not j.receipts
    assert suspended(f)['settlement_confirmed'] is False


@pytest.mark.parametrize('failure',['cancel','deadline','recognition','journal_missing','journal_failure'])
def test_final_reproof_and_storage_failures_never_create_success_evidence(failure):
    s,f,j=case(('score',));recognize=f.recognize
    def failing(name,image):
        result=recognize(name,image)
        if s.readonly_captures==2 and name=='玩法_weekly_prepare_settlement':
            if failure=='cancel':s.cancel=True
            elif failure=='deadline':s.clock=180
            elif failure=='recognition':return None
        return result
    f.recognize=failing
    if failure=='journal_missing':f.journal=None
    if failure=='journal_failure':
        def fail(*args):raise OSError('disk full')
        j.record_receipt=fail
    with pytest.raises((FlowStopped,RuntimeError,OSError)):BattleFlow(f).run('weekly_prepare',seconds=180)
    assert not j.receipts and not any(e.get('kind')=='settlement' for e in f.evidence)
    assert suspended(f)['settlement_confirmed'] is False
    assert not f.battle_active and s.deadline is None


def test_bridge_failure_after_ack_is_not_converted_to_readonly_completion():
    s,f,j=case();original=s.ready
    def ready(gesture=False):
        if gesture and s.calls:raise RuntimeError('桥接截图已过期')
        original(gesture)
    s.ready=ready
    with pytest.raises(RuntimeError,match='桥接'):BattleFlow(f).run('weekly_prepare')
    assert len(s.calls)==1 and not j.receipts
    assert not any(e.get('kind')=='controls_suspended' for e in f.evidence)


def test_two_stale_frames_can_recover_normally_without_a_suspension_receipt():
    s,f,j=case();original=s.ready
    def ready(gesture=False):
        if gesture and s.stales==2:
            # A third fresh analysis completes in time; preserve the two
            # actual stale attempts but stop the fixture's delay injection.
            count=s.stales;s.stales=3
            try:original(gesture)
            finally:s.stales=count
        else:original(gesture)
    s.ready=ready;s.transitions[('run','slide')]='score'
    BattleFlow(f).run('weekly_prepare')
    assert s.calls==[('run','jump'),('run','slide')] and len(j.receipts)==1
    assert not any(e.get('kind')=='controls_suspended' for e in f.evidence)


def test_cancellation_during_readonly_capture_cannot_create_a_result():
    def after(s):s.cancel=True
    s,f,j=case(after)
    with pytest.raises(RuntimeError,match='停止'):BattleFlow(f).run('weekly_prepare')
    assert len(s.calls)==1 and not j.receipts
    assert suspended(f)['outcome']=='stopped' and s.deadline is None


def test_a_rejected_second_gesture_propagates_uncertainty_without_suspending():
    s,f,j=case();original=s.click;s.ready=Session.ready.__get__(s)
    def click(x,y):
        if s.calls:return False
        return original(x,y)
    s.click=click
    with pytest.raises(RuntimeError,match='不确定'):BattleFlow(f).run('weekly_prepare')
    assert len(s.calls)==1 and not j.receipts and s.failure
    assert not any(e.get('kind')=='controls_suspended' for e in f.evidence)
