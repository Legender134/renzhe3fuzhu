"""Read three observed Arena challenges and claim their proved aggregate once."""
import json
import os
import re
import hashlib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .visual_flow import FlowStopped, MissingProof, MissingPreActionProof, RecognizerScope, StalePreAction, clamp_local_deadline, local_deadline


ROWS = {
    'coins': ('金币收集', r'拾取([1-9]\d{0,5})个忍币'),
    'weapon': ('武器大师', r'释放([1-9]\d{0,5})次武器技能'),
    'boss': ('击杀BOSS', r'消灭([1-9]\d{0,5})个BOSS'),
}
ROW_TYPES = {**ROWS, 'monsters': ('击杀怪物', r'消灭([1-9]\d{0,5})只怪物'),
             'ninjutsu': ('忍术达人', r'释放([1-9]\d{0,5})次忍术'),
             'score': ('勤学苦练', r'累计得分达到([1-9]\d{0,4})万')}
ROW_ORDERS = (list(ROWS), ['coins', 'weapon', 'monsters'],
              ['ninjutsu', 'score', 'monsters'], ['coins', 'score', 'boss'])
GUARDS = ('pve_navigation_friend_overlay', 'arena_daily_dialog_guard')
PENDING_FILE = 'arena-daily-pending.json'
CLAIM_FAST_FIELDS = ('coins_title', 'coins_value', 'score_title', 'score_value',
                     'boss_value', 'claim')


def _context(flow):
    journal = flow.journal
    if not all(callable(getattr(journal, name, None)) for name in
               ('current_day', 'record_diagnostic', 'record_receipt')):
        raise FlowStopped('竞技场挑战目标无法保存来源和实际画面，未操作。')
    active = journal.data.get('active_run')
    day = journal.current_day()
    if (not isinstance(active, dict) or active.get('state') != 'running'
            or active.get('day') != day
            or not re.fullmatch(r'[a-f0-9]{32}', str(active.get('run_id', '')))
            or 'arena' not in active.get('request', {}).get('tasks', [])):
        raise FlowStopped('竞技场挑战目标没有当前日期的有效运行来源。')
    return day, active['run_id']


def _safe(flow):
    if flow.cache.get('_arena_daily_safe') is True:
        flow.session.ready()
        return
    try:
        for name in GUARDS:
            flow.box(name)
            flow.session.ready()
            if flow.details[name].hit:
                raise FlowStopped('竞技场挑战目标出现危险弹窗或安全识别缺失，未操作。')
    except Exception:
        # An incomplete guard pass cannot retain a partial safety proof.
        for name in GUARDS:
            flow.cache.pop(name, None)
            flow.details.pop(name, None)
        raise
    # GuardedVisualFlow.capture clears this cache before every new image.
    # Only both successful negative proofs may be reused on that image.
    flow.cache['_arena_daily_safe'] = True


def _text(flow, node):
    if node == 'weapon_value':
        flow.box('arena_daily_weapon_value')  # Validates strict bool and box first.
        if flow.details['arena_daily_weapon_value'].hit is False:
            node = 'weapon_value_whole'
    return re.sub(r'\s+', '', flow.text('arena_daily_' + node)).upper()


def _state_hit(flow, node):
    box = flow.box('arena_daily_' + node)
    detail = flow.details['arena_daily_' + node]
    if detail.hit and box is None:
        raise FlowStopped('竞技场挑战行状态缺少有效识别区域。')
    return box is not None


def _target(ident, match):
    return int(match[1]) * (10000 if ident == 'score' else 1)


_TITLE_TO_IDENT = {title: ident for ident, (title, _) in ROW_TYPES.items()}
_STANDARD_SLOT_TYPES = (('coins', 'ninjutsu'), ('weapon', 'score'), ('boss', 'monsters'))


def _pinned_row_states(flow, ident, current, target):
    active = _state_hit(flow, ident + '_active')
    terminal = _state_hit(flow, ident + '_terminal')
    if ident == 'weapon' and target == 16:
        active = active or _state_hit(flow, 'weapon_tier16_active')
    if ident == 'score' and target == 35000000:
        active = active or _state_hit(flow, 'score_tier3500_active')
    if ident == 'score' and target == 20000000:
        active = active or _state_hit(flow, 'score_tier2000_active')
    if ident == 'monsters' and target == 1500:
        active = active or _state_hit(flow, 'monsters_tier1500_active')
        if current == target:
            active = active or _state_hit(flow, 'monsters_tier1500_claimable')
    if ident == 'ninjutsu' and target == 8:
        active = active or _state_hit(flow, 'ninjutsu_tier8_active')
        if current == target:
            active = active or _state_hit(flow, 'ninjutsu_tier8_claimable')
    if ident == 'ninjutsu' and target == 12:
        active = active or _state_hit(flow, 'ninjutsu_tier12_active')
        if current == target:
            active = active or _state_hit(flow, 'ninjutsu_tier12_claimable')
    if ident == 'monsters' and target == 2500:
        active = active or _state_hit(flow, 'monsters_tier2500_active')
        if current == target:
            active = active or _state_hit(flow, 'monsters_tier2500_claimable')
    if ident == 'coins' and target == 2000:
        active = active or _state_hit(flow, 'coins_tier2000_active')
        if current == target:
            active = active or _state_hit(flow, 'coins_tier2000_claimable')
            active = active or _state_hit(flow, 'coins_tier2000_claimable_focused')
    if ident == 'coins' and target == 4000:
        active = active or _state_hit(flow, 'coins_tier4000_active')
        if current == target:
            active = active or _state_hit(flow, 'coins_tier4000_claimable')
    if ident == 'boss' and target == 4:
        active = active or _state_hit(flow, 'boss_tier4_active')
        if current == target:
            active = active or _state_hit(flow, 'boss_tier4_claimable')
    if ident == 'boss' and target == 6:
        active = active or _state_hit(flow, 'boss_tier6_active')
    if ident == 'coins' and target in (2500, 4500):
        active = active or _state_hit(flow, 'coins_tier' + str(target) + '_active')
        if current == target:
            active = active or _state_hit(flow, 'coins_tier' + str(target) + '_claimable')
    return active, terminal


def _read_generic_slot(flow, slot_idx):
    slot = f'slot{slot_idx}_'
    observed_title = _text(flow, slot + 'title')
    ident = _TITLE_TO_IDENT.get(observed_title)
    if ident is None:
        raise FlowStopped('竞技场挑战行标题缺失或重叠，未操作。')
    title, pattern = ROW_TYPES[ident]
    goal = _text(flow, slot + 'goal')
    fraction = _text(flow, slot + 'value')
    match = re.fullmatch(pattern, goal)
    digits = 9 if ident == 'score' else 6
    progress = re.fullmatch(r'(\d{1,%d})/(\d{1,%d})' % (digits, digits), fraction)
    if (observed_title != title or not match or not progress
            or int(progress[2]) != _target(ident, match)
            or int(progress[1]) > _target(ident, match)):
        raise FlowStopped('竞技场挑战目标、进度或分母不完整：' + title)
    current, target = int(progress[1]), _target(ident, match)
    if ident in _STANDARD_SLOT_TYPES[slot_idx]:
        # Standard-slot type must still satisfy its pinned reward proofs (never bypass via generic slot).
        active, terminal = _pinned_row_states(flow, ident, current, target)
    else:
        active = _state_hit(flow, slot + 'active_arrow') or _state_hit(flow, slot + 'active_tier')
        if current == target:
            active = active or _state_hit(flow, slot + 'claimable_tier')
        terminal = _state_hit(flow, slot + 'terminal')
    if active == terminal or (terminal and current != target):
        raise FlowStopped('竞技场挑战行的活跃或已完成状态未知：' + title)
    state = 'terminal' if terminal else ('tier_claimable' if current == target else 'in_progress')
    return dict(id=ident, title=title, goal=goal, current=current, target=target, state=state)


def _rows(flow):
    _safe(flow)
    flow.require('arena_daily_page')
    result = []
    for slot_idx, choices in enumerate(_STANDARD_SLOT_TYPES):
        hits = [name for name in choices if flow.hit('arena_daily_' + name + '_title')]
        if len(hits) == 0 and flow.hit(f'arena_daily_slot{slot_idx}_title'):
            result.append(_read_generic_slot(flow, slot_idx))
            continue
        if len(hits) != 1:
            raise FlowStopped('竞技场挑战行标题缺失或重叠，未操作。')
        ident = hits[0]
        title, pattern = ROW_TYPES[ident]
        observed_title = _text(flow, ident + '_title')
        goal = _text(flow, ident + '_goal')
        fraction = _text(flow, ident + '_value')
        match = re.fullmatch(pattern, goal)
        digits = 9 if ident == 'score' else 6
        progress = re.fullmatch(r'(\d{1,%d})/(\d{1,%d})' % (digits, digits), fraction)
        if (observed_title != title or not match or not progress
                or int(progress[2]) != _target(ident, match)
                or int(progress[1]) > _target(ident, match)):
            raise FlowStopped('竞技场挑战目标、进度或分母不完整：' + title)
        current, target = int(progress[1]), _target(ident, match)
        active, terminal = _pinned_row_states(flow, ident, current, target)
        if active == terminal or (terminal and current != target):
            raise FlowStopped('竞技场挑战行的活跃或已完成状态未知：' + title)
        state = 'terminal' if terminal else ('tier_claimable' if current == target else 'in_progress')
        result.append(dict(id=ident, title=title, goal=goal, current=current,
                           target=target, state=state))
    if len(result) != 3 or len({row['id'] for row in result}) != 3:
        raise FlowStopped('竞技场挑战行组合重复或不完整，未操作。')
    return result


def _diagnostic(flow, phase):
    saved = flow.journal.record_diagnostic(flow.image)
    flow.evidence.append(dict(name='竞技场挑战观察', kind='diagnostic', success=False,
                              phase=phase, **saved))
    return saved


def _observation_ready(flow):
    flow.session.ready()
    if flow.now() - flow.captured_at > 3:
        raise RuntimeError('竞技场挑战只读截图已过期')


def read(flow, phase='before', *, historical=False):
    """Return two agreeing complete observations; no click or reward inference."""
    if phase not in ('before', 'after'):
        raise ValueError('未知竞技场挑战目标检查阶段')
    day, run_id = _context(flow)
    observations, diagnostics = [], []
    for index in range(2):
        flow.capture()
        try:
            if historical and (flow.hit('arena_daily_reward_title') or flow.hit('arena_daily_confirm')):
                raise FlowStopped('历史挑战记录仍有奖励弹窗，未导航或确认旧奖励。')
            rows = _rows(flow)
            # These two immutable observations issue no gesture. Every later
            # action still captures and proves its own frame within 1.7 s.
            _observation_ready(flow)
            if _context(flow) != (day, run_id):
                raise FlowStopped('竞技场挑战目标读取跨越日期或运行。')
        except (FlowStopped, RuntimeError):
            _diagnostic(flow, phase)
            raise
        diagnostics.append(_diagnostic(flow, phase))
        observations.append(rows)
        if index == 0:
            flow.pause()
    if observations[0] != observations[1]:
        raise FlowStopped('竞技场挑战目标两次完整读取不一致。')
    result = dict(name='玩法_arena_daily_objectives', kind='objective_check', success=True,
        phase=phase, day=day, run_id=run_id, objectives=rows,
        panel='周常挑战', reset_period='unverified',
        claimable_ids=[r['id'] for r in rows if r['state'] == 'tier_claimable'],
        all_terminal=all(r['state'] == 'terminal' for r in rows), diagnostics=diagnostics)
    flow.evidence.append(result)
    return result


def _path(flow):
    return Path(flow.journal.root) / PENDING_FILE


def _write(flow, pending, status):
    pending['status'] = status
    path = _path(flow)
    temp = path.with_suffix('.tmp')
    # A failed write prevents dispatch; any surviving attempted marker is
    # conservative. Never erase pending merely because an ACK was uncertain.
    with temp.open('w', encoding='utf-8') as stream:
        json.dump(pending, stream, ensure_ascii=False, separators=(',', ':'))
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, path)


def _load(flow):
    path = _path(flow)
    if not path.exists():
        return None
    try:
        value = json.loads(path.read_text('utf-8'))
        before = value['before']
        if (value['version'] != 1 or value['source'] != 'arena_daily'
                or value['source_run'] != before['run_id'] or value['day'] != before['day']
                or not re.fullmatch(r'[a-f0-9]{32}', value['source_run'])
                or value['status'] not in ('attempted', 'acknowledged', 'reward_observed', 'reward_saved',
                                            'confirm_attempted', 'completed')
                or len(before['objectives']) != 3
                or len({r['id'] for r in before['objectives']}) != 3
                or any(r['id'] not in ROW_TYPES for r in before['objectives'])
                or before['claimable_ids'] != [r['id'] for r in before['objectives']
                                              if r['state'] == 'tier_claimable']
                or not before['claimable_ids']):
            raise ValueError('unknown pending')
        for row in before['objectives']:
            title, pattern = ROW_TYPES[row['id']]
            match = re.fullmatch(pattern, row['goal'])
            if (row['title'] != title or not match or type(row['current']) is not int
                    or type(row['target']) is not int or row['target'] != _target(row['id'], match)
                    or not 0 <= row['current'] <= row['target']
                    or row['state'] not in ('in_progress', 'tier_claimable', 'terminal')
                    or (row['state'] != 'in_progress' and row['current'] != row['target'])
                    or (row['state'] == 'in_progress' and row['current'] == row['target'])):
                raise ValueError('invalid before row')
        current_day = _context(flow)[0]
        if (date.fromisoformat(value['day']).isoformat() != value['day']
                or value['day'] > current_day):
            raise ValueError('invalid pending day')
        if value['status'] in ('reward_observed', 'reward_saved', 'confirm_attempted', 'completed'):
            if ([item['name'] for item in value['items']] not in (['忍币', '铁锤'], ['竞技币'], ['铁锤'], ['忍币'], ['铁锤','忍币','竞技币'], ['铁锤','竞技币'], ['忍币','竞技币'])
                    or any(type(item['quantity']) is not int or item['quantity'] <= 0
                           for item in value['items'])
                    or not isinstance(value.get('prior_receipts'), list)
                    or any(not isinstance(path, str) for path in value['prior_receipts'])
                    or not re.fullmatch(r'[a-f0-9]{32}', str(value.get('receipt_run', '')))):
                raise ValueError('invalid saved reward')
        if (value['status'] in ('reward_saved', 'confirm_attempted', 'completed')
                and not isinstance(value.get('receipt'), dict)):
            raise ValueError('missing saved receipt')
        return value
    except (KeyError, TypeError, ValueError, OSError) as error:
        raise FlowStopped('竞技场挑战待确认记录未知或已跨日，未重新领取。') from error


def has_pending(flow):
    """Validate the dedicated marker without capturing or navigating anywhere."""
    flow.session.ready()
    _context(flow)
    pending = _load(flow)
    return (pending is not None and pending['day'] == _context(flow)[0]
            and pending['status'] != 'completed')


def _archive_historical(flow, pending):
    """Preserve exact old bytes before any new attempt can replace the marker."""
    raw = _path(flow).read_bytes()
    if json.loads(raw) != pending:
        raise FlowStopped('历史挑战记录发生变化，未覆盖。')
    directory = _path(flow).parent / 'arena-daily-history'
    directory.mkdir(exist_ok=True)
    destination = directory / (hashlib.sha256(raw).hexdigest() + '.json')
    if not destination.exists():
        temporary = destination.with_suffix('.tmp')
        with temporary.open('wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
    if destination.read_bytes() != raw:
        raise FlowStopped('历史挑战记录归档不完整，未领取。')
    return str(destination.relative_to(flow.journal.root))


def guard_historical_navigation(flow):
    pending = _load(flow)
    if pending is not None and pending['day'] < _context(flow)[0]:
        flow.capture()
        _safe(flow)
        if flow.hit('arena_daily_reward_title') or flow.hit('arena_daily_confirm'):
            raise FlowStopped('历史挑战记录仍有奖励弹窗，未导航或确认旧奖励。')


def wait_page(flow):
    """Wait only for the observed empty Arena shell to load its challenge panel."""
    day_run = _context(flow)
    end = clamp_local_deadline(flow, flow.now()+8)
    for _ in range(16):
        flow.session.ready()
        if flow.now() >= end or _context(flow) != day_run:
            raise FlowStopped('竞技场挑战加载等待超时或跨日，未操作。')
        flow.capture()
        _safe(flow)
        if flow.hit('arena_daily_reward_title') or flow.hit('arena_daily_confirm'):
            raise FlowStopped('竞技场加载时出现奖励弹窗，未操作。')
        if flow.hit('arena_daily_page'):
            return
        if flow.hit('arena_daily_first_run_page'):
            return False
        flow.require('arena_daily_arena_quiz','arena_daily_arena_shop')
        flow.pause()
    raise FlowStopped('竞技场挑战加载仍未完成，未操作。')


class _RewardOpening(FlowStopped):
    """The full reward shell is proved, but neither item identity has expanded."""


class _StaleRewardObservation(RuntimeError):
    """A read-only reward observation expired before any saving began."""


def _reward_fresh(flow, retry_stale=False):
    if not retry_stale:
        return flow.fresh_ready()
    try:
        flow.fresh_ready(pre_action=True)
    except StalePreAction as error:
        raise _StaleRewardObservation(str(error)) from error


def _reward_layout_hit(flow, name, shared):
    """Reuse only a below-threshold scan of an identical original OCR region."""
    pairs = {'reward_reverse_hammer_name': 'reward_coins_name',
             'reward_reverse_coins_name': 'reward_hammer_name'}
    if pairs.get(name) != shared:
        raise ValueError('未知竞技场奖励同区域判据')
    key = 'arena_daily_' + shared
    detail = flow.details.get(key)
    if (key in flow.cache and flow.cache[key] is None
            and getattr(detail, 'hit', None) is False
            and getattr(detail, 'algorithm', None) == 'OCR'
            and getattr(detail, 'filtered_results', None) == []):
        from math import isfinite
        values = getattr(detail, 'all_results', None)
        # A strict .8 original scan with no eligible detection cannot match
        # either exact name in this same ROI. Missing, malformed or eligible
        # results take the original alternative recognition, without repair.
        if (isinstance(values, list) and all(
                isinstance(getattr(value, 'text', None), str)
                and type(getattr(value, 'score', None)) in (float, int)
                and isfinite(value.score) and 0 <= value.score < .8
                for value in values)):
            flow.session.ready()
            return False
    return flow.hit('arena_daily_' + name)


def _reward(flow, retry_stale=False):
    _safe(flow)
    flow.require('arena_daily_reward_source')
    if _text(flow, 'reward_title') != '恭喜获得' or _text(flow, 'confirm') != '确定':
        raise FlowStopped('竞技场挑战聚合奖励标题或确认不完整。')
    # Exact names at the recorded layouts decide the form. Partial or
    # overlapping layouts cannot be mistaken for an allowed item combination.
    single = flow.hit('arena_daily_reward_single_name')
    coins_left = flow.hit('arena_daily_reward_coins_name')
    star_right = flow.hit('arena_daily_reward_hammer_star_name')
    coins_star = coins_left and star_right
    double = (coins_left or flow.hit('arena_daily_reward_hammer_name')) and not coins_star
    hammer_star = star_right and not coins_star
    reverse = (_reward_layout_hit(flow, 'reward_reverse_coins_name', 'reward_hammer_name')
               or (_reward_layout_hit(flow, 'reward_reverse_hammer_name', 'reward_coins_name')
                   and not star_right))
    if coins_star and any(flow.hit('arena_daily_reward_'+name) for name in
                         ('hammer_name','reverse_hammer_name','reverse_coins_name')):
        raise FlowStopped('竞技场挑战奖励布局身份重叠。')
    triple = (flow.hit('arena_daily_reward_triple_hammer_name')
              or flow.hit('arena_daily_reward_triple_star_name'))
    # The triple's central coin name shares the single-item region. Either
    # side item requires the complete triple, never a partial single receipt.
    if single and triple and _text(flow, 'reward_single_name') == '忍币':
        single = False
    if not any((single,double,triple,reverse,hammer_star,coins_star)):
        raise _RewardOpening('竞技场挑战完整奖励弹窗内物品尚未展开。')
    if sum((bool(single),bool(double),bool(triple),bool(reverse),bool(hammer_star),bool(coins_star))) != 1:
        raise FlowStopped('竞技场挑战奖励布局身份重叠。')
    items = []
    if single:
        name = _text(flow, 'reward_single_name')
        if name not in ('竞技币', '铁锤', '忍币'):
            raise FlowStopped('竞技场挑战单件奖励名称未知。')
        form = (('single', name),)
    elif triple:
        form = (('triple_hammer','铁锤'),('triple_coins','忍币'),('triple_star','竞技币'))
    elif coins_star:
        # Actual score/BOSS claim: left ninja coins and right competitive coins.
        # Both original name/quantity regions remain mandatory below.
        form = (('coins','忍币'),('hammer_star','竞技币'))
    elif hammer_star:
        form = (('reverse_hammer','铁锤'),('hammer_star','竞技币'))
    elif reverse:
        # Preserve the persisted two-item canonical order across layouts.
        form = (('reverse_coins','忍币'),('reverse_hammer','铁锤'))
    else:
        form = (('coins', '忍币'), ('hammer', '铁锤'))
    for ident, name in form:
        quantity = _text(flow, 'reward_' + ident + '_quantity')
        match = re.fullmatch(r'[X×]?([1-9]\d{0,8})', quantity)
        if _text(flow, 'reward_' + ident + '_name') != name or not match:
            raise FlowStopped('竞技场挑战聚合奖励名称或数量未知，未保存或确认。')
        items.append(dict(name=name, quantity=int(match[1])))
    _reward_fresh(flow, retry_stale)
    return items


def _reward_wait_ready(flow, end):
    flow.session.ready()
    if flow.now() >= end:
        raise FlowStopped('竞技场挑战奖励只读等待达到时限，未重新点击。')


def _await_reward(flow, first_frame=False, readings=1, retry_stale=False):
    start = flow.captured_at if first_frame else flow.now()
    end = clamp_local_deadline(flow, start + 8)
    expected, consecutive = None, 0
    for index in range(24):
        _reward_wait_ready(flow, end)
        if index or not first_frame:
            flow.capture()
        _safe(flow)
        try:
            items = None
            if flow.hit('arena_daily_reward_title') or flow.hit('arena_daily_confirm'):
                try:
                    items = _reward(flow, retry_stale=retry_stale)
                except (_RewardOpening, MissingProof):
                    pass  # Only the same complete Arena source may briefly fade in.
            if items is None:
                consecutive = 0
                flow.require('arena_daily_page')
                _reward_fresh(flow, retry_stale)
            else:
                if expected is not None and items != expected:
                    raise FlowStopped('竞技场挑战聚合奖励两帧数量改变。')
                expected = items
                consecutive += 1
                _reward_wait_ready(flow, end)
                if consecutive >= readings:
                    return items
        except _StaleRewardObservation:
            # Discard the expired frame and any previous pair count. Keep an
            # already fresh identity as a conflict check; saving has not begun.
            consecutive = 0
        _reward_wait_ready(flow, end)
        flow.pause()
    raise FlowStopped('竞技场挑战领取后未出现完整奖励，未重新点击。')


def _verify_after(before, after, *, allow_unclaimed_progress=False):
    for old, new in zip(before['objectives'], after['objectives']):
        if old['id'] != new['id']:
            raise FlowStopped('竞技场挑战领取后任务类型改变，保留证据。')
        if old['id'] in before['claimable_ids']:
            if not ((new['state'] == 'terminal' and new['target'] >= old['target'])
                    or new['target'] > old['target']):
                raise FlowStopped('竞技场挑战领取后没有已完成章或完整新档，未再次领取。')
        elif new != old:
            # A previously confirmed reward may be recovered after more play.
            # Only forward progress in the very same unclaimed tier is allowed;
            # a reset, changed target, claimed stamp or different row still stops.
            if (allow_unclaimed_progress and old['state'] == 'in_progress'
                    and new['state'] in ('in_progress', 'tier_claimable')
                    and new['current'] >= old['current']
                    and dict(new, current=old['current'], state=old['state']) == old):
                continue
            raise FlowStopped('竞技场挑战未领取行在确认后发生变化，保留证据。')


def _await_after(flow, items):
    # Acknowledged dismissal can still show the same reward while it fades.
    # Wait read-only on that exact source or the positively identified Arena
    # panel. Arbitrary pages never extend the wait, and confirm is not resent.
    end = clamp_local_deadline(flow, flow.now() + 8)
    for _ in range(24):
        _reward_wait_ready(flow, end)
        flow.capture()
        _safe(flow)
        if flow.hit('arena_daily_reward_title') or flow.hit('arena_daily_confirm'):
            try:
                observed = _reward(flow)
            except _RewardOpening:
                pass  # Synthetic-tested closing shell; confirmation is never resent.
            else:
                if observed != items:
                    raise FlowStopped('竞技场挑战确认后奖励身份发生变化。')
        else:
            flow.require('arena_daily_page')
            try:
                _rows(flow)
            except MissingProof:
                pass  # Only this proved panel may briefly lose a row to fading.
            else:
                _observation_ready(flow)  # Same complete, gesture-free rows as read().
                _reward_wait_ready(flow, end)
                return
        flow.fresh_ready()
        _reward_wait_ready(flow, end)
        flow.pause()
    raise FlowStopped('竞技场挑战确认后完整三行仍未稳定，未重发确认。')


def _receipt_valid(flow, receipt, pending):
    if not isinstance(receipt, dict) or receipt not in flow.journal.data.get('receipts', []):
        raise FlowStopped('竞技场挑战待确认回执不属于已持久化记录。')
    if not isinstance(receipt.get('path'), str):
        raise FlowStopped('竞技场挑战待确认回执路径无效。')
    path = Path(flow.journal.root) / receipt['path']
    if (receipt.get('task_id') != 'arena' or receipt.get('label') != 'reward'
            or receipt.get('run_id') != pending.get('receipt_run')
            or not path.resolve().is_relative_to(Path(flow.journal.root).resolve())
            or not path.is_file()):
        raise FlowStopped('竞技场挑战待确认回执文件缺失，未确认或重新领取。')


def _finish(flow, pending, evidence, recovering):
    # Recover the small crash interval after Journal saved the receipt but
    # before the dedicated marker learned its path. The source run and the
    # pre-save receipt set identify one existing receipt; ambiguity stops.
    if recovering and pending['status'] == 'reward_observed':
        candidates = [r for r in flow.journal.data.get('receipts', [])
                      if r.get('run_id') == pending['receipt_run'] and r.get('task_id') == 'arena'
                      and r.get('label') == 'reward' and r.get('path') not in pending['prior_receipts']]
        if len(candidates) > 1:
            raise FlowStopped('竞技场挑战持久回执来源有歧义，未新增回执或确认。')
        if candidates:
            _receipt_valid(flow, candidates[0], pending)
            pending['receipt'] = candidates[0]
            _write(flow, pending, 'reward_saved')
    if recovering:
        flow.capture()
        _safe(flow)
        if not flow.hit('arena_daily_reward_title') and not flow.hit('arena_daily_confirm'):
            _receipt_valid(flow, pending.get('receipt'), pending)
            _await_after(flow, pending['items'])
            after = read(flow, 'after')
            _verify_after(pending['before'], after,
                          allow_unclaimed_progress=pending['status'] == 'confirm_attempted')
            evidence.update(after=after, items=pending['items'], receipt=pending['receipt'])
            _write(flow, pending, 'completed')
            evidence.update(success=True, claimed_ids=pending['before']['claimable_ids'])
            return evidence
        if pending['status'] == 'confirm_attempted':
            raise FlowStopped('竞技场挑战确认已尝试且奖励仍在，未重发确认。')
        items = _await_reward(flow, first_frame=True,
                              readings=1 if pending.get('receipt') else 2,
                              retry_stale=not pending.get('receipt'))
    else:
        items = _await_reward(flow, readings=2, retry_stale=True)
    # Every new save requires two complete fresh observations of the same items.
    if pending.get('receipt'):
        _receipt_valid(flow, pending['receipt'], pending)
        if pending.get('items') != items:
            raise FlowStopped('竞技场挑战遗留奖励与持久回执数量不一致。')
    else:
        # _await_reward returned only after two matching complete fresh frames.
        flow.fresh_ready()
        if pending.get('items') is not None and pending['items'] != items:
            raise FlowStopped('竞技场挑战奖励与先前持久数量不一致。')
        pending.update(items=items, receipt_run=_context(flow)[1],
                       prior_receipts=[r['path'] for r in flow.journal.data.get('receipts', [])])
        _write(flow, pending, 'reward_observed')
        flow.fresh_ready()
        receipt = flow.journal.record_receipt('arena', flow.image, 'reward')
        pending.update(receipt=receipt, items=items)
        evidence.update(receipt=receipt, items=items)
        flow.evidence.append(dict(name='竞技场挑战聚合奖励', kind='reward', success=True,
                                  source_run=pending['source_run'], items=items, receipt=receipt))
        _write(flow, pending, 'reward_saved')
    evidence.update(items=items, receipt=pending['receipt'])

    def confirm_guard():
        if _context(flow)[0] != pending['day'] or _reward(flow) != items:
            raise FlowStopped('竞技场挑战确认前日期或完整奖励发生变化。')
        return 'safe'

    def confirming():
        _write(flow, pending, 'confirm_attempted')
        evidence['confirm_attempted'] = True

    if not flow.act('arena_daily_confirm', priority_guard=(confirm_guard, 'safe'), reserve=confirming):
        raise FlowStopped('竞技场挑战奖励确认未执行。')
    _await_after(flow, items)
    after = read(flow, 'after')
    _verify_after(pending['before'], after)
    evidence['after'] = after
    _write(flow, pending, 'completed')
    evidence.update(success=True, claimed_ids=pending['before']['claimable_ids'])
    return evidence


def _claim_row_call(flow, operation):
    """Use fixed-ROI row clones only for this uncommitted claim operation."""
    _context(flow)
    original = flow.recognize
    names = {'玩法_arena_daily_' + field: '玩法_arena_daily_claim_fast_' + field
             for field in CLAIM_FAST_FIELDS}

    def recognize(name, image):
        if name not in names:
            return original(name, image)
        detail = original(names[name], image)
        flow.session.ready()
        if type(getattr(detail, 'hit', None)) is not bool:
            raise FlowStopped('竞技场领取前字段识别未能执行，未操作。')
        # Misses use the original model on this same image. Ambiguous positive
        # text still goes through the original complete-row parser/equality.
        return original(name, image) if detail.hit is False else detail

    # No substituted proof survives this closed operation, including errors.
    with RecognizerScope(
        flow,
        recognize=recognize,
        clear_cache=False,
        invalidate_keys=tuple(name.removeprefix('玩法_') for name in names),
    ):
        return operation()


def _claim_action(flow, guard, attempting):
    """Replace only an uncommitted missing/stale claim frame, at most twice."""
    end = clamp_local_deadline(flow, flow.now() + 6)
    commit_started = False

    def safe():
        result = guard()  # Original complete three rows and four guards, once per new frame.
        flow.session.ready()
        return result

    def commit():
        nonlocal commit_started
        flow.session.ready()
        commit_started = True  # Before the atomic marker writer, including its failures.
        attempting()

    # A local proof window must not trip BridgeSession's irreversible total
    # budget latch. Keep its original checks first, including gesture checks.
    with local_deadline(flow, end, '竞技场挑战领取前重新取帧达到时限，未再次尝试。'):
        for attempt in range(3):
            flow.session.ready()
            try:
                return flow.act('arena_daily_claim', priority_guard=(safe, 'safe'), reserve=commit)
            except (MissingPreActionProof, StalePreAction):
                flow.evidence.append(dict(name='竞技场领取前取帧耗时', kind='arena_claim_frame_timing',
                    success=False, attempt=attempt + 1, epoch=flow.frame_epoch,
                    age_ms=round((flow.now()-flow.captured_at)*1000, 1),
                    capture_ms=flow.capture_ms, recognition_ms=dict(flow.frame_timings)))
                if commit_started or flow.frame_consumed or attempt == 2:
                    raise
                flow.session.ready()
                flow.pause()


def _observed_score_target_reset(historical,current,prior,source,run_id):
    """Only the recorded 20M-to-10M panel replacement, in this active run."""
    before=historical['before']
    old=before['objectives']
    fresh=current['objectives']
    return (historical['status']=='completed' and source==run_id
        and [r['id'] for r in old]==['ninjutsu','score','monsters']
        and before['claimable_ids']==['ninjutsu','score']
        and [r['target'] for r in old]==[12,20000000,2500]
        and old[1]['state']=='tier_claimable' and old[1]['current']==20000000
        and [r['id'] for r in fresh]==['coins','score','boss']
        and [r['target'] for r in fresh]==[1000,10000000,2]
        and prior['score']['state']=='in_progress'
        and 0<=prior['score']['current']<10000000)


def _prior_archived_score_reset(flow,historical,current,prior,source,observation):
    """Reuse only a finished run's already archived, exact 20M-to-10M proof."""
    day,run_id=_context(flow)
    if source==run_id or not _observed_score_target_reset(historical,current,prior,run_id,run_id):
        return False
    root=Path(flow.journal.root).resolve()
    runs=[r for r in flow.journal.data.get('recent_runs',[]) if r.get('run_id')==source]
    if len(runs)!=1:return False
    run=runs[0]
    if (run.get('day')!=day or run.get('state') not in ('finished','failed')
            or 'arena' not in run.get('request',{}).get('tasks',[])):
        return False
    flow.session.ready()
    try:
        started=datetime.fromisoformat(run['started_at'])
        finished=datetime.fromisoformat(run['finished_at'])
        active_started=datetime.fromisoformat(flow.journal.data['active_run']['started_at'])
        if any(d.tzinfo is None for d in (started,finished,active_started)) or not started<finished<=active_started:
            return False
        local=timezone(timedelta(hours=8))
        if any((d.astimezone(local)-timedelta(hours=5)).date().isoformat()!=day
               for d in (started,finished,active_started)):
            return False
        if (observation.get('phase')!='before' or observation.get('claimable_ids')!=[]
                or observation.get('all_terminal') is not False
                or observation.get('panel')!='周常挑战'):
            return False
        diagnostics=observation.get('diagnostics',[])
        if len(diagnostics)!=2:return False
        stamps=[]
        for saved in diagnostics:
            if (saved.get('synthetic') is not None
                    or not re.fullmatch('diagnostics/'+source+r'-[a-f0-9]{32}\.png',str(saved.get('path','')))):
                return False
            stamp=datetime.fromisoformat(saved['created_at'])
            if stamp.tzinfo is None or not started<=stamp<=finished:return False
            stamps.append(stamp)
        if not stamps[0]<stamps[1]:return False
        raw=_path(flow).read_bytes()
        if json.loads(raw)!=historical:return False
        archive='arena-daily-history/'+hashlib.sha256(raw).hexdigest()+'.json'
        if (root/archive).read_bytes()!=raw:return False
        matches=[]
        for result in run.get('results',[]):
            if result.get('id')!='arena':continue
            evidence=result.get('evidence',[])
            if observation not in evidence:continue
            index=evidence.index(observation)
            matches.extend(row for row in evidence[index+1:] if (
                row.get('kind')=='historical_pending' and row.get('success') is False
                and row.get('source_run')==historical['source_run'] and row.get('day')==historical['day']
                and row.get('status')=='completed' and row.get('superseded') is True
                and row.get('counter_reset') is True and row.get('archive')==archive
                and row.get('cycle_observation_run')==source))
        valid=len(matches)==1
    except (KeyError,TypeError,ValueError,OSError):
        return False
    flow.session.ready()
    return valid


def _observed_replaced_cycle(flow,historical,current):
    """A changed panel plus a saved lower shared counter proves a new cycle.

    Old same-tier claims remain blocked. Prior observations are bookkeeping
    evidence only; the new claim still re-proves all current rows before input.
    """
    order=[row['id'] for row in current['objectives']]
    if order==[row['id'] for row in historical['before']['objectives']]:return None
    old={row['id']:row for row in historical['before']['objectives']
         if row['id'] in historical['before']['claimable_ids']}
    shared=set(old)&set(order)
    if not shared:return None
    day,run_id=_context(flow)
    sources=[(run_id,flow.evidence)]
    for run in flow.journal.data.get('recent_runs',[]):
        if run.get('day')==day:
            sources.extend((run.get('run_id'),result.get('evidence',[]))
                for result in run.get('results',[]) if result.get('id')=='arena')
    root=Path(flow.journal.root).resolve()
    for source,observations in sources:
        if not isinstance(source,str) or not re.fullmatch(r'[a-f0-9]{32}',source):continue
        for observation in observations:
            if (observation.get('name')!='玩法_arena_daily_objectives'
                    or observation.get('kind')!='objective_check' or observation.get('success') is not True
                    or observation.get('day')!=day or observation.get('run_id')!=source):continue
            rows=observation.get('objectives',[])
            if [r.get('id') for r in rows]!=order:continue
            if any(type(r.get('current')) is not int or not 0<=r['current']<r.get('target',0)
                   or r.get('state')!='in_progress'
                   or any(r.get(k)!=fresh[k] for k in ('id','title','goal','target'))
                   or r['current']>fresh['current']
                   for r,fresh in zip(rows,current['objectives'])):continue
            prior={row['id']:row for row in rows}
            same_target=all(prior[k]['target']==old[k]['target'] and prior[k]['current']<old[k]['current']
                            for k in shared)
            score_reset=(_observed_score_target_reset(historical,current,prior,source,run_id)
                or _prior_archived_score_reset(flow,historical,current,prior,source,observation))
            if not (same_target or score_reset):continue
            diagnostics=observation.get('diagnostics',[])
            if len(diagnostics)!=2 or len({d.get('path') for d in diagnostics})!=2:continue
            valid=True
            for saved in diagnostics:
                path=root/str(saved.get('path',''))
                if score_reset and (saved.get('synthetic') is not None
                        or Path(str(saved.get('path',''))).parts[:1]!=('diagnostics',)
                        or not path.name.startswith(source+'-') or path.suffix!='.png'):
                    valid=False;break
                if (saved.get('run_id')!=source or not path.resolve().is_relative_to(root)
                        or not path.is_file()
                        or hashlib.sha256(path.read_bytes()).hexdigest()!=saved.get('sha256')):
                    valid=False;break
                if score_reset and not path.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'):
                    valid=False;break
            if valid:return source
    return None


def claim(flow):
    """One proved claim attempt, persisted before dispatch; pending only resumes."""
    day, run_id = _context(flow)
    pending = _load(flow)
    historical = pending if pending is not None and pending['day'] < day else None
    if historical is not None:
        before = read(flow, historical=True)
        # The date alone proves nothing about a weekly reset. A stable lower
        # tier, or a previously full counter now in progress at the same tier,
        # distinguishes a new cycle from the old claim. Preserve the original
        # record before allowing this cycle's claim to replace its marker.
        advanced = all(
            new['id'] == old['id'] and (new['target'] > old['target'] or
            (new['state'] == 'terminal' and new['target'] >= old['target']))
            for old, new in zip(historical['before']['objectives'], before['objectives'])
            if old['id'] in historical['before']['claimable_ids'])
        reset_or_advanced = all(
            new['id'] == old['id'] and (new['target'] != old['target'] or
            new['state'] == 'terminal' or
            (new['state'] == 'in_progress' and new['current'] < old['current']))
            for old, new in zip(historical['before']['objectives'], before['objectives'])
            if old['id'] in historical['before']['claimable_ids'])
        observed_cycle=_observed_replaced_cycle(flow,historical,before)
        superseded = advanced or (bool(before['claimable_ids']) and reset_or_advanced) or bool(observed_cycle)
        if before['claimable_ids'] and not superseded:
            raise FlowStopped('历史挑战档位尚未证明已完成或升档，保留记录，未重复领取。')
        history_path = _archive_historical(flow, historical) if superseded else None
        flow.evidence.append(dict(name='竞技场历史挑战记录',kind='historical_pending',
            success=False,source_run=historical['source_run'],day=historical['day'],
            status=historical['status'],superseded=superseded,archive=history_path,
            counter_reset=superseded and not advanced,cycle_observation_run=observed_cycle))
        if not before['claimable_ids']:
            return dict(name='竞技场挑战领取',kind='arena_daily_claim',success=True,
                day=day,run_id=run_id,before=before,after=before,claimed_ids=[],
                claim_attempted=False,claim_acknowledged=False,confirm_attempted=False,recovering=False)
        pending = None
    recovering = pending is not None and pending['status'] != 'completed'
    if historical is None:
        before = pending['before'] if recovering else read(flow)
    if (pending is not None and not recovering and before['claimable_ids']
            and before['objectives'] == pending['before']['objectives']):
        raise FlowStopped('竞技场挑战这组三行领取已完成，未重新领取旧档。')
    evidence = dict(name='竞技场挑战领取', kind='arena_daily_claim', success=False,
                    day=day, run_id=run_id, before=before, claimed_ids=[],
                    claim_attempted=False, claim_acknowledged=False,
                    confirm_attempted=False, recovering=recovering)
    flow.evidence.append(evidence)
    if not recovering and not before['claimable_ids']:
        evidence.update(success=True, after=before)
        return evidence
    try:
        if not recovering:
            pending = dict(version=1, source='arena_daily', day=day, source_run=run_id,
                           before=before, receipt=None, status='attempted')

            def claim_guard():
                if _context(flow) != (day, run_id) or _rows(flow) != before['objectives']:
                    raise FlowStopped('竞技场挑战领取前完整三行发生变化，未点击。')
                return 'safe'

            def attempting():
                _write(flow, pending, 'attempted')
                evidence['claim_attempted'] = True

            operation = lambda: _claim_action(flow, claim_guard, attempting)
            if [row['id'] for row in before['objectives']] == ['coins', 'score', 'boss']:
                operation = lambda: _claim_row_call(flow, lambda: _claim_action(flow, claim_guard, attempting))
            if not operation():
                raise FlowStopped('竞技场挑战领取未执行。')
            evidence['claim_acknowledged'] = True
            _write(flow, pending, 'acknowledged')
        return _finish(flow, pending, evidence, recovering)
    except (FlowStopped, RuntimeError, OSError):
        if flow.image is not None:
            _diagnostic(flow, 'pending')
        raise
