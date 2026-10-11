"""Saved reward confirmation can outlive forward progress in other rows."""
import json
from copy import deepcopy
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_objectives import make

def interrupted_after_confirm(tmp_path,monkeypatch):
    s,f,j=make(tmp_path)
    original=arena_daily._verify_after
    def interrupt(*args,**kwargs):raise RuntimeError('after-confirm interruption')
    monkeypatch.setattr(arena_daily,'_verify_after',interrupt)
    with pytest.raises(RuntimeError,match='after-confirm'):arena_daily.claim(f)
    assert s.calls==['claim','confirm'] and len(j.data['receipts'])==1
    monkeypatch.setattr(arena_daily,'_verify_after',original)
    return s,f,j

@pytest.mark.parametrize('progress',['5/8','8/8'])
def test_recovery_preserves_receipt_and_never_claims_newly_earned_rows(tmp_path,monkeypatch,progress):
    s,f,j=interrupted_after_confirm(tmp_path,monkeypatch)
    original=deepcopy(j.data['receipts'])
    s.scenes['after']['arena_daily_weapon_value']=progress
    result=arena_daily.claim(f)
    assert result['success'] and result['claimed_ids']==['coins','boss']
    assert result['after']['objectives'][1]['current']==int(progress.split('/')[0])
    assert s.calls==['claim','confirm'] and j.data['receipts']==original
    assert json.loads((tmp_path/arena_daily.PENDING_FILE).read_text())['status']=='completed'

@pytest.mark.parametrize('fault',['backward','target','terminal','identity','receipt_missing','not_confirmed'])
def test_changed_identity_or_missing_confirmation_never_uses_forward_progress_recovery(tmp_path,monkeypatch,fault):
    s,f,j=interrupted_after_confirm(tmp_path,monkeypatch)
    row=s.scenes['after'];row['arena_daily_weapon_value']='5/8'
    if fault=='backward':row['arena_daily_weapon_value']='0/8'
    if fault=='target':row.update(arena_daily_weapon_value='5/16',arena_daily_weapon_goal='释放16次武器技能')
    if fault=='terminal':
        row.update(arena_daily_weapon_value='8/8',arena_daily_weapon_terminal=True);row.pop('arena_daily_weapon_active')
    if fault=='identity':row['arena_daily_weapon_title']='金币收集'
    if fault=='receipt_missing':j.data['receipts']=[]
    if fault=='not_confirmed':
        path=tmp_path/arena_daily.PENDING_FILE;pending=json.loads(path.read_text())
        pending['status']='reward_saved';path.write_text(json.dumps(pending))
    with pytest.raises(FlowStopped):arena_daily.claim(f)
    assert s.calls==['claim','confirm']

def test_immediate_claim_does_not_accept_other_row_changes(tmp_path):
    s,f,j=make(tmp_path);s.scenes['after']['arena_daily_weapon_value']='8/8'
    with pytest.raises(FlowStopped):arena_daily.claim(f)
    assert s.calls==['claim','confirm']
