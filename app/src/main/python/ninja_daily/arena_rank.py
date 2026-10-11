"""Inspect and claim one proved Arena ranking reward without replaying input."""
import json
import os
import re
from pathlib import Path

from .visual_flow import FlowStopped, MissingProof


PENDING_FILE = 'arena-rank-pending.json'
GUARDS = ('pve_navigation_friend_overlay', 'arena_rank_dialog_guard')
STATUSES = ('open_attempted', 'open_acknowledged', 'modal_observed',
            'claim_attempted', 'claim_acknowledged', 'reward_observed',
            'reward_saved', 'confirm_attempted', 'completed')


def _context(flow):
    journal = flow.journal
    if not all(callable(getattr(journal, name, None)) for name in
               ('current_day', 'record_diagnostic', 'record_receipt')):
        raise FlowStopped('竞技场排名奖励无法保存来源和实际画面，未操作。')
    active = journal.data.get('active_run')
    day = journal.current_day()
    if (not isinstance(active, dict) or active.get('state') != 'running'
            or active.get('day') != day
            or not re.fullmatch(r'[a-f0-9]{32}', str(active.get('run_id', '')))
            or 'arena' not in active.get('request', {}).get('tasks', [])):
        raise FlowStopped('竞技场排名奖励没有当前日期的有效运行来源。')
    return day, active['run_id']


def _safe(flow):
    # GuardedVisualFlow clears cache on every capture. A successful marker is
    # therefore valid only for this immutable frame; failures are never saved.
    if flow.cache.get('_arena_rank_safe') is True:
        return
    for name in GUARDS:
        detail = flow.recognize('玩法_' + name, flow.image)
        flow.session.ready()
        if type(getattr(detail, 'hit', None)) is not bool or detail.hit:
            raise FlowStopped('竞技场排名奖励出现危险弹窗或安全识别缺失，未操作。')
    flow.cache['_arena_rank_safe'] = True


def _text(flow, node):
    return re.sub(r'\s+', '', flow.text('arena_rank_' + node)).upper()


def _amount(text):
    match = re.fullmatch(r'[X×]([1-9]\d{0,8})', text)
    if not match:
        raise FlowStopped('竞技场排名奖励数量未知。')
    return int(match[1])


def _cooldown_interval(timer):
    match=re.fullmatch(r'(\d{2})小时([0-5]\d)([分秒])',timer)
    if not match:
        raise FlowStopped('竞技场排名奖励冷却时间未知。')
    seconds=int(match[1])*3600+int(match[2])*(60 if match[3]=='分' else 1)
    if seconds<=0:
        raise FlowStopped('竞技场排名奖励冷却时间已到，需重新观察。')
    # Minute text omits the seconds. At zero minutes the observed game uses
    # hours + seconds instead; retain that precision when comparing frames.
    return seconds,seconds+(59 if match[3]=='分' else 0)


def _same_state(before,after,elapsed):
    if before.get('state')!='cooldown' or after.get('state')!='cooldown':
        return before==after
    if before['amount']!=after['amount'] or elapsed<0:return False
    first=_cooldown_interval(before['timer']);second=_cooldown_interval(after['timer'])
    # Only an ordinary countdown within the observed elapsed time agrees.
    # State/amount changes, increases and implausible jumps remain unknown.
    return second[0]<=first[1] and first[0]-second[1]<=elapsed+1


def _state(flow, *, readonly=False):
    _safe(flow)
    flow.require('arena_rank_page')
    layouts=[suffix for suffix in ('','_middle','_scrolled') if flow.hit('arena_rank_label'+suffix)]
    if len(layouts)!=1:
        raise FlowStopped('竞技场排名奖励行位置未知或不唯一。')
    suffix=layouts[0]
    flow.cache['_arena_rank_row_suffix']=suffix
    if _text(flow, 'label'+suffix) != '当前排名奖励':
        raise FlowStopped('竞技场排名奖励行身份未知。')
    claimable = flow.hit('arena_rank_claim_text'+suffix)
    cooldown = flow.hit('arena_rank_cooldown_timer'+suffix)
    if claimable == cooldown:
        raise FlowStopped('竞技场排名奖励可领取或冷却状态未知。')
    if claimable:
        if _text(flow, 'claim_text'+suffix) not in ('现在点击领取!', '现在点击领取！'):
            raise FlowStopped('竞技场排名奖励领取文字未知。')
        result = {'state': 'claimable'}
    else:
        amount = _amount(_text(flow, 'cooldown_amount'+suffix))
        timer = _text(flow, 'cooldown_timer'+suffix)
        _cooldown_interval(timer)
        result = {'state': 'cooldown', 'amount': amount, 'timer': timer}
    if readonly:
        flow.session.ready()
        if flow.now()-flow.captured_at>3:
            raise RuntimeError('竞技场排名只读截图已过期')
    else:
        flow.fresh_ready()
    return result


def _diagnostic(flow, phase):
    saved = flow.journal.record_diagnostic(flow.image)
    flow.evidence.append(dict(name='竞技场排名奖励观察', kind='diagnostic',
                              success=False, phase=phase, **saved))
    return saved


def inspect(flow, phase='rank'):
    """Read two agreeing complete row states without issuing any gesture."""
    day, run_id = _context(flow)
    observations, diagnostics, times = [], [], []
    for index in range(2):
        flow.capture()
        try:
            observations.append(_state(flow, readonly=True))
            times.append(flow.captured_at)
            if _context(flow) != (day, run_id):
                raise FlowStopped('竞技场排名奖励读取跨越日期或运行。')
        except (FlowStopped, RuntimeError):
            _diagnostic(flow, phase)
            raise
        diagnostics.append(_diagnostic(flow, phase))
        if index == 0:
            flow.pause()
    if not _same_state(observations[0],observations[1],times[1]-times[0]):
        raise FlowStopped('竞技场排名奖励两次完整读取不一致。')
    result = dict(name='玩法_arena_rank', kind='arena_rank_check', success=True,
                  day=day, run_id=run_id, diagnostics=diagnostics, **observations[1])
    flow.evidence.append(result)
    return result


def _modal(flow, *, readonly=False):
    _safe(flow)
    flow.require('arena_rank_modal_source', 'arena_rank_modal_title',
                 'arena_rank_modal_rank', 'arena_rank_modal_weekday',
                 'arena_rank_modal_row_amount', 'arena_rank_modal_total_text',
                 'arena_rank_modal_total_amount')
    if _text(flow, 'modal_title') != '排名奖励' or _text(flow, 'modal_total_text') != '领取':
        raise FlowStopped('竞技场排名奖励弹窗标题或领取区未知。')
    rank_text = _text(flow, 'modal_rank')
    rank = re.fullmatch(r'第([1-9]\d{0,5})名排名奖励[!！]', rank_text)
    weekday = _text(flow, 'modal_weekday')
    if not rank or not re.fullmatch(r'(?:今天|周[一二三四五六日天])', weekday):
        raise FlowStopped('竞技场排名奖励单行名次或星期未知。')
    row_amount = _amount(_text(flow, 'modal_row_amount'))
    total_amount = _amount(_text(flow, 'modal_total_amount'))
    rows=[{'rank':int(rank[1]),'weekday':weekday,'amount':row_amount}]
    gap=False
    for index in (1,2):
        suffix='_'+str(index)
        names=tuple('modal_'+field+suffix for field in ('rank','weekday','row_amount'))
        present=[flow.hit('arena_rank_'+name) for name in names]
        if not any(present):
            gap=True
            continue
        if gap or not all(present):
            raise FlowStopped('竞技场排名累计奖励行缺失或不连续。')
        next_rank=re.fullmatch(r'第([1-9]\d{0,5})名排名奖励[!！]',_text(flow,names[0]))
        next_day=_text(flow,names[1])
        if not next_rank or not re.fullmatch(r'周[一二三四五六日天]',next_day):
            raise FlowStopped('竞技场排名累计奖励行身份未知。')
        rows.append({'rank':int(next_rank[1]),'weekday':next_day,'amount':_amount(_text(flow,names[2]))})
    # Only the observed single-row layout uses 今天. Do not mix a relative
    # date with weekday rows without a proved distinct-day layout.
    if weekday=='今天' and len(rows)!=1:
        raise FlowStopped('竞技场排名今天奖励出现未验证的累计明细。')
    if len({row['weekday'] for row in rows})!=len(rows) or sum(row['amount'] for row in rows)!=total_amount:
        raise FlowStopped('竞技场排名奖励明细与总领取数量不一致。')
    if readonly:
        flow.session.ready()
        if flow.now()-flow.captured_at>3:
            raise RuntimeError('竞技场排名弹窗只读截图已过期')
    else:
        flow.fresh_ready()
    result={'rank':int(rank[1]),'weekday':weekday,'amount':total_amount}
    if len(rows)>1:result['rows']=rows
    return result


def _reward(flow):
    _safe(flow)
    flow.require('arena_rank_reward_source', 'arena_rank_reward_title',
                 'arena_rank_reward_name', 'arena_rank_reward_amount',
                 'arena_rank_confirm')
    if _text(flow, 'reward_title') != '恭喜获得' or _text(flow, 'reward_name') != '竞技币' \
            or _text(flow, 'confirm') != '确定':
        raise FlowStopped('竞技场排名奖励最终页身份未知。')
    amount = _amount(_text(flow, 'reward_amount'))
    flow.fresh_ready()
    return {'name': '竞技币', 'quantity': amount}


def _await_two(flow, parser, allowed, message):
    values = []
    end = flow.now() + 8
    for _ in range(24):
        flow.capture()
        try:
            value = parser(flow)
        except MissingProof:
            _safe(flow)
            if not any(flow.hit(name) for name in allowed):
                raise MissingProof('当前画面缺少排名奖励有界等待来源。')
            flow.fresh_ready()
            if flow.now() >= end:
                break
            flow.pause()
            continue
        if flow.now() >= end:
            break
        values.append(value)
        if len(values) == 2:
            if values[0] != values[1]:
                raise FlowStopped(message + '两帧内容改变。')
            return values[0]
        flow.pause()
    raise FlowStopped(message + '未在有界等待内稳定。')


def _path(flow):
    return Path(flow.journal.root) / PENDING_FILE


def _write(flow, pending, status):
    pending['status'] = status
    path = _path(flow)
    temp = path.with_suffix('.tmp')
    with temp.open('w', encoding='utf-8') as stream:
        json.dump(pending, stream, ensure_ascii=False, separators=(',', ':'))
        stream.flush(); os.fsync(stream.fileno())
    os.replace(temp, path)


def _load(flow):
    path = _path(flow)
    if not path.exists():
        return None
    try:
        value = json.loads(path.read_text('utf-8'))
        if (value.get('version') != 1 or value.get('source') != 'arena_rank'
                or value.get('status') not in STATUSES
                or not re.fullmatch(r'[a-f0-9]{32}', str(value.get('source_run', '')))):
            raise ValueError('invalid pending')
        if value['status'] in STATUSES[2:]:
            modal = value.get('modal')
            if (not isinstance(modal, dict) or type(modal.get('rank')) is not int
                    or modal['rank'] <= 0 or not re.fullmatch(r'(?:今天|周[一二三四五六日天])', str(modal.get('weekday')))
                    or type(modal.get('amount')) is not int or modal['amount'] <= 0):
                raise ValueError('invalid modal')
            if 'rows' in modal:
                rows=modal['rows']
                if (modal['weekday']=='今天' or not isinstance(rows,list) or not 2<=len(rows)<=3
                    or any(not isinstance(row,dict) or type(row.get('rank')) is not int or row['rank']<=0
                        or not re.fullmatch(r'周[一二三四五六日天]',str(row.get('weekday')))
                        or type(row.get('amount')) is not int or row['amount']<=0 for row in rows)
                    or len({row['weekday'] for row in rows})!=len(rows)
                    or sum(row['amount'] for row in rows)!=modal['amount']
                    or (rows[0]['rank'],rows[0]['weekday'])!=(modal['rank'],modal['weekday'])):
                    raise ValueError('invalid accumulated modal')
        if value['status'] in STATUSES[5:]:
            if (value.get('items') != [{'name': '竞技币', 'quantity': value['modal']['amount']}]
                    or not re.fullmatch(r'[a-f0-9]{32}', str(value.get('receipt_save_run', '')))
                    or not isinstance(value.get('prior_receipts'), list)
                    or any(not isinstance(item, str) for item in value['prior_receipts'])):
                raise ValueError('invalid reward')
        if value['status'] in STATUSES[6:] and not isinstance(value.get('receipt'), dict):
            raise ValueError('missing receipt')
        if value.get('day') != _context(flow)[0]:
            if value['status'] == 'completed':
                return None
            raise ValueError('pending crossed day')
        return value
    except (KeyError, TypeError, ValueError, OSError) as error:
        raise FlowStopped('竞技场排名奖励待确认记录未知或已跨日，未重新领取。') from error


def has_pending(flow):
    flow.session.ready(); _context(flow)
    pending = _load(flow)
    return pending is not None and pending['status'] != 'completed'


def _receipt_valid(flow, receipt, pending):
    if not isinstance(receipt, dict) or receipt not in flow.journal.data.get('receipts', []):
        raise FlowStopped('竞技场排名奖励回执不属于持久日志。')
    relative = receipt.get('path')
    if not isinstance(relative, str):
        raise FlowStopped('竞技场排名奖励回执路径未知。')
    path = Path(flow.journal.root) / relative
    if (receipt.get('task_id') != 'arena' or receipt.get('label') != 'reward'
            or receipt.get('run_id') != pending.get('receipt_save_run')
            or not path.resolve().is_relative_to(Path(flow.journal.root).resolve())
            or not path.is_file()):
        raise FlowStopped('竞技场排名奖励回执文件缺失。')


def _save_reward(flow, pending, item, evidence, recovering):
    if item['quantity'] != pending['modal']['amount']:
        raise FlowStopped('竞技场排名弹窗与最终奖励数量不一致。')
    if pending.get('receipt'):
        _receipt_valid(flow, pending['receipt'], pending)
        return
    candidates = []
    if recovering and pending['status'] == 'reward_observed':
        candidates = [row for row in flow.journal.data.get('receipts', [])
            if row.get('task_id') == 'arena' and row.get('label') == 'reward'
            and row.get('run_id') == pending['receipt_save_run']
            and row.get('path') not in pending['prior_receipts']]
        if len(candidates) > 1:
            raise FlowStopped('竞技场排名奖励回执来源有歧义。')
    if candidates:
        pending['receipt'] = candidates[0]
        _receipt_valid(flow, pending['receipt'], pending)
        _write(flow, pending, 'reward_saved')
        return
    # No prior receipt means the earlier Journal call did not finish. Persist
    # this run and its exact receipt set before the single replacement save.
    pending.update(items=[item], receipt_save_run=_context(flow)[1],
        prior_receipts=[row['path'] for row in flow.journal.data.get('receipts', [])])
    _write(flow, pending, 'reward_observed')
    flow.fresh_ready()
    receipt = flow.journal.record_receipt('arena', flow.image, 'reward')
    pending['receipt'] = receipt
    evidence.update(items=[item], receipt=receipt)
    flow.evidence.append(dict(name='竞技场排名奖励', kind='reward', success=True,
        source_run=pending['source_run'], items=[item], receipt=receipt))
    _write(flow, pending, 'reward_saved')


def _await_cooldown(flow, pending, item):
    """Wait read-only through exact reward fade for two cooldown frames."""
    end = flow.now() + 8
    cooldowns, diagnostics, times = [], [], []
    for _ in range(24):
        flow.capture(); _safe(flow)
        if flow.hit('arena_rank_reward_title') or flow.hit('arena_rank_confirm'):
            if _reward(flow) != item:
                raise FlowStopped('竞技场排名奖励确认后身份发生变化。')
        else:
            state = _state(flow, readonly=True)
            if state['state'] != 'cooldown':
                raise FlowStopped('竞技场排名奖励确认后未进入冷却态。')
            diagnostics.append(_diagnostic(flow, 'rank_after'))
            cooldowns.append(state)
            times.append(flow.captured_at)
            if len(cooldowns) == 2:
                if not _same_state(cooldowns[0],cooldowns[1],times[1]-times[0]):
                    raise FlowStopped('竞技场排名奖励冷却态两帧不一致。')
                if flow.now() >= end:
                    break
                result = dict(name='玩法_arena_rank', kind='arena_rank_check', success=True,
                    day=pending['day'], run_id=_context(flow)[1],
                    diagnostics=diagnostics, **cooldowns[1])
                flow.evidence.append(result)
                return result
        if flow.now() >= end:
            break
        flow.pause()
    raise FlowStopped('竞技场排名奖励确认后冷却态未在有界等待内稳定。')


def _finish(flow, pending, evidence, recovering):
    # A survived claim attempt never replays. It may advance only when the
    # complete final reward proves that the earlier input took effect.
    item = _await_two(flow, _reward, ('arena_rank_page', 'arena_rank_modal_source'),
                      '竞技场排名最终奖励')
    _save_reward(flow, pending, item, evidence, recovering)
    evidence.update(items=[item], receipt=pending['receipt'])

    def guard():
        if _context(flow)[0] != pending['day'] or _reward(flow) != item:
            raise FlowStopped('竞技场排名奖励确认前页面或日期改变。')
        return 'safe'

    def attempting():
        _write(flow, pending, 'confirm_attempted')
        evidence['confirm_attempted'] = True

    if not flow.act('arena_rank_confirm', authorizers=(
            'arena_rank_reward_source', 'arena_rank_reward_title',
            'arena_rank_reward_name', 'arena_rank_reward_amount'),
            priority_guard=(guard, 'safe'), reserve=attempting):
        raise FlowStopped('竞技场排名奖励确认未执行。')
    after = _await_cooldown(flow, pending, item)
    evidence.update(success=True, claimed=True, after=after)
    _write(flow, pending, 'completed')
    return evidence


def claim(flow):
    """Inspect cooldown read-only, or finish one persisted ranking claim."""
    day, run_id = _context(flow)
    pending = _load(flow)
    recovering = pending is not None and pending['status'] != 'completed'
    evidence = dict(name='竞技场排名奖励领取', kind='arena_rank_claim', success=False,
        claimed=False, day=day, run_id=run_id, recovering=recovering,
        open_attempted=False, claim_attempted=False, confirm_attempted=False)
    flow.evidence.append(evidence)
    if not recovering:
        before = inspect(flow, 'rank_before')
        evidence['before'] = before
        if before['state'] == 'cooldown':
            evidence.update(success=True, after=before)
            return evidence
        pending = dict(version=1, source='arena_rank', day=day, source_run=run_id,
                       before=before, status='open_attempted')

        row_suffix=flow.cache['_arena_rank_row_suffix']

        def open_guard():
            ready=(_context(flow) == (day, run_id) and _state(flow) == {'state': 'claimable'}
                   and flow.cache.get('_arena_rank_row_suffix')==row_suffix)
            return 'safe' if ready else 'changed'

        def opening():
            _write(flow, pending, 'open_attempted'); evidence['open_attempted'] = True

        if not flow.act('arena_rank_claim_text'+row_suffix,
                authorizers=('arena_rank_page', 'arena_rank_label'+row_suffix),
                priority_guard=(open_guard, 'safe'), reserve=opening):
            raise FlowStopped('竞技场排名奖励领取入口发生变化。')
        _write(flow, pending, 'open_acknowledged')
    elif pending['status'] == 'confirm_attempted':
        _receipt_valid(flow, pending.get('receipt'), pending)
        after = _await_cooldown(flow, pending, pending['items'][0])
        evidence.update(success=True, claimed=True, after=after,
            modal=pending['modal'], items=pending['items'], receipt=pending['receipt'],
            **pending['modal'])
        _write(flow, pending, 'completed')
        return evidence
    elif pending['status'] in ('claim_attempted', 'claim_acknowledged', 'reward_observed', 'reward_saved'):
        if pending['status'] == 'claim_attempted':
            flow.capture(); _safe(flow)
            if flow.hit('arena_rank_modal_title') or flow.hit('arena_rank_modal_total_amount'):
                raise FlowStopped('竞技场排名奖励领取已尝试且弹窗仍在，未重复领取。')
        evidence.update(pending['modal'], modal=pending['modal'])
        return _finish(flow, pending, evidence, True)

    modal = _await_two(flow, lambda f: _modal(f, readonly=True), ('arena_rank_page', 'arena_rank_modal_source'),
                       '竞技场排名奖励弹窗')
    if pending.get('modal') is not None and pending['modal'] != modal:
        raise FlowStopped('竞技场排名奖励弹窗与持久记录不一致。')
    pending['modal'] = modal
    _write(flow, pending, 'modal_observed')
    evidence.update(modal, modal=modal)

    def claim_guard():
        return 'safe' if _context(flow)[0] == day and _modal(flow) == modal else 'changed'

    def claiming():
        _write(flow, pending, 'claim_attempted'); evidence['claim_attempted'] = True

    if not flow.act('arena_rank_modal_total_amount', authorizers=(
            'arena_rank_modal_source', 'arena_rank_modal_title', 'arena_rank_modal_rank',
            'arena_rank_modal_weekday', 'arena_rank_modal_row_amount',
            'arena_rank_modal_total_text'), priority_guard=(claim_guard, 'safe'), reserve=claiming):
        raise FlowStopped('竞技场排名奖励弹窗领取发生变化。')
    _write(flow, pending, 'claim_acknowledged')
    return _finish(flow, pending, evidence, False)
