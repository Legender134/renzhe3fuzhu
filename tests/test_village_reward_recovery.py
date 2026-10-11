"""A previous sweep reward can close without a new budget or reward receipt."""
from pathlib import Path
from types import SimpleNamespace
import sys

import pytest

from ninja_daily.budget import BudgetLedger
from ninja_daily.resource_actions import ResourceFlow
from test_village_navigation_arrival import make

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from resource_graphs import resource_graphs

SOURCE = ROOT / '.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46'
PARTS = ['trial_title', 'village_reward_level', 'village_reward_title',
         'village_reward_thunder', 'village_reward_thunder_count',
         'village_reward_wind', 'village_reward_wind_count',
         'village_reward_water', 'village_reward_water_count', 'village_reward_confirm']


def test_every_receipt_variant_requires_the_reward_title_on_same_frame():
    graph = resource_graphs(SOURCE)['预算资源']
    variants = graph['预算_village_receipt']['recognition']['param']['any_of']
    assert variants
    for name in variants:
        predicate = graph[name]['recognition']
        assert predicate['type'] == 'And'
        assert '预算_village_reward_title' in predicate['param']['all_of']


def test_sweep_receipt_requires_exact_source_three_named_amounts_and_confirm():
    graph = resource_graphs(SOURCE)['预算资源']
    assert graph['预算_village_receipt_three']['recognition'] == {
        'type': 'And', 'param': {'all_of': ['预算_' + n for n in PARTS], 'box_index': 9}}
    for name, text in [('level', '^第50关$'), ('title', '^恭喜获得$'),
                       ('thunder', '^雷纹石$'), ('wind', '^风纹石$'), ('water', '^水纹石$'),
                       ('thunder_count', '^[xX×]1$'), ('wind_count', '^[xX×]2$'),
                       ('water_count', '^[xX×]1$'), ('confirm', '^确定$')]:
        node = graph['预算_village_reward_' + name]
        assert node['recognition']['param']['expected'] == [text]
        assert node['recognition']['param']['threshold'] == .8
        assert node['action']['type'] == 'DoNothing'
        if name.endswith('_count'):
            assert node['recognition']['param']['model'] == 'pve_navigation'
            assert node['recognition']['param']['only_rec'] is True
    assert graph['预算_village_after_reward_one']['recognition']['param']['all_of'] == [
        '预算_village_page', '预算_village_reward_level', '预算_sweep_remaining_label', '预算_village_reward_remaining_one']
    assert graph['预算_village_after_reward_exhausted']['recognition']['param']['all_of'] == [
        '预算_village_page', '预算_village_reward_level', '预算_village_exhausted']
    assert graph['预算_village_reward_remaining_one']['recognition']['param']['expected'] == ['^1$']


def case(frames):
    # The production receipt is a conjunction containing the title. Keep fake
    # frames consistent with that implication, including dimmed backgrounds.
    frames = [f | {'village_reward_title'} if 'village_receipt' in f else f for f in frames]
    s, flow, ledger, journal = make(frames)
    journal.diagnostics = []
    def save(image):
        journal.diagnostics.append(image)
        return dict(path='diagnostics/previous-reward.png')
    journal.record_diagnostic = save
    return s, flow, ledger, journal


def recovery_frames():
    return [{'village_receipt'}] * 4 + [
        {'village_after_reward'}, {'village_after_reward'}, {'village_back'}, {'village_back'},
        {'hall_back'}, {'hall_back'}, {'home'}]


@pytest.mark.parametrize('recovery_only', [False, True])
def test_existing_reward_returns_home_without_reservation_or_new_receipt(recovery_only):
    s, flow, _, journal = case(recovery_frames())
    # Even available budget cannot turn recovery into another sweep.
    ledger = BudgetLedger({'rice': 0 if recovery_only else 5})
    flow.ledger = ledger
    result = flow.run('village', recovery_only=recovery_only)
    assert result['state'] == 'checked_unverified'
    assert s.calls == ['village_receipt', 'village_back', 'hall_back']
    assert not ledger.snapshot()['actions'] and not journal.receipts
    assert journal.diagnostics == [{'village_receipt', 'village_reward_title'}]
    assert len(result['evidence']) == 1 and result['evidence'][0]['kind'] == 'reward_recovery'


@pytest.mark.parametrize('frame', [set(), {'village_page'}, {'village_sweep'}, {'village_reward_title'}])
def test_no_budget_no_complete_reward_has_no_navigation_or_consumption(frame):
    s, flow, _, journal = case([frame]); flow.ledger = BudgetLedger({})
    result = flow.run('village', recovery_only=True)
    assert result['state'] == 'skipped' and '预算不足' in result['reason']
    assert s.captures == 1 and not s.calls and not journal.receipts and not journal.diagnostics


@pytest.mark.parametrize('where', ['stable_first', 'stable_second', 'action'])
def test_any_fresh_reward_loss_prevents_confirm_and_new_receipts(where):
    frames = [{'village_receipt'}] * 4
    frames[{'stable_first': 1, 'stable_second': 2, 'action': 3}[where]] = {'village_reward_confirm'}
    s, flow, ledger, journal = case(frames)
    with pytest.raises(RuntimeError):
        flow.run('village', recovery_only=True)
    assert not s.calls and not ledger.snapshot()['actions'] and not journal.receipts


def test_recovery_diagnostic_storage_failure_prevents_confirm():
    s, flow, ledger, journal = case(recovery_frames())
    def fail(image): raise OSError('diagnostic storage unavailable')
    journal.record_diagnostic = fail
    with pytest.raises(OSError, match='storage'):
        flow.run('village', recovery_only=True)
    assert not s.calls and not ledger.snapshot()['actions'] and not journal.receipts


def test_uncertain_recovery_confirm_never_retries_or_refunds():
    s, flow, ledger, journal = case(recovery_frames()); s.ok = False
    with pytest.raises(RuntimeError, match='动作结果不确定'):
        flow.run('village', recovery_only=True)
    assert s.calls == ['village_receipt'] and s.captures == 4
    assert not ledger.snapshot()['actions'] and not journal.receipts


def test_recovery_unknown_destination_is_bounded_without_back_or_receipt():
    s, flow, ledger, journal = case([{'village_receipt'}] * 4 + [set()] * 12)
    with pytest.raises(RuntimeError, match='收尾后'):
        flow.run('village', recovery_only=True)
    assert s.calls == ['village_receipt'] and s.captures <= 16
    assert not ledger.snapshot()['actions'] and not journal.receipts


@pytest.mark.parametrize('task,flag', [('patrol', True), ('house_training', True), ('village', 1), ('village', 'true')])
def test_recovery_flag_is_boolean_and_village_only(task, flag):
    s, flow, ledger, journal = case([])
    with pytest.raises((ValueError, RuntimeError)):
        flow.run(task, recovery_only=flag)
    assert s.captures == 0 and not s.calls and not ledger.snapshot()['actions']


def test_normal_acknowledged_sweep_still_records_current_receipt_once():
    s, flow, ledger, journal = case([
        {'village_sweep'}, {'village_sweep'}, {'village_receipt'},
        {'village_receipt'}, {'village_receipt'},
        {'village_back'}, {'village_back'}, {'hall_back'}, {'hall_back'}, {'home'}])
    result = flow.run('village')
    assert result['state'] == 'completed'
    assert s.calls == ['village_sweep', 'village_receipt', 'village_back', 'hall_back']
    assert ledger.snapshot()['reserved']['rice'] == 5 and len(ledger.snapshot()['actions']) == 1
    assert len(journal.receipts) == 1 and not journal.diagnostics
    assert any(e['kind'] == 'authorization_reservation' and e['dispatch_acknowledged'] for e in result['evidence'])


@pytest.mark.parametrize('index', [1, 2, 3])
@pytest.mark.parametrize('guard_hit', [True, None, 'false'])
def test_full_reward_coexisting_with_danger_or_unexecuted_guard_cannot_confirm(index, guard_hit):
    frames = recovery_frames(); frames[index] = {'village_receipt', 'unsafe_guard'}
    s, flow, ledger, journal = case(frames); original = flow.recognize
    def recognize(name, image):
        if name == '玩法_pve_navigation_guard':
            return SimpleNamespace(hit=guard_hit if 'unsafe_guard' in image else False, box=None)
        return original(name, image)
    flow.recognize = recognize
    with pytest.raises(RuntimeError, match='安全|弹窗'):
        flow.run('village', recovery_only=True)
    assert not s.calls and not ledger.snapshot()['actions'] and not journal.receipts


def test_normal_pending_receipt_checks_guard_and_keeps_pending_on_danger():
    s, flow, ledger, journal = case([{'village_receipt'}] * 2)
    original = flow.recognize
    flow.recognize = lambda name, image: SimpleNamespace(hit=True, box=None) if name == '玩法_pve_navigation_guard' else original(name, image)
    flow.pending = True
    with pytest.raises(RuntimeError, match='弹窗'):
        flow.receipt('village')
    assert flow.pending and not s.calls and not journal.receipts


def test_pending_sweep_waits_for_two_consecutive_rewards_without_redispatch():
    s, flow, ledger, journal = case([set(), {'village_receipt'}, set(),
                                   {'village_receipt'}, {'village_receipt'}])
    flow.pending = True
    flow.receipt('village')
    assert s.captures == 5 and not s.calls and not flow.pending
    assert len(journal.receipts) == 1 and not ledger.snapshot()['actions']


def test_missing_pending_reward_stops_after_bounded_reads_and_keeps_reservation():
    s, flow, ledger, journal = case([set()] * 12)
    flow.pending = True
    with pytest.raises(RuntimeError, match='稳定消费回执'):
        flow.receipt('village')
    assert s.captures == 12 and flow.pending and not s.calls and not journal.receipts


@pytest.mark.parametrize('still_visible', ['village_receipt', 'village_reward_title'])
def test_dimmed_background_poststate_does_not_prove_reward_disappeared(still_visible):
    s, flow, ledger, journal = case([{'village_receipt'}] * 4 + [
        {'village_after_reward', still_visible}] * 12)
    with pytest.raises(RuntimeError, match='收尾后'):
        flow.run('village', recovery_only=True)
    assert s.calls == ['village_receipt'] and not journal.receipts
    assert not ledger.snapshot()['actions']


@pytest.mark.parametrize('index', [4, 5, 6, 7])
def test_poststate_and_home_fresh_frames_recheck_danger(index):
    frames = recovery_frames(); frames[index] = frames[index] | {'danger'}
    s, flow, ledger, journal = case(frames); original = flow.recognize
    flow.recognize = lambda name, image: SimpleNamespace(hit='danger' in image, box=None) if name == '玩法_pve_navigation_guard' else original(name, image)
    with pytest.raises(RuntimeError, match='弹窗'):
        flow.run('village', recovery_only=True)
    assert s.calls == ['village_receipt'] and not journal.receipts and not ledger.snapshot()['actions']


def test_poststate_absence_requires_executed_boolean_not_missing_native_result():
    s, flow, ledger, journal = case(recovery_frames()); original = flow.recognize
    flow.recognize = lambda name, image: None if name == '预算_village_reward_title' and 'village_after_reward' in image else original(name, image)
    with pytest.raises(RuntimeError, match='消失状态'):
        flow.run('village', recovery_only=True)
    assert s.calls == ['village_receipt'] and not journal.receipts and not ledger.snapshot()['actions']


def test_pending_current_spend_cannot_be_rerouted_into_old_reward_recovery():
    s, flow, ledger, journal = case([{'village_receipt'}]); flow.pending = True
    with pytest.raises(RuntimeError, match='本次消费'):
        flow.run('village', recovery_only=True)
    assert flow.pending and not s.calls and not journal.receipts and not journal.diagnostics


@pytest.mark.parametrize('at_capture', [3, 4])
def test_session_cancellation_before_diagnostic_or_fresh_confirm_has_no_click(at_capture):
    s, flow, ledger, journal = case(recovery_frames()); recognize = flow.recognize
    def cancel(name, image):
        value = recognize(name, image)
        if s.captures == at_capture: s.failure = 'cancelled'
        return value
    flow.recognize = cancel
    with pytest.raises(RuntimeError, match='cancelled'):
        flow.run('village', recovery_only=True)
    assert not s.calls and not journal.receipts and not ledger.snapshot()['actions']


def test_fresh_confirm_keeps_the_existing_session_age_gate():
    s, flow, ledger, journal = case(recovery_frames()); ready = s.ready
    def expired(gesture=False):
        ready(gesture)
        if gesture: raise RuntimeError('frame expired')
    s.ready = expired
    with pytest.raises(RuntimeError, match='expired'):
        flow.run('village', recovery_only=True)
    assert not s.calls and not ledger.snapshot()['actions'] and not journal.receipts
