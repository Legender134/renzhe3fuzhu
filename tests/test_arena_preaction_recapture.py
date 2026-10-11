"""Only proved pre-reservation misses/staleness permit a new arena action frame."""
from types import SimpleNamespace

import pytest
from test_duel_modes import make
from ninja_daily.visual_flow import FlowStopped, MissingPreActionProof, StalePreAction

GUARDS = ('玩法_pve_navigation_friend_overlay', '玩法_arena_menu_dialog_guard')


def setup(target='extra_clear', misses=1, costs=()):
    s, f, _, j, ledger = make(); s.deadline = 100.; s.scene = 'good'
    s.scenes['good'] = {target, 'ordinary_rice'}
    calls, reads, captures, events = [], [], [], []
    ready, recognize = s.ready, f.recognize
    def check(gesture=False):
        ready(gesture)
        if s.clock >= s.deadline: raise RuntimeError('deadline')
    s.ready = check
    def capture():
        s.frame_at = s.clock; captures.append(len(captures)); return 'good'
    s.capture = capture
    def reco(name, image):
        reads.append((len(captures), name))
        if name == '玩法_' + target:
            if len(captures) <= len(costs): s.clock += costs[len(captures)-1]
            if len(captures) <= misses: return SimpleNamespace(hit=False, box=None)
        return recognize(name, image)
    f.recognize = reco
    def click(*args): calls.append(args); events.append('dispatch'); return True
    s.click = s.swipe = click
    def reserve(): events.append('reserve'); ledger.reserve('arena', 'rice', 1)
    def act(**kwargs):
        options = {'reserve': reserve} if target == 'arena_start' else {}
        options.update(kwargs)
        return f._arena_menu_call(lambda: f._arena_action(target, ('ordinary_rice',) if target == 'extra_clear' else (), **options))
    return s, f, ledger, calls, reads, captures, events, act


@pytest.mark.parametrize('target', ['extra_clear', 'arena_start'])
@pytest.mark.parametrize('misses', [1, 2])
def test_new_complete_frames_can_succeed_once_without_spending_on_glint(target, misses):
    s, f, ledger, calls, reads, captures, events, act = setup(target, misses)
    assert act()
    assert len(captures) == misses + 1 and len(calls) == 1
    assert events == (['reserve', 'dispatch'] if target == 'arena_start' else ['dispatch'])
    for index in range(1, len(captures)+1):
        names = [name for frame, name in reads if frame == index]
        assert all(name in names for name in GUARDS)
        assert names.count('玩法_' + target) == 1
        if target == 'extra_clear': assert '玩法_ordinary_rice' in names
    assert s.deadline == 100. and not f.cache and not f.details


def test_persistent_glint_stops_after_three_fresh_frames_without_reserve():
    s, f, ledger, calls, reads, captures, events, act = setup('arena_start', 99)
    with pytest.raises(MissingPreActionProof): act()
    assert len(captures) == 3 and s.clock <= 6 and not calls and not events
    assert not ledger.snapshot()['actions'] and s.deadline == 100.


def test_pre_action_staleness_can_recover_but_does_not_reuse_old_proof():
    s, f, ledger, calls, reads, captures, events, act = setup('arena_start', 0, (1.701, .1))
    assert act() and len(captures) == 2 and len(calls) == 1
    assert events == ['reserve', 'dispatch'] and len(ledger.snapshot()['actions']) == 1


@pytest.mark.parametrize('guard', GUARDS)
@pytest.mark.parametrize('value', [True, None])
def test_new_guard_or_guard_failure_after_glint_never_dispatches(guard, value):
    s, f, ledger, calls, reads, captures, events, act = setup('arena_start')
    original = f.recognize
    def reco(name, image):
        if len(captures) >= 2 and name == guard: return SimpleNamespace(hit=value, box=None)
        return original(name, image)
    f.recognize = reco
    with pytest.raises(FlowStopped): act()
    assert len(captures) == (3 if guard==GUARDS[0] and value is True else 2)
    assert not events and not ledger.snapshot()['actions']


def test_cancellation_between_frames_wins_before_recapture():
    s, f, ledger, calls, reads, captures, events, act = setup('arena_start')
    def pause(): s.cancel = True
    f.pause = pause
    with pytest.raises(RuntimeError, match='停止'): act()
    assert len(captures) == 1 and not events and s.deadline == 100.


@pytest.mark.parametrize('limit', [.8, 100.])
def test_original_or_six_second_limit_includes_target_recognition(limit):
    s, f, ledger, calls, reads, captures, events, act = setup('arena_start', 0, (2.1, 2.1, 1.01))
    s.deadline = limit
    with pytest.raises((FlowStopped, RuntimeError)): act()
    assert len(captures) <= 3 and not events and not ledger.snapshot()['actions']
    assert s.deadline == limit


def test_changed_condition_returns_false_without_retry():
    s, f, ledger, calls, reads, captures, events, act = setup('arena_start', 0)
    assert act(condition=lambda: False) is False
    assert len(captures) == 1 and not events


@pytest.mark.parametrize('failure', ['runtime', 'budget', 'post_reserve_stale', 'typed_reserve', 'ack_false', 'typed_dispatch'])
def test_errors_at_or_after_commit_never_retry_or_refund(failure):
    s, f, ledger, calls, reads, captures, events, act = setup('arena_start', 0)
    def reserve():
        events.append('reserve')
        if failure == 'budget': raise ValueError('budget')
        if failure == 'typed_reserve': raise MissingPreActionProof('callback typed error')
        ledger.reserve('arena', 'rice', 1)
        if failure == 'runtime': raise RuntimeError('after durable reserve')
        if failure == 'post_reserve_stale': s.clock += 1.8
    def click(*args):
        calls.append(args)
        if failure == 'typed_dispatch': raise StalePreAction('dispatch typed error')
        return False
    s.click = click
    with pytest.raises((RuntimeError, ValueError, FlowStopped)): act(reserve=reserve)
    assert len(captures) == 1 and events == ['reserve']
    assert len(ledger.snapshot()['actions']) == (0 if failure in ('budget', 'typed_reserve') else 1)
    assert len(calls) == (1 if failure in ('ack_false', 'typed_dispatch') else 0)
    assert s.deadline == 100.


def test_unclassified_recognition_runtime_error_is_not_a_retry_signal():
    s, f, ledger, calls, reads, captures, events, act = setup('arena_start', 0)
    def reco(name, image): raise RuntimeError('recognizer failed')
    f.recognize = reco
    with pytest.raises(RuntimeError, match='recognizer'): act()
    assert len(captures) == 1 and not events


@pytest.mark.parametrize('limited', ['run', 'daily'])
def test_real_budget_exhaustion_after_new_complete_frame_never_dispatches_or_retries(tmp_path, limited):
    from ninja_daily.budget import BudgetLedger
    from ninja_daily.journal import Journal
    s, f, _, calls, reads, captures, events, act = setup('arena_start', 1)
    journal = Journal(tmp_path)
    limits = {'rice': 0 if limited == 'daily' else 1}
    active = journal.start_run({'tasks': ['arena'], 'daily_budgets': limits})
    ledger = BudgetLedger({'rice': 0 if limited == 'run' else 1},
        reserve_callback=lambda task, resource, amount: journal.reserve(active['run_id'], task, resource, amount, limits))
    attempted = []
    def reserve(): attempted.append(True); ledger.reserve('arena', 'rice', 1)
    with pytest.raises(ValueError, match='不足'): act(reserve=reserve)
    assert len(captures) == 2 and len(attempted) == 1 and not calls
    assert not ledger.snapshot()['actions'] and journal.daily_snapshot(active['day'])['reserved']['rice'] == 0
