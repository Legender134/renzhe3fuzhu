"""Observed single coin reward and persisted interrupted-claim recovery."""
import json
import pytest

from ninja_daily import arena_daily
from test_arena_daily_single_reward import single_weapon


@pytest.mark.parametrize('interruption', ['acknowledged', 'reward_saved'])
def test_single_coin_reward_recovers_without_another_claim(tmp_path, monkeypatch, interruption):
    # Synthetic row progression tests orchestration, not a device reward receipt.
    session, flow, journal = single_weapon(tmp_path, '8500')
    session.scenes['reward']['arena_daily_reward_single_name'] = '忍币'
    original = arena_daily._write
    interrupted = False

    def write(flow, pending, status):
        nonlocal interrupted
        original(flow, pending, status)
        if status == interruption and not interrupted:
            interrupted = True
            raise RuntimeError('simulated interruption')

    monkeypatch.setattr(arena_daily, '_write', write)
    with pytest.raises(RuntimeError, match='simulated interruption'):
        arena_daily.claim(flow)
    assert session.calls == ['claim']
    result = arena_daily.claim(flow)
    assert result['success'] and result['items'] == [{'name': '忍币', 'quantity': 8500}]
    assert session.calls == ['claim', 'confirm']
    assert len(journal.data['receipts']) == 1
    saved = json.loads((tmp_path / arena_daily.PENDING_FILE).read_text('utf8'))
    assert saved['status'] == 'completed'
    assert arena_daily._load(flow)['items'] == result['items']


@pytest.mark.parametrize('missing', [None, 'triple_hammer_name', 'triple_star_name', 'triple_coins_quantity'])
def test_triple_center_coin_cannot_be_saved_as_single(tmp_path, missing):
    from ninja_daily.visual_flow import FlowStopped
    from test_arena_daily_triple_reward import setup, ITEMS
    session, flow, journal = setup(tmp_path)
    session.scenes['reward']['arena_daily_reward_single_name'] = '忍币'
    session.scenes['reward']['arena_daily_reward_single_quantity'] = '8500'
    if missing:
        session.scenes['reward'].pop('arena_daily_reward_' + missing)
        with pytest.raises(FlowStopped):
            arena_daily.claim(flow)
        assert session.calls == ['claim'] and not journal.data['receipts']
    else:
        assert arena_daily.claim(flow)['items'] == ITEMS
