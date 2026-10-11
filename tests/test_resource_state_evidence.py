"""Resource state pictures are checks; only actual sweep reward pages are receipts."""
import hashlib
import json
import re
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from ninja_daily.budget import BudgetLedger
from ninja_daily.callbacks import register_callbacks
from ninja_daily.journal import Journal
from ninja_daily.resource_actions import ResourceFlow
from test_flow_diagnostics import callback_resource

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / '.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46'


def pixels(value):
    return np.full((6, 10, 3), value, np.uint8)


def hit():
    return SimpleNamespace(hit=True, box=[900, 630, 60, 35])


def test_patrol_active_adds_exact_observed_bottom_state_without_cancel_action(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / 'scripts'))
    from resource_graphs import resource_graphs
    graph = resource_graphs(SOURCE)['预算资源']
    parts = graph['预算_patrol_active_countdown']['recognition']['param']['all_of']
    assert parts == ['预算_spirit_page', '预算_patrol_remaining',
                     '预算_patrol_ends_after', '预算_patrol_cancel_text']
    assert graph['预算_patrol_active']['recognition']['param']['any_of'] == [
        '预算_patrol_active_countdown', '预算_patrol_active_legacy']
    assert graph['预算_patrol_ends_after']['recognition']['param']['expected'] == ['^后巡逻结束$']
    assert graph['预算_patrol_cancel_text']['recognition']['param']['expected'] == ['^取消$']
    assert graph['预算_patrol_active_legacy']['recognition']['param']['all_of'] == [
        '预算_spirit_page', '预算_patrol_active_text', '预算_patrol_clock']
    for name in ('patrol_remaining', 'patrol_ends_after', 'patrol_cancel_text'):
        node = graph['预算_' + name]
        assert node['action']['type'] == 'DoNothing'
        assert node['recognition']['param']['threshold'] == .8


@pytest.mark.parametrize('text,expected', [('1小时59分', True), ('2小时0分', True),
    ('1小时 59分', True), ('59分', False), ('1秒', False), ('0分', False), ('0秒', False),
    ('1小时60分', False), ('59', False), ('1小时59分领取', False)])
def test_started_countdown_requires_a_complete_nonzero_duration(monkeypatch, text, expected):
    monkeypatch.syspath_prepend(str(ROOT / 'scripts'))
    from resource_graphs import resource_graphs
    graph = resource_graphs(SOURCE)['预算资源']
    expression = graph['预算_patrol_remaining']['recognition']['param']['expected'][0]
    assert bool(re.fullmatch(expression, text)) is expected


def test_capture_failure_retains_last_existing_image_without_recapturing():
    image = pixels(7); images = iter([image, None])
    session = SimpleNamespace(ready=lambda *args: None, capture=lambda: next(images))
    flow = ResourceFlow(session, BudgetLedger({}), lambda *args: None)
    assert flow._capture() is image
    with pytest.raises(RuntimeError, match='截图失败'):
        flow._capture()
    assert flow.image is image


@pytest.mark.parametrize('task,resource,cost', [
    ('patrol', 'patrol_rations', 2), ('house_training', 'rice', 5), ('village', 'rice', 5)])
def test_two_frame_check_saves_exact_second_frame_with_no_extra_capture(tmp_path, task, resource, cost):
    journal = Journal(tmp_path)
    run = journal.start_run({'tasks': [task]})
    journal.reserve(run['run_id'], task, resource, cost, {resource: cost})
    first, second = pixels(11), pixels(22)
    frames = iter([first, second]); captures = []
    def capture():
        image = next(frames); captures.append(image); return image
    session = SimpleNamespace(ready=lambda *args: None, capture=capture,
                              click=lambda *args: pytest.fail('receipt cannot click'))
    flow = ResourceFlow(session, BudgetLedger({resource: cost}),
                        lambda name, image: SimpleNamespace(hit=False, box=None) if name == '玩法_pve_navigation_guard' else hit(),
                        pause=lambda: None, journal=journal)
    flow.pending = True
    flow.receipt(task)
    assert len(captures) == 2 and flow.image is second and not flow.pending
    check = next(e for e in flow.evidence if e['kind'] == 'candidate_receipt')
    if task == 'village':
        assert check['receipt']['label'] == 'reward'
        assert len(journal.data['receipts']) == 1
        target = tmp_path / check['receipt']['path']
    else:
        assert check['path'].startswith('diagnostics/' + run['run_id'])
        target = tmp_path / check['path']
        assert hashlib.sha256(target.read_bytes()).hexdigest() == check['sha256']
        assert not journal.data['receipts']
    saved = cv2.imdecode(np.frombuffer(target.read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED)
    assert np.array_equal(saved, second)
    assert journal.data['days'][run['day']]['daily_reserved'][resource] == cost


def test_unstable_check_has_no_picture_or_reward_and_keeps_pending(tmp_path):
    journal = Journal(tmp_path); journal.start_run({'tasks': ['patrol']})
    image = pixels(33); results = iter([hit()] + [None] * 11)
    session = SimpleNamespace(ready=lambda *args: None, capture=lambda: image,
                              block_gestures=lambda *args: None)
    flow = ResourceFlow(session, BudgetLedger({'patrol_rations': 2}),
                        lambda name, image: SimpleNamespace(hit=False, box=None) if name == '玩法_pve_navigation_guard' else next(results),
                        pause=lambda: None, journal=journal)
    flow.pending = True
    with pytest.raises(RuntimeError, match='稳定消费回执'):
        flow.receipt('patrol')
    assert flow.pending and flow.image is image and flow.evidence == []
    assert journal.data['receipts'] == [] and not (tmp_path / 'diagnostics').exists()


@pytest.mark.parametrize('missing', [False, True])
def test_optional_legacy_journal_does_not_change_two_frame_behavior(missing):
    journal = SimpleNamespace() if missing else None
    session = SimpleNamespace(ready=lambda *args: None, capture=lambda: pixels(1))
    flow = ResourceFlow(session, BudgetLedger({'patrol_rations': 2}),
                        lambda name, image: SimpleNamespace(hit=False, box=None) if name == '玩法_pve_navigation_guard' else hit(),
                        pause=lambda: None, journal=journal)
    flow.pending = True; flow.receipt('patrol')
    assert not flow.pending and len(flow.evidence) == 1


def callback_case(monkeypatch, callback_resource, tmp_path, *, mode='success', stopped=False,
                  save_failure=False):
    from ninja_daily import resource_actions, runtime
    # Real ResourceFlow and real registered callback/GuardedContext/consumer;
    # only UI transport and recognition outputs are fake, with no native library.
    monkeypatch.setattr(resource_actions.time, 'sleep', lambda *args: None)
    journal = Journal(tmp_path); active = journal.start_run({'tasks': ['patrol']})
    ledger = BudgetLedger({'patrol_rations': 2}, reserve_callback=lambda *args:
                          journal.reserve(active['run_id'], *args, {'patrol_rations': 2}))
    scenes = {'start': pixels(1), 'active': pixels(2), 'home': pixels(3), 'unknown': pixels(4)}
    if save_failure:
        def fail_save(image): raise OSError('state PNG unavailable')
        monkeypatch.setattr(journal, 'record_diagnostic', fail_save)
    class Session:
        failure = ''; day = None; day_provider = None
        def __init__(self):
            self.scene = 'active' if mode == 'already' else 'start'
            self.calls = []; self.captures = []; self.blocks = []; self.active_reads = 0
        def ready(self, *args):
            if self.failure: raise RuntimeError(self.failure)
        def stopped(self): return stopped
        def block_gestures(self, reason): self.blocks.append(reason)
        def capture(self):
            self.ready()
            if self.scene == 'active':
                self.active_reads += 1
                if mode == 'back_failure' and self.active_reads > 2: self.scene = 'unknown'
            self.captures.append(scenes[self.scene]); return scenes[self.scene]
        def click(self, *args):
            self.calls.append(args)
            if mode == 'click_failure': raise RuntimeError('original transport failure')
            self.scene = 'active' if self.scene == 'start' else 'home'
            return True
    session = Session(); recognized = []
    scene_nodes = {'start': {'patrol_start_2h'}, 'active': {'patrol_active', 'spirit_back'},
                   'home': {'home'}, 'unknown': set()}
    def recognize(name, image):
        recognized.append((name, image))
        if name == '玩法_pve_navigation_guard': return SimpleNamespace(hit=False, box=None)
        return hit() if name.removeprefix('预算_') in scene_nodes[session.scene] else None
    register_callbacks(callback_resource, session, ROOT / 'vendor/mr3a', ledger, journal)
    callback = callback_resource.actions['BudgetedResourceFlow']
    argv = SimpleNamespace(custom_action_param=json.dumps({'task': 'patrol'}))
    native_results = []
    def post_task(*args):
        answer = callback.run(SimpleNamespace(run_recognition=recognize), argv)
        native_results.append(answer)
        node = SimpleNamespace(name='预算巡逻entry', completed=answer.success,
                               action=SimpleNamespace(success=answer.success))
        return SimpleNamespace(done=True, succeeded=answer.success,
                               get=lambda: SimpleNamespace(nodes=[node]))
    engine = runtime.Engine.__new__(runtime.Engine)
    engine.session = session; engine.tasker = SimpleNamespace(post_task=post_task)
    item = dict(id='patrol', name='巡逻', entry='预算巡逻entry', overrides={})
    return SimpleNamespace(engine=engine, item=item, session=session, ledger=ledger,
                           journal=journal, active=active, native_results=native_results,
                           callback=callback, argv=argv, recognize=recognize)


@pytest.mark.parametrize('mode', ['click_failure', 'back_failure'])
@pytest.mark.parametrize('stopped', [False, True])
def test_registered_resource_failure_retains_reservation_last_image_and_original_state(
        monkeypatch, callback_resource, tmp_path, mode, stopped):
    case = callback_case(monkeypatch, callback_resource, tmp_path, mode=mode, stopped=stopped)
    result = case.engine.execute(case.item)
    assert result['state'] == ('stopped' if stopped else 'failed')
    assert result['reason'] == case.session.failure
    assert 'transport' in result['reason'] if mode == 'click_failure' else '未能确认返回主页' in result['reason']
    reservation = next(e for e in result['evidence'] if e.get('kind') == 'authorization_reservation')
    assert reservation['resource'] == 'patrol_rations' and reservation['amount'] == 2
    assert reservation['dispatch_acknowledged'] is (mode == 'back_failure')
    diagnostic = next(e for e in result['evidence'] if e.get('kind') == 'diagnostic')
    assert diagnostic['success'] is False and diagnostic['run_id'] == case.active['run_id']
    saved = cv2.imdecode(np.frombuffer((tmp_path / diagnostic['path']).read_bytes(), np.uint8), 1)
    assert np.array_equal(saved, case.session.captures[-1])
    checks = [e for e in result['evidence'] if e.get('kind') == 'candidate_receipt']
    assert len(checks) == (1 if mode == 'back_failure' else 0)
    assert case.ledger.snapshot()['reserved']['patrol_rations'] == 2
    assert case.journal.data['days'][case.active['day']]['daily_reserved']['patrol_rations'] == 2
    assert not case.journal.data['receipts'] and len(case.session.calls) == 1
    assert len(case.session.captures) == (8 if mode == 'back_failure' else 2)
    assert not case.native_results[0].success
    count = len(case.session.calls)
    assert not case.callback.run(SimpleNamespace(run_recognition=case.recognize), case.argv).success
    assert len(case.session.calls) == count  # Latch survives every reporting path.


@pytest.mark.parametrize('mode', ['success', 'already'])
def test_registered_resource_success_or_active_check_preserves_semantics_without_fake_rewards(
        monkeypatch, callback_resource, tmp_path, mode):
    case = callback_case(monkeypatch, callback_resource, tmp_path, mode=mode)
    result = case.engine.execute(case.item)
    assert result['state'] == ('completed' if mode == 'success' else 'checked_unverified')
    check = next(e for e in result['evidence'] if e.get('kind') == (
        'candidate_receipt' if mode == 'success' else 'active_check'))
    assert (tmp_path / check['path']).exists() and check['success']
    assert not any(e.get('kind') == 'diagnostic' for e in result['evidence'])
    assert not case.journal.data['receipts'] and case.session.scene == 'home'
    assert case.ledger.snapshot()['reserved']['patrol_rations'] == (2 if mode == 'success' else 0)
    assert len(case.session.calls) == (2 if mode == 'success' else 1)


@pytest.mark.parametrize('mode', ['click_failure', 'success'])
def test_picture_write_error_never_hides_original_failure_or_fabricates_completion(
        monkeypatch, callback_resource, tmp_path, mode):
    case = callback_case(monkeypatch, callback_resource, tmp_path, mode=mode, save_failure=True)
    result = case.engine.execute(case.item)
    assert result['state'] == 'failed'
    assert result['reason'] == ('original transport failure' if mode == 'click_failure' else 'state PNG unavailable')
    assert not any(e.get('kind') == 'diagnostic' for e in result['evidence'])
    assert case.ledger.snapshot()['reserved']['patrol_rations'] == 2
    assert not case.journal.data['receipts'] and len(case.session.calls) == 1
