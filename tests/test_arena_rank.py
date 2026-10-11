from copy import deepcopy
from types import SimpleNamespace

import pytest

from ninja_daily.visual_flow import FlowStopped, GuardedVisualFlow


class Journal:
    def __init__(self, root):
        self.root = root
        self.data = {'active_run': {'run_id': 'a' * 32, 'day': '2026-09-09',
            'state': 'running', 'request': {'tasks': ['arena']}}, 'receipts': []}
        self.diagnostics = []

    def current_day(self): return '2026-09-09'

    def record_diagnostic(self, image):
        row = {'path': 'diagnostics/%d.png' % len(self.diagnostics),
               'run_id': self.data['active_run']['run_id']}
        self.diagnostics.append((deepcopy(image), row))
        return row

    def record_receipt(self, task, image, label):
        assert task == 'arena' and label == 'reward'
        row = {'path': 'receipts/%d.png' % len(self.data['receipts']),
               'run_id': self.data['active_run']['run_id'], 'task_id': task, 'label': label}
        self.data['receipts'].append(row)
        target = self.root / row['path']; target.parent.mkdir(exist_ok=True)
        target.write_bytes(b'rank-reward')
        return row


class Session:
    def __init__(self):
        self.scene = 'lobby'; self.calls = []; self.clock = 0; self.captures = 0
        self.cancelled = False; self.frame_hook = None; self.recognition_hook = None
        page = {'arena_rank_page': True, 'arena_rank_label': '当前排名奖励'}
        self.scenes = {
            'lobby': dict(page, arena_rank_claim_text='现在点击领取!', arena_rank_claimable=True),
            'modal': dict(page, arena_rank_modal=True, arena_rank_modal_source=True,
                arena_rank_modal_title='排名奖励',
                arena_rank_modal_rank='第38名排名奖励!', arena_rank_modal_weekday='周二',
                arena_rank_modal_row_amount='×1515', arena_rank_modal_total_text='领取',
                arena_rank_modal_total_amount='×1515'),
            'reward': dict(page, arena_rank_reward=True, arena_rank_reward_source=True,
                arena_rank_reward_title='恭喜获得',
                arena_rank_reward_name='竞技币', arena_rank_reward_amount='×1515',
                arena_rank_confirm='确定'),
            'after': dict(page, arena_rank_cooldown=True,
                arena_rank_cooldown_amount='×1510', arena_rank_cooldown_timer='07小时41分'),
        }

    def ready(self, gesture=False):
        if self.cancelled: raise RuntimeError('cancelled')

    def capture(self):
        self.ready(); self.captures += 1
        if self.frame_hook: self.frame_hook(self)
        return deepcopy(self.scenes[self.scene])

    def recognize(self, name, image):
        node = name.removeprefix('玩法_')
        if self.recognition_hook:
            value = self.recognition_hook(self, node, image)
            if value is not None: return value
        value = image.get(node)
        if node.startswith('pve_navigation_'):
            return SimpleNamespace(hit=bool(value), box=None, filtered_results=[])
        hit = value is not None and value is not False
        boxes = {'arena_rank_claimable': (1050, 415, 155, 55),
                 'arena_rank_modal': (510, 545, 290, 75),
                 'arena_rank_reward': (600, 620, 80, 45)}
        box = boxes.get(node, (500, 100, 40, 30)) if hit else None
        values = value if isinstance(value, list) else [value]
        return SimpleNamespace(hit=hit, box=box,
            filtered_results=[SimpleNamespace(text=str(v)) for v in values] if hit else [])

    def click(self, x, y):
        mapping = {'lobby': ('open', 'modal'), 'modal': ('claim', 'reward'),
                   'reward': ('confirm', 'after')}
        if self.scene not in mapping: raise AssertionError(('unexpected click', self.scene, x, y))
        action, target = mapping[self.scene]; self.calls.append(action); self.scene = target
        return True

    def pause(self): self.clock += .4
    def block_gestures(self, reason): self.cancelled = True


def make(tmp_path):
    session, journal = Session(), Journal(tmp_path)
    flow = GuardedVisualFlow(session, session.recognize, journal=journal,
        now=lambda: session.clock, pause=session.pause)
    return session, flow, journal


def inspect(flow):
    from ninja_daily.arena_rank import inspect
    return inspect(flow)


def claim(flow):
    from ninja_daily.arena_rank import claim
    return claim(flow)


@pytest.mark.parametrize('scene,state,amount', [('lobby', 'claimable', None), ('after', 'cooldown', 1510)])
def test_two_fresh_agreeing_reads_distinguish_claimable_and_cooldown(tmp_path, scene, state, amount):
    session, flow, journal = make(tmp_path); session.scene = scene
    result = inspect(flow)
    assert result['state'] == state and result.get('amount') == amount
    assert len(result['diagnostics']) == 2 and not session.calls and not journal.data['receipts']


def test_full_single_row_claim_persists_receipt_confirms_and_reads_cooldown(tmp_path):
    session, flow, journal = make(tmp_path)
    result = claim(flow)
    assert session.calls == ['open', 'claim', 'confirm']
    assert result['success'] and result['rank'] == 38 and result['weekday'] == '周二'
    assert result['items'] == [{'name': '竞技币', 'quantity': 1515}]
    assert result['after']['state'] == 'cooldown' and result['after']['amount'] == 1510
    assert len(journal.data['receipts']) == 1


def test_cooldown_is_read_only_even_with_zero_budget(tmp_path):
    session, flow, journal = make(tmp_path); session.scene = 'after'
    result = claim(flow)
    assert result['success'] and not result['claimed']
    assert not session.calls and not journal.data['receipts']


@pytest.mark.parametrize('node', ['page', 'label', 'claim_text'])
def test_incomplete_claimable_source_never_writes_pending_or_clicks(tmp_path, node):
    session, flow, journal = make(tmp_path)
    session.scenes['lobby'].pop('arena_rank_' + node)
    with pytest.raises(FlowStopped): claim(flow)
    assert not session.calls and not journal.data['receipts']
    assert not (tmp_path / 'arena-rank-pending.json').exists()


@pytest.mark.parametrize('node', ['modal_source', 'modal_title', 'modal_rank', 'modal_weekday',
    'modal_row_amount', 'modal_total_text', 'modal_total_amount'])
def test_incomplete_or_ambiguous_modal_never_claims(tmp_path, node):
    session, flow, journal = make(tmp_path)
    session.scenes['modal'].pop('arena_rank_' + node)
    with pytest.raises(FlowStopped): claim(flow)
    assert session.calls == ['open'] and not journal.data['receipts']


@pytest.mark.parametrize('rank', [['第38名排名奖励!', '第39名排名奖励!'], '第0名排名奖励!',
                                  '第38名排名奖励!\n第39名排名奖励!'])
def test_multirow_or_invalid_rank_is_unknown(tmp_path, rank):
    session, flow, journal = make(tmp_path)
    session.scenes['modal']['arena_rank_modal_rank'] = rank
    with pytest.raises(FlowStopped): claim(flow)
    assert session.calls == ['open'] and not journal.data['receipts']


def test_modal_row_and_total_amount_must_match(tmp_path):
    session, flow, journal = make(tmp_path)
    session.scenes['modal']['arena_rank_modal_total_amount'] = '×1514'
    with pytest.raises(FlowStopped): claim(flow)
    assert session.calls == ['open'] and not journal.data['receipts']


@pytest.mark.parametrize('node', ['reward_source', 'reward_title', 'reward_name', 'reward_amount', 'confirm'])
def test_incomplete_reward_never_saves_or_confirms(tmp_path, node):
    session, flow, journal = make(tmp_path)
    session.scenes['reward'].pop('arena_rank_' + node)
    with pytest.raises(FlowStopped): claim(flow)
    assert session.calls == ['open', 'claim'] and not journal.data['receipts']


def test_reward_amount_must_equal_modal_before_receipt(tmp_path):
    session, flow, journal = make(tmp_path)
    session.scenes['reward']['arena_rank_reward_amount'] = '×1514'
    with pytest.raises(FlowStopped): claim(flow)
    assert session.calls == ['open', 'claim'] and not journal.data['receipts']


@pytest.mark.parametrize('guard', ['pve_navigation_friend_overlay', 'arena_rank_dialog_guard'])
def test_danger_guard_stops_before_any_click(tmp_path, guard):
    session, flow, journal = make(tmp_path)
    def danger(s, node, image):
        if node == guard:
            return SimpleNamespace(hit=True, box=None, filtered_results=[])
    session.recognition_hook = danger
    with pytest.raises(FlowStopped): claim(flow)
    assert not session.calls and not journal.data['receipts']


def test_restart_after_journal_write_marker_gap_reuses_cross_run_receipt(tmp_path, monkeypatch):
    from ninja_daily import arena_rank
    session, flow, journal = make(tmp_path)
    original = arena_rank._write
    def fail_saved(f, pending, status):
        if status == 'reward_saved': raise OSError('marker crash')
        return original(f, pending, status)
    monkeypatch.setattr(arena_rank, '_write', fail_saved)
    with pytest.raises(OSError, match='marker crash'): claim(flow)
    assert len(journal.data['receipts']) == 1 and session.calls == ['open', 'claim']
    monkeypatch.setattr(arena_rank, '_write', original)
    journal.data['active_run']['run_id'] = 'b' * 32
    result = claim(GuardedVisualFlow(session, session.recognize, journal=journal,
        now=lambda: session.clock, pause=session.pause))
    assert result['success'] and session.calls == ['open', 'claim', 'confirm']
    assert len(journal.data['receipts']) == 1


def test_restart_after_claim_attempt_never_repeats_claim(tmp_path, monkeypatch):
    from ninja_daily import arena_rank
    session, flow, journal = make(tmp_path)
    original = arena_rank._write
    def fail_ack(f, pending, status):
        if status == 'claim_acknowledged': raise OSError('ack marker crash')
        return original(f, pending, status)
    monkeypatch.setattr(arena_rank, '_write', fail_ack)
    with pytest.raises(OSError, match='ack marker crash'): claim(flow)
    assert session.calls == ['open', 'claim'] and not journal.data['receipts']
    monkeypatch.setattr(arena_rank, '_write', original)
    result = claim(GuardedVisualFlow(session, session.recognize, journal=journal,
        now=lambda: session.clock, pause=session.pause))
    assert result['success'] and session.calls == ['open', 'claim', 'confirm']
    assert len(journal.data['receipts']) == 1


def test_restart_after_confirm_attempt_never_repeats_confirm(tmp_path, monkeypatch):
    from ninja_daily import arena_rank
    session, flow, journal = make(tmp_path)
    original = arena_rank._write
    def fail_complete(f, pending, status):
        if status == 'completed': raise OSError('completion marker crash')
        return original(f, pending, status)
    monkeypatch.setattr(arena_rank, '_write', fail_complete)
    with pytest.raises(OSError, match='completion marker crash'): claim(flow)
    assert session.calls == ['open', 'claim', 'confirm'] and len(journal.data['receipts']) == 1
    monkeypatch.setattr(arena_rank, '_write', original)
    result = claim(GuardedVisualFlow(session, session.recognize, journal=journal,
        now=lambda: session.clock, pause=session.pause))
    assert result['success'] and session.calls == ['open', 'claim', 'confirm']
    assert len(journal.data['receipts']) == 1


def test_completed_marker_from_previous_day_does_not_block_new_read(tmp_path):
    session, flow, journal = make(tmp_path)
    claim(flow)
    marker = tmp_path / 'arena-rank-pending.json'
    import json
    data = json.loads(marker.read_text('utf-8')); data['day'] = '2026-09-08'
    marker.write_text(json.dumps(data, ensure_ascii=False), 'utf-8')
    session.scene = 'after'; session.calls.clear(); journal.data['receipts'].clear()
    result = claim(GuardedVisualFlow(session, session.recognize, journal=journal,
        now=lambda: session.clock, pause=session.pause))
    assert result['success'] and not result['claimed'] and not session.calls


def test_confirm_fade_repeats_exact_reward_then_reads_two_cooldown_frames(tmp_path):
    session, flow, journal = make(tmp_path)
    original = session.capture
    fade = {'left': 2}
    def capture():
        if session.scene == 'after' and fade['left']:
            fade['left'] -= 1; session.captures += 1
            return deepcopy(session.scenes['reward'])
        return original()
    session.capture = capture
    result = claim(flow)
    assert result['success'] and fade['left'] == 0
    assert session.calls == ['open', 'claim', 'confirm'] and len(journal.data['receipts']) == 1


def test_restart_confirm_attempted_waits_reward_fade_without_reconfirm(tmp_path, monkeypatch):
    from ninja_daily import arena_rank
    session, flow, journal = make(tmp_path)
    original_write = arena_rank._write
    def fail_complete(f, pending, status):
        if status == 'completed': raise OSError('completion marker crash')
        return original_write(f, pending, status)
    monkeypatch.setattr(arena_rank, '_write', fail_complete)
    with pytest.raises(OSError, match='completion marker crash'): claim(flow)
    monkeypatch.setattr(arena_rank, '_write', original_write)
    session.scene = 'reward'
    original_capture = session.capture
    fade = {'left': 2}
    def capture():
        if fade['left']:
            fade['left'] -= 1
            if not fade['left']: session.scene = 'after'
            return deepcopy(session.scenes['reward'])
        return original_capture()
    session.capture = capture
    result = claim(GuardedVisualFlow(session, session.recognize, journal=journal,
        now=lambda: session.clock, pause=session.pause))
    assert result['success'] and session.calls == ['open', 'claim', 'confirm']
    assert len(journal.data['receipts']) == 1


def test_local_eight_second_wait_rejects_late_success(tmp_path):
    from ninja_daily.arena_rank import _await_two
    session, flow, journal = make(tmp_path)
    calls = {'count': 0}
    def late(current):
        calls['count'] += 1
        session.clock += 8.1
        return {'ok': True}
    with pytest.raises(FlowStopped, match='稳定'):
        _await_two(flow, late, ('arena_rank_page',), '测试')
    assert calls['count'] == 1


def test_cooldown_second_success_after_local_deadline_is_rejected(tmp_path, monkeypatch):
    from ninja_daily import arena_rank
    session, flow, journal = make(tmp_path); session.scene = 'after'
    original = arena_rank._state
    calls = {'count': 0}
    def late_second(current, **kwargs):
        result = original(current, **kwargs); calls['count'] += 1
        if calls['count'] == 2: session.clock += 8.1
        return result
    monkeypatch.setattr(arena_rank, '_state', late_second)
    with pytest.raises(FlowStopped, match='有界等待'):
        arena_rank._await_cooldown(flow, {'day': '2026-09-09'},
                                   {'name': '竞技币', 'quantity': 1515})
    assert calls['count'] == 2


def test_same_frame_safe_guard_set_is_evaluated_once(tmp_path):
    from ninja_daily import arena_rank
    session, flow, journal = make(tmp_path)
    calls = []
    original = session.recognize
    def counted(name, image):
        calls.append(name)
        return original(name, image)
    flow.recognize = counted
    flow.capture(); arena_rank._safe(flow); arena_rank._safe(flow)
    assert calls == ['玩法_' + name for name in arena_rank.GUARDS]


def test_full_claim_reuses_leaf_proofs_without_composite_reanalysis(tmp_path):
    from collections import Counter
    session, flow, journal = make(tmp_path)
    calls = []
    original = session.recognize
    def counted(name, image):
        calls.append((flow.frame_epoch, name.removeprefix('玩法_')))
        return original(name, image)
    flow.recognize = counted
    assert claim(flow)['success']
    names = {name for epoch, name in calls}
    assert not {'arena_rank_claimable', 'arena_rank_modal', 'arena_rank_reward'} & names
    assert max(Counter(calls).values()) == 1
    assert session.calls == ['open', 'claim', 'confirm']


def test_claim_text_and_cooldown_timer_on_same_frame_are_unknown(tmp_path):
    session, flow, journal = make(tmp_path)
    session.scenes['lobby'].update(arena_rank_cooldown=True,
        arena_rank_cooldown_amount='×1510', arena_rank_cooldown_timer='07小时41分')
    with pytest.raises(FlowStopped, match='状态未知'):
        inspect(flow)
    assert not session.calls


def test_modal_source_can_bridge_one_incomplete_transition_frame(tmp_path):
    session, flow, journal = make(tmp_path)
    original = session.capture
    bridged = {'modal': False, 'reward': False}
    def capture():
        image = original()
        if session.scene in bridged and not bridged[session.scene]:
            bridged[session.scene] = True
            return {'arena_rank_modal_source': True}
        return image
    session.capture = capture
    result = claim(flow)
    assert result['success'] and bridged == {'modal': True, 'reward': True}
    assert session.calls == ['open', 'claim', 'confirm']
