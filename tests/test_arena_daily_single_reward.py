"""Single-item layout support; fake challenge input is not a ranking receipt."""
from copy import deepcopy
import pytest

from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_objectives import make, claim


def single_weapon(tmp_path, amount='375'):
    session, flow, journal = make(tmp_path)
    # Explicit synthetic challenge completion. The real supplied 1515 image
    # came from ranking, so it supplies layout evidence only.
    session.scenes['before'] = deepcopy(session.scenes['after'])
    session.scenes['before']['arena_daily_weapon_value'] = '8/8'
    session.scenes['before']['arena_daily_claim'] = '一键领取'
    session.scenes['after']['arena_daily_weapon_value'] = '8/8'
    session.scenes['after'].pop('arena_daily_weapon_active')
    session.scenes['after']['arena_daily_weapon_terminal'] = True
    for node in ('reward_coins_name', 'reward_coins_quantity', 'reward_hammer_name', 'reward_hammer_quantity'):
        session.scenes['reward'].pop('arena_daily_' + node)
    session.scenes['reward']['arena_daily_reward_single_name'] = '竞技币'
    session.scenes['reward']['arena_daily_reward_single_quantity'] = amount
    return session, flow, journal


@pytest.mark.parametrize('amount', ['375', '1515', '2000'])
def test_single_competitive_quantity_is_dynamic_and_requires_actual_challenge_chain(tmp_path, amount):
    session, flow, journal = single_weapon(tmp_path, amount)
    result = claim(flow)
    assert result['items'] == [{'name': '竞技币', 'quantity': int(amount)}]
    assert result['before']['claimable_ids'] == result['claimed_ids'] == ['weapon']
    assert result['after']['all_terminal'] and session.calls == ['claim', 'confirm']
    assert len(journal.data['receipts']) == 1


@pytest.mark.parametrize('node', ['reward_single_name', 'reward_single_quantity', 'reward_source', 'confirm'])
def test_single_missing_name_quantity_source_or_confirm_never_creates_receipt(tmp_path, node):
    session, flow, journal = single_weapon(tmp_path)
    session.scenes['reward'].pop('arena_daily_' + node)
    with pytest.raises(FlowStopped):
        claim(flow)
    assert session.calls == ['claim'] and not journal.data['receipts']


def test_mixed_complete_single_and_double_layouts_are_ambiguous(tmp_path):
    session, flow, journal = make(tmp_path)
    session.scenes['reward']['arena_daily_reward_single_name'] = '竞技币'
    session.scenes['reward']['arena_daily_reward_single_quantity'] = '1515'
    with pytest.raises(FlowStopped):
        claim(flow)
    assert session.calls == ['claim'] and not journal.data['receipts']


def test_unrelated_single_reward_without_challenge_pending_is_not_counted(tmp_path):
    session, flow, journal = single_weapon(tmp_path)
    session.scene = 'reward'
    with pytest.raises(FlowStopped):
        claim(flow)
    assert not session.calls and not journal.data['receipts']


def test_single_hammer_claim_and_saved_receipt_recovery(tmp_path,monkeypatch):
    from ninja_daily import arena_daily
    import json
    s,f,j=single_weapon(tmp_path,'21')
    s.scenes['reward']['arena_daily_reward_single_name']='铁锤'
    original=arena_daily._write
    def interrupted(flow,pending,status):
        if status=='confirm_attempted':raise RuntimeError('interrupted before confirm')
        return original(flow,pending,status)
    monkeypatch.setattr(arena_daily,'_write',interrupted)
    with pytest.raises(RuntimeError,match='interrupted'):claim(f)
    assert s.calls==['claim'] and len(j.data['receipts'])==1
    saved=json.loads((tmp_path/arena_daily.PENDING_FILE).read_text('utf8'))
    assert saved['items']==[{'name':'铁锤','quantity':21}]
    monkeypatch.setattr(arena_daily,'_write',original)
    result=claim(f)
    assert result['success'] and s.calls==['claim','confirm']
    assert len(j.data['receipts'])==1


def test_unknown_single_item_stops_without_saving_or_confirmation(tmp_path):
    s,f,j=single_weapon(tmp_path,'21')
    s.scenes['reward']['arena_daily_reward_single_name']='勾玉'
    with pytest.raises(FlowStopped):claim(f)
    assert s.calls==['claim'] and not j.data['receipts']
