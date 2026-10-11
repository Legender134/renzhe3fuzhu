"""Timing contracts use synthetic clocks; they never authorize a device click."""
import pytest

from ninja_daily import arena_daily
from ninja_daily.visual_flow import FlowStopped, StalePreAction
from test_arena_daily_objectives import make


def delayed_guards(session, seconds):
    calls = []

    def recognize(current, node, image):
        if node in arena_daily.GUARDS:
            current.clock += seconds
            calls.append((current.captures, node))
        return None

    session.recognition_hook = recognize
    return calls


def test_readonly_complete_rows_can_take_between_gesture_and_observation_limits(tmp_path):
    session, flow, journal = make(tmp_path)
    calls = delayed_guards(session, .9)  # Each complete read costs 1.8 seconds.
    result = arena_daily.read(flow)
    assert result['success'] and len(result['diagnostics']) == 2
    assert [row['id'] for row in result['objectives']] == ['coins', 'weapon', 'boss']
    assert len(calls) == 4 and not session.calls and not journal.data['receipts']


def test_readonly_observation_still_rejects_over_three_seconds(tmp_path):
    session, flow, journal = make(tmp_path)
    delayed_guards(session, 1.501)
    with pytest.raises(RuntimeError, match='过期|超时'):
        arena_daily.read(flow)
    assert not session.calls and not journal.data['receipts']


def test_slow_readonly_success_cannot_loosen_fresh_claim_limit(tmp_path):
    session, flow, journal = make(tmp_path)
    delayed_guards(session, .9)
    with pytest.raises((StalePreAction, FlowStopped)):
        arena_daily.claim(flow)
    assert not session.calls and not journal.data['receipts']
    assert not (tmp_path / arena_daily.PENDING_FILE).exists()


def test_safe_guards_are_reused_only_in_the_identical_captured_frame(tmp_path):
    session, flow, journal = make(tmp_path)
    calls = delayed_guards(session, 0)
    flow.capture()
    arena_daily._safe(flow)
    arena_daily._safe(flow)
    assert len(calls) == 2
    flow.capture()
    arena_daily._safe(flow)
    assert len(calls) == 4
    assert not session.calls


def test_same_frame_safe_cache_does_not_skip_session_cancellation(tmp_path):
    session, flow, journal = make(tmp_path)
    flow.capture()
    arena_daily._safe(flow)
    session.cancelled = True
    with pytest.raises(RuntimeError, match='cancelled'):
        arena_daily._safe(flow)


def test_failed_guard_cannot_leave_a_cached_safe_proof(tmp_path):
    from types import SimpleNamespace
    from ninja_daily.visual_flow import FlowStopped
    session, flow, journal = make(tmp_path)
    calls = delayed_guards(session, 0)
    original = session.recognition_hook

    def fail(current, node, image):
        original(current, node, image)
        if node == 'arena_daily_dialog_guard':
            return SimpleNamespace(hit=None, box=None)

    session.recognition_hook = fail
    flow.capture()
    for _ in range(2):
        with pytest.raises(FlowStopped):
            arena_daily._safe(flow)
    assert len(calls) == 4
