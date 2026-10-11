"""Arena component C contract; fake frames are logic tests, not device receipts."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from ninja_daily.visual_flow import FlowStopped, GuardedVisualFlow


GUARDS = ('pve_navigation_friend_overlay', 'arena_daily_dialog_guard')
ROW_TEXT = {
    'coins': ('金币收集', '拾取1000个忍币', '1000/1000'),
    'weapon': ('武器大师', '释放8次武器技能', '2/8'),
    'boss': ('击杀BOSS', '消灭2个BOSS', '2/2'),
}


class Journal:
    def __init__(self, root):
        self.root = root
        self.data = {'active_run': {'run_id': 'a' * 32, 'day': '2026-09-09',
                                   'state': 'running', 'request': {'tasks': ['arena']}},
                     'receipts': []}
        self.diagnostics = []

    def current_day(self):
        return '2026-09-09'

    def record_diagnostic(self, image):
        value = {'path': 'diagnostics/fake-%s.png' % len(self.diagnostics),
                 'run_id': self.data['active_run']['run_id'], 'synthetic': True}
        self.diagnostics.append((deepcopy(image), value))
        return value

    def record_receipt(self, task, image, label):
        assert task == 'arena' and label == 'reward'
        value = {'path': 'receipts/fake-%s.png' % len(self.data['receipts']),
                 'run_id': self.data['active_run']['run_id'], 'task_id': task,
                 'label': label, 'synthetic': True}
        self.data['receipts'].append(value)
        path = self.root / value['path']
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b'explicit-synthetic-receipt')
        return value


class Session:
    def __init__(self):
        self.clock = 0
        self.captures = 0
        self.calls = []
        self.cancelled = False
        self.frame_hook = None
        self.recognition_hook = None
        self.scene = 'before'
        self.scenes = {name: self.page() for name in ('before', 'after')}
        self.scenes['after']['arena_daily_coins_goal'] = '拾取4000个忍币'
        self.scenes['after']['arena_daily_coins_value'] = '4000/4000'
        self.scenes['after']['arena_daily_boss_goal'] = '消灭6个BOSS'
        self.scenes['after']['arena_daily_boss_value'] = '6/6'
        for ident in ('coins', 'boss'):
            self.scenes['after'].pop('arena_daily_' + ident + '_active')
            self.scenes['after']['arena_daily_' + ident + '_terminal'] = True
        self.scenes['after'].pop('arena_daily_claim')
        self.scenes['reward'] = {
            'arena_daily_reward': True, 'arena_daily_reward_source': True,
            'arena_daily_reward_title': '恭喜获得',
            'arena_daily_reward_coins_name': '忍币',
            'arena_daily_reward_coins_quantity': '30000',
            'arena_daily_reward_hammer_name': '铁锤',
            'arena_daily_reward_hammer_quantity': '88',
            'arena_daily_confirm': '确定',
        }

    @staticmethod
    def page():
        page = {'arena_daily_page': True, 'arena_daily_claim': '一键领取'}
        for ident, values in ROW_TEXT.items():
            for part, value in zip(('title', 'goal', 'value'), values):
                page['arena_daily_' + ident + '_' + part] = value
            page['arena_daily_' + ident + '_active'] = True
        return page

    def ready(self, gesture=False):
        if self.cancelled:
            raise RuntimeError('cancelled')

    def capture(self):
        self.ready()
        self.captures += 1
        if self.frame_hook:
            self.frame_hook(self)
        return deepcopy(self.scenes[self.scene])

    def recognize(self, name, image):
        node = name.removeprefix('玩法_')
        if self.recognition_hook:
            overridden = self.recognition_hook(self, node, image)
            if overridden is not None:
                return overridden
        value = image.get(node)
        if node in GUARDS:
            return SimpleNamespace(hit=bool(value), box=None)
        hit = value is not None and value is not False
        box = (900, 100, 20, 20) if hit else None
        if node == 'arena_daily_claim':
            box = (1120, 130, 20, 20) if hit else None
        elif node == 'arena_daily_confirm':
            box = (620, 430, 20, 20) if hit else None
        values = value if isinstance(value, list) else [value]
        return SimpleNamespace(hit=hit, box=box,
            filtered_results=[SimpleNamespace(text=str(v)) for v in values] if hit else [])

    def click(self, x, y):
        self.ready(True)
        if self.scene == 'before' and (x, y) == (1130, 140):
            self.calls.append('claim')
            self.scene = 'reward'
        elif self.scene == 'reward' and (x, y) == (630, 440):
            self.calls.append('confirm')
            self.scene = 'after'
        else:
            raise AssertionError(('unproved fake gesture', self.scene, x, y))
        return True

    def pause(self):
        self.clock += .4

    def block_gestures(self, reason):
        self.cancelled = True


def make(tmp_path):
    session = Session()
    journal = Journal(tmp_path)
    flow = GuardedVisualFlow(session, session.recognize, journal=journal,
                            now=lambda: session.clock, pause=session.pause)
    return session, flow, journal


def read(flow, phase='before'):
    from ninja_daily.arena_daily import read
    return read(flow, phase)


def claim(flow):
    from ninja_daily.arena_daily import claim
    return claim(flow)


def test_full_three_rows_equal_progress_is_current_tier_not_terminal(tmp_path):
    session, flow, journal = make(tmp_path)
    result = read(flow)
    assert result['kind'] == 'objective_check' and result['phase'] == 'before'
    assert result['day'] == '2026-09-09' and result['run_id'] == 'a' * 32
    assert result['panel'] == '周常挑战' and result['reset_period'] == 'unverified'
    assert [(row['id'], row['current'], row['target'], row['state'])
            for row in result['objectives']] == [
        ('coins', 1000, 1000, 'tier_claimable'),
        ('weapon', 2, 8, 'in_progress'), ('boss', 2, 2, 'tier_claimable')]
    assert result['claimable_ids'] == ['coins', 'boss'] and not result['all_terminal']
    assert len(result['diagnostics']) == 2 and session.captures == 2
    assert not session.calls and not journal.data['receipts']


def test_actual_after_goals_are_dynamic_and_explicit_stamps_define_terminal(tmp_path):
    session, flow, journal = make(tmp_path)
    session.scene = 'after'
    result = read(flow, 'after')
    assert [(r['target'], r['state']) for r in result['objectives']] == [
        (4000, 'terminal'), (8, 'in_progress'), (6, 'terminal')]
    assert result['claimable_ids'] == [] and not result['all_terminal']
    assert not session.calls and not journal.data['receipts']


@pytest.mark.parametrize('ident', ROW_TEXT)
@pytest.mark.parametrize('part', ('title', 'goal', 'value', 'active'))
def test_missing_complete_row_proof_stops_without_claim(tmp_path, ident, part):
    session, flow, journal = make(tmp_path)
    session.scenes['before'].pop('arena_daily_' + ident + '_' + part)
    with pytest.raises(FlowStopped):
        claim(flow)
    assert not session.calls and not journal.data['receipts']


@pytest.mark.parametrize('part,value', [
    ('title', '竞技场奖励'), ('goal', '拾取2000个忍币'),
    ('goal', '拾取1000个竞技币'), ('value', '1001/1000'),
    ('value', '-1/1000'), ('value', '0/0'), ('value', '1000/'),
    ('value', ['1000/1000', '1000/1000']), ('value', '1000/1000 1/2'),
])
def test_goal_fraction_and_unique_ocr_must_all_agree(tmp_path, part, value):
    session, flow, journal = make(tmp_path)
    session.scenes['before']['arena_daily_coins_' + part] = value
    with pytest.raises(FlowStopped):
        claim(flow)
    assert not session.calls and not journal.data['receipts']


def test_active_and_terminal_together_are_unknown(tmp_path):
    session, flow, journal = make(tmp_path)
    session.scenes['before']['arena_daily_coins_terminal'] = True
    with pytest.raises(FlowStopped):
        read(flow)
    assert not session.calls


@pytest.mark.parametrize('capture', (2, 3))
def test_changed_second_read_or_fresh_claim_frame_has_zero_ack(tmp_path, capture):
    session, flow, journal = make(tmp_path)
    def change(s):
        if s.captures == capture:
            s.scenes['before']['arena_daily_weapon_value'] = '3/8'
    session.frame_hook = change
    with pytest.raises(FlowStopped):
        claim(flow)
    assert not session.calls and not journal.data['receipts']


@pytest.mark.parametrize('guard', GUARDS)
@pytest.mark.parametrize('hit', (True, None, 1))
def test_both_guard_regions_are_strict_even_without_target_box(tmp_path, guard, hit):
    session, flow, journal = make(tmp_path)
    def guard_detail(s, node, image):
        if node == guard:
            return SimpleNamespace(hit=hit, box=None)
    session.recognition_hook = guard_detail
    with pytest.raises(FlowStopped):
        claim(flow)
    assert not session.calls and not journal.data['receipts']


def test_fresh_claim_cancellation_is_zero_ack(tmp_path):
    session, flow, journal = make(tmp_path)
    def cancel(s):
        if s.captures == 3:
            s.cancelled = True
    session.frame_hook = cancel
    with pytest.raises(RuntimeError, match='cancelled'):
        claim(flow)
    assert not session.calls and not journal.data['receipts']


def test_partial_eligible_rows_claim_once_then_receipt_confirm_and_complete_after(tmp_path):
    session, flow, journal = make(tmp_path)
    result = claim(flow)
    assert session.calls == ['claim', 'confirm']
    assert result['claimed_ids'] == ['coins', 'boss']
    assert result['items'] == [{'name': '忍币', 'quantity': 30000},
                               {'name': '铁锤', 'quantity': 88}]
    assert result['receipt'] == journal.data['receipts'][0]
    assert len(journal.data['receipts']) == 1
    assert result['after']['objectives'][1]['state'] == 'in_progress'
    assert not result['after']['all_terminal']


def test_reward_quantities_are_parsed_not_hardcoded_to_observed_sample(tmp_path):
    session, flow, journal = make(tmp_path)
    session.scenes['reward']['arena_daily_reward_coins_quantity'] = '15000'
    session.scenes['reward']['arena_daily_reward_hammer_quantity'] = '17'
    assert claim(flow)['items'] == [{'name': '忍币', 'quantity': 15000},
                                    {'name': '铁锤', 'quantity': 17}]


@pytest.mark.parametrize('node', ('reward_source', 'reward_title', 'reward_coins_name',
    'reward_coins_quantity', 'reward_hammer_name', 'reward_hammer_quantity', 'confirm'))
def test_incomplete_reward_has_no_receipt_confirm_or_second_claim(tmp_path, node):
    session, flow, journal = make(tmp_path)
    session.scenes['reward'].pop('arena_daily_' + node)
    with pytest.raises(FlowStopped):
        claim(flow)
    assert session.calls == ['claim'] and not journal.data['receipts']


def test_after_without_changed_claimed_rows_preserves_receipt_and_never_reclaims(tmp_path):
    session, flow, journal = make(tmp_path)
    session.scenes['after'] = deepcopy(session.scenes['before'])
    with pytest.raises(FlowStopped):
        claim(flow)
    assert session.calls == ['claim', 'confirm'] and len(journal.data['receipts']) == 1


def test_no_claimable_rows_is_read_only_and_does_not_infer_all_done(tmp_path):
    session, flow, journal = make(tmp_path)
    session.scene = 'after'
    result = claim(flow)
    assert result['claimed_ids'] == [] and not result['before']['all_terminal']
    assert not session.calls and not journal.data['receipts']


def test_every_fresh_claim_analysis_exceeding_original_1_7_seconds_has_zero_ack(tmp_path):
    session, flow, journal = make(tmp_path)
    def slow(s, node, image):
        if s.captures >= 3 and node == 'arena_daily_boss_terminal':
            s.clock += 1.701
    session.recognition_hook = slow
    with pytest.raises(RuntimeError, match='过期'):
        claim(flow)
    assert not session.calls and not (tmp_path / 'arena-daily-pending.json').exists()


def test_save_failure_leaves_attempted_claim_and_never_confirms(tmp_path):
    session, flow, journal = make(tmp_path)
    def fail(*args):
        raise OSError('disk unavailable')
    journal.record_receipt = fail
    with pytest.raises(OSError, match='disk unavailable'):
        claim(flow)
    assert session.calls == ['claim']
    assert not journal.data['receipts'] and (tmp_path / 'arena-daily-pending.json').exists()


def test_restart_with_claim_ack_and_incomplete_reward_never_reclaims(tmp_path):
    session, flow, journal = make(tmp_path)
    session.scenes['reward'].pop('arena_daily_reward_hammer_name')
    with pytest.raises(FlowStopped):
        claim(flow)
    session.scene = 'before'
    restarted = GuardedVisualFlow(session, session.recognize, journal=journal,
                                  now=lambda: session.clock, pause=session.pause)
    with pytest.raises(FlowStopped):
        claim(restarted)
    assert session.calls == ['claim'] and not journal.data['receipts']


def test_restart_after_receipt_write_gap_reuses_exact_receipt_once(tmp_path, monkeypatch):
    from ninja_daily import arena_daily
    session, flow, journal = make(tmp_path)
    original = arena_daily._write
    def break_gap(f, pending, status):
        if status == 'reward_saved':
            raise OSError('crash after Journal receipt')
        return original(f, pending, status)
    monkeypatch.setattr(arena_daily, '_write', break_gap)
    with pytest.raises(OSError, match='crash after'):
        claim(flow)
    assert session.calls == ['claim'] and len(journal.data['receipts']) == 1
    monkeypatch.setattr(arena_daily, '_write', original)
    result = claim(flow)
    assert result['recovering'] and result['claimed_ids'] == ['coins', 'boss']
    assert session.calls == ['claim', 'confirm'] and len(journal.data['receipts']) == 1


def test_restart_after_confirm_ack_only_reads_after_and_reuses_receipt(tmp_path):
    session, flow, journal = make(tmp_path)
    saved_after = deepcopy(session.scenes['after'])
    session.scenes['after'].pop('arena_daily_boss_title')
    with pytest.raises(FlowStopped):
        claim(flow)
    assert session.calls == ['claim', 'confirm']
    session.scenes['after'] = saved_after
    result = claim(flow)
    assert result['recovering'] and not result['claim_attempted']
    assert session.calls == ['claim', 'confirm'] and len(journal.data['receipts']) == 1


def test_completed_old_tier_reappearing_is_never_claimed_again(tmp_path):
    session, flow, journal = make(tmp_path)
    claim(flow)
    session.scene = 'before'
    with pytest.raises(FlowStopped, match='旧档'):
        claim(flow)
    assert session.calls == ['claim', 'confirm'] and len(journal.data['receipts']) == 1


def test_next_tier_need_not_already_be_full_to_verify_claim(tmp_path):
    session, flow, journal = make(tmp_path)
    session.scenes['after']['arena_daily_coins_goal'] = '拾取2000个忍币'
    session.scenes['after']['arena_daily_coins_value'] = '1000/2000'
    session.scenes['after'].pop('arena_daily_coins_terminal')
    session.scenes['after']['arena_daily_coins_active'] = True
    result = claim(flow)
    assert result['after']['objectives'][0]['state'] == 'in_progress'
    assert result['claimed_ids'] == ['coins', 'boss'] and not result['after']['all_terminal']


def test_pending_write_failure_before_dispatch_has_zero_ack(tmp_path, monkeypatch):
    from ninja_daily import arena_daily
    session, flow, journal = make(tmp_path)
    def fail(*args):
        raise OSError('atomic marker failed')
    monkeypatch.setattr(arena_daily, '_write', fail)
    with pytest.raises(OSError, match='atomic marker failed'):
        claim(flow)
    assert not session.calls and not journal.data['receipts']


@pytest.mark.parametrize('node,value', [('reward_coins_name', '竞技币'),
    ('reward_hammer_name', '家族币'), ('reward_coins_quantity', '0'),
    ('reward_hammer_quantity', ['88', '88']), ('reward_hammer_quantity', '24/5')])
def test_unsupported_name_or_ambiguous_amount_never_saves_or_confirms(tmp_path, node, value):
    session, flow, journal = make(tmp_path)
    session.scenes['reward']['arena_daily_' + node] = value
    with pytest.raises(FlowStopped):
        claim(flow)
    assert session.calls == ['claim'] and not journal.data['receipts']


@pytest.mark.parametrize('guard', GUARDS)
def test_hazard_arriving_on_fresh_confirm_frame_preserves_receipt_without_confirm(tmp_path, guard):
    session, flow, journal = make(tmp_path)
    def arrive(s):
        if s.scene == 'reward' and journal.data['receipts']:
            s.scenes['reward'][guard] = True
    session.frame_hook = arrive
    with pytest.raises(FlowStopped):
        claim(flow)
    assert session.calls == ['claim'] and len(journal.data['receipts']) == 1


def test_all_three_explicit_terminal_rows_are_readonly(tmp_path):
    session, flow, journal = make(tmp_path)
    session.scene = 'after'
    session.scenes['after']['arena_daily_weapon_value'] = '8/8'
    session.scenes['after'].pop('arena_daily_weapon_active')
    session.scenes['after']['arena_daily_weapon_terminal'] = True
    result = claim(flow)
    assert result['before']['all_terminal'] and not session.calls
    assert result['claimed_ids'] == [] and not journal.data['receipts']


def test_completed_stamp_with_regressed_target_does_not_verify_claim(tmp_path):
    session, flow, journal = make(tmp_path)
    session.scenes['after']['arena_daily_coins_goal'] = '拾取500个忍币'
    session.scenes['after']['arena_daily_coins_value'] = '500/500'
    with pytest.raises(FlowStopped):
        claim(flow)
    assert session.calls == ['claim', 'confirm'] and len(journal.data['receipts']) == 1


def test_public_has_pending_is_readonly_before_navigation(tmp_path):
    from ninja_daily.arena_daily import has_pending
    session, flow, journal = make(tmp_path)
    assert has_pending(flow) is False and session.captures == 0
    session.scenes['reward'].pop('arena_daily_reward_hammer_name')
    with pytest.raises(FlowStopped):
        claim(flow)
    captures = session.captures
    assert has_pending(flow) is True
    assert session.captures == captures and session.calls == ['claim']


def test_public_has_pending_is_false_after_completed_and_rejects_corrupt_marker(tmp_path):
    from ninja_daily.arena_daily import has_pending
    session, flow, journal = make(tmp_path)
    claim(flow)
    assert has_pending(flow) is False
    (tmp_path / 'arena-daily-pending.json').write_text('{broken', encoding='utf-8')
    with pytest.raises(FlowStopped):
        has_pending(flow)
    assert session.calls == ['claim', 'confirm']


def test_confirm_fade_waits_on_same_full_reward_without_resending(tmp_path):
    session, flow, journal = make(tmp_path)
    original = session.capture
    faded = 0
    def capture():
        nonlocal faded
        image = original()
        if session.scene == 'after' and faded < 2:
            faded += 1
            return deepcopy(session.scenes['reward'])
        return image
    session.capture = capture
    assert claim(flow)['claimed_ids'] == ['coins', 'boss']
    assert faded == 2 and session.calls == ['claim', 'confirm']


def test_confirm_fade_unknown_page_stops_without_repeat(tmp_path):
    session, flow, journal = make(tmp_path)
    session.scenes['after'] = {}
    with pytest.raises(FlowStopped):
        claim(flow)
    assert session.calls == ['claim', 'confirm'] and len(journal.data['receipts']) == 1


def test_expired_reward_observations_never_form_a_pair_or_save_receipt(tmp_path):
    session, flow, journal = make(tmp_path)
    def slow(s, node, image):
        if s.captures >= 4 and node == 'arena_daily_reward_hammer_name':
            s.clock += 1.701
    session.recognition_hook = slow
    with pytest.raises((RuntimeError, FlowStopped), match='过期|时限'):
        claim(flow)
    assert session.calls == ['claim'] and not journal.data['receipts']


def test_receipt_gap_across_claim_run_a_and_recovery_runs_b_c_saves_once(tmp_path, monkeypatch):
    from ninja_daily import arena_daily
    session, flow, journal = make(tmp_path)
    session.scenes['reward'].pop('arena_daily_reward_hammer_name')
    with pytest.raises(FlowStopped):
        claim(flow)
    assert session.calls == ['claim']
    session.scenes['reward']['arena_daily_reward_hammer_name'] = '铁锤'
    journal.data['active_run']['run_id'] = 'b' * 32
    original = arena_daily._write
    def break_gap(f, pending, status):
        if status == 'reward_saved':
            raise OSError('B crashed after Journal save')
        return original(f, pending, status)
    monkeypatch.setattr(arena_daily, '_write', break_gap)
    with pytest.raises(OSError, match='B crashed'):
        claim(flow)
    assert len(journal.data['receipts']) == 1
    assert journal.data['receipts'][0]['run_id'] == 'b' * 32
    journal.data['active_run']['run_id'] = 'c' * 32
    monkeypatch.setattr(arena_daily, '_write', original)
    result = claim(flow)
    assert result['recovering'] and result['before']['run_id'] == 'a' * 32
    assert len(journal.data['receipts']) == 1
    assert result['receipt']['run_id'] == 'b' * 32
    assert session.calls == ['claim', 'confirm']
