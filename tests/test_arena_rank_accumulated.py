import json
import pytest
from test_arena_rank import make, claim
from ninja_daily.visual_flow import FlowStopped


def accumulated(session):
    scene=session.scenes['modal']
    for index,day in enumerate(('周五','周四','周三')):
        suffix='_'+str(index) if index else ''
        scene['arena_rank_modal_rank'+suffix]='第49名排名奖励!'
        scene['arena_rank_modal_weekday'+suffix]=day
        scene['arena_rank_modal_row_amount'+suffix]='×1460'
    scene['arena_rank_modal_total_amount']='×4380'
    session.scenes['reward']['arena_rank_reward_amount']='×4380'


def test_three_days_claim_once_and_recover_receipt(tmp_path):
    session,flow,journal=make(tmp_path);accumulated(session)
    result=claim(flow)
    assert result['claimed'] and result['amount']==4380
    assert [row['weekday'] for row in result['modal']['rows']]==['周五','周四','周三']
    assert session.calls==['open','claim','confirm'] and len(journal.data['receipts'])==1
    assert claim(flow)['claimed'] is False


@pytest.mark.parametrize('change',['missing_amount','gap','duplicate_day','wrong_total'])
def test_partial_or_inconsistent_rows_do_not_claim(tmp_path,change):
    session,flow,journal=make(tmp_path);accumulated(session)
    scene=session.scenes['modal']
    if change=='missing_amount':scene.pop('arena_rank_modal_row_amount_1')
    elif change=='gap':
        for field in ('rank','weekday','row_amount'):scene.pop('arena_rank_modal_'+field+'_1')
    elif change=='duplicate_day':scene['arena_rank_modal_weekday_2']='周五'
    else:scene['arena_rank_modal_total_amount']='×4381'
    with pytest.raises(FlowStopped):claim(flow)
    assert session.calls==['open'] and not journal.data['receipts']


def test_corrupted_accumulated_pending_is_rejected(tmp_path):
    session,flow,journal=make(tmp_path);accumulated(session);claim(flow)
    path=tmp_path/'arena-rank-pending.json'
    pending=json.loads(path.read_text('utf8'))
    pending['modal']['rows'][1]['amount']=1
    path.write_text(json.dumps(pending),'utf8')
    with pytest.raises(FlowStopped,match='待确认记录'):claim(flow)
    assert session.calls==['open','claim','confirm']


@pytest.mark.parametrize('age,readonly,accepted',[(2.1,True,True),(3.1,True,False),(2.1,False,False)])
def test_accumulated_readonly_limit_does_not_extend_action_limit(tmp_path,age,readonly,accepted):
    from ninja_daily.arena_rank import _modal
    session,flow,journal=make(tmp_path);accumulated(session);session.scene='modal';flow.capture()
    def slow(s,node,image):
        if node=='arena_rank_modal_row_amount_2':s.clock=age
    session.recognition_hook=slow
    if accepted:assert _modal(flow,readonly=readonly)['amount']==4380
    else:
        with pytest.raises(RuntimeError,match='过期'):_modal(flow,readonly=readonly)
    assert not session.calls


@pytest.mark.parametrize('status',['claim_acknowledged','reward_saved','completed'])
def test_accumulated_crash_recovers_without_replaying_claim_or_confirm(tmp_path,monkeypatch,status):
    from ninja_daily import arena_rank
    from ninja_daily.visual_flow import GuardedVisualFlow
    session,flow,journal=make(tmp_path);accumulated(session)
    original=arena_rank._write
    def crash(f,pending,next_status):
        if next_status==status:raise OSError('simulated marker failure')
        return original(f,pending,next_status)
    monkeypatch.setattr(arena_rank,'_write',crash)
    with pytest.raises(OSError,match='simulated'):claim(flow)
    monkeypatch.setattr(arena_rank,'_write',original)
    journal.data['active_run']['run_id']='b'*32
    recovered=claim(GuardedVisualFlow(session,session.recognize,journal=journal,
        now=lambda:session.clock,pause=session.pause))
    assert recovered['success'] and recovered['amount']==4380
    assert len(recovered['modal']['rows'])==3
    assert session.calls==['open','claim','confirm'] and len(journal.data['receipts'])==1
