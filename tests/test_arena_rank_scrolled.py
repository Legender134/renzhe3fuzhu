"""A scrolled player's reward row stays bound to one complete layout."""
from copy import deepcopy
import pytest
from test_arena_rank import make,claim,inspect
from ninja_daily.visual_flow import FlowStopped

FIELDS=('label','claim_text','cooldown_amount','cooldown_timer')
def scrolled(s):
    for scene in ('lobby','after'):
        for field in FIELDS:
            key='arena_rank_'+field
            if key in s.scenes[scene]:s.scenes[scene][key+'_scrolled']=s.scenes[scene].pop(key)


def test_scrolled_rank_claim_retains_receipt_and_cooldown(tmp_path):
    s,f,j=make(tmp_path);scrolled(s)
    result=claim(f)
    assert result['success'] and result['after']['state']=='cooldown'
    assert s.calls==['open','claim','confirm'] and len(j.data['receipts'])==1
    assert not claim(f)['claimed'] and len(s.calls)==3


@pytest.mark.parametrize('mode',['two_labels','opposite_claim','opposite_timer'])
def test_row_fields_from_different_layouts_never_authorize(tmp_path,mode):
    s,f,j=make(tmp_path);scrolled(s)
    if mode=='two_labels':s.scenes['lobby']['arena_rank_label']='当前排名奖励'
    elif mode=='opposite_claim':s.scenes['lobby']['arena_rank_claim_text']=s.scenes['lobby'].pop('arena_rank_claim_text_scrolled')
    else:
        s.scene='after'
        s.scenes['after']['arena_rank_cooldown_timer']=s.scenes['after'].pop('arena_rank_cooldown_timer_scrolled')
    with pytest.raises(FlowStopped):claim(f)
    assert not s.calls and not j.data['receipts']


def test_layout_moving_before_click_requires_new_plan(tmp_path):
    s,f,j=make(tmp_path);scrolled(s)
    def move(session):
        if session.captures==3:
            for field in FIELDS:
                key='arena_rank_'+field
                if key+'_scrolled' in session.scenes['lobby']:
                    session.scenes['lobby'][key]=session.scenes['lobby'].pop(key+'_scrolled')
    s.frame_hook=move
    with pytest.raises(FlowStopped,match='入口发生变化'):claim(f)
    assert not s.calls and not (tmp_path/'arena-rank-pending.json').exists()
@pytest.mark.parametrize('age,readonly,accepted',[(2.1,True,True),(3.1,True,False),(2.1,False,False)])
def test_readonly_observation_does_not_extend_action_freshness(tmp_path,age,readonly,accepted):
    from ninja_daily.arena_rank import _state
    s,f,j=make(tmp_path);f.capture()
    def slow(session,node,image):
        if node=='arena_rank_cooldown_timer':session.clock=age
    s.recognition_hook=slow
    if accepted:assert _state(f,readonly=readonly)=={'state':'claimable'}
    else:
        with pytest.raises(RuntimeError,match='过期'):_state(f,readonly=readonly)
    assert not s.calls
