"""Only initial 3v3 entry may wait through repeated all-zero buffers."""
import numpy as np
import pytest
from test_duel_modes import make
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import BlankCapture, FlowStopped


def setup(blanks,task='3v3'):
    s,f,p,j,l=make(task);s.scene='run';s.deadline=100
    black=np.zeros((720,1280,3),np.uint8);capture=s.capture;ready=s.ready
    calls=[]
    def current():
        calls.append(s.clock)
        return black if len(calls)<=blanks else capture()
    def bounded(gesture=False):
        ready(gesture)
        if s.clock>=s.deadline:raise FlowStopped('session deadline')
    s.capture=current;s.ready=bounded
    return s,f,j,calls


@pytest.mark.parametrize('blanks',[3,5,7])
def test_initial_black_recovers_to_fresh_hud_and_one_gesture(blanks):
    s,f,j,calls=setup(blanks)
    BattleFlow(f).run('3v3',seconds=20)
    assert s.calls==[('run','jump')] and len(j.receipts)==1
    assert len(calls)>blanks and s.deadline==100


def test_persistent_black_has_fixed_short_deadline_and_no_input():
    s,f,j,calls=setup(100)
    with pytest.raises(FlowStopped):BattleFlow(f).run('3v3',seconds=60)
    assert 15<=s.clock<15.5 and not s.calls and not j.receipts
    assert f.frame_consumed and not f.cache and s.deadline==100


@pytest.mark.parametrize('limit',['battle','session','cancel','missing'])
def test_entry_black_preserves_other_stop_conditions(limit):
    s,f,j,calls=setup(100)
    seconds=.5 if limit=='battle' else 20
    if limit=='session':s.deadline=.5
    elif limit=='cancel':
        pause=f.pause
        def cancel():pause();s.cancel=True
        f.pause=cancel
    elif limit=='missing':s.capture=lambda:None
    deadline=s.deadline
    with pytest.raises((FlowStopped,RuntimeError)):BattleFlow(f).run('3v3',seconds=seconds)
    assert s.clock<1 and not s.calls and not j.receipts and s.deadline==deadline


@pytest.mark.parametrize('hazard',['pause_dialog','unknown_dialog','friend_overlay','revive'])
def test_recovered_danger_stops_even_with_hud(hazard):
    s,f,j,calls=setup(3);s.scenes['run'].add(hazard)
    with pytest.raises(FlowStopped):BattleFlow(f).run('3v3',seconds=20)
    assert not s.calls and not j.receipts and s.deadline==100


@pytest.mark.parametrize('task',['arena','narrow'])
def test_other_modes_keep_original_blank_stop(task):
    s,f,j,calls=setup(100,task)
    with pytest.raises(BlankCapture):BattleFlow(f).run(task,seconds=20)
    assert len(calls)==3 and not s.calls and not j.receipts


def test_black_after_proved_combat_does_not_resume_controls():
    s,f,j,calls=setup(0);capture=s.capture
    black=np.zeros((720,1280,3),np.uint8)
    s.capture=lambda:black if s.calls else capture()
    with pytest.raises(BlankCapture):BattleFlow(f).run('3v3',seconds=20)
    assert s.calls==[('run','jump')] and not j.receipts


@pytest.mark.parametrize('slow',['classifier','target','stale_retry'])
def test_recovered_frame_and_stale_retry_keep_original_blank_deadline(slow):
    s,f,j,calls=setup(3);recognize=f.recognize;capture=s.capture;once=[]
    def current():
        if len(calls)==3:s.clock=14.8  # Preserve the original fixed entry deadline.
        return capture()
    def reco(name,image):
        key='玩法_3v3_settlement' if slow=='classifier' else '玩法_3v3_jump_ready'
        if name==key and not once:
            s.clock+=1.8 if slow=='stale_retry' else .3;once.append(True)
        return recognize(name,image)
    s.capture=current;f.recognize=reco
    with pytest.raises(FlowStopped):BattleFlow(f).run('3v3',seconds=20)
    assert once and not s.calls and not j.receipts and s.deadline==100
