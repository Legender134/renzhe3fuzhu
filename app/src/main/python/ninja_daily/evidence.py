"""A successful engine task is not sufficient proof of a reward."""
import re

RUN_SCOPED_TASKS = frozenset(('arena', '3v3', 'narrow', 'treasure', 'bounty',
                            'weekly_summon', 'weekly_summon_ssplus', 'weekly_abyss'))
_FINAL_COUNTERS = {'bounty': 'bounty_count', 'weekly_summon': 'summon_S_count',
                   'weekly_summon_ssplus': 'summon_SS+_count'}
_PARTIAL_REASON = '所选局数已结算；每日或周常全部目标与奖励尚未确认完成。'
_ARENA_ROW_IDS = frozenset(('coins', 'weapon', 'boss', 'monsters', 'ninjutsu', 'score'))

UNVERIFIED_SUBSTATES = frozenset((
    'action_uncertain_blocked',
    'reward_recovered_no_new_spend',
    'already_exhausted_or_soldout',
    'partial_runs_completed',
    'no_reward_evidence',
))


def classify_unverified_substate(result):
    """Return a fine-grained UI/reporting sub-state for checked_unverified items."""
    if not isinstance(result, dict) or result.get('state') != 'checked_unverified':
        return None
    reason = str(result.get('reason', '') or '')
    rows = result.get('evidence', [])
    kinds = {row.get('kind') for row in rows if isinstance(row, dict)} if isinstance(rows, list) else set()
    if result.get('continuation_blocked') is True or any(
        token in reason for token in ('预算预留保留', '不自动重试', '未稳定确认')
    ):
        return 'action_uncertain_blocked'
    if 'reward_recovery' in kinds or '收尾' in reason:
        return 'reward_recovered_no_new_spend'
    if ('exhaustion_check' in kinds or 'active_check' in kinds
            or any(token in reason for token in ('已售罄', '已为0', '已在修炼', '已在巡逻'))):
        return 'already_exhausted_or_soldout'
    if _PARTIAL_REASON in reason or '所选局数已结算' in reason:
        return 'partial_runs_completed'
    return 'no_reward_evidence'


def daily_result(result):
    """Project a run outcome onto the daily plan without discarding its evidence."""
    task = result.get('id')
    if result.get('state') != 'completed' or task not in RUN_SCOPED_TASKS:
        return result
    rows = result.get('evidence', [])
    if task == 'arena':
        scopes = [row for row in rows if isinstance(row, dict)
                  and row.get('kind') == 'arena_objective_scope']
        if scopes:
            scope = scopes[-1]
            observations = scope.get('observations', [])
            check = (observations[-1].get('check', {}) if isinstance(observations, list)
                     and observations and isinstance(observations[-1], dict) else {})
            if not isinstance(check, dict): check = {}
            objectives = check.get('objectives', [])
            diagnostics = check.get('diagnostics', [])
            run_id = check.get('run_id')
            # The flow persists each image first. Projection retains the two
            # distinct diagnostic identities and their common source run.
            paired = (isinstance(run_id, str) and re.fullmatch(r'[a-f0-9]{32}', run_id)
                      and isinstance(diagnostics, list) and len(diagnostics) == 2
                      and all(isinstance(row, dict) and row.get('run_id') == run_id
                              and isinstance(row.get('path'), str)
                              and re.fullmatch(r'diagnostics/' + run_id + r'-[a-f0-9]{32}\.png', row['path'])
                              and re.fullmatch(r'[a-f0-9]{64}', str(row.get('sha256', '')))
                              for row in diagnostics)
                      and diagnostics[0]['path'] != diagnostics[1]['path'])
            if (all(scope.get(key) is True for key in ('success', 'all_terminal', 'returned_home', 'rank_checked'))
                    and check.get('kind') == 'objective_check' and check.get('success') is True
                    and check.get('all_terminal') is True and check.get('claimable_ids') == []
                    and isinstance(objectives, list) and all(isinstance(row, dict) for row in objectives)
                    and len(objectives) == 3
                    and objectives[0].get('id') in ('coins', 'ninjutsu')
                    and objectives[1].get('id') in ('weapon', 'score')
                    and objectives[2].get('id') in ('boss', 'monsters')
                    and all(row.get('state') == 'terminal' for row in objectives)
                    and paired):
                return result
    counter = _FINAL_COUNTERS.get(task)
    candidates = [(i, row) for i, row in enumerate(rows) if isinstance(row, dict)
                  and row.get('kind') == 'counter' and row.get('counter') == counter]
    if counter and candidates:
        index, last = candidates[-1]
        reward = any(isinstance(row, dict) and row.get('kind') == 'reward'
                     and row.get('success') is True and row.get('receipt')
                     for row in rows[:index])
        if (reward and last.get('success') is True and type(last.get('before')) is int
                and last['before'] == 1 and type(last.get('after')) is int and last['after'] == 0):
            return result
    if (task == 'bounty' and type(result.get('remaining')) is int and result['remaining'] == 0
            and type(result.get('completed_runs')) is int and 1 <= result['completed_runs'] <= 4
            and any(isinstance(row, dict) and row.get('kind') == 'reward_receipt'
                    and row.get('success') is True and row.get('receipt') for row in rows)):
        return result
    return dict(result, state='checked_unverified',
                reason=(result.get('reason', '') + ' ' + _PARTIAL_REASON).strip())


PROOF = {'mail':[('点击一键领取邮件','一键领取点击确定')],
         'rank':[('领取每周随机道具','每周随机道具确定'),('点击点击领取','忍阶宝箱继续')],
         'battle_pass':[('点击一键领取','战令确定'),('点击奖励-0','每日试炼确定')],
         'rice':[('全部收取','确定')],
         'summon':[('免费炼化','炼化确定'),('每日首次免费','免费召唤确定')],
         'house':[(' 修炼完成','确定碎片')],
         'patrol_rewards':[('领取巡逻奖励','巡逻奖励确定')],
         'launch':[('离线启动签到领取','离线启动签到奖励确认'),('离线启动签到首日领取','离线启动签到奖励确认')],
         'quiz':[('离线问答领取奖励','离线问答奖励确认')]}

def has_proof(task_id,nodes):
    names=[x['name'] for x in nodes if x.get('success')]
    return any(first in names and second in names[names.index(first)+1:] for first,second in PROOF.get(task_id,[]))

def classify(task_id,nodes,succeeded,stopped):
    evidence=[dict(name=x['name'],success=bool(x.get('success'))) for x in nodes]
    if stopped: state,reason='stopped','用户停止，未确认完成。'
    elif not succeeded or any('任务出错' in x['name'] or x['name']=='Default_on_error' or not x.get('success') for x in nodes):
        state,reason='failed','引擎失败、动作失败或命中错误分支。'
    elif task_id=='launch' and any(x['name']=='离线启动提示未完整' and x.get('success') for x in nodes):
        state,reason='failed','启动提示仍遮挡页面，未确认关闭或返回主页。'
    elif task_id=='quiz' and any(x['name'] in ('离线问答上次成绩未完整','离线问答奖杯结算未完整','离线问答降级未完整','离线问答遗留竞技币未完整') and x.get('success') for x in nodes):
        state,reason='failed','竞技场结算提示缺少完整证明，未确认或进入问答。'
    elif has_proof(task_id,nodes):
        state,reason='completed','命中已审核的奖励确认分支；请结合设备实测验证。'
    elif task_id=='launch' and any(x['name']=='启动游戏到了主页面' and x.get('success') for x in nodes):
        state,reason='completed','已识别当前账号主页；未确认签到奖励领取。'
    elif task_id=='quiz' and all(any(x['name']==name and x.get('success') for x in nodes)
                                for name in ('离线问答全部答完','离线问答退出完成')):
        state,reason='completed','已识别全部答完并退出问答；未确认本次奖励领取（可能此前已答完）。'
    else: state,reason='checked_unverified','已检查流程，但没有充分领奖证据。'
    return dict(state=state,reason=reason,evidence=evidence)
