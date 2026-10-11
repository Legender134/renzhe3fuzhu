"""Actual #96/#97 pixels, controlled cold latency; private receipt and fake ACK only."""
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from ninja_daily import arena_daily
from ninja_daily.callbacks import GuardedContext
from ninja_daily.journal import Journal
from ninja_daily.visual_flow import FlowStopped, GuardedVisualFlow
from test_arena_daily_native import base_native, graph, native
from test_gameplay_visuals import frame, in_native_context

ROOT = Path(__file__).resolve().parents[1]
PENDING = ROOT / '.local/goal-completion-20260908/arena-whole-r8-pending-before-recovery.json'


@pytest.mark.parametrize('mode', ['new', 'recover', 'source_mask', 'overlap'])
def test_native_actual_opening_cold_observation_and_private_save_confirm(native, graph, tmp_path, monkeypatch, mode):
    before = frame('goal_arena_r7_claim_diagnostic-3.png')
    opening = frame('goal_arena_r8_claim_diagnostic-3.png')
    complete = frame('goal_arena_r8_claim_current.png')
    if mode == 'source_mask':
        complete = complete.copy()
        x, y, w, h = graph['玩法_arena_daily_arena_shop']['recognition']['param']['roi']
        complete[y:y+h, x:x+w] = 0  # Explicit synthetic missing source.
    if mode == 'overlap':
        complete = complete.copy()
        old_double = frame('goal_arena_component_daily_reward.png')
        x, y, w, h = graph['玩法_arena_daily_reward_coins_name']['recognition']['param']['roi']
        complete[y:y+h, x:x+w] = old_double[y:y+h, x:x+w]  # Explicit synthetic two-layout conflict.

    class StopAfterFakeConfirm(Exception): pass

    def operation(reco):
        journal = Journal(tmp_path / 'journal')
        journal.start_run({'tasks': ['arena']})
        if mode != 'new':
            pending = json.loads(PENDING.read_bytes())
            # This fixture exercises same-cycle recovery. Cross-day markers
            # have separate tests and cannot confirm an old reward popup.
            pending['day'] = pending['before']['day'] = journal.current_day()
            (journal.root / arena_daily.PENDING_FILE).write_text(json.dumps(pending), 'utf-8')
        reads, ages, saved_at = [], [], []

        class Session:
            scene = 'before' if mode == 'new' else 'reward'
            captures = 0
            reward_frames = 0
            offset = 0.
            calls = []
            deadline = time.monotonic() + 30

            def now(self): return time.monotonic() + self.offset

            def ready(self, *args):
                if self.now() >= self.deadline: raise RuntimeError('native fixture deadline')

            def capture(self):
                self.captures += 1
                if self.scene == 'before': return before
                self.reward_frames += 1
                return opening if mode == 'new' and self.reward_frames == 1 else complete

            def click(self, x, y):
                pending = json.loads((journal.root / arena_daily.PENDING_FILE).read_text('utf-8'))
                if self.scene == 'before':
                    assert 1122 <= x < 1234 and 132 <= y < 162
                    assert pending['status'] == 'attempted' and not journal.data['receipts']
                    self.calls.append('claim'); self.scene = 'reward'
                else:
                    assert 601 <= x < 679 and 626 <= y < 669
                    assert pending['status'] == 'confirm_attempted' and len(journal.data['receipts']) == 1
                    self.calls.append('confirm')
                return True

            def block_gestures(self, reason): pytest.fail(reason)

        session = Session()
        original_deadline = session.deadline

        def measured(name, image):
            result = reco(name, image)
            reads.append((session.captures, name, result.hit))
            cold_frame = 2 if mode == 'new' else 1
            if (mode in ('new', 'recover') and session.reward_frames == cold_frame
                    and name == '玩法_arena_daily_reward_hammer_name'):
                session.offset += 1.701  # Controlled cold-start age, not Android timing.
            return result

        context = GuardedContext(SimpleNamespace(run_recognition=measured), session)
        flow = GuardedVisualFlow(session, context.run_recognition, journal=journal,
                                pause=lambda: None, now=session.now)
        original_fresh = flow.fresh_ready
        record = journal.record_receipt

        def fresh(*args, **kwargs):
            result = original_fresh(*args, **kwargs)
            ages.append((session.captures, flow.now() - flow.captured_at))
            return result

        def save(*args):
            saved_at.append(session.reward_frames)
            return record(*args)

        def stop(*args): raise StopAfterFakeConfirm()

        flow.fresh_ready = fresh
        journal.record_receipt = save
        monkeypatch.setattr(arena_daily, '_await_after', stop)
        if mode in ('source_mask', 'overlap'):
            with pytest.raises(FlowStopped): arena_daily.claim(flow)
            assert not session.calls and not journal.data['receipts'] and session.captures == 1
        else:
            with pytest.raises(StopAfterFakeConfirm): arena_daily.claim(flow)
            assert session.calls == (['claim', 'confirm'] if mode == 'new' else ['confirm'])
            assert saved_at == ([4] if mode == 'new' else [3])
            assert len(journal.data['receipts']) == 1
            pending = json.loads((journal.root / arena_daily.PENDING_FILE).read_text('utf-8'))
            assert pending['status'] == 'confirm_attempted'
            assert pending['items'] == [{'name': '竞技币', 'quantity': 375}]
            assert pending['receipt_run'] == journal.data['active_run']['run_id']
            for index in range(1, session.captures + 1):
                names = [name for capture, name, hit in reads if capture == index]
                assert all(names.count('玩法_' + guard) == 1 for guard in arena_daily.GUARDS)
            assert all(age <= 1.7 for capture, age in ages)
        assert session.deadline == original_deadline
        print('actual96-97-private-reward-chain', json.dumps(dict(mode=mode, reads=reads, ages=ages,
            fake_ack=session.calls, saved_at=saved_at, receipt_count=len(journal.data['receipts']),
            device_success=False, after_observed=False), ensure_ascii=False))

    in_native_context(native, before, operation)
