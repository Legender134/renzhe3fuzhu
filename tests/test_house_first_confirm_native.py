"""Actual first-confirmation/timer frames; isolated native replay, no device."""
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
        graph = resource_graphs(ROOT / '.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46')['预算资源']
    assert base_native.resource.override_pipeline(graph)
    return base_native


@pytest.mark.parametrize('file', ['goal_house_training_state_failed.png', 'goal_house_training_state_current.png'])
def test_actual_first_confirmation_has_all_specific_parts_and_known_prompt_guard(native, file):
    image = frame(file)
    def check(reco):
        for name in ('house_page', 'training_first_title', 'training_first_prompt', 'training_first_confirm', 'house_start'):
            detail = reco('预算_' + name, image)
            assert detail.hit, (name, detail.raw_detail)
        assert reco('玩法_pve_navigation_guard', image).hit  # Its exact 提示 is expected.
        for name in ('pve_navigation_friend_overlay', 'pve_navigation_pause_dialog', 'pve_navigation_pve_revive', 'relay_selector'):
            assert not reco('玩法_' + name, image).hit
        assert not reco('预算_house_continue', image).hit
        assert not reco('预算_house_active', image).hit
    in_native_context(native, image, check)


@pytest.mark.parametrize('file', ['goal_house_training_first_current.png', '../task3-device/expansion-004-training-panel.png', 'sep26_r42_training_last.png'])
def test_preview_only_authorizes_open_not_resource_confirmation(native, file):
    image = frame(file)
    def check(reco):
        assert reco('预算_house_start_open', image).hit
        assert not reco('预算_house_start', image).hit
    in_native_context(native, image, check)


@pytest.mark.parametrize('file, timer', [('goal_house_training_reserved_confirmation_manual.png', '22小时59分'),
                                      ('goal_house_training_timer_actual.png', '22小时58分')])
def test_actual_manual_timer_is_running_state_but_not_an_apk_receipt(native, file, timer):
    image = frame(file)
    def check(reco):
        detail = reco('预算_training_clock', image)
        assert detail.hit, detail.raw_detail
        assert detail.raw_detail['best']['text'] == timer
        assert reco('预算_house_active', image).hit
        assert not reco('预算_house_start', image).hit
    in_native_context(native, image, check)


@pytest.mark.parametrize('file', ['goal_house_training_reserved_confirmation_manual.png', 'goal_house_training_timer_actual.png'])
@pytest.mark.parametrize('roi', [[266, 677, 117, 30], [1031, 3, 245, 133]])
def test_missing_timer_or_house_identity_cannot_complete_training(native, file, roi):
    image = frame(file)
    x, y, w, h = roi; image[y:y+h, x:x+w] = 0
    assert not in_native_context(native, image, lambda reco: reco('预算_house_active', image).hit)


@pytest.mark.parametrize('roi', [[1031, 3, 245, 133], [595, 263, 90, 40],
                               [420, 330, 440, 85], [700, 488, 220, 80]])
def test_each_missing_first_confirmation_component_prevents_spending(native, roi):
    image = frame('goal_house_training_state_failed.png')
    x, y, w, h = roi; image[y:y+h, x:x+w] = 0
    assert not in_native_context(native, image, lambda reco: reco('预算_house_start', image).hit)


@pytest.mark.parametrize('file', ['../task3-device/41-house-third-result.png',
    'goal_quiz_glow_reward_stale.png', 'shop_d_dialog.png', 'goal_house_training_first_current.png'])
def test_continue_other_purchase_reward_and_preview_are_not_first_confirm(native, file):
    image = frame(file)
    assert not in_native_context(native, image, lambda reco: reco('预算_house_start', image).hit)


@pytest.mark.parametrize('preview_file',['goal_house_training_first_current.png','sep26_r42_training_last.png'])
def test_registered_native_first_chain_opens_free_then_reserves_at_confirmation_only(native, tmp_path, monkeypatch,preview_file):
    from ninja_daily import resource_actions
    from ninja_daily.budget import BudgetLedger
    from ninja_daily.callbacks import register_callbacks
    from ninja_daily.journal import Journal
    preview = frame(preview_file)
    first = frame('goal_house_training_state_failed.png')
    active = frame('goal_house_training_reserved_confirmation_manual.png')
    active2 = frame('goal_house_training_timer_actual.png')
    home = frame('goal_patrol_second_entry_failed.png')
    journal = Journal(tmp_path / 'journal'); run = journal.start_run({'tasks': ['house_training']})
    ledger = BudgetLedger({'rice': 5}, reserve_callback=lambda *args:
        journal.reserve(run['run_id'], *args, {'rice': 5}))
    class Session:
        def __init__(self):
            self.image = preview; self.queue = []; self.failure = ''; self.calls = []; self.captures = []
            self.captured = 0; self.gesture_ages = []
        def ready(self, gesture=False):
            if self.failure: raise RuntimeError(self.failure)
            if gesture:
                age = time.monotonic() - self.captured
                self.gesture_ages.append(age)
                assert age < 1.7, age
        def capture(self):
            self.ready(); self.captured = time.monotonic()
            image = self.queue.pop(0) if self.queue else self.image
            self.captures.append(image); return image
        def click(self, x, y):
            self.ready(True)
            if y > 600:
                assert self.image is preview and 1065 <= x <= 1196
                assert ledger.snapshot()['reserved']['rice'] == 0
                self.calls.append('open'); self.image = first; self.queue = [preview, first]
            elif x > 700:
                assert self.image is first and 700 <= x <= 920 and 488 <= y <= 568
                assert ledger.snapshot()['reserved']['rice'] == 5
                self.calls.append('confirm'); self.image = active2; self.queue = [first, active, active2]
            else:
                assert self.image is active2 and x < 115 and y < 120
                self.calls.append('back'); self.image = home
            return True
        def block_gestures(self, reason): self.failure = reason
    session = Session(); base = resource_actions.ResourceFlow
    class NoSleepFlow(base):
        def __init__(self, *args, **kwargs):
            kwargs['pause'] = lambda: None
            super().__init__(*args, **kwargs)
    monkeypatch.setattr(resource_actions, 'ResourceFlow', NoSleepFlow)
    retained = register_callbacks(native.resource, session, ROOT / 'vendor/mr3a', ledger, journal)
    callback = next(value for value in retained if type(value).__name__ == 'BudgetedResourceFlow')
    answer = in_native_context(native, preview, lambda reco: callback.run(
        SimpleNamespace(run_recognition=reco), SimpleNamespace(custom_action_param=json.dumps({'task': 'house_training'}))))
    assert answer.success, session.failure
    assert session.resource_result['state'] == 'completed' and session.image is home
    assert session.calls == ['open', 'confirm', 'back'] and len(session.captures) == 12
    assert len(ledger.snapshot()['actions']) == 1 and not journal.data['receipts']
    print('first_chain_gesture_ages', session.gesture_ages)
    check = next(e for e in session.resource_result['evidence'] if e.get('kind') == 'candidate_receipt')
    import cv2, numpy as np
    saved = cv2.imdecode(np.frombuffer((tmp_path / 'journal' / check['path']).read_bytes(), np.uint8), 1)
    assert np.array_equal(saved, active2)
