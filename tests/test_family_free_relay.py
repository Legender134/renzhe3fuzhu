"""One explicit zero-price family relay; fake scenes never imply device success."""
import ast
from pathlib import Path
from types import SimpleNamespace

import pytest

from ninja_daily.combat import BattleFlow
from ninja_daily.pve_modes import PveFlow
from ninja_daily.visual_flow import FlowStopped
from test_pve_modes import Session, Journal


PARTS = ('relay_title', 'family_free_relay_remaining', 'family_free_relay_hair',
         'family_free_relay_face', 'family_free_relay_outline',
         'family_free_relay_level', 'family_free_relay_currency',
         'family_free_relay_zero_left', 'family_free_relay_zero_right', 'family_free_relay_price')
TEXTS = {'relay_title': '选择忍者接力',
         'family_free_relay_remaining': '本局还可接力1次',
         'family_free_relay_level': 'LV.120', 'family_free_relay_price': '0'}


class RelaySession(Session):
    def __init__(self):
        super().__init__()
        self.deadline = None
        self.relay_captures = 0
        self.on_relay_capture = None
        self.duplicate_price = False
        self.reject_relay = False
        self.relay_dispatches = 0
        self.resume = 'resumed'
        self.resume_at = None

    def ready(self, gesture=False):
        super().ready(gesture)
        if self.deadline is not None and self.clock >= self.deadline:
            raise RuntimeError('运行时间预算已到')

    def capture(self):
        if self.scene == 'relay':
            self.relay_captures += 1
            if self.on_relay_capture:
                self.on_relay_capture(self.relay_captures)
        return super().capture()

    def recognize(self, name, image):
        key = name.removeprefix('玩法_')
        if key == 'family_free_relay':
            valid = all(self.recognize('玩法_' + part, image).hit for part in PARTS)
            if not valid:
                return SimpleNamespace(hit=False, box=None)
        if key in TEXTS and self.texts.get((image, key)) != TEXTS[key]:
            return SimpleNamespace(hit=False, box=None)
        result = super().recognize(name, image)
        if key == 'family_free_relay_price' and result.hit and self.duplicate_price:
            result.filtered_results = [SimpleNamespace(text='0'), SimpleNamespace(text='0')]
        return result

    def click(self, x, y):
        target = next(n for n, i in self.names.items()
                      if (20 + (i % 30) * 40, 110 + (i // 30) * 40) == (x, y))
        if target == 'family_free_relay':
            self.relay_dispatches += 1
            if self.reject_relay:
                return False
        result = super().click(x, y)
        if target == 'family_free_relay':
            self.resume_at = self.clock + .8
        return result

    def pause(self):
        super().pause()
        if self.scene == 'resuming' and self.resume_at is not None and self.clock >= self.resume_at:
            self.scene = self.resume


def relay_case(task='weekly_prepare'):
    s = RelaySession()
    s.scene = 'run'
    s.scenes = {
        'run': {'hud', 'jump', 'slide'},
        'relay': {'relay_selector', 'family_free_relay', *PARTS},
        'resuming': set(),
        'resumed': {'hud', 'jump', 'slide'},
        'score': {task + '_settlement'},
    }
    for name, value in TEXTS.items():
        s.texts[('relay', name)] = value
    s.transitions = {('run', 'jump'): 'relay',
                     ('relay', 'family_free_relay'): 'resuming',
                     ('resumed', 'slide'): 'score',
                     ('resumed', 'jump'): 'score'}
    j = Journal()
    f = PveFlow(s, s.recognize, journal=j, pause=s.pause, now=lambda: s.clock)
    return s, f, j


def run(f, task='weekly_prepare', seconds=60):
    return BattleFlow(f).run(task, seconds=seconds, intro=('prepare_intro',), map_name='拯救神木')


def test_family_zero_price_relay_recaptures_then_reproves_hud_before_controls():
    s, f, j = relay_case()
    run(f)
    assert s.calls == [('run', 'jump'), ('relay', 'family_free_relay'), ('resumed', 'slide')]
    assert s.relay_captures >= 2 and s.relay_dispatches == 1
    assert len(j.receipts) == 1 and j.receipts[0]['image'] == 'score'
    evidence = [e for e in f.evidence if e.get('kind') == 'free_relay_attempt']
    assert len(evidence) == 1 and evidence[0]['resumed'] is True
    assert s.deadline is None


@pytest.mark.parametrize('missing', PARTS)
def test_incomplete_free_relay_proofs_never_authorize_a_portrait(missing):
    s, f, j = relay_case()
    s.scenes['relay'].remove(missing)
    with pytest.raises(FlowStopped):
        run(f)
    assert s.relay_dispatches == 0 and not j.receipts


@pytest.mark.parametrize('price', ['1', '10', '20', '30', '100', '300', '1000', '', 'O', '免费', '0.0'])
def test_nonzero_or_unknown_price_keeps_the_readonly_relay_path(price):
    s, f, j = relay_case()
    s.texts[('relay', 'family_free_relay_price')] = price
    with pytest.raises(FlowStopped):
        run(f)
    assert s.relay_dispatches == 0 and not j.receipts


@pytest.mark.parametrize('remaining', ['本局还可接力0次', '本局还可接力2次'])
def test_only_an_explicit_single_remaining_relay_is_eligible(remaining):
    s, f, j = relay_case()
    s.texts[('relay', 'family_free_relay_remaining')] = remaining
    with pytest.raises(FlowStopped):
        run(f)
    assert s.relay_dispatches == 0 and not j.receipts


@pytest.mark.parametrize('change', ['price', 'pause_dialog', 'friend_overlay', 'unknown_dialog',
                                    'pve_revive', 'death', 'card_shop', 'settlement',
                                    'remaining', 'portrait'])
def test_free_relay_new_action_frame_cannot_reuse_previous_proofs(change):
    s, f, j = relay_case()
    def on_capture(count):
        if count != 2:
            return
        if change == 'price': s.texts[('relay', 'family_free_relay_price')] = '1'
        elif change in ('pause_dialog', 'friend_overlay', 'unknown_dialog', 'pve_revive', 'death', 'card_shop'):
            s.scenes['relay'] = {'hud', 'jump', 'slide', change}
        elif change == 'settlement': s.scene = 'score'
        elif change == 'remaining': s.texts[('relay', 'family_free_relay_remaining')] = '本局还可接力2次'
        else: s.scenes['relay'].remove('family_free_relay_face')
    s.on_relay_capture = on_capture
    with pytest.raises(FlowStopped):
        run(f)
    assert s.relay_captures == 2 and s.relay_dispatches == 0 and not j.receipts


def test_duplicate_zero_ocr_results_stop_instead_of_selecting_a_slot():
    s, f, j = relay_case()
    s.duplicate_price = True
    with pytest.raises(FlowStopped):
        run(f)
    assert s.relay_captures == 2 and s.relay_dispatches == 0 and not j.receipts


def test_uncertain_relay_gesture_is_attempted_once_and_never_retried():
    s, f, j = relay_case()
    s.reject_relay = True
    with pytest.raises(RuntimeError, match='不确定'):
        run(f)
    assert s.relay_dispatches == 1 and s.failure and not j.receipts
    assert s.deadline is None


@pytest.mark.parametrize('task,prior_battle', [('arena', True), ('bounty', True), ('weekly_prepare', False)])
def test_free_price_does_not_authorize_other_tasks_or_a_missing_battle(task, prior_battle):
    s, f, j = relay_case(task)
    if not prior_battle:
        s.scene = 'relay'
    with pytest.raises(FlowStopped):
        run(f, task)
    assert s.relay_dispatches == 0 and not j.receipts


def test_second_relay_cannot_send_another_portrait_click():
    s, f, j = relay_case()
    s.transitions[('resumed', 'slide')] = 'relay'
    with pytest.raises(FlowStopped):
        run(f)
    assert s.relay_dispatches == 1 and not j.receipts


@pytest.mark.parametrize('resume', ['resuming', 'paused', 'invited', 'reviving', 'dead', 'shopping'])
def test_relay_must_recover_a_new_hud_without_hazards_before_continuing(resume):
    s, f, j = relay_case()
    s.scenes['paused'] = {'hud', 'jump', 'slide', 'pause_dialog'}
    s.scenes['invited'] = {'hud', 'jump', 'slide', 'friend_overlay'}
    s.scenes['reviving'] = {'hud', 'jump', 'slide', 'pve_revive'}
    s.scenes['dead'] = {'hud', 'jump', 'slide', 'death'}
    s.scenes['shopping'] = {'hud', 'jump', 'slide', 'card_shop'}
    s.resume = resume
    with pytest.raises(FlowStopped):
        run(f)
    assert s.relay_dispatches == 1 and not j.receipts
    assert not any(scene in ('resuming', 'resumed', resume) for scene, _ in s.calls)
    assert s.clock < 10


@pytest.mark.parametrize('hazard', ['death', 'card_shop'])
@pytest.mark.parametrize('capture_number', [1, 2])
def test_free_relay_positive_and_hazard_coexistence_never_authorizes(hazard, capture_number):
    s, f, j = relay_case()
    def on_capture(count):
        if count == capture_number:
            s.scenes['relay'].add(hazard)
    s.on_relay_capture = on_capture
    with pytest.raises(FlowStopped):
        run(f)
    assert s.relay_dispatches == 0 and not j.receipts
    assert s.relay_captures == capture_number


@pytest.mark.parametrize('after_resume_deadline', [False, True])
def test_direct_settlement_keeps_real_receipt_without_asserting_relay_resumed(after_resume_deadline):
    s, f, j = relay_case()
    s.resume = 'score'
    original_capture = f.capture
    def capture():
        if s.scene == 'score' and after_resume_deadline:
            s.clock = 9
        return original_capture()
    f.capture = capture
    run(f)
    assert s.calls == [('run', 'jump'), ('relay', 'family_free_relay')]
    assert len(j.receipts) == 1 and j.receipts[0]['image'] == 'score'
    evidence = [e for e in f.evidence if e.get('kind') == 'free_relay_attempt']
    assert len(evidence) == 1 and evidence[0]['acknowledged'] and not evidence[0]['resumed']


def test_family_catalog_describes_only_one_explicit_free_relay():
    from ninja_daily.catalog import load_catalog
    root = Path(__file__).resolve().parents[1]
    task = next(t for t in load_catalog(root / 'vendor/mr3a') if t['id'] == 'weekly_prepare')
    note = task['reason']
    assert '每局最多' in note and '1次' in note and '明确0价格' in note and '付费接力' in note
    assert '禁用所有接力' not in note


def test_free_relay_recovery_does_not_extend_the_original_battle_deadline():
    s, f, j = relay_case()
    s.resume = 'resuming'
    with pytest.raises(FlowStopped):
        run(f, seconds=2)
    assert s.relay_dispatches == 1 and s.clock <= 2.5 and not j.receipts


@pytest.mark.parametrize('deadline', [None, .6, 100])
def test_relay_action_respects_and_restores_the_original_session_deadline(deadline):
    s, f, j = relay_case()
    s.deadline = deadline
    def on_capture(count):
        if count == 2:
            s.clock = 2
    s.on_relay_capture = on_capture
    with pytest.raises((FlowStopped, RuntimeError)):
        run(f, seconds=2)
    assert s.relay_captures == 2 and s.relay_dispatches == 0 and not j.receipts
    assert s.deadline == deadline


@pytest.mark.parametrize('defect', ['stale', 'cancel', 'late_ready'])
def test_relay_freshness_permission_and_final_deadline_failure_do_not_retry(defect):
    s, f, j = relay_case()
    original_recognize = f.recognize
    original_ready = s.ready
    def recognize(name, image):
        result = original_recognize(name, image)
        if name == '玩法_family_free_relay' and s.relay_captures == 2:
            if defect == 'stale': s.clock += 1.8
            if defect == 'cancel': s.cancel = True
        return result
    def ready(gesture=False):
        if defect == 'late_ready' and gesture and s.scene == 'relay':
            s.clock = 60
        return original_ready(gesture)
    f.recognize = recognize
    s.ready = ready
    with pytest.raises((FlowStopped, RuntimeError)):
        run(f)
    assert s.relay_captures == 2 and s.relay_dispatches == 0 and not j.receipts
    assert s.deadline is None


def test_free_relay_graph_has_independent_exact_proofs_and_first_slot_target():
    path = Path(__file__).resolve().parents[1] / 'scripts/gameplay_graphs.py'
    nodes = {}
    for node in ast.walk(ast.parse(path.read_text('utf8'))):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.args:
            if isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                name = node.args[0].value
                if name.startswith('family_free_relay'):
                    nodes[name] = (node.func.id, [ast.literal_eval(arg) for arg in node.args[1:]])
    kind, args = nodes['family_free_relay_price']
    assert kind == 'add' and args[0]['type'] == 'OCR'
    assert args[0]['param'] == {'roi': [440, 440, 90, 30], 'expected': ['^0$'],
                              'threshold': .8, 'only_rec': True}
    kind, anchors = nodes['family_free_relay_currency']
    assert kind == 'all_' and len(anchors) == 7
    assert all(nodes[name][0] == 'color' for name in anchors)
    assert nodes['family_free_relay_jade_gap'][1][0] == [435, 440, 5, 30]
    assert nodes['family_free_relay_remaining'][1][-1] == '^本局还可接力1次$'
    assert nodes['family_free_relay_level'][1][-1] == '^LV[.]120$'
    kind, args = nodes['family_free_relay']
    assert kind == 'target' and args[0] == [414, 317, 57, 67]
    assert set(args[1:]) == set(PARTS)
