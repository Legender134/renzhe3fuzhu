import json
from .policy import guard_overrides

class GuardedContext:
    def __init__(self,context,session): self._context=context; self._session=session
    def override_pipeline(self,value):
        self._session.ready()
        return self._context.override_pipeline(guard_overrides(value))
    def run_recognition(self,*args,**kwargs):
        self._session.ready()
        return self._context.run_recognition(*args,**kwargs)
    def __getattr__(self,name):
        # Only the retained Count callback accesses task_detail through argv.
        raise AttributeError('Callback context operation is not permitted: '+name)

def register_callbacks(resource,session,root=None):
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
    return retained
