"""Recorded patrol arrival and leaf regressions; opt-in, no device gestures."""
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_gameplay_visuals import native as base_native, frame, in_native_context

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def native(base_native):
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / 'scripts'))
        from resource_graphs import resource_graphs
        nodes = resource_graphs(ROOT / '.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46')['预算资源']
    assert base_native.resource.override_pipeline(nodes)
    return base_native


@pytest.mark.parametrize('file', ['goal_patrol_second_entry_failed.png', 'goal_patrol_second_entry_current.png'])
def test_real_home_entry_exact_label_has_fresh_authorized_box(native, file):
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.resource_actions import ResourceFlow
    image = frame(file); calls = []
    class Session:
        captured = None
        def ready(self, gesture=False):
            if gesture: assert time.monotonic() - self.captured < 1.7
        def capture(self): self.captured = time.monotonic(); return image
        def click(self, x, y):
            assert 107 <= x <= 170 and 293 <= y <= 322
            calls.append((x, y)); return True
    session = Session()
    def check(recognize):
        context = GuardedContext(SimpleNamespace(run_recognition=recognize), session)
        flow = ResourceFlow(session, None, context.run_recognition, pause=lambda: None)
        flow._navigate('enter_spirit')
    in_native_context(native, image, check)
    assert len(calls) == 1


@pytest.mark.parametrize('roi', [[102, 290, 75, 40], [10, 360, 115, 200]])
def test_home_missing_label_or_home_anchor_never_enters(native, roi):
    image = frame('goal_patrol_second_entry_failed.png')
    x, y, w, h = roi; image[y:y+h, x:x+w] = 0
    assert not in_native_context(native, image, lambda reco: reco('预算_enter_spirit', image).hit)


@pytest.mark.parametrize('file', ['goal_capped_patrol_receipt_failed.png',
    'goal_patrol_second_state_failed.png', 'goal_patrol_second_state_current.png'])
def test_active_reads_the_whole_timer_in_all_actual_variants(native, file):
    image = frame(file)
    def check(reco):
        timer = reco('预算_patrol_remaining', image)
        assert timer.hit and timer.raw_detail['best']['text'] == '1小时59分'
        assert reco('预算_patrol_active', image).hit
        assert not reco('预算_patrol_start_2h', image).hit
    in_native_context(native, image, check)


@pytest.mark.parametrize('roi', [[90, 0, 265, 100], [877, 641, 150, 40],
    [877, 641, 75, 40], [877, 677, 135, 28], [1120, 650, 105, 42]])
def test_missing_component_or_hour_prefix_cannot_authorize_active(native, roi):
    image = frame('goal_patrol_second_state_failed.png')
    x, y, w, h = roi; image[y:y+h, x:x+w] = 0
    assert not in_native_context(native, image, lambda reco: reco('预算_patrol_active', image).hit)


@pytest.mark.parametrize('file', ['goal_patrol_second_entry_failed.png',
    '../daily-bounty-20260907/patrol_2h_restored.png', 'goal_quiz_glow_reward_stale.png'])
def test_home_route_and_unrelated_reward_do_not_count_as_active(native, file):
    image = frame(file)
    assert not in_native_context(native, image, lambda reco: reco('预算_patrol_active', image).hit)


def test_registered_callback_native_route_transition_requires_two_active_and_keeps_one_reserve(
        native, tmp_path, monkeypatch):
    from ninja_daily import resource_actions
    from ninja_daily.budget import BudgetLedger
    from ninja_daily.callbacks import register_callbacks
    from ninja_daily.journal import Journal
    route = frame('../daily-bounty-20260907/patrol_2h_restored.png')
    active = frame('goal_patrol_second_state_failed.png')
    active2 = frame('goal_patrol_second_state_current.png')
    home = frame('goal_patrol_second_entry_failed.png')
    class Session:
        def __init__(self):
            self.scene = 'start'; self.failure = ''; self.calls = []; self.captures = []
            self.after = iter([route, active, active2]); self.captured = 0
        def ready(self, gesture=False):
            if self.failure: raise RuntimeError(self.failure)
            if gesture: assert time.monotonic() - self.captured < 1.7
        def capture(self):
            self.ready(); self.captured = time.monotonic()
            image = route if self.scene == 'start' else home if self.scene == 'home' else next(self.after, active2)
            self.captures.append(image); return image
        def click(self, x, y):
            self.ready(True)
            if self.scene == 'start':
                assert 1048 <= x <= 1193 and 630 <= y <= 669
                self.calls.append('start'); self.scene = 'after'
            else:
                assert x < 115 and y < 120
                self.calls.append('back'); self.scene = 'home'
            return True
        def block_gestures(self, reason): self.failure = reason
    session = Session(); journal = Journal(tmp_path / 'journal')
    run = journal.start_run({'tasks': ['patrol']})
    ledger = BudgetLedger({'patrol_rations': 2}, reserve_callback=lambda *args:
        journal.reserve(run['run_id'], *args, {'patrol_rations': 2}))
    base = resource_actions.ResourceFlow
    class NoSleepFlow(base):
        def __init__(self, *args, **kwargs):
            kwargs['pause'] = lambda: None
            super().__init__(*args, **kwargs)
    monkeypatch.setattr(resource_actions, 'ResourceFlow', NoSleepFlow)
    retained = register_callbacks(native.resource, session, ROOT / 'vendor/mr3a', ledger, journal)
    callback = next(item for item in retained if type(item).__name__ == 'BudgetedResourceFlow')
    argv = SimpleNamespace(custom_action_param=json.dumps({'task': 'patrol'}))
    answer = in_native_context(native, route, lambda reco:
        callback.run(SimpleNamespace(run_recognition=reco), argv))
    assert answer.success, session.failure
    assert session.resource_result['state'] == 'completed' and session.scene == 'home'
    assert session.calls == ['start', 'back'] and len(session.captures) == 8
    assert ledger.snapshot()['reserved']['patrol_rations'] == 2
    assert not journal.data['receipts']
    check = next(e for e in session.resource_result['evidence'] if e.get('kind') == 'candidate_receipt')
    import cv2, numpy as np
    saved = cv2.imdecode(np.frombuffer((tmp_path / 'journal' / check['path']).read_bytes(), np.uint8), 1)
    assert np.array_equal(saved, active2)
