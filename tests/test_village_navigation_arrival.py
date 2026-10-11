"""An arrived village page is only a reason to rescan, never to spend."""
from types import SimpleNamespace

import pytest

from ninja_daily.budget import BudgetLedger, resolve_resource_plan
from ninja_daily.resource_actions import ResourceFlow


BOXES = {name: (20 + i * 70, 100, 30, 30) for i, name in enumerate([
    'enter_village', 'enter_hall', 'enter_house', 'village_sweep',
    'village_receipt', 'village_back', 'hall_back', 'village_page',
])}


class Session:
    def __init__(self, frames):
        self.frames = list(frames)
        self.captures = 0
        self.calls = []
        self.failure = ''
        self.ok = True
        self.on_click = lambda name: None

    def ready(self, gesture=False):
        if self.failure:
            raise RuntimeError(self.failure)

    def capture(self):
        self.ready()
        self.captures += 1
        assert self.frames, 'unexpected recapture/retry'
        return self.frames.pop(0)

    def click(self, x, y):
        self.ready(True)
        name = next(n for n, (bx, by, w, h) in BOXES.items()
                    if (x, y) == (bx + w // 2, by + h // 2))
        self.on_click(name)
        self.calls.append(name)
        return self.ok

    def block_gestures(self, reason):
        self.failure = reason


class Journal:
    def __init__(self):
        self.receipts = []

    def record_receipt(self, task, image, label):
        receipt = dict(task=task, image=image, label=label)
        self.receipts.append(receipt)
        return receipt


def make(frames):
    session = Session(frames)
    ledger = BudgetLedger({'rice': 5}, plan=resolve_resource_plan({
        'village': {'最多扫荡次数': '1'}}))
    journal = Journal()

    def recognize(name, image):
        if name == '玩法_pve_navigation_guard':
            return SimpleNamespace(hit=False, box=None)
        name = name.removeprefix('预算_')
        return SimpleNamespace(hit=True, box=BOXES.get(name, (10, 10, 20, 20))) if name in image else SimpleNamespace(hit=False, box=None)

    flow = ResourceFlow(session, ledger, recognize, pause=lambda: None, journal=journal)
    return session, flow, ledger, journal


def arrival_frames():
    # First entrance tap succeeded. The outer loop still sees the departing
    # hall once; the next actual navigation frame has already arrived.
    return [{'enter_village'}, {'enter_village'}, {'enter_village'}, {'village_page'}]


def test_arrived_village_navigation_is_readonly_and_does_not_claim_completion():
    s, flow, ledger, journal = make([{'village_page', 'village_sweep'}])
    flow._navigate('enter_village')
    assert s.captures == 1 and not s.calls and not s.failure
    assert not flow.evidence and not journal.receipts and not flow.pending
    assert not ledger.snapshot()['actions']


def test_lagged_hall_observation_rescans_village_before_one_reserved_sweep():
    frames = arrival_frames() + [
        {'village_page', 'village_sweep'}, {'village_page', 'village_sweep'},
        {'village_receipt'}, {'village_receipt'}, {'village_receipt'},
        {'village_back'}, {'village_back'}, {'hall_back'}, {'hall_back'}, {'home'},
    ]
    s, flow, ledger, journal = make(frames)

    def before_click(name):
        reserved = ledger.snapshot()['reserved']['rice']
        assert reserved == (0 if name == 'enter_village' else 5)
        if name == 'village_sweep':
            assert s.captures == 6 and flow.pending

    s.on_click = before_click
    result = flow.run('village')
    assert result['state'] == 'completed'
    assert s.calls == ['enter_village', 'village_sweep', 'village_receipt', 'village_back', 'hall_back']
    assert len(ledger.snapshot()['actions']) == 1
    assert ledger.snapshot()['reserved']['rice'] == 5
    assert len(journal.receipts) == 1 and journal.receipts[0]['image'] == {'village_receipt'}


@pytest.mark.parametrize('fresh', [set(), {'village_page'}])
def test_arrival_does_not_authorize_a_sweep_when_fresh_cost_proof_disappears(fresh):
    s, flow, ledger, journal = make(arrival_frames() + [{'village_sweep'}, fresh])
    with pytest.raises(RuntimeError, match='精确费用'):
        flow.run('village')
    assert s.calls == ['enter_village'] and s.captures == 6
    assert not ledger.snapshot()['actions'] and not journal.receipts


@pytest.mark.parametrize('name,fresh', [
    ('enter_village', set()), ('enter_village', {'trial_title'}),
    ('enter_village', {'village_sweep'}), ('enter_village', {'house_page'}),
    ('enter_hall', {'village_page'}), ('enter_house', {'village_page'}),
])
def test_only_exact_village_arrival_can_replace_a_missing_village_entrance(name, fresh):
    s, flow, ledger, journal = make([fresh])
    with pytest.raises(RuntimeError, match='入口画面已变化'):
        flow._navigate(name)
    assert s.captures == 1 and not s.calls and s.failure
    assert not ledger.snapshot()['actions'] and not journal.receipts


def test_uncertain_entrance_ack_still_stops_without_destination_retry():
    s, flow, ledger, journal = make(arrival_frames())
    s.ok = False
    with pytest.raises(RuntimeError, match='动作结果不确定'):
        flow.run('village')
    assert s.calls == ['enter_village'] and s.captures == 2
    assert not ledger.snapshot()['actions'] and not journal.receipts


def test_arrival_recovery_keeps_the_original_outer_step_limit():
    s, flow, ledger, journal = make([{'enter_village'}, {'village_page'}] * 12)
    with pytest.raises(RuntimeError, match='步骤超限'):
        flow.run('village')
    assert s.captures == 24 and not s.calls
    assert not ledger.snapshot()['actions'] and not journal.receipts
