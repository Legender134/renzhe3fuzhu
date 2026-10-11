"""Actual #95 pixels, synthetic first-frame age and fake claim ACK; no reward claim."""
import json
import time
from types import SimpleNamespace

import pytest

from ninja_daily import arena_daily
from ninja_daily.callbacks import GuardedContext
from ninja_daily.journal import Journal
from ninja_daily.visual_flow import FlowStopped, GuardedVisualFlow
from test_arena_daily_native import base_native, graph, native
from test_gameplay_visuals import frame, in_native_context


@pytest.mark.parametrize('masked', [None, 'claim', 'boss_goal'])
def test_native_actual_eight_of_eight_retries_only_before_marker(native, graph, tmp_path, monkeypatch, masked):
    image = frame('goal_arena_r7_claim_diagnostic-3.png')
    retry_image = image.copy()
    if masked:
        x, y, w, h = graph['玩法_arena_daily_' + masked]['recognition']['param']['roi']
        retry_image[y:y+h, x:x+w] = 0  # Explicit synthetic missing proof on retry frame.

    def operation(reco):
        # This test isolates pre-action recapture after Arena navigation,
        # which already loaded both OCR models. Keep model initialization
        # outside its real-time frame-age and injected-staleness measurements.
        reco('玩法_arena_daily_page', image)
        reco('玩法_arena_daily_dialog_guard', image)
        journal = Journal(tmp_path / 'journal')
        journal.start_run({'tasks': ['arena']})
        calls, reads, targets, ages = [], [], {}, []

        class Session:
            captures = 0
            offset = 0.
            deadline = time.monotonic() + 30

            def now(self): return time.monotonic() + self.offset

            def ready(self, *args):
                if self.now() >= self.deadline: raise RuntimeError('session deadline')

            def capture(self):
                self.captures += 1
                return image if self.captures <= 3 else retry_image

            def click(self, x, y):
                pending = json.loads((journal.root / arena_daily.PENDING_FILE).read_text('utf-8'))
                assert pending['status'] == 'attempted' and pending['source'] == 'arena_daily'
                assert pending['before']['claimable_ids'] == ['weapon']
                box = targets[self.captures]
                assert (x, y) == (box[0] + box[2] // 2, box[1] + box[3] // 2)
                ages.append(self.now() - flow.captured_at)
                assert ages[-1] <= 1.7
                calls.append((x, y))
                return True  # Fake acknowledgement only; actual game remains untouched.

            def block_gestures(self, reason): pytest.fail(reason)

        session = Session()
        original_deadline = session.deadline

        def measured(name, picture):
            result = reco(name, picture)
            reads.append((session.captures, name, result.hit))
            if name == '玩法_arena_daily_claim' and result.hit:
                targets[session.captures] = [int(v) for v in result.box]
                if session.captures == 3:
                    session.offset += 1.701  # Controlled latency; not an Android benchmark.
            return result

        context = GuardedContext(SimpleNamespace(run_recognition=measured), session)
        flow = GuardedVisualFlow(session, context.run_recognition, journal=journal,
                                pause=lambda: None, now=session.now)
        # Stop exactly after the claim ACK. No manufactured reward/after-state.
        monkeypatch.setattr(arena_daily, '_finish', lambda f, pending, evidence, recovering: evidence)
        if masked:
            with pytest.raises(FlowStopped): arena_daily.claim(flow)
            assert not calls and not (journal.root / arena_daily.PENDING_FILE).exists()
            assert session.captures == (5 if masked == 'claim' else 4)
        else:
            result = arena_daily.claim(flow)
            assert result['claim_attempted'] and result['claim_acknowledged'] and not result['success']
            assert result['before']['claimable_ids'] == ['weapon']
            assert [(r['current'], r['target'], r['state']) for r in result['before']['objectives']] == [
                (4000, 4000, 'terminal'), (8, 8, 'tier_claimable'), (6, 6, 'terminal')]
            assert len(calls) == 1 and session.captures == 4
            pending = json.loads((journal.root / arena_daily.PENDING_FILE).read_text('utf-8'))
            assert pending['status'] == 'acknowledged'
            for index in (3, 4):
                names = [name for capture, name, hit in reads if capture == index]
                assert all(names.count('玩法_' + guard) == 1 for guard in arena_daily.GUARDS)
                assert all('玩法_arena_daily_' + row + '_' + part in names
                           for row in arena_daily.ROWS for part in ('title', 'goal', 'value', 'active', 'terminal'))
        assert session.deadline == original_deadline and not journal.data['receipts']
        print('actual95-claim-recapture', json.dumps(dict(masked=masked, captures=session.captures,
            fake_ack=calls, ack_ages=ages, receipts=journal.data['receipts'], reads=reads), ensure_ascii=False))

    in_native_context(native, image, operation)
