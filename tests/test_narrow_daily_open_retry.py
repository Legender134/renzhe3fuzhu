"""Only a proved zero-ACK narrow daily entry miss may recapture and retry."""
from types import SimpleNamespace as NS
import pytest
from ninja_daily.daily_objectives import read_narrow_rewards
from ninja_daily.duel_modes import GameplayFlow
from ninja_daily.visual_flow import FlowStopped, MissingProof, MissingPreActionProof, StalePreAction
from test_narrow_daily_close_identity import Session, PREFIX

GUARDS = ('玩法_pve_navigation_guard', PREFIX+'detail', PREFIX+'title')


class EntrySession(Session):
    def __init__(self, effects):
        super().__init__()
        self.effects = effects; self.attempts = 0; self.pauses = 0
        self.stop_on_pause = False; self.open_ack_failure = False
        self.initial_missing = False

    def capture(self):
        frame = super().capture()
        frame.attempt = 0; frame.effect = {}
        if frame.seq == 0 and self.initial_missing:
            frame.leaves.discard('lobby')
        if frame.scene == 'lobby' and frame.seq > 0 and not self.calls:
            self.attempts += 1; frame.attempt = self.attempts
            frame.effect = self.effects[self.attempts-1] if self.attempts <= len(self.effects) else {}
            frame.leaves -= set(frame.effect.get('missing', ()))
        return frame

    def recognize(self, name, frame):
        effect = frame.effect
        if name == effect.get('guard'):
            self.recognitions.append((frame.seq, name))
            return effect['result']
        if name == PREFIX+'open' and frame.attempt:
            self.clock += effect.get('age', 0.)
            if effect.get('stop'): self.blocked = True
            if 'raw_target' in effect:
                self.recognitions.append((frame.seq, name))
                return effect['raw_target']
        if name in ('玩法_friend_overlay', '玩法_unknown_dialog',
                    '玩法_pause_dialog', '玩法_navigation_revive'):
            self.recognitions.append((frame.seq, name))
            return NS(hit=False, box=None)
        return super().recognize(name, frame)

    def pause(self):
        self.pauses += 1
        super().pause()
        if self.stop_on_pause and not self.calls: self.blocked = True

    def click(self, x, y):
        if self.open_ack_failure and self.scene == 'lobby':
            self.ready(True)
            self.calls.append((self.scene, x, y, self.frames[-1].seq))
            return False
        return super().click(x, y)


def setup(effects):
    s = EntrySession(effects); j = NS(diagnostics=[], receipts=[])
    def diagnostic(frame):
        j.diagnostics.append(frame); s.phase = 'close'
        return dict(path='diagnostic.png', sha256='a'*64)
    j.record_diagnostic = diagnostic
    f = GameplayFlow(s, s.recognize, journal=j, pause=s.pause, now=lambda:s.clock)
    return s, f, j


def no_open(s, f, j):
    assert s.calls == [] and j.receipts == [] and j.diagnostics == []
    assert f.starts == f.completed == 0
    assert not any(e.get('inspection_complete') for e in f.evidence)


@pytest.mark.parametrize('misses', [1, 2])
@pytest.mark.parametrize('missing', ['lobby', 'entry_label'])
def test_transient_entry_miss_recaptures_full_original_proofs_before_one_ack(misses, missing):
    s, f, j = setup([{'missing': (missing,)} for _ in range(misses)] + [{}])
    result = read_narrow_rewards(f)
    assert s.attempts == misses + 1
    assert len(s.calls) == 2 and result['inspection_complete']
    opened = s.frames[s.calls[0][3]]
    assert opened.attempt == misses + 1
    names = {name for seq, name in s.recognitions if seq == opened.seq}
    assert {*GUARDS, PREFIX+'open', PREFIX+'lobby', PREFIX+'entry_label'} <= names
    assert all(frame.seq < opened.seq for frame in s.frames if 0 < frame.attempt <= misses)
    assert j.receipts == [] and f.starts == f.completed == 0
    assert len(j.diagnostics) == 1 and j.diagnostics[0].seq > opened.seq
    assert result['claimable_count'] == result['claimed_count'] == result['unlocked_count'] == 'unknown'


@pytest.mark.parametrize('missing', [('lobby',), ('entry_label',), ('lobby', 'entry_label')])
def test_three_missing_entries_stop_without_a_fourth_capture_or_ack(missing):
    s, f, j = setup([{'missing': missing}] * 3 + [{}])
    with pytest.raises(MissingPreActionProof): read_narrow_rewards(f)
    assert s.attempts == 3 and s.pauses == 2
    no_open(s, f, j)


@pytest.mark.parametrize('guard', GUARDS)
@pytest.mark.parametrize('result', [None, NS(hit=None), NS(hit=1),
    NS(hit=True, box=None), NS(hit=True, box=(-1, 0, 20, 20))])
def test_retry_rechecks_every_raw_guard_before_target_and_stops_on_hit_or_unknown(guard, result):
    s, f, j = setup([{'missing': ('lobby',)}, {'guard': guard, 'result': result}, {}])
    with pytest.raises(FlowStopped): read_narrow_rewards(f)
    assert s.attempts == 2
    second = next(frame for frame in s.frames if frame.attempt == 2)
    assert (second.seq, PREFIX+'open') not in s.recognitions
    no_open(s, f, j)


@pytest.mark.parametrize('raw', [None, NS(hit=None), NS(hit=1)])
def test_unknown_target_result_after_miss_is_not_a_retryable_proof_miss(raw):
    s, f, j = setup([{'missing': ('lobby',)}, {'raw_target': raw}, {}])
    with pytest.raises(FlowStopped): read_narrow_rewards(f)
    assert s.attempts == 2
    no_open(s, f, j)


def test_complete_but_stale_retry_frame_never_gets_an_ack_or_another_attempt():
    s, f, j = setup([{'missing': ('lobby',)}, {'age': 1.701}, {}])
    with pytest.raises(StalePreAction): read_narrow_rewards(f)
    assert s.attempts == 2
    no_open(s, f, j)


@pytest.mark.parametrize('failure', ['deadline_before_pause', 'deadline_after_pause', 'stop_before_pause', 'stop_in_pause'])
def test_session_stop_or_deadline_wins_before_any_retry_capture(failure):
    effect = {'missing': ('lobby',)}
    s, f, j = setup([effect, {}])
    if failure == 'deadline_before_pause': s.deadline = .1; effect['age'] = .1
    elif failure == 'deadline_after_pause': s.deadline = .3
    elif failure == 'stop_before_pause': effect['stop'] = True
    else: s.stop_on_pause = True
    with pytest.raises(RuntimeError, match='deadline or blocked'): read_narrow_rewards(f)
    assert s.attempts == 1
    assert s.pauses == (0 if failure.endswith('before_pause') else 1)
    no_open(s, f, j)


@pytest.mark.parametrize('age, pauses', [(6., 0), (5.6, 1)])
def test_retry_admission_window_does_not_start_a_new_attempt_at_or_after_six_seconds(age, pauses):
    s, f, j = setup([{'missing': ('lobby',), 'age': age}, {}])
    with pytest.raises(MissingPreActionProof): read_narrow_rewards(f)
    assert s.attempts == 1 and s.pauses == pauses
    no_open(s, f, j)


def test_uncertain_open_ack_is_never_retried():
    s, f, j = setup([{}, {}]); s.open_ack_failure = True
    with pytest.raises(RuntimeError, match='动作结果不确定'): read_narrow_rewards(f)
    assert s.attempts == 1 and len(s.calls) == 1 and s.blocked
    assert not j.diagnostics and not j.receipts and f.starts == f.completed == 0


def test_initial_lobby_proof_is_still_required_without_entry_retry():
    s, f, j = setup([{}]); s.initial_missing = True
    with pytest.raises(MissingProof): read_narrow_rewards(f)
    assert s.attempts == 0
    no_open(s, f, j)


def test_full_panel_read_failure_is_not_retried_by_entry_recovery():
    s, f, j = setup([{}]); s.read_missing = 'rule_1'; s.read_missing_at = 2
    with pytest.raises(FlowStopped): read_narrow_rewards(f)
    assert s.attempts == 1 and len(s.calls) == 1
    assert not j.diagnostics and not j.receipts


def test_fresh_close_failure_is_not_retried_by_entry_recovery():
    s, f, j = setup([{}]); s.fresh_missing = {'title'}
    with pytest.raises(MissingPreActionProof): read_narrow_rewards(f)
    assert s.attempts == 1 and len(s.calls) == 1 and len(j.diagnostics) == 1
    assert len([frame for frame in s.frames if frame.phase == 'close']) == 1
    assert not j.receipts and not any(e.get('inspection_complete') for e in f.evidence)
