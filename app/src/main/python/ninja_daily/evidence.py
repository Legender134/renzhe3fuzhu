"""A successful engine task is not sufficient proof of a reward."""
PROOF = {'mail':[('点击一键领取邮件','一键领取点击确定')],
         'rank':[('领取每周随机道具','每周随机道具确定'),('点击点击领取','忍阶宝箱继续')],
         'battle_pass':[('点击一键领取','战令确定'),('点击奖励-0','每日试炼确定')],
         'rice':[('全部收取','确定')],
         'summon':[('免费炼化','炼化确定'),('每日首次免费','免费召唤确定')],
         'house':[(' 修炼完成','确定碎片')],
         'patrol_rewards':[('领取巡逻奖励','巡逻奖励确定')]}

def has_proof(task_id,nodes):
    names=[x['name'] for x in nodes if x.get('success')]
    return any(first in names and second in names[names.index(first)+1:] for first,second in PROOF.get(task_id,[]))

def classify(task_id,nodes,succeeded,stopped):
    evidence=[dict(name=x['name'],success=bool(x.get('success'))) for x in nodes]
    if stopped: state,reason='stopped','用户停止，未确认完成。'
    elif not succeeded or any('任务出错' in x['name'] or x['name']=='Default_on_error' or not x.get('success') for x in nodes):
        state,reason='failed','引擎失败、动作失败或命中错误分支。'
    elif has_proof(task_id,nodes):
        state,reason='completed','命中已审核的奖励确认分支；请结合设备实测验证。'
    else: state,reason='checked_unverified','已检查流程，但没有充分领奖证据。'
    return dict(state=state,reason=reason,evidence=evidence)
