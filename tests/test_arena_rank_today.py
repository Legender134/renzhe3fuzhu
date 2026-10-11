"""The observed single-row today reward retains durable single-claim recovery."""
import json

import pytest

from ninja_daily import arena_rank
from ninja_daily.visual_flow import FlowStopped, GuardedVisualFlow
from test_arena_rank import make, claim


def today(session):
    scene=session.scenes['modal']
    scene.update(arena_rank_modal_rank='第36名排名奖励!',
                 arena_rank_modal_weekday='今天', arena_rank_modal_row_amount='×1325',
                 arena_rank_modal_total_amount='×1325')
    session.scenes['reward']['arena_rank_reward_amount']='×1325'


def test_today_claims_exact_amount_once(tmp_path):
    session,flow,journal=make(tmp_path);today(session)
    result=claim(flow)
    assert result['success'] and result['modal']=={'rank':36,'weekday':'今天','amount':1325}
    assert result['items']==[{'name':'竞技币','quantity':1325}]
    assert not claim(flow)['claimed']
    assert session.calls==['open','claim','confirm'] and len(journal.data['receipts'])==1


@pytest.mark.parametrize('status',['open_acknowledged','modal_observed','claim_acknowledged',
                                   'reward_saved','completed'])
def test_today_restart_resumes_without_repeating_acknowledged_input(tmp_path,monkeypatch,status):
    session,flow,journal=make(tmp_path);today(session)
    original=arena_rank._write
    def crash(f,pending,next_status):
        if next_status==status:raise OSError('simulated marker failure')
        return original(f,pending,next_status)
    monkeypatch.setattr(arena_rank,'_write',crash)
    with pytest.raises(OSError,match='simulated'):claim(flow)
    monkeypatch.setattr(arena_rank,'_write',original)
    journal.data['active_run']['run_id']='b'*32
    result=claim(GuardedVisualFlow(session,session.recognize,journal=journal,
        now=lambda:session.clock,pause=session.pause))
    assert result['success'] and result['amount']==1325
    assert session.calls==['open','claim','confirm'] and len(journal.data['receipts'])==1


@pytest.mark.parametrize('label',['昨天','明天','今天周五','今','天',''])
def test_unobserved_day_labels_never_claim(tmp_path,label):
    session,flow,journal=make(tmp_path);today(session)
    session.scenes['modal']['arena_rank_modal_weekday']=label
    with pytest.raises(FlowStopped):claim(flow)
    assert session.calls==['open'] and not journal.data['receipts']


def test_today_cannot_mix_with_accumulated_weekday_rows(tmp_path):
    session,flow,journal=make(tmp_path);today(session)
    session.scenes['modal'].update(arena_rank_modal_rank_1='第36名排名奖励!',
        arena_rank_modal_weekday_1='周五',arena_rank_modal_row_amount_1='×1325',
        arena_rank_modal_total_amount='×2650')
    with pytest.raises(FlowStopped,match='累计明细'):claim(flow)
    assert session.calls==['open'] and not journal.data['receipts']


def test_persisted_today_cannot_contain_unverified_rows(tmp_path):
    session,flow,journal=make(tmp_path);today(session);claim(flow)
    path=tmp_path/arena_rank.PENDING_FILE
    pending=json.loads(path.read_text('utf8'))
    pending['modal']['rows']=[{'rank':36,'weekday':'今天','amount':1000},
                            {'rank':36,'weekday':'周五','amount':325}]
    path.write_text(json.dumps(pending),'utf8')
    with pytest.raises(FlowStopped,match='待确认记录'):claim(flow)
    assert session.calls==['open','claim','confirm']
