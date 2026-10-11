"""Bounded patrol arrival after one reserved dispatch; no retry or new grant."""
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from ninja_daily import resource_actions
from ninja_daily.budget import BudgetLedger
from ninja_daily.resource_actions import ResourceFlow
from test_flow_diagnostics import callback_resource
from test_resource_state_evidence import callback_case

ROOT = Path(__file__).resolve().parents[1]


def graph(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / 'scripts'))
    from resource_graphs import resource_graphs
    return resource_graphs(ROOT / '.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46')['预算资源']


def test_spirit_layouts_keep_exact_label_and_home_authorization(monkeypatch):
    nodes = graph(monkeypatch)
    assert nodes['预算_spirit_legacy_label']['recognition'] == dict(type='OCR', param=dict(
        roi=[10, 152, 301, 450], expected=['^通灵兽$'], threshold=.8, model='pve_navigation'))
    assert nodes['预算_spirit_current_label']['recognition'] == dict(type='OCR', param=dict(
        roi=[108, 300, 76, 24], expected=['^通灵兽$'], threshold=.8,
        model='pve_navigation', only_rec=True))
    assert nodes['预算_spirit_icon']['recognition'] == dict(type='Or', param=dict(
        any_of=['预算_spirit_current_label', '预算_spirit_current_timer', '预算_spirit_legacy_label']))
    assert nodes['预算_enter_spirit']['recognition']['param'] == dict(
        all_of=['预算_home', '预算_spirit_icon'], box_index=1)


@pytest.mark.parametrize('text, valid', [('1小时59分', True), ('2小时0分', True),
    ('1小时 59分', True), ('59分30秒', True), ('1分0秒', True), ('59分', False),
    ('1秒', False), ('0秒', False), ('0分0秒', False), ('1小时60分', False),
    ('1小时59分领取', False), ('1小吋59分', False), ('59', False)])
def test_remaining_recognizes_whole_time_roi_without_standalone_tail(monkeypatch, text, valid):
    node = graph(monkeypatch)['预算_patrol_remaining']['recognition']['param']
    assert node['roi'] == [877, 641, 150, 40]
    assert node['threshold'] == .8 and node.get('only_rec') is True
    assert node.get('model', '') == ''
    assert bool(re.fullmatch(node['expected'][0], text)) is valid


class Session:
    def __init__(self, frames):
        self.frames = iter(frames); self.captures = []; self.calls = []
        self.cancel = False; self.failure = ''

    def ready(self, *args):
        if self.cancel: raise RuntimeError('cancelled')
        if self.failure: raise RuntimeError(self.failure)

    def capture(self):
        self.ready()
        image = next(self.frames)
        self.captures.append(image)
        return image

    def click(self, *args):
        pytest.fail('arrival waiting cannot gesture')

    def block_gestures(self, reason):
        self.failure = reason


def waiting(monkeypatch, frames, *, step=.4, guard=None):
    now = [0.0]
    monkeypatch.setattr(resource_actions.time, 'monotonic', lambda: now[0])
    session = Session(frames); recognized = []
    def recognize(name, image):
        recognized.append((name, image))
        if name == '玩法_pve_navigation_guard':
            return guard if guard is not None else SimpleNamespace(hit=False, box=None)
        return SimpleNamespace(hit=image == 'active', box=[129, 13, 175, 66] if image == 'active' else None)
    def pause(): now[0] += step
    flow = ResourceFlow(session, BudgetLedger({'patrol_rations': 2}), recognize, pause=pause)
    flow.ledger.reserve('patrol', 'patrol_rations', 2)
    flow.pending = True
    return session, flow, now, recognized


def test_known_route_then_two_active_frames_accepts_only_second_active(monkeypatch):
    session, flow, now, recognized = waiting(monkeypatch, ['route', 'active', 'active'])
    flow.receipt('patrol')
    assert session.captures == ['route', 'active', 'active']
    assert not session.calls and not flow.pending
    assert len(flow.evidence) == 1 and flow.evidence[0]['kind'] == 'candidate_receipt'
    assert flow.ledger.snapshot()['reserved']['patrol_rations'] == 2
    assert [name for name, _ in recognized].count('玩法_pve_navigation_guard') == 3


def test_nonconsecutive_active_frames_do_not_count_as_two(monkeypatch):
    session, flow, _, _ = waiting(monkeypatch, ['active', 'unknown', 'active', 'active'])
    flow.receipt('patrol')
    assert session.captures == ['active', 'unknown', 'active', 'active']
    assert not flow.pending and not session.calls


@pytest.mark.parametrize('step, expected_frames', [(.1, 12), (2.0, 2)])
def test_unknown_arrival_stops_at_frame_or_time_bound_without_refund(monkeypatch, step, expected_frames):
    session, flow, now, _ = waiting(monkeypatch, ['unknown'] * 20, step=step)
    with pytest.raises(RuntimeError, match='稳定消费回执'):
        flow.receipt('patrol')
    assert len(session.captures) == expected_frames
    assert flow.pending and not flow.evidence and not session.calls
    assert flow.ledger.snapshot()['reserved']['patrol_rations'] == 2
    assert now[0] <= 6


@pytest.mark.parametrize('guard', [SimpleNamespace(hit=True, box=None),
    SimpleNamespace(hit=True, box=[-1, 0, 1, 1]), SimpleNamespace(hit=None, box=None),
    SimpleNamespace(hit=1, box=[0, 0, 1, 1]), SimpleNamespace(hit='false', box=None), object()])
def test_danger_or_unavailable_guard_stops_before_active_and_any_gesture(monkeypatch, guard):
    session, flow, _, recognized = waiting(monkeypatch, ['active'] * 3, guard=guard)
    with pytest.raises(RuntimeError, match='安全识别|邀请|弹窗'):
        flow.receipt('patrol')
    assert len(session.captures) == 1 and recognized == [('玩法_pve_navigation_guard', 'active')]
    assert flow.pending and not flow.evidence and not session.calls
    assert flow.ledger.snapshot()['reserved']['patrol_rations'] == 2


def test_cancellation_during_wait_stops_before_capture_and_keeps_reservation(monkeypatch):
    session, flow, _, recognized = waiting(monkeypatch, ['active'])
    flow.pause = lambda: setattr(session, 'cancel', True)
    with pytest.raises(RuntimeError, match='cancelled'): flow.receipt('patrol')
    assert not session.captures and not recognized and not session.calls
    assert flow.pending and flow.ledger.snapshot()['reserved']['patrol_rations'] == 2


@pytest.mark.parametrize('stop', ['deadline', 'cancelled'])
def test_stop_during_last_recognition_cannot_record_success(monkeypatch, stop):
    session, flow, now, _ = waiting(monkeypatch, ['active', 'active'])
    original = flow.recognize
    def recognize(name, image):
        result = original(name, image)
        if name == '预算_patrol_active' and len(session.captures) == 2:
            if stop == 'deadline': now[0] = 6.1
            else: session.cancel = True
        return result
    flow.recognize = recognize
    with pytest.raises(RuntimeError, match='稳定消费回执|cancelled'): flow.receipt('patrol')
    assert flow.pending and not flow.evidence and not session.calls
    assert flow.ledger.snapshot()['reserved']['patrol_rations'] == 2


def test_missing_guard_result_is_not_treated_as_safe(monkeypatch):
    session, flow, _, _ = waiting(monkeypatch, ['active'])
    flow.recognize = lambda *args: None
    with pytest.raises(RuntimeError, match='安全识别'): flow.receipt('patrol')
    assert flow.pending and not flow.evidence and not session.calls


def test_no_budget_does_not_navigate_or_check_existing_patrol(monkeypatch):
    session, flow, _, recognized = waiting(monkeypatch, ['active'])
    flow.ledger = BudgetLedger({}); flow.pending = False
    with pytest.raises(ValueError, match='预算'): flow.run('patrol')
    assert not session.captures and not recognized and not session.calls
    assert not flow.ledger.snapshot()['actions']


@pytest.mark.parametrize('name', ['house_active', 'village_exhausted'])
def test_other_stable_paths_keep_exactly_two_captures_without_patrol_guard(monkeypatch, name):
    session, flow, _, recognized = waiting(monkeypatch, ['route', 'active', 'active'])
    assert flow._stable(name) is None
    assert session.captures == ['route', 'active']
    assert [node for node, _ in recognized] == ['预算_' + name] * 2


def test_registered_callback_real_images_route_then_two_active_preserves_receipt_kind(
        monkeypatch, callback_resource, tmp_path):
    # Images are recorded, but recognition/transport are deliberately fake here.
    # The actual callback, GuardedContext, ResourceFlow, Journal and runtime run.
    from test_gameplay_visuals import frame
    case = callback_case(monkeypatch, callback_resource, tmp_path)
    start = frame('../daily-bounty-20260907/patrol_2h_restored.png')
    active = frame('goal_patrol_second_state_failed.png')
    active2 = frame('goal_patrol_second_state_current.png')
    original_capture = case.session.capture
    sequence = iter([('start', start), ('start', start), ('unknown', start),
                     ('active', active), ('active', active2)])
    def capture():
        item = next(sequence, None)
        if item is None: return original_capture()
        case.session.scene, image = item
        case.session.captures.append(image)
        return image
    case.session.capture = capture
    result = case.engine.execute(case.item)
    assert result['state'] == 'completed'
    assert case.ledger.snapshot()['reserved']['patrol_rations'] == 2
    assert len(case.session.calls) == 2 and case.session.scene == 'home'
    assert not case.journal.data['receipts']
    check = next(e for e in result['evidence'] if e.get('kind') == 'candidate_receipt')
    assert check['success'] and check['path'].startswith('diagnostics/')
    import cv2, numpy as np
    saved = cv2.imdecode(np.frombuffer((tmp_path / check['path']).read_bytes(), np.uint8), 1)
    assert np.array_equal(saved, active2)
