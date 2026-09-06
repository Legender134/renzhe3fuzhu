import json
import re
from .policy import guard_overrides

class GuardedContext:
    def __init__(self,context,session): self._context=context; self._session=session
    def override_pipeline(self,value):
        self._session.ready()
        allowed={prefix+suffix for prefix in ('领取邮件','忍阶任务','领取战令') for suffix in ('任务出错','入口')}
        for name,fields in value.items():
            if re.fullmatch(r'count_[0-9]{16}',name) and set(fields)=={'recognition'}: continue
            if name in allowed and fields=={'enabled':False}: continue
            raise ValueError('回调只能添加只读计数识别或关闭指定节点')
        return self._context.override_pipeline(guard_overrides(value))
    def run_recognition(self,entry,image):
        self._session.ready()
        return self._context.run_recognition(entry,image)
    def __getattr__(self,name):
        # Only the retained Count callback accesses task_detail through argv.
        raise AttributeError('Callback context operation is not permitted: '+name)

def register_callbacks(resource,session,root=None,ledger=None,journal=None):
    from maa.custom_action import CustomAction
    from maa.custom_recognition import CustomRecognition
    from mr3a_registry import Registry
    from . import upstream_callbacks
    upstream_callbacks.Count.reset_count()

    class Action(CustomAction):
        def __init__(self,wrapped): super().__init__(); self.wrapped=wrapped
        def run(self,context,argv):
            try:
                session.ready()
                result=self.wrapped.run(GuardedContext(context,session),argv)
                session.ready()
                return result
            except Exception as exc:
                session.failure=str(exc); return CustomAction.RunResult(success=False)

    class Recognition(CustomRecognition):
        def __init__(self,wrapped): super().__init__(); self.wrapped=wrapped
        def analyze(self,context,argv):
            try:
                session.ready()
                result=self.wrapped.analyze(GuardedContext(context,session),argv)
                session.ready()
                return result
            except Exception as exc:
                session.failure=str(exc); return None

    class DisableNode(CustomAction):
        def run(self,context,argv):
            try:
                params=json.loads(argv.custom_action_param)
                name=params['node_name']
                # The curated graphs only disable their own retry/error nodes.
                allowed={prefix+suffix for prefix in ('领取邮件','忍阶任务','领取战令')
                         for suffix in ('任务出错','入口')}
                if name not in allowed: return CustomAction.RunResult(success=False)
                ok=context.override_pipeline({name:{'enabled':False}})
                return CustomAction.RunResult(success=ok)
            except Exception: return CustomAction.RunResult(success=False)

    retained=[]
    for name in ('Count',):
        instance=Recognition(Registry.recognitions[name]()); retained.append(instance)
        if not resource.register_custom_recognition(name,instance): raise RuntimeError('注册识别失败：'+name)
    from pathlib import Path
    from .quiz import make_recognition
    quiz=Recognition(make_recognition(root or Path(__file__).resolve().parents[2]/'assets/mr3a'))
    retained.append(quiz)
    if not resource.register_custom_recognition('OfflineQuizAnswer',quiz): raise RuntimeError('注册离线问答识别失败')
    for name,wrapped in [('ResetCount',Registry.actions['ResetCount']()),('DisableNode',DisableNode())]:
        instance=Action(wrapped); retained.append(instance)
        if not resource.register_custom_action(name,instance): raise RuntimeError('注册动作失败：'+name)
    from .budget import BudgetLedger, TASK_COSTS
    from .resource_actions import ResourceFlow
    from .evidence import classify
    ledger=ledger if ledger is not None else BudgetLedger({})
    class BudgetedResourceFlow(CustomAction):
        def __init__(self): super().__init__(); self.used=False
        def run(self,context,argv):
            try:
                params=json.loads(argv.custom_action_param)
                task=params.get('task')
                if set(params)!={'task'} or task not in TASK_COSTS or self.used:
                    raise ValueError('无效或重复的预算流程')
                self.used=True
                session.ready()
                def claim(id_):
                    source='小屋修炼entry' if id_=='house_training' else '通灵巡逻entry'
                    detail=context.run_task(source,guard_overrides({}))
                    nodes=[] if detail is None else [dict(name=n.name,success=n.completed and (n.action is None or n.action.success)) for n in detail.nodes]
                    result=classify('house' if id_=='house_training' else 'patrol_rewards',nodes,detail is not None and detail.status.succeeded,session.stopped())
                    if result['state']!='completed': raise RuntimeError('免费领取分支缺少已有领奖证明，已停止。')
                flow=ResourceFlow(session,ledger,GuardedContext(context,session).run_recognition)
                session.resource_result=flow.run(task,claim)
                return CustomAction.RunResult(success=True)
            except Exception as exc:
                session.failure=str(exc); session.block_gestures(str(exc))
                return CustomAction.RunResult(success=False)
    instance=BudgetedResourceFlow(); retained.append(instance)
    if not resource.register_custom_action('BudgetedResourceFlow',instance): raise RuntimeError('注册预算动作失败')
    from .daily_trials import DailyTrialFlow
    class TrialAction(CustomAction):
        def __init__(self): super().__init__(); self.used=False
        def run(self,context,argv):
            try:
                if self.used: raise ValueError('日常试炼禁止原生自动重入')
                self.used=True; params=json.loads(argv.custom_action_param); task=params.pop('task')
                flow=DailyTrialFlow(session,GuardedContext(context,session).run_recognition,journal=journal)
                session.resource_result=flow.run_bounty(params) if task=='bounty' else flow.run_treasure()
                return CustomAction.RunResult(success=True)
            except Exception as exc:
                session.failure=str(exc); session.block_gestures(str(exc)); return CustomAction.RunResult(success=False)
    instance=TrialAction(); retained.append(instance)
    if not resource.register_custom_action('DailyTrialFlow',instance): raise RuntimeError('注册日常试炼动作失败')
    return retained
