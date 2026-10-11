"""Initial free draft arrival is a wait, never another entry tap."""
from types import SimpleNamespace
import pytest
from test_duel_modes import make
from ninja_daily.visual_flow import FlowStopped


def setup(open_frames=1):
    s,f,p,j,l=make('narrow');s.scene='narrow'
    # Mirror BridgeSession.ready's deadline boundary while using fake frames.
    original_ready=s.ready
    def ready(gesture=False):
        original_ready(gesture)
        if getattr(s,'deadline',None) is not None and s.clock>=s.deadline:
            s.block_gestures('运行时间预算已到，已停止')
            raise RuntimeError(s.failure)
    s.ready=ready
    s.scenes['narrow'].add('narrow_talents')
    s.scenes['opening']={'talent_title','talent_select','talent_middle','talent_free','talent_name'}
    s.scenes['talents']={'talent_page','talent_free','talent_select','talent_name'}
    s.transitions.update({('narrow','narrow_talents'):'opening',('talents','talent_select'):'narrow'})
    original=s.capture;counts={'opening':0,'talents':0}
    def capture():
        if s.scene=='opening':
            counts['opening']+=1
            if counts['opening']>open_frames:s.scene='talents'
        if s.scene=='talents':counts['talents']+=1
        return original()
    s.capture=capture;f.capture()
    f.queue=lambda task,seconds:None
    return s,f,p,j,l,counts


def test_initial_partial_three_card_frame_waits_then_selects_once():
    s,f,p,j,l,c=setup(2)
    f.narrow_prepare(p)
    assert s.calls==[('narrow','narrow_talents'),('talents','talent_select'),('narrow','narrow_start')]
    assert c['opening']==3 and f.starts==1 and not j.receipts and l.snapshot()['actions']==[]
    assert [e['title'] for e in f.evidence if e.get('kind')=='free_initial_talent']==['talents']


def test_persistent_unknown_waits_only_three_seconds_without_another_tap():
    s,f,p,j,l,c=setup(100)
    with pytest.raises(FlowStopped,match='未知'):f.narrow_prepare(p)
    assert 3<=s.clock<=4
    assert s.calls==[('narrow','narrow_talents')] and f.starts==0 and not j.receipts


@pytest.mark.parametrize('node',['pve_navigation_friend_overlay','pve_navigation_pause_dialog',
    'pve_navigation_unknown_dialog','pve_navigation_pve_revive'])
@pytest.mark.parametrize('fresh',[False,True])
def test_complete_talent_proof_with_danger_is_never_selected(node,fresh):
    s,f,p,j,l,c=setup(0);original=f.recognize
    def recognize(name,image):
        if name=='玩法_'+node and image=='talents' and c['talents']>=(2 if fresh else 1):
            return SimpleNamespace(hit=True,box=None,filtered_results=[])
        return original(name,image)
    f.recognize=recognize
    with pytest.raises(FlowStopped):f.narrow_prepare(p)
    assert s.calls==[('narrow','narrow_talents')] and f.starts==0 and not j.receipts


@pytest.mark.parametrize('bad',[None,1])
def test_missing_or_non_boolean_guard_never_becomes_safe(bad):
    s,f,p,j,l,c=setup(0);original=f.recognize
    def recognize(name,image):
        if name=='玩法_pve_navigation_friend_overlay' and image=='talents':
            return None if bad is None else SimpleNamespace(hit=bad,box=None)
        return original(name,image)
    f.recognize=recognize
    with pytest.raises(FlowStopped):f.narrow_prepare(p)
    assert s.calls==[('narrow','narrow_talents')]


def test_known_single_card_animation_does_not_extend_original_45_seconds():
    s,f,p,j,l,c=setup(1000);s.scenes['opening'].add('talent_animation')
    with pytest.raises(FlowStopped):f.narrow_prepare(p)
    assert s.clock<=45.8 and s.calls==[('narrow','narrow_talents')]


def test_fresh_identity_change_keeps_existing_refusal():
    s,f,p,j,l,c=setup(0);original=f.recognize
    def recognize(name,image):
        result=original(name,image)
        if name=='玩法_talent_name' and image=='talents':
            result.filtered_results=[SimpleNamespace(text='first' if c['talents']==1 else 'changed')]
        return result
    f.recognize=recognize
    with pytest.raises(FlowStopped,match='身份'):f.narrow_prepare(p)
    assert s.calls==[('narrow','narrow_talents')]


@pytest.mark.parametrize('fresh',[False,True])
def test_original_end_checked_after_title_and_at_actual_dispatch(fresh):
    s,f,p,j,l,c=setup(0);original=f.recognize
    def recognize(name,image):
        if name=='玩法_talent_name' and image=='talents':
            s.clock+=(44 if fresh else 46) if c['talents']==1 else 1.1
        return original(name,image)
    f.recognize=recognize
    with pytest.raises((FlowStopped,RuntimeError),match='超时|预算'):f.narrow_prepare(p)
    assert s.calls==[('narrow','narrow_talents')] and not j.receipts


def test_no_free_proof_never_selects_or_reserves():
    s,f,p,j,l,c=setup(0);s.scenes['talents'].remove('talent_free')
    with pytest.raises(FlowStopped):f.narrow_prepare(p)
    assert s.calls==[('narrow','narrow_talents')] and not j.receipts and not l.snapshot()['actions']


def test_three_distinct_free_drafts_are_the_absolute_limit():
    s,f,p,j,l,c=setup(0)
    for i in range(2,5):s.scenes['talents'+str(i)]=set(s.scenes['talents'])
    s.transitions[('talents','talent_select')]='talents2'
    s.transitions[('talents2','talent_select')]='talents3'
    s.transitions[('talents3','talent_select')]='talents4'
    with pytest.raises(FlowStopped,match='三次'):f.narrow_prepare(p)
    assert sum(target=='talent_select' for _,target in s.calls)==3
    assert sum(target=='narrow_talents' for _,target in s.calls)==1
    assert f.starts==0 and not j.receipts and not l.snapshot()['actions']


def test_same_title_acknowledged_once_does_not_repeat_during_wait():
    s,f,p,j,l,c=setup(0);s.transitions[('talents','talent_select')]='talents'
    with pytest.raises(FlowStopped):f.narrow_prepare(p)
    assert s.calls==[('narrow','narrow_talents'),('talents','talent_select')]
    assert f.starts==0 and s.clock<=45.8 and not j.receipts


@pytest.mark.parametrize('original',[None,1000,2])
def test_original_session_deadline_is_restored_after_draft_exit(original):
    s,f,p,j,l,c=setup(100 if original==2 else 0);s.deadline=original
    if original==2:
        with pytest.raises((FlowStopped,RuntimeError)):f.narrow_prepare(p)
        assert s.calls==[('narrow','narrow_talents')] and s.clock<=2.4
    else:f.narrow_prepare(p)
    assert s.deadline==original
