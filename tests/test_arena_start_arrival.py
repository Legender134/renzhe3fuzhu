"""A spent, acknowledged arena start waits through preparation before combat."""
from types import SimpleNamespace
import pytest
from test_duel_modes import make
from ninja_daily.visual_flow import FlowStopped

GUARDS={**{n:'pve_navigation_'+n for n in ('friend_overlay','pause_dialog','unknown_dialog')},
        'navigation_revive':'pve_navigation_pve_revive'}


def departing(count=2):
    s,f,p,j,l=make('arena');s.scene='arena';s.deadline=100.
    s.scenes['depart']={'arena_prep','revive'}
    s.transitions[('prep','arena_start')]='depart'
    capture=s.capture;left=[count];reads=[]
    def frames():
        if s.scene=='depart':
            if left[0]:left[0]-=1
            else:s.scene='run'
        value=capture();reads.append(value);return value
    s.capture=frames
    return s,f,p,j,l,reads


def test_acknowledged_start_waits_for_surface_without_restarting_or_refunding():
    s,f,p,j,l,reads=departing();original=f.recognize
    f.arena_prepare()
    assert s.scene=='run' and reads.count('depart')==2
    assert [c for c in s.calls if c[1]=='arena_start']==[('prep','arena_start')]
    assert f.starts==1 and len(l.snapshot()['actions'])==1 and not j.receipts
    assert f.recognize is original and f.cache==f.details=={} and s.deadline==100.


def test_outer_run_enters_battle_only_after_departing_shop_is_gone():
    s,f,p,j,l,reads=departing();s.scene='home'
    result=f.run(p)
    assert result['state']=='completed' and ('run','jump') in s.calls
    assert not any(scene=='depart' for scene,target in s.calls)
    assert f.starts==f.completed==len(j.receipts)==1 and len(l.snapshot()['actions'])==1


@pytest.mark.parametrize('name',tuple(GUARDS))
@pytest.mark.parametrize('value',[True,None])
def test_menu_raw_guard_or_execution_failure_stops_after_spend_without_control(name,value):
    s,f,p,j,l,reads=departing();original=f.recognize
    def danger(node,image):
        if image=='depart' and node=='玩法_'+GUARDS[name]:return SimpleNamespace(hit=value,box=None)
        return original(node,image)
    f.recognize=danger
    with pytest.raises(FlowStopped):f.arena_prepare()
    assert s.scene=='depart' and f.starts==1 and len(l.snapshot()['actions'])==1
    assert not j.receipts and not any(scene=='depart' for scene,target in s.calls)
    assert f.recognize is danger and f.cache==f.details=={}


def test_continuous_complete_prep_is_bounded_and_preserves_one_start():
    s,f,p,j,l,reads=departing(1000)
    with pytest.raises(FlowStopped):f.arena_prepare()
    assert 45<=s.clock<=50 and f.starts==1 and len(l.snapshot()['actions'])==1
    assert sum(target=='arena_start' for scene,target in s.calls)==1 and not j.receipts


def test_unknown_transition_uses_full_readonly_arrival_deadline():
    s,f,p,j,l,reads=departing(1000);s.scenes['depart']=set()
    with pytest.raises(FlowStopped):f.arena_prepare()
    assert 45<=s.clock<=50 and f.starts==1 and not j.receipts


def test_original_deadline_and_late_surface_do_not_become_a_successful_arrival():
    s,f,p,j,l,reads=departing(0);original=f.recognize
    def late(node,image):
        value=original(node,image)
        if image=='run' and node=='玩法_arena_surface':s.clock=100.
        return value
    f.recognize=late
    with pytest.raises(FlowStopped):f.arena_prepare()
    assert f.starts==1 and not f.completed and len(l.snapshot()['actions'])==1
    assert not j.receipts and s.deadline==100.


def black_departure(blanks):
    import numpy as np
    s,f,p,j,l,reads=departing(1000)
    capture=s.capture;original=f.recognize;remaining=[blanks]
    black=np.zeros((12,20,3),np.uint8)
    def frames():
        if s.scene=='depart':
            if remaining[0]:
                remaining[0]-=1;s.frame_at=s.clock;return black
            s.scene='run'
        return capture()
    def recognize(node,image):
        assert not isinstance(image,np.ndarray), 'blank frame must not authorize recognition'
        return original(node,image)
    s.capture=frames;f.recognize=recognize
    return s,f,p,j,l,remaining


def test_several_blank_batches_after_start_resume_on_new_surface_once():
    s,f,p,j,l,left=black_departure(9)
    f.arena_prepare()
    assert left[0]==0 and s.scene=='run'
    assert f.starts==1 and not f.completed and not j.receipts
    assert len(l.snapshot()['actions'])==1
    assert sum(target=='arena_start' for scene,target in s.calls)==1
    assert s.deadline==100.


def test_continuous_black_entry_does_not_renew_arrival_window():
    s,f,p,j,l,left=black_departure(10000)
    with pytest.raises(FlowStopped,match='等待战斗画面超时'):f.arena_prepare()
    assert 45<=s.clock<=50 and f.starts==1 and not f.completed
    assert len(l.snapshot()['actions'])==1 and not j.receipts
    assert sum(target=='arena_start' for scene,target in s.calls)==1


def test_cancellation_during_black_entry_remains_immediate():
    s,f,p,j,l,left=black_departure(10000)
    pause=f.pause
    def cancel():
        pause()
        if left[0]<10000:s.cancel=True
    f.pause=cancel
    with pytest.raises(RuntimeError,match='已停止'):f.arena_prepare()
    assert f.starts==1 and len(l.snapshot()['actions'])==1
    assert not j.receipts and s.clock<10


def test_black_entry_obeys_earlier_session_deadline():
    s,f,p,j,l,left=black_departure(10000);s.deadline=10.
    with pytest.raises(FlowStopped,match='等待战斗画面超时'):f.arena_prepare()
    assert 10<=s.clock<12 and f.starts==1 and not j.receipts
    assert s.deadline==10. and len(l.snapshot()['actions'])==1
