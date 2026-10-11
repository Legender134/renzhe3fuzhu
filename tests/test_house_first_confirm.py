"""The preview opens one dialog; only an exact first confirmation spends rice."""
import json
import re
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from ninja_daily import resource_actions, runtime
from ninja_daily.budget import BudgetLedger
from ninja_daily.callbacks import register_callbacks
from ninja_daily.journal import Journal
from ninja_daily.resource_actions import ResourceFlow
from test_flow_diagnostics import callback_resource

ROOT = Path(__file__).resolve().parents[1]
DANGERS = ('pve_navigation_friend_overlay', 'pve_navigation_pause_dialog',
           'pve_navigation_pve_revive', 'relay_selector')
BOXES = {'house_start_open': [1065, 638, 131, 49], 'house_start': [700, 488, 220, 80],
         'house_continue': [865, 488, 226, 80], 'house_back': [20, 10, 80, 80]}
SCENES = {'preview': {'house_start_open', 'house_page'}, 'first': {'house_start', 'house_page'},
          'continue': {'house_continue', 'house_page'},
          'active': {'house_active', 'house_back', 'house_page'}, 'home': {'home'}, 'unknown': set(),
          'unknown_prompt': {'house_start_open', 'house_page'}}


def graph(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / 'scripts'))
    from resource_graphs import resource_graphs
    return resource_graphs(ROOT / '.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46')['预算资源']


def test_preview_target_is_navigation_and_first_confirmation_is_distinct(monkeypatch):
    nodes = graph(monkeypatch)
    assert nodes['预算_house_start_open']['recognition']['param']['all_of'] == [
        '预算_house_page', '预算_training_panel_text', '预算_training_rice',
        '预算_training_cost', '预算_training_start_text']
    assert nodes['预算_house_start']['recognition']['param'] == dict(all_of=[
        '预算_training_first_title', '预算_training_first_prompt', '预算_house_page',
        '预算_training_first_confirm'], box_index=3)
    assert nodes['预算_training_first_confirm']['recognition']['param']['roi'] == [700, 488, 220, 80]
    assert nodes['预算_training_confirm']['recognition']['param']['roi'] == [865, 488, 226, 80]
    assert nodes['预算_house_continue']['recognition']['param']['all_of'] == [
        '预算_house_page', '预算_training_prompt', '预算_training_confirm']


def test_running_clock_crops_out_neighboring_visit_label_without_loosening_format(monkeypatch):
    param = graph(monkeypatch)['预算_training_clock']['recognition']['param']
    assert param['roi'] == [266, 677, 117, 30]
    assert param.get('only_rec') is True and param['threshold'] == .8
    expression = param['expected'][0]
    assert re.fullmatch(expression, '22小时58分')
    assert not re.fullmatch(expression, '随机访问22小时58分')
    assert not re.fullmatch(expression, '可22小时58分')
    assert not re.fullmatch(expression, '58分')


@pytest.mark.parametrize('text, expected', [('是否消耗5饭团进行修炼?', True),
    ('是否消耗5饭团进行修炼？', True), ('是否消耗5饭团继续进行修炼?', False),
    ('是否消耗50饭团进行修炼?', False), ('是否消耗5包子进行修炼?', False),
    ('是否消耗5饭团进行解锁?', False), ('确定', False), ('消耗5饭团进行修炼?', False)])
def test_exact_first_prompt_rejects_continue_wrong_cost_currency_or_action(monkeypatch, text, expected):
    param = graph(monkeypatch)['预算_training_first_prompt']['recognition']['param']
    assert param['threshold'] == .8
    assert bool(re.fullmatch(param['expected'][0], text)) is expected


def make(monkeypatch, *, scene='preview', budget=5, delay=None, after=None, danger=None, tmp_path=None):
    images = {name: np.full((6, 10, 3), i + 1, np.uint8) for i, name in enumerate(SCENES)}
    names = {id(image): name for name, image in images.items()}
    journal = Journal(tmp_path) if tmp_path else None
    active = journal.start_run({'tasks': ['house_training']}) if journal else None
    ledger = BudgetLedger({'rice': budget}, reserve_callback=(lambda *args:
        journal.reserve(active['run_id'], *args, {'rice': budget})) if journal else None)
    class Session:
        failure = ''; day = None; day_provider = None
        def __init__(self):
            self.scene = scene; self.queue = []; self.calls = []; self.captures = []
            self.clock = 0; self.cancel = False; self.captured_at = 0
        def ready(self, gesture=False):
            if self.cancel: raise RuntimeError('cancelled')
            if self.failure: raise RuntimeError(self.failure)
            if gesture: assert self.clock - self.captured_at < 1.7
        def capture(self):
            self.ready(); self.captured_at = self.clock
            image = images[self.queue.pop(0) if self.queue else self.scene]
            self.captures.append(image); return image
        def click(self, x, y):
            self.ready(True)
            name = next(name for name, (a, b, w, h) in BOXES.items() if (x, y) == (a+w//2, b+h//2))
            reserved = ledger.snapshot()['reserved']['rice']
            self.calls.append((name, reserved))
            if name == 'house_start_open': self.scene = 'first'; self.queue = list(delay or ['preview', 'first'])
            elif name in ('house_start', 'house_continue'):
                self.scene = 'active'; self.queue = list(after or (['first', 'active', 'active'] if name == 'house_start' else ['active', 'active']))
            else: self.scene = 'home'
            return True
        def block_gestures(self, reason): self.failure = reason
        def stopped(self): return self.cancel
    session = Session(); recognized = []
    monkeypatch.setattr(resource_actions.time, 'monotonic', lambda: session.clock)
    def pause(*args): session.clock += .4
    monkeypatch.setattr(resource_actions.time, 'sleep', pause)
    def recognize(name, image):
        page = names[id(image)]; recognized.append((name, page))
        if name == '玩法_pve_navigation_guard':
            return SimpleNamespace(hit=page in ('first', 'continue', 'unknown_prompt'), box=None)
        if name.startswith('玩法_'):
            detail = (danger or {}).get(name.removeprefix('玩法_'), False)
            return detail if detail is None or hasattr(detail, 'hit') else SimpleNamespace(hit=detail, box=None)
        node = name.removeprefix('预算_')
        return SimpleNamespace(hit=node in SCENES[page], box=BOXES.get(node, [100, 100, 40, 30]) if node in SCENES[page] else None)
    flow = ResourceFlow(session, ledger, recognize, pause=pause, journal=journal)
    return SimpleNamespace(session=session, ledger=ledger, flow=flow, recognize=recognize,
                           recognized=recognized, journal=journal, images=images)


def test_preview_one_open_before_exact_confirm_one_reserve_then_two_active_and_home(monkeypatch):
    case = make(monkeypatch)
    result = case.flow.run('house_training')
    assert result['state'] == 'completed'
    assert case.session.calls == [('house_start_open', 0), ('house_start', 5), ('house_back', 5)]
    assert len(case.ledger.snapshot()['actions']) == 1 and not case.flow.pending
    assert case.session.scene == 'home'


def test_existing_exact_first_dialog_still_requires_normal_budget_and_one_attempt(monkeypatch):
    case = make(monkeypatch, scene='first')
    assert case.flow.run('house_training')['state'] == 'completed'
    assert case.session.calls == [('house_start', 5), ('house_back', 5)]


def test_existing_continue_retains_independent_mode_and_two_frame_behavior(monkeypatch):
    case = make(monkeypatch, scene='continue')
    assert case.flow.run('house_training')['state'] == 'completed'
    assert case.session.calls == [('house_continue', 5), ('house_back', 5)]


@pytest.mark.parametrize('scene', ['preview', 'first', 'active', 'home'])
def test_zero_budget_does_not_recover_confirm_or_navigate(monkeypatch, scene):
    case = make(monkeypatch, scene=scene, budget=0)
    with pytest.raises(ValueError, match='预算'): case.flow.run('house_training')
    assert not case.session.captures and not case.session.calls and not case.recognized


@pytest.mark.parametrize('node', DANGERS)
@pytest.mark.parametrize('detail', [SimpleNamespace(hit=True, box=None),
    SimpleNamespace(hit=True, box=[-1, 0, 1, 1]), SimpleNamespace(hit=None),
    SimpleNamespace(hit=1), None])
def test_known_first_prompt_never_bypasses_real_danger_or_unavailable_result(monkeypatch, node, detail):
    case = make(monkeypatch, scene='first', danger={node: detail})
    with pytest.raises(RuntimeError, match='安全|危险|邀请|暂停|弹窗'):
        case.flow.run('house_training')
    assert not case.session.calls and not case.ledger.snapshot()['actions']


def test_unchanged_preview_after_open_cannot_be_clicked_again(monkeypatch):
    case = make(monkeypatch, delay=['preview'] * 20)
    with pytest.raises(RuntimeError, match='确认|等待'): case.flow.run('house_training')
    assert case.session.calls == [('house_start_open', 0)]
    assert not case.ledger.snapshot()['actions'] and case.session.clock <= 6


def test_unknown_after_open_stops_without_any_confirm(monkeypatch):
    case = make(monkeypatch, delay=['unknown'])
    with pytest.raises(RuntimeError, match='未知|确认'): case.flow.run('house_training')
    assert case.session.calls == [('house_start_open', 0)] and not case.ledger.snapshot()['actions']


def test_generic_prompt_with_visible_preview_has_no_known_confirmation_exception(monkeypatch):
    case = make(monkeypatch, scene='unknown_prompt')
    with pytest.raises(RuntimeError, match='弹窗'): case.flow.run('house_training')
    assert not case.session.calls and not case.ledger.snapshot()['actions']


def test_fresh_changed_first_dialog_cannot_reserve_using_previous_confirmation(monkeypatch):
    case = make(monkeypatch, scene='first')
    case.session.queue = ['first', 'unknown_prompt']
    with pytest.raises(RuntimeError, match='识别不完整'): case.flow.run('house_training')
    assert not case.session.calls and not case.ledger.snapshot()['actions']


def test_danger_after_confirm_keeps_reservation_and_does_not_ack_again(monkeypatch):
    case = make(monkeypatch, scene='first')
    original = case.flow.recognize
    def recognize(name, image):
        if case.session.calls and name == '玩法_pve_navigation_friend_overlay':
            return SimpleNamespace(hit=True, box=None)
        return original(name, image)
    case.flow.recognize = recognize
    with pytest.raises(RuntimeError, match='邀请'): case.flow.run('house_training')
    assert case.session.calls == [('house_start', 5)] and case.flow.pending
    assert len(case.ledger.snapshot()['actions']) == 1


def test_cancel_after_open_stops_before_a_confirmation_capture(monkeypatch):
    case = make(monkeypatch)
    case.flow.pause = lambda: setattr(case.session, 'cancel', bool(case.session.calls))
    with pytest.raises(RuntimeError, match='cancelled'): case.flow.run('house_training')
    assert case.session.calls == [('house_start_open', 0)] and not case.ledger.snapshot()['actions']


def test_first_confirmation_persisting_after_ack_is_read_only_until_bound(monkeypatch):
    case = make(monkeypatch, scene='first', after=['first'] * 20)
    with pytest.raises(RuntimeError, match='回执'): case.flow.run('house_training')
    assert case.session.calls == [('house_start', 5)] and case.flow.pending
    assert case.ledger.snapshot()['reserved']['rice'] == 5


def test_registered_callback_and_runtime_preserve_one_real_journal_reservation(monkeypatch, callback_resource, tmp_path):
    case = make(monkeypatch, tmp_path=tmp_path)
    register_callbacks(callback_resource, case.session, ROOT / 'vendor/mr3a', case.ledger, case.journal)
    callback = callback_resource.actions['BudgetedResourceFlow']
    def post_task(*args):
        answer = callback.run(SimpleNamespace(run_recognition=case.recognize),
            SimpleNamespace(custom_action_param=json.dumps({'task': 'house_training'})))
        node = SimpleNamespace(name='预算修炼entry', completed=answer.success, action=SimpleNamespace(success=answer.success))
        return SimpleNamespace(done=True, succeeded=answer.success, get=lambda: SimpleNamespace(nodes=[node]))
    engine = runtime.Engine.__new__(runtime.Engine); engine.session = case.session
    engine.tasker = SimpleNamespace(post_task=post_task)
    result = engine.execute(dict(id='house_training', name='修炼', entry='预算修炼entry', overrides={}))
    assert result['state'] == 'completed', result
    assert case.session.calls == [('house_start_open', 0), ('house_start', 5), ('house_back', 5)]
    assert not case.journal.data['receipts']
    reservation = next(e for e in result['evidence'] if e.get('kind') == 'authorization_reservation')
    assert reservation['name'] == '预算_house_start' and reservation['dispatch_acknowledged']
    assert len(case.ledger.snapshot()['actions']) == 1
