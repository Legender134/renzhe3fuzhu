"""Synthetic animation clocks verify waiting; device evidence is in native replay."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from ninja_daily import arena_daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_single_reward import single_weapon


def setup(tmp_path, opening_frames=2):
    session, flow, journal = single_weapon(tmp_path)
    opening = deepcopy(session.scenes['reward'])
    opening['arena_daily_page'] = True  # Same Arena anchors under the actual reward.
    opening.pop('arena_daily_reward_single_name')
    opening.pop('arena_daily_reward_single_quantity')
    capture = session.capture
    counts = {'reward': 0}

    def animated():
        image = capture()
        if session.scene == 'reward':
            counts['reward'] += 1
            if counts['reward'] <= opening_frames:
                return deepcopy(opening)
        return image

    session.capture = animated
    return session, flow, journal, opening, counts


def test_proved_opening_waits_then_two_complete_rewards_save_and_confirm_once(tmp_path):
    session, flow, journal, opening, counts = setup(tmp_path)
    saved_at = []
    record = journal.record_receipt

    def save(*args):
        saved_at.append(counts['reward'])
        return record(*args)

    journal.record_receipt = save
    result = arena_daily.claim(flow)
    assert result['success'] and result['items'] == [{'name': '竞技币', 'quantity': 375}]
    assert saved_at == [4] and session.calls == ['claim', 'confirm']
    assert len(journal.data['receipts']) == 1


def test_persistent_proved_opening_stops_at_original_eight_seconds(tmp_path):
    session, flow, journal, _, _ = setup(tmp_path, 99)
    session.scene = 'reward'
    with pytest.raises(FlowStopped): arena_daily._await_reward(flow)
    assert 8 <= session.clock < 8.5 and session.captures <= 24
    assert not session.calls and not journal.data['receipts']


@pytest.mark.parametrize('limit', [1., 8.])
def test_successful_complete_frame_cannot_bypass_original_or_local_deadline(tmp_path, limit):
    session, flow, journal, _, _ = setup(tmp_path, 1)
    session.scene = 'reward'
    session.deadline = limit if limit == 1 else 100.
    flow.pause = lambda: setattr(session, 'clock', limit - .2)

    def slow(current, node, image):
        if current.captures == 2 and node == 'arena_daily_reward_single_quantity':
            current.clock += .3  # Fresh frame, but beyond the original wait bound.

    session.recognition_hook = slow
    with pytest.raises((FlowStopped, RuntimeError)): arena_daily._await_reward(flow)
    assert session.captures == 2 and not session.calls and not journal.data['receipts']
    assert session.deadline == (limit if limit == 1 else 100.)


@pytest.mark.parametrize('problem', ['source', 'title', 'confirm', 'unknown', 'overlap', 'wrong_name', 'invalid_amount', 'ambiguous_amount'])
def test_unknown_overlap_or_semantic_conflict_does_not_become_animation_wait(tmp_path, problem):
    session, flow, journal, opening, _ = setup(tmp_path, 99)
    session.scene = 'reward'
    if problem == 'source':
        opening.pop('arena_daily_reward_source'); opening.pop('arena_daily_page')
    elif problem == 'title': opening['arena_daily_reward_title'] = '其他奖励'
    elif problem == 'confirm': opening['arena_daily_confirm'] = '购买'
    elif problem == 'unknown': opening.clear()
    elif problem == 'overlap':
        opening['arena_daily_reward_single_name'] = '竞技币'
        opening['arena_daily_reward_coins_name'] = '忍币'
    else:
        opening['arena_daily_reward_single_name'] = '竞技币'
        opening['arena_daily_reward_single_quantity'] = '375'
        if problem == 'wrong_name': opening['arena_daily_reward_single_name'] = '家族币'
        if problem == 'invalid_amount': opening['arena_daily_reward_single_quantity'] = '0'
        if problem == 'ambiguous_amount': opening['arena_daily_reward_single_quantity'] = ['375', '375']
    with pytest.raises(FlowStopped): arena_daily._await_reward(flow)
    assert session.captures == 1 and session.clock == 0
    assert not session.calls and not journal.data['receipts']


@pytest.mark.parametrize('guard', arena_daily.GUARDS)
@pytest.mark.parametrize('hit', [True, None])
def test_opening_does_not_waive_each_hazard_or_failed_guard(tmp_path, guard, hit):
    session, flow, journal, _, _ = setup(tmp_path)
    session.scene = 'reward'

    def danger(current, node, image):
        if node == guard: return SimpleNamespace(hit=hit, box=None)

    session.recognition_hook = danger
    with pytest.raises(FlowStopped): arena_daily._await_reward(flow)
    assert session.captures == 1 and not session.calls and not journal.data['receipts']


def test_stale_opening_frame_is_not_washed_by_fresh_complete_frame(tmp_path):
    session, flow, journal, _, _ = setup(tmp_path, 1)
    session.scene = 'reward'

    def slow(current, node, image):
        if current.captures == 1 and node == 'arena_daily_reward_hammer_name': current.clock += 1.701

    session.recognition_hook = slow
    with pytest.raises(RuntimeError, match='过期'): arena_daily._await_reward(flow)
    assert session.captures == 1 and not session.calls and not journal.data['receipts']


def test_cancellation_between_opening_frames_prevents_next_capture(tmp_path):
    session, flow, journal, _, _ = setup(tmp_path)
    session.scene = 'reward'
    flow.pause = lambda: setattr(session, 'cancelled', True)
    with pytest.raises(RuntimeError, match='cancelled'): arena_daily._await_reward(flow)
    assert session.captures == 1 and not session.calls and not journal.data['receipts']


@pytest.mark.parametrize('slow_frame,save_frame', [(1, 3), (2, 4)])
def test_cold_observation_is_discarded_and_two_new_complete_frames_precede_save(tmp_path, slow_frame, save_frame):
    session, flow, journal, _, counts = setup(tmp_path, 0)
    saved_at = []
    record = journal.record_receipt

    def slow(current, node, image):
        if counts['reward'] == slow_frame and node == 'arena_daily_reward_hammer_name': current.clock += 1.701

    session.recognition_hook = slow
    journal.record_receipt = lambda *args: (saved_at.append(counts['reward']) or record(*args))
    assert arena_daily.claim(flow)['success']
    assert saved_at == [save_frame] and session.calls == ['claim', 'confirm']


def test_recovery_cold_first_frame_saves_once_in_new_run_without_reclaim(tmp_path, monkeypatch):
    session, flow, journal, _, counts = setup(tmp_path, 0)
    original = arena_daily._finish

    def stop(*args): raise FlowStopped('synthetic stop after claim ACK')

    monkeypatch.setattr(arena_daily, '_finish', stop)
    with pytest.raises(FlowStopped): arena_daily.claim(flow)
    monkeypatch.setattr(arena_daily, '_finish', original)
    journal.data['active_run']['run_id'] = 'b' * 32

    def slow(current, node, image):
        if counts['reward'] == 1 and node == 'arena_daily_reward_hammer_name': current.clock += 1.701

    session.recognition_hook = slow
    result = arena_daily.claim(flow)
    assert result['recovering'] and result['before']['run_id'] == 'a' * 32
    assert result['receipt']['run_id'] == 'b' * 32
    assert session.calls == ['claim', 'confirm'] and len(journal.data['receipts']) == 1


def test_changed_complete_items_after_stale_frame_never_save(tmp_path):
    session, flow, journal, _, counts = setup(tmp_path, 0)

    def change(current, node, image):
        if counts['reward'] == 2 and node == 'arena_daily_reward_hammer_name':
            current.clock += 1.701
            current.scenes['reward']['arena_daily_reward_single_quantity'] = '376'

    session.recognition_hook = change
    with pytest.raises(FlowStopped, match='数量改变'): arena_daily.claim(flow)
    assert session.calls == ['claim'] and not journal.data['receipts']


def test_closing_empty_identity_is_synthetic_known_shell_wait_without_second_confirm(tmp_path):
    session, flow, journal, opening, _ = setup(tmp_path, 0)
    capture = session.capture
    closing = 0

    def fade():
        nonlocal closing
        image = capture()
        if session.scene == 'after' and closing < 2:
            closing += 1
            return deepcopy(opening)  # Explicit synthetic closing sequence, not device pixels.
        return image

    session.capture = fade
    assert arena_daily.claim(flow)['success']
    assert closing == 2 and session.calls == ['claim', 'confirm']
    assert len(journal.data['receipts']) == 1


@pytest.mark.parametrize('stage', ['reward_observed', 'receipt'])
def test_typed_stale_after_saving_begins_cannot_restart_observation(tmp_path, monkeypatch, stage):
    session, flow, journal, _, _ = setup(tmp_path, 0)
    write = arena_daily._write
    record = journal.record_receipt
    attempts = []

    def saving(f, pending, status):
        if stage == status:
            attempts.append(status)
            raise arena_daily._StaleRewardObservation('synthetic writer failure')
        return write(f, pending, status)

    def save(*args):
        attempts.append('receipt')
        record(*args)
        raise arena_daily._StaleRewardObservation('synthetic failure after durable receipt')

    monkeypatch.setattr(arena_daily, '_write', saving)
    if stage == 'receipt': journal.record_receipt = save
    with pytest.raises(arena_daily._StaleRewardObservation): arena_daily.claim(flow)
    assert session.captures == 5 and session.calls == ['claim'] and attempts == [stage]
    assert len(journal.data['receipts']) == (1 if stage == 'receipt' else 0)


def test_after_complete_rows_use_existing_three_second_observation_bound(tmp_path):
    session, flow, journal, _, _ = setup(tmp_path, 0)
    session.scene = 'after'

    def slow(current, node, image):
        if node in arena_daily.GUARDS: current.clock += .9

    session.recognition_hook = slow
    arena_daily._await_after(flow, [{'name': '竞技币', 'quantity': 375}])
    assert session.captures == 1 and session.clock == 1.8 and not session.calls


@pytest.mark.parametrize('limit', [1., 8.])
def test_after_successful_rows_cannot_pass_wait_or_session_deadline(tmp_path, limit):
    session, flow, journal, _, _ = setup(tmp_path, 99)
    session.scene = 'reward'
    session.deadline = limit if limit == 1 else 100.

    def next_frame():
        session.scene = 'after'; session.clock = limit - .2

    def slow(current, node, image):
        if current.captures == 2 and node == 'arena_daily_boss_value': current.clock += .3

    flow.pause = next_frame
    session.recognition_hook = slow
    with pytest.raises((FlowStopped, RuntimeError)):
        arena_daily._await_after(flow, [{'name': '竞技币', 'quantity': 375}])
    assert session.captures == 2 and not session.calls


@pytest.mark.parametrize('problem', ['source', 'overlap', 'changed_items'])
def test_closing_conflict_stops_without_retrying_confirm(tmp_path, problem):
    session, flow, journal, opening, _ = setup(tmp_path, 99)
    session.scene = 'reward'
    if problem == 'source': opening.pop('arena_daily_reward_source')
    else:
        opening['arena_daily_reward_single_name'] = '竞技币'
        opening['arena_daily_reward_single_quantity'] = '376'
        if problem == 'overlap': opening['arena_daily_reward_coins_name'] = '忍币'
    with pytest.raises(FlowStopped):
        arena_daily._await_after(flow, [{'name': '竞技币', 'quantity': 375}])
    assert session.captures == 1 and session.clock == 0 and not session.calls
