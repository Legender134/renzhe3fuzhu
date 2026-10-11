"""Synthetic frames/clocks exercise claim boundaries; no device reward evidence."""
from types import SimpleNamespace

import pytest

from ninja_daily import arena_daily
from ninja_daily.visual_flow import FlowStopped, MissingPreActionProof, StalePreAction
from test_arena_daily_objectives import GUARDS, make


def setup(tmp_path, *, misses=0, costs=()):
    session, flow, journal = make(tmp_path)
    session.deadline = 100.
    ready = session.ready
    reads = []

    def check(gesture=False):
        ready(gesture)
        if session.clock >= session.deadline:
            raise RuntimeError('session deadline')

    def recognize(current, node, image):
        reads.append((current.captures, node))
        if node == 'arena_daily_claim':
            attempt = current.captures - 3  # First two captures are read-only.
            if attempt < len(costs):
                current.clock += costs[attempt]
            if attempt < misses:
                return SimpleNamespace(hit=False, box=None)

    session.ready = check
    session.recognition_hook = recognize
    return session, flow, journal, reads


@pytest.mark.parametrize('misses,costs', [(1, ()), (2, ()), (0, (1.701, .1)), (0, (1.701, 1.701, .1))])
def test_only_precommit_failures_get_new_complete_frames_then_one_claim(tmp_path, misses, costs):
    session, flow, journal, reads = setup(tmp_path, misses=misses, costs=costs)
    result = arena_daily.claim(flow)
    attempts = max(misses + 1, len(costs))
    assert result['success'] and session.calls == ['claim', 'confirm']
    assert len(journal.data['receipts']) == 1 and session.deadline == 100.
    for index in range(3, 3 + attempts):
        names = [node for frame, node in reads if frame == index]
        assert all(names.count(guard) == 1 for guard in GUARDS)
        assert all('arena_daily_' + row + '_' + part in names
                   for row in arena_daily.ROWS for part in ('title', 'goal', 'value', 'active', 'terminal'))
        assert names.count('arena_daily_claim') == 1


@pytest.mark.parametrize('misses,costs,error', [(99, (), MissingPreActionProof), (0, (1.701,) * 3, StalePreAction)])
def test_three_bad_fresh_attempts_stop_without_marker_or_ack(tmp_path, misses, costs, error):
    session, flow, journal, _ = setup(tmp_path, misses=misses, costs=costs)
    with pytest.raises(error):
        arena_daily.claim(flow)
    assert session.captures == 5 and not session.calls and not journal.data['receipts']
    assert not (tmp_path / arena_daily.PENDING_FILE).exists() and session.deadline == 100.


@pytest.mark.parametrize('guard', GUARDS)
@pytest.mark.parametrize('hit', [True, None])
def test_retry_rechecks_each_danger_and_recognizer_failure(tmp_path, guard, hit):
    session, flow, journal, _ = setup(tmp_path, misses=1)
    original = session.recognition_hook

    def recognize(current, node, image):
        if current.captures == 4 and node == guard:
            return SimpleNamespace(hit=hit, box=None)
        return original(current, node, image)

    session.recognition_hook = recognize
    with pytest.raises(FlowStopped):
        arena_daily.claim(flow)
    assert session.captures == 4 and not session.calls and not journal.data['receipts']
    assert not (tmp_path / arena_daily.PENDING_FILE).exists()


@pytest.mark.parametrize('change', ['missing_row', 'changed_row', 'ambiguous_row', 'changed_run'])
def test_retry_cannot_waive_complete_rows_or_original_source(tmp_path, change):
    session, flow, journal, _ = setup(tmp_path, misses=1)

    def mutate(current):
        if current.captures != 4:
            return
        page = current.scenes['before']
        if change == 'missing_row': page.pop('arena_daily_boss_title')
        if change == 'changed_row': page['arena_daily_weapon_value'] = '3/8'
        if change == 'ambiguous_row': page['arena_daily_weapon_value'] = ['2/8', '2/8']
        if change == 'changed_run': journal.data['active_run']['run_id'] = 'b' * 32

    session.frame_hook = mutate
    with pytest.raises(FlowStopped):
        arena_daily.claim(flow)
    assert session.captures == 4 and not session.calls and not journal.data['receipts']
    assert not (tmp_path / arena_daily.PENDING_FILE).exists()


def test_cancel_between_attempts_prevents_recapture(tmp_path):
    session, flow, journal, _ = setup(tmp_path, misses=1)
    pause = flow.pause

    def cancel():
        pause()
        if session.captures == 3: session.cancelled = True

    flow.pause = cancel
    with pytest.raises(RuntimeError, match='cancelled'):
        arena_daily.claim(flow)
    assert session.captures == 3 and not session.calls and session.deadline == 100.


@pytest.mark.parametrize('limit,costs', [(1., (1.1,)), (100., (2.1, 2.1, 1.01))])
def test_original_and_six_second_deadlines_include_recognition(tmp_path, limit, costs):
    session, flow, journal, _ = setup(tmp_path, costs=costs)
    session.deadline = limit
    with pytest.raises((RuntimeError, FlowStopped)):
        arena_daily.claim(flow)
    assert session.captures <= 5 and not session.calls and not journal.data['receipts']
    assert session.deadline == limit and not (tmp_path / arena_daily.PENDING_FILE).exists()


@pytest.mark.parametrize('failure', ['write_os', 'typed_write', 'typed_after_write', 'post_write_stale', 'ack_false', 'typed_dispatch'])
def test_any_started_commit_or_dispatch_never_recaptures(tmp_path, monkeypatch, failure):
    session, flow, journal, _ = setup(tmp_path)
    original = arena_daily._write
    writes, dispatches = [], []

    def write(f, pending, status):
        writes.append(status)
        if failure == 'write_os': raise OSError('write failed')
        if failure == 'typed_write': raise MissingPreActionProof('writer typed failure')
        original(f, pending, status)
        if failure == 'typed_after_write': raise StalePreAction('writer typed failure after durable write')
        if failure == 'post_write_stale': session.clock += 1.701

    def click(*args):
        dispatches.append(args)
        if failure == 'typed_dispatch': raise StalePreAction('dispatch typed failure')
        return False

    monkeypatch.setattr(arena_daily, '_write', write)
    session.click = click
    with pytest.raises((RuntimeError, FlowStopped, OSError)):
        arena_daily.claim(flow)
    assert session.captures == 3 and writes == ['attempted']
    assert len(dispatches) == (1 if failure in ('ack_false', 'typed_dispatch') else 0)
    assert not journal.data['receipts'] and session.deadline == 100.


def test_untyped_recognizer_error_stops_without_retry(tmp_path):
    session, flow, journal, _ = setup(tmp_path)

    def fail(current, node, image):
        if current.captures == 3: raise RuntimeError('recognizer failure')

    session.recognition_hook = fail
    with pytest.raises(RuntimeError, match='recognizer'):
        arena_daily.claim(flow)
    assert session.captures == 3 and not session.calls and not journal.data['receipts']


def test_consumed_frame_never_retries_even_without_commit_callback(tmp_path):
    session, flow, journal, _ = setup(tmp_path)

    def consumed(*args, **kwargs):
        flow.capture()
        flow.frame_consumed = True
        raise StalePreAction('consumed frame')

    flow.act = consumed
    with pytest.raises(StalePreAction, match='consumed frame'):
        arena_daily.claim(flow)
    assert session.captures == 3 and not session.calls and not journal.data['receipts']
    assert session.deadline == 100.
