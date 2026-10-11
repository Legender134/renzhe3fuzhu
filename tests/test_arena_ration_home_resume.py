"""HOME unblocks navigation while retaining the uncertain prior loot marker."""
import json
from copy import deepcopy
import pytest
from ninja_daily import arena_result_recovery as recovery
from ninja_daily.visual_flow import FlowStopped
from test_arena_classic_ration_recovery import fixture as ration_fixture
from test_arena_neutral_pair_recovery import NEW, DAY

CURRENT = 'e' * 32


def fixture(tmp_path):
    s, f, receipts, source = ration_fixture(tmp_path)
    record = f.journal.record_receipt
    def dated(*args):
        receipt = record(*args)
        receipt['created_at'] = '2026-10-08T03:21:00+08:00'
        return receipt
    f.journal.record_receipt = dated
    click = s.click
    def stuck(*args):
        result = click(*args); s.scene = 'chest'; return result
    s.click = stuck
    with pytest.raises(FlowStopped, match='仍滞留'):recovery.recover(f, True)
    prior = deepcopy(f.journal.data['active_run'])
    prior.update(state='failed', finished_at='2026-10-08T03:30:00+08:00',
        receipts=deepcopy(receipts), results=[dict(id='arena', name='竞技场', state='skipped',
            reason='运行已中断，未开始此项。', evidence=[], unstarted=True)])
    f.journal.data['recent_runs'].append(prior)
    f.journal.data['active_run'] = dict(run_id=CURRENT, day=DAY, state='running',
        started_at='2026-10-08T03:40:00+08:00', request=dict(tasks=['arena']))
    s.scene = 'home'; s.scenes['home'] = {'home'}; s.click = click
    return s, f, receipts, source, prior


def test_two_fresh_home_frames_keep_all_durable_bytes_and_do_not_claim_or_complete(tmp_path):
    s, f, r, source, prior = fixture(tmp_path)
    path = tmp_path/recovery.RATION_FILE; before = path.read_bytes()
    history = deepcopy(f.journal.data); calls = list(s.calls); captures = []; capture = s.capture
    s.capture = lambda: (captures.append(s.scene) or capture())
    recovery.recover(f, True)
    assert captures == ['home', 'home'] and s.calls == calls and len(r) == 1
    assert path.read_bytes() == before and f.journal.data == history
    assert recovery.has_pending(f, True) and json.loads(before)['status'] == 'chest_confirmed'
    row = f.evidence[-1]
    assert row['kind'] == 'navigation' and row['success'] and row['home_frames'] == 2
    assert row['new_battle'] is False and row['prior_reward_verified'] is False
    assert row['pending_marker_retained'] is True
    assert row['outcome'] == 'home_observed_prior_reward_unverified'
    assert s.deadline == 100. and f.frame_consumed


@pytest.mark.parametrize('fault', ['missing', 'duplicate', 'finished', 'wrong_day', 'request', 'started_task',
    'second_result', 'missing_receipt', 'another_receipt', 'naive', 'future', 'before_source', 'receipt_time'])
def test_only_unique_ended_unstarted_recovery_is_eligible(tmp_path, fault):
    s, f, r, source, prior = fixture(tmp_path)
    path = tmp_path/recovery.RATION_FILE; before = path.read_bytes(); calls = list(s.calls)
    if fault == 'missing':f.journal.data['recent_runs'].remove(prior)
    elif fault == 'duplicate':f.journal.data['recent_runs'].append(deepcopy(prior))
    elif fault == 'finished':prior['state'] = 'finished'
    elif fault == 'wrong_day':prior['day'] = '2026-10-08'
    elif fault == 'request':prior['request'] = ['arena']
    elif fault == 'started_task':prior['results'][0]['unstarted'] = False
    elif fault == 'second_result':prior['results'].append(deepcopy(prior['results'][0]))
    elif fault == 'missing_receipt':prior['receipts'] = []
    elif fault == 'another_receipt':prior['receipts'].append(dict(task_id='arena'))
    elif fault == 'naive':prior['finished_at'] = '2026-10-08T03:30:00'
    elif fault == 'future':prior['finished_at'] = '2026-10-08T04:30:00+08:00'
    elif fault == 'before_source':prior['started_at'] = '2026-10-08T03:01:00+08:00'
    else:
        marker = json.loads(before); marker['receipt']['created_at'] = '2026-10-08T03:01:00+08:00'
        f.journal.data['receipts'][0].update(marker['receipt']); prior['receipts'][0].update(marker['receipt'])
        path.write_text(json.dumps(marker), 'utf8'); before = path.read_bytes()
    with pytest.raises(FlowStopped):recovery.recover(f, True)
    assert s.calls == calls and len(r) == 1 and path.read_bytes() == before


@pytest.mark.parametrize('danger', ['pause_dialog', 'unknown_dialog', 'friend_overlay',
    'death', 'revive', 'card_shop', 'relay_selector'])
def test_home_never_overrides_any_original_result_guard(tmp_path, danger):
    s, f, r, _, _ = fixture(tmp_path); s.scenes['home'].add(danger)
    path = tmp_path/recovery.RATION_FILE; before = path.read_bytes(); calls = list(s.calls)
    with pytest.raises(FlowStopped):recovery.recover(f, True)
    assert s.calls == calls and len(r) == 1 and path.read_bytes() == before


@pytest.mark.parametrize('fault', ['partial_home', 'second_unknown', 'cancel', 'stale', 'day_change', 'failed_ack'])
def test_two_home_frames_and_original_freshness_are_required(tmp_path, fault):
    s, f, r, _, _ = fixture(tmp_path); calls = list(s.calls)
    path = tmp_path/recovery.RATION_FILE; before = path.read_bytes()
    if fault == 'partial_home':s.scene = 'unknown'
    elif fault == 'stale':
        original = f.recognize
        def slow(name, image):s.clock += 2.; return original(name, image)
        f.recognize = slow
    elif fault == 'failed_ack':
        marker = json.loads(before); marker['status'] = 'confirm_attempted'
        path.write_text(json.dumps(marker), 'utf8'); before = path.read_bytes()
    else:
        pause = f.pause
        def change():
            pause()
            if fault == 'cancel':s.cancel = True
            elif fault == 'second_unknown':s.scene = 'unknown'
            else:f.journal.current_day = lambda: '2026-10-08'
        f.pause = change
    with pytest.raises((FlowStopped, RuntimeError)):recovery.recover(f, True)
    assert s.calls == calls and len(r) == 1 and path.read_bytes() == before


def test_invitation_can_open_from_proved_home_without_mutating_old_marker(tmp_path):
    from ninja_daily.invite_settings import InvitationUI
    s, f, r, _, _ = fixture(tmp_path); calls = list(s.calls); path = tmp_path/recovery.RATION_FILE
    before = path.read_bytes(); navigated = []
    def home(task):
        assert task == 'arena' and s.scene == 'home'; navigated.append('home')
    f.home = home; f._preproof = lambda operation: navigated.append('settings')
    f._arena_menu_call = lambda operation: operation(); f.wait = lambda *a, **kw: None
    ui = InvitationUI(f); ui.enter()
    assert navigated == ['home', 'settings'] and ui.opened and s.calls == calls
    assert path.read_bytes() == before and len(r) == 1


def test_two_item_chest_does_not_borrow_the_ration_home_exception(tmp_path):
    s, f, r, _, _ = fixture(tmp_path)
    path = tmp_path/recovery.RATION_FILE; (tmp_path/recovery.FILE).write_bytes(path.read_bytes())
    path.unlink(); calls = list(s.calls)
    with pytest.raises(FlowStopped):recovery.recover(f)
    assert s.calls == calls and len(r) == 1
