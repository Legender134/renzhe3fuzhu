"""Recover the observed two-item chest of a uniquely recorded failed Arena run.

This is navigation and existing loot recovery, never a new battle completion.
"""
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from .visual_flow import FlowStopped, clamp_local_deadline, local_deadline
from .arena_daily import _context
from .reason_codes import (
    ARENA_RESULT_CONFLICT_STOP,
    ARENA_UNKNOWN_BATTLE_STOP,
    matches_reason,
)

FILE = 'arena-result-recovery-pending.json'
RATION_FILE = 'arena-classic-ration-recovery-pending.json'
STATES = ('confirm_attempted', 'chest_confirmed', 'rank_confirm_attempted',
          'rank_confirmed', 'score_confirm_attempted', 'completed')

def _read(flow, classic_ration=False):
    path = Path(flow.journal.root) / (RATION_FILE if classic_ration else FILE)
    if not path.exists():return None
    try:data = json.loads(path.read_text('utf8'))
    except (OSError, ValueError):raise FlowStopped('竞技场遗留宝箱恢复记录无法读取。')
    if (not isinstance(data, dict) or data.get('version') != 1 or data.get('status') not in STATES
            or not re.fullmatch('[a-f0-9]{32}', str(data.get('source_run')))
            or not re.fullmatch('[a-f0-9]{32}', str(data.get('recovery_run')))):
        raise FlowStopped('竞技场遗留宝箱恢复记录无效。')
    receipt = data.get('receipt')
    if (not isinstance(receipt, dict) or receipt.get('run_id') != data['recovery_run']
            or receipt.get('task_id') != 'arena' or receipt.get('label') != 'reward'
            or not re.fullmatch(r'receipts/arena-[a-f0-9]{32}\.png', str(receipt.get('path')))
            or not re.fullmatch('[a-f0-9]{64}', str(data.get('receipt_sha256')))):
        raise FlowStopped('竞技场遗留宝箱回执来源无效。')
    if _receipt_digest(flow, receipt) != data['receipt_sha256']:
        raise FlowStopped('竞技场遗留宝箱回执字节不符。')
    return data

def _receipt_digest(flow, receipt):
    root = Path(flow.journal.root).resolve()
    path = (root / receipt['path']).resolve()
    if not path.is_relative_to(root):raise FlowStopped('竞技场遗留宝箱回执路径越界。')
    try:payload = path.read_bytes()
    except OSError:raise FlowStopped('竞技场遗留宝箱回执图像缺失。')
    if not payload.startswith(b'\x89PNG\r\n\x1a\n'):
        raise FlowStopped('竞技场遗留宝箱回执图像无效。')
    return hashlib.sha256(payload).hexdigest()

def has_pending(flow, classic_ration=False):
    data = _read(flow, classic_ration)
    return data is not None and data['status'] != 'completed'

def _write(flow, data, classic_ration=False):
    from .invite_settings import InvitationLease
    writer = InvitationLease(flow.journal.root)
    writer.path = Path(flow.journal.root) / (RATION_FILE if classic_ration else FILE)
    writer.write(data)

def _is_explicit_nonexecution(row):
    return (
        isinstance(row, dict)
        and row.get('state') == 'skipped'
        and (row.get('unstarted') is True or row.get('journal_completed') is True)
    )


def _source(flow, source_id=None, classic_ration=False):
    day, run_id = _context(flow)
    active = flow.journal.data['active_run']
    history = flow.journal.data.get('recent_runs', [])
    if not isinstance(history, list):raise FlowStopped('遗留宝箱来源列表无效。')
    candidates = [r for r in history if isinstance(r, dict) and r.get('run_id') == source_id] if source_id else history[-1:]
    if len(candidates) != 1:raise FlowStopped('遗留宝箱缺少唯一已结束来源。')
    source = candidates[0]
    if not isinstance(source, dict):raise FlowStopped('遗留宝箱来源无效。')
    if sum(isinstance(r, dict) and r.get('run_id') == source.get('run_id') for r in history) != 1:
        raise FlowStopped('遗留宝箱来源身份重复。')
    def date_of(value):
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None:raise ValueError('naive source time')
        return stamp
    try:
        start, finish, current = [date_of(v) for v in (source['started_at'], source['finished_at'], active['started_at'])]
        source_day = (finish.astimezone(timezone(timedelta(hours=8))) - timedelta(hours=5)).date().isoformat()
    except (KeyError, TypeError, ValueError):raise FlowStopped('遗留宝箱来源时间无效。')
    req = source.get('request')
    req_tasks = req.get('tasks') if isinstance(req, dict) else None
    if (source.get('state') != 'failed' or source.get('day') != day or source_day != day
            or not start < finish <= current or source.get('run_id') == run_id
            or not re.fullmatch('[a-f0-9]{32}', str(source.get('run_id')))
            or not isinstance(req_tasks, list) or 'arena' not in req_tasks
            or len(req_tasks) != len(set(req_tasks))):
        raise FlowStopped('遗留宝箱不属于本日先前唯一失败竞技场运行。')
    if not isinstance(source.get('results'), list):raise FlowStopped('遗留宝箱来源结果无效。')
    arena_idx = req_tasks.index('arena')
    trailing_tasks = req_tasks[arena_idx + 1:]
    if any(not isinstance(r, dict) for r in source['results']):
        raise FlowStopped('遗留宝箱来源结果无效。')
    results_by_id = {}
    for row in source['results']:
        tid = row.get('id')
        if tid in results_by_id:
            raise FlowStopped('遗留宝箱来源结果重复。')
        results_by_id[tid] = row
    if any(not _is_explicit_nonexecution(results_by_id.get(tid)) for tid in trailing_tasks):
        raise FlowStopped('竞技场失败后仍有后续任务已启动或缺少未执行证明，未恢复遗留宝箱。')
    results = [r for r in source.get('results', []) if isinstance(r, dict) and r.get('id') == 'arena']
    reason = '竞技场结果与死亡或接力冲突，未继续。' if classic_ration else '战斗页面未知，已停止后续动作。'
    expected_code = ARENA_RESULT_CONFLICT_STOP if classic_ration else ARENA_UNKNOWN_BATTLE_STOP
    if (len(results) != 1 or results[0].get('state') != 'failed'
            or not matches_reason(results[0], expected_code=expected_code, legacy_reason=reason)):
        raise FlowStopped('遗留宝箱来源不是已记录的未知战斗停止。')
    evidence = results[0].get('evidence', [])
    if not isinstance(evidence, list) or any(not isinstance(r, dict) for r in evidence):
        raise FlowStopped('遗留宝箱来源证据无效。')
    counts = [r for r in evidence if r.get('kind') == 'run_counts']
    attempts = [r for r in evidence if r.get('kind') == 'basic_attempts']
    last = [r for r in evidence if r.get('kind') == 'diagnostic' and r.get('name') == '玩法_last_frame']
    if (len(counts) != 1 or type(counts[0].get('started_runs')) is not int or counts[0]['started_runs'] != 1
            or type(counts[0].get('completed_runs')) is not int or counts[0]['completed_runs'] != 0
            or len(attempts) != 1 or attempts[0].get('success') is not True
            or not isinstance(attempts[0].get('attempts'), dict) or not attempts[0]['attempts']
            or any(type(v) is not int or v <= 0 for v in attempts[0]['attempts'].values()) or len(last) != 1):
        raise FlowStopped('遗留宝箱缺少先前单局控制及未结算证明。')
    if any(isinstance(r, dict) and r.get('run_id') == source['run_id'] and r.get('task_id') == 'arena'
           for r in flow.journal.data.get('receipts', [])):
        raise FlowStopped('先前竞技场已保存结果或奖励，未重复恢复宝箱。')
    diagnostic = last[0]
    relative = diagnostic.get('path', '')
    if (diagnostic.get('run_id') != source['run_id']
            or not isinstance(relative, str)
            or not re.fullmatch('diagnostics/' + source['run_id'] + r'-[a-f0-9]{32}\.png', relative)
            or not re.fullmatch('[a-f0-9]{64}', str(diagnostic.get('sha256')))):
        raise FlowStopped('遗留宝箱战斗诊断来源无效。')
    root = Path(flow.journal.root).resolve(); path = (root / relative).resolve()
    if not path.is_relative_to(root):raise FlowStopped('遗留宝箱诊断路径越界。')
    try:payload = path.read_bytes()
    except OSError:raise FlowStopped('遗留宝箱战斗诊断缺失。')
    if not payload.startswith(b'\x89PNG\r\n\x1a\n') or hashlib.sha256(payload).hexdigest() != diagnostic['sha256']:
        raise FlowStopped('遗留宝箱战斗诊断字节不符。')
    if classic_ration:
        _ration_source_proof(flow, payload, evidence)
    return day, run_id, source['run_id']

def _ration_source_proof(flow, payload, evidence):
    # Saved pixels establish provenance only, never freshness for an action.
    steps = [r for r in evidence if r.get('kind') == 'postbattle_steps']
    if (len(steps) != 1 or steps[0].get('attempted') != [] or steps[0].get('acknowledged') != []
            or steps[0].get('settlement_confirmed') is not False
            or steps[0].get('outcome') != 'unverified'):
        raise FlowStopped('兵粮丸宝箱来源已有结算动作或缺少未确认证明。')
    import cv2
    import numpy as np
    image = cv2.imdecode(np.frombuffer(payload, np.uint8), cv2.IMREAD_COLOR)
    if image is None or image.shape != (720, 1280, 3):
        raise FlowStopped('兵粮丸宝箱来源诊断尺寸无效。')
    for name, expected in (('arena_revive_wait', True), ('pve_navigation_pause_dialog', False),
                           ('pve_navigation_unknown_dialog', False), ('pve_navigation_friend_overlay', False)):
        flow.session.ready()
        detail = flow.recognize('玩法_' + name, image)
        if type(getattr(detail, 'hit', None)) is not bool or detail.hit is not expected:
            raise FlowStopped('兵粮丸宝箱来源缺少完整只读复活页证明。')

def _ration_home_source(flow, marker, day):
    # Only an ended recovery which never started a new task can leave this
    # specific chest ACK unresolved. Its saved receipt/marker remain intact.
    matches = [r for r in flow.journal.data.get('recent_runs', [])
               if isinstance(r, dict) and r.get('run_id') == marker['recovery_run']]
    if len(matches) != 1:raise FlowStopped('兵粮丸旧确认缺少唯一已中断恢复来源。')
    prior = matches[0]; active = flow.journal.data['active_run']
    try:
        source = next(r for r in flow.journal.data['recent_runs']
                      if isinstance(r, dict) and r.get('run_id') == marker['source_run'])
        source_end, start, receipt_at, finish, current = [datetime.fromisoformat(v) for v in
            (source['finished_at'], prior['started_at'], marker['receipt']['created_at'],
             prior['finished_at'], active['started_at'])]
        valid_time = (all(v.tzinfo is not None for v in (source_end, start, receipt_at, finish, current))
                      and source_end <= start <= receipt_at <= finish <= current and start < finish
                      and (finish.astimezone(timezone(timedelta(hours=8))) - timedelta(hours=5)).date().isoformat() == day)
    except (KeyError, TypeError, ValueError):valid_time = False
    prior_req = prior.get('request')
    prior_tasks = prior_req.get('tasks') if isinstance(prior_req, dict) else None
    prior_results = prior.get('results')
    valid_prior_results = False
    if (isinstance(prior_tasks, list) and 'arena' in prior_tasks
            and len(prior_tasks) == len(set(prior_tasks))
            and isinstance(prior_results, list)
            and all(isinstance(r, dict) and r.get('id') in prior_tasks for r in prior_results)
            and len({r.get('id') for r in prior_results}) == len(prior_results)):
        arena_idx = prior_tasks.index('arena')
        trailing = prior_tasks[arena_idx + 1:]
        prior_by_id = {r.get('id'): r for r in prior_results}
        arena_rows = [r for r in prior_results if r.get('id') == 'arena']
        valid_prior_results = (
            len(arena_rows) == 1
            and arena_rows[0] == dict(id='arena', name='竞技场', state='skipped',
                                      reason='运行已中断，未开始此项。', evidence=[], unstarted=True)
            and all(_is_explicit_nonexecution(prior_by_id.get(tid)) for tid in trailing)
        )
    if (not valid_time or prior.get('state') != 'failed' or prior.get('day') != day
            or not valid_prior_results
            or prior.get('receipts') != [marker['receipt']]):
        raise FlowStopped('兵粮丸旧确认后恢复来源未证明任务尚未开始。')


def recover(flow, classic_ration=False):
    from .combat import BattleFlow
    f = flow; marker = _read(f, classic_ration)
    if has_pending(f, not classic_ration):
        raise FlowStopped('竞技场同时有两种遗留宝箱待确认，未操作。')
    day, run_id, source = _source(f, marker['source_run'] if marker else None, classic_ration)
    chest_node = 'arena_result_classic_ration1_chest' if classic_ration else 'arena_result_best_pair_chest'
    def persist():_write(f, marker, classic_ration)
    if marker and (marker.get('day') != day or marker['status'] == 'completed'
                   or marker.get('receipt') not in f.journal.data.get('receipts', [])):
        raise FlowStopped('遗留宝箱恢复记录与当前账本不一致。')
    battle = BattleFlow(f)
    end = clamp_local_deadline(f, f.now() + 60)
    row = dict(name='竞技场遗留宝箱恢复', kind='navigation', success=False,
               source_run=source, run_id=run_id, new_battle=False, passive_prior_result=True)
    f.evidence.append(row)
    def ready():
        f.session.ready()
        if _context(f) != (day, run_id):raise FlowStopped('遗留竞技场恢复日期或运行已变化。')
        if f.now() >= end:raise FlowStopped('遗留竞技场结果恢复达到有界时限。')
    def safe():
        battle.arena_result_safe();ready();return 'safe'
    def step():
        nonlocal marker
        unknown_end = None; home_frames = 0
        for _ in range(100):
            ready();f.capture();safe()
            chest = f.hit(chest_node)
            rank = f.hit('arena_result_rank') if not chest else False
            score = (f.hit('arena_result_score') or f.hit('arena_result_classic_score')) if not chest and not rank else False
            if marker is None:
                if not chest:raise FlowStopped('遗留竞技场缺少完整已观察双项宝箱。')
                def reserve():
                    nonlocal marker
                    ready()
                    receipt = f.journal.record_receipt('arena', f.image, 'reward')
                    marker = dict(version=1, day=day, source_run=source, recovery_run=run_id,
                                  status='confirm_attempted', receipt=receipt,
                                  receipt_sha256=_receipt_digest(f, receipt))
                    persist();row['receipt'] = receipt
                if not f.act('arena_result_chest_confirm', authorizers=(chest_node,),
                             priority_guard=(safe, 'safe'), reserve=reserve):
                    raise FlowStopped('遗留双项宝箱确认未授权。')
                marker['status'] = 'chest_confirmed';persist();unknown_end = None
                continue
            status = marker['status']
            if (classic_ration and status == 'chest_confirmed' and not chest and not rank
                    and not score and f.hit('home')):
                _ration_home_source(f, marker, day)
                f.fresh_ready();ready();home_frames += 1
                if home_frames >= 2:
                    # A complete current HOME permits navigation only. It does
                    # not prove the old loot was credited or complete its marker.
                    row.update(success=True, receipt=marker['receipt'], home_frames=home_frames,
                               prior_reward_verified=False, pending_marker_retained=True,
                               outcome='home_observed_prior_reward_unverified')
                    return
                f.pause();continue
            home_frames = 0
            if chest:
                if status != 'chest_confirmed':
                    raise FlowStopped('已尝试的遗留宝箱仍显示，未重复确认。')
                unknown_end = unknown_end or min(end, f.now()+12)
                if f.now() >= unknown_end:raise FlowStopped('遗留宝箱确认后仍滞留，未重复确认。')
                f.pause();continue
            if status == 'confirm_attempted' and (rank or score):
                marker['status'] = 'chest_confirmed';persist();status = marker['status']
            if rank:
                if status == 'rank_confirmed':
                    unknown_end = unknown_end or min(end, f.now()+12)
                    if f.now() >= unknown_end:raise FlowStopped('遗留排名确认后仍滞留，未重复确认。')
                    f.pause();continue
                if status != 'chest_confirmed':raise FlowStopped('遗留排名页已尝试或步骤倒退，未重复确认。')
                def reserve_rank():
                    marker['status'] = 'rank_confirm_attempted';persist()
                if not f.act('arena_result_rank_confirm', authorizers=('arena_result_rank',),
                             priority_guard=(safe, 'safe'), reserve=reserve_rank):
                    raise FlowStopped('遗留排名页确认未授权。')
                marker['status'] = 'rank_confirmed';persist();unknown_end = None
            elif score:
                if status == 'score_confirm_attempted':raise FlowStopped('遗留终局已尝试，未重复确认。')
                if status not in ('chest_confirmed','rank_confirm_attempted','rank_confirmed'):
                    raise FlowStopped('遗留终局步骤未知。')
                marker['status'] = 'score_confirm_attempted';persist()
                battle.finish_arena_result()
                marker['status'] = 'completed';persist()
                row.update(success=True, receipt=marker['receipt']);return
            elif status == 'score_confirm_attempted' and f.hit('arena'):
                # A prior acknowledged return can stop while waiting for the
                # lobby. Observe its complete destination without another tap.
                marker['status'] = 'completed';persist()
                row.update(success=True, receipt=marker['receipt']);return
            elif f.hit('arena_result_rank_animation') or f.hit('arena_result_score_animation') or f.hit('loading'):
                unknown_end = None
            else:
                unknown_end = unknown_end or min(end, f.now()+3)
                if f.now() >= unknown_end:raise FlowStopped('遗留竞技场结果过渡未知。')
            f.pause()
        raise FlowStopped('遗留竞技场结果达到轮询上限。')
    with local_deadline(f, end, '遗留竞技场结果恢复达到有界时限。'):
        battle.arena_result_call(step)
