"""A third complete fixed row must retain single input and ambiguity guards."""
import pytest
from test_arena_rank import make,claim,inspect
from ninja_daily.visual_flow import FlowStopped

FIELDS=('label','claim_text','cooldown_amount','cooldown_timer')

def middle(session):
    for scene in ('lobby','after'):
        for field in FIELDS:
            key='arena_rank_'+field
            if key in session.scenes[scene]:
                session.scenes[scene][key+'_middle']=session.scenes[scene].pop(key)

def test_middle_complete_claim_then_cooldown_never_repeats(tmp_path):
    s,f,j=make(tmp_path);middle(s)
    result=claim(f)
    assert result['success'] and result['after']['state']=='cooldown'
    assert s.calls==['open','claim','confirm'] and len(j.data['receipts'])==1
    assert not claim(f)['claimed'] and len(s.calls)==3

@pytest.mark.parametrize('suffix',['','_scrolled'])
@pytest.mark.parametrize('field',['label','claim_text','cooldown_amount','cooldown_timer'])
def test_middle_cannot_borrow_other_layout_fields(tmp_path,suffix,field):
    s,f,j=make(tmp_path);middle(s)
    scene='after' if field.startswith('cooldown') else 'lobby'
    s.scene=scene;key='arena_rank_'+field
    if field=='label':s.scenes[scene][key+suffix]='当前排名奖励'
    else:s.scenes[scene][key+suffix]=s.scenes[scene].pop(key+'_middle')
    with pytest.raises(FlowStopped):claim(f)
    assert not s.calls and not j.data['receipts']
    assert not (tmp_path/'arena-rank-pending.json').exists()

def test_middle_moving_after_two_reads_has_zero_input(tmp_path):
    s,f,j=make(tmp_path);middle(s)
    def move(session):
        if session.captures==3:
            for field in FIELDS:
                key='arena_rank_'+field
                if key+'_middle' in session.scenes['lobby']:
                    session.scenes['lobby'][key+'_scrolled']=session.scenes['lobby'].pop(key+'_middle')
    s.frame_hook=move
    with pytest.raises(FlowStopped,match='入口发生变化'):claim(f)
    assert not s.calls and not (tmp_path/'arena-rank-pending.json').exists()

@pytest.mark.parametrize('age,readonly,accepted',[(2.1,True,True),(3.1,True,False),(2.1,False,False)])
def test_middle_readonly_never_extends_input_age(tmp_path,age,readonly,accepted):
    from ninja_daily.arena_rank import _state
    s,f,j=make(tmp_path);middle(s);f.capture()
    def slow(session,node,image):
        if node=='arena_rank_cooldown_timer_middle':session.clock=age
    s.recognition_hook=slow
    if accepted:assert _state(f,readonly=readonly)=={'state':'claimable'}
    else:
        with pytest.raises(RuntimeError,match='过期'):_state(f,readonly=readonly)
    assert not s.calls
