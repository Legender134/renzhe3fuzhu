"""Pinned native runtime; all waits are polled and bounded, no network facilities."""
import time
import os
from pathlib import Path
from .bridge_controller import BridgeSession, make_controller
from .callbacks import register_callbacks
from .evidence import classify

VERSION='5.12.2'

def trial_task_cap(trial):
    """Bound every selected public run while the request deadline remains authoritative."""
    if trial.get('mode')!='public': return 180
    runs=trial.get('max_runs',0)
    per_run=trial.get('room_wait_seconds',0)+60+180+30
    return max(180,runs*per_run)

def load_native(library_dir,log_dir):
    os.environ['MAAFW_BINARY_PATH']=str(Path(library_dir))
    from maa.library import Library
    from maa.tasker import Tasker
    Library.open(Path(library_dir))
    version=Library.version()
    if version.lstrip('v')!=VERSION: raise RuntimeError('MaaFramework版本不符：'+version)
    Path(log_dir).mkdir(parents=True,exist_ok=True)
    Tasker.set_log_dir(Path(log_dir))
    Tasker.set_save_on_error(False)
    return version

def bounded(job,seconds,session=None,require_success=True):
    deadline=time.monotonic()+seconds
    while not job.done:
        if session:
            if session.stopped(): raise InterruptedError('用户停止')
            if session.failure: raise RuntimeError(session.failure)
        if time.monotonic()>=deadline: raise TimeoutError('Maa操作超时')
        time.sleep(.05)
    if require_success and not job.succeeded: raise RuntimeError('Maa操作失败')
    return job

class Engine:
    def __init__(self,root,library_dir,bridge,stop_event,viewport=None,notify=None,log_dir=None,ledger=None,
                 deadline=None,day=None,day_provider=None,journal=None):
        self.root=Path(root)
        self.deadline=deadline
        self.version=load_native(library_dir,log_dir or self.root.parent/'logs')
        from maa.resource import Resource
        from maa.tasker import Tasker
        self.session=BridgeSession(bridge,viewport,stop_event,deadline,day,day_provider)
        self.resource=Resource()
        self.callbacks=register_callbacks(self.resource,self.session,self.root,ledger,journal)
        bounded(self.resource.post_bundle(self.root/'resource'),90)
        self.controller=make_controller(self.session)
        if not self.controller.set_screenshot_use_raw_size(True): raise RuntimeError('无法设置原始截图尺寸')
        bounded(self.controller.post_connection(),5)
        self.tasker=Tasker()
        if not self.tasker.bind(self.resource,self.controller): raise RuntimeError('无法绑定Maa资源和控制器')
        self.sink=None
        if notify:
            from maa.context import ContextEventSink
            class Sink(ContextEventSink):
                def on_node_pipeline_node(self,context,noti_type,detail):
                    notify(detail.name)
            self.sink=Sink(); self.tasker.add_context_sink(self.sink)

    def stop(self,reason='引擎已停止'):
        # Close the Python gate BEFORE invoking native cancellation, even if the
        # native call raises, hangs, or subsequently invokes a retained callback.
        self.session.block_gestures(reason)
        self.tasker.post_stop()

    def execute(self,item):
        job=self.tasker.post_task(item['entry'],item['overrides'])
        trial=item.get('trial') or {}
        task_cap=trial_task_cap(trial)
        task_deadline=time.monotonic()+task_cap
        overall_deadline=getattr(self,'deadline',None)
        deadline=min(task_deadline,overall_deadline) if overall_deadline is not None else task_deadline
        timed_out=False
        crossed_day=False
        while not job.done:
            crossed_day=bool(self.session.day is not None and self.session.day_provider and self.session.day_provider()!=self.session.day)
            if self.session.stopped() or self.session.failure or time.monotonic()>deadline or crossed_day:
                timed_out=not crossed_day and time.monotonic()>deadline
                overall_timeout=timed_out and overall_deadline is not None and deadline==overall_deadline
                self.stop('运行跨越每日边界，已停止' if crossed_day else ('运行时间预算已到' if overall_timeout else ('单项任务超时' if timed_out else (self.session.failure or '已停止'))))
                # Native callbacks remain alive until job drains; no gestures can pass.
                drain=time.monotonic()+5
                while not job.done and time.monotonic()<drain: time.sleep(.05)
                if not job.done: raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                break
            time.sleep(.05)
        detail=job.get()
        nodes=[] if detail is None else [dict(name=n.name,success=n.completed and (n.action is None or n.action.success)) for n in detail.nodes]
        result=classify(item['id'],nodes,job.succeeded and not self.session.failure and not timed_out and not crossed_day,self.session.stopped())
        from .budget import TASK_COSTS
        if item['id'] in set(TASK_COSTS)|{'bounty','treasure'} and result['state'] not in ('failed','stopped'):
            result=getattr(self.session,'resource_result',dict(state='checked_unverified',reason='没有限定消费回执。',evidence=[]))
        if self.session.failure: result['reason']=self.session.failure
        if crossed_day: result['reason']='运行跨越每日边界，已停止。'
        if timed_out:
            result['reason']='运行时间预算已到，已停止。' if overall_timeout else (
                '单项任务超过180秒，已停止。' if task_cap==180 else '单项试运行超过限定时间，已停止。')
        return dict(id=item['id'],name=item['name'],**result)

    def diagnose(self):
        image=self.session.capture(diagnostic=True)
        if image is None: raise RuntimeError(self.session.failure)
        if self.session.viewport is None:
            return dict(version=self.version,resource_loaded=True,screenshot=True,
                        home_recognized=False,viewport=None,physical_size=[image.shape[1],image.shape[0]],
                        calibration_required=True)
        # Recognition only: this API never posts an action or task pipeline.
        from maa.pipeline import JTemplateMatch
        node=self.resource.get_node_data('主页面检测_back')
        job=self.tasker.post_recognition('TemplateMatch',JTemplateMatch(**node['recognition']['param']),image)
        bounded(job,20,require_success=False)
        detail=job.get()
        return dict(version=self.version,resource_loaded=True,screenshot=True,
                    home_recognized=bool(detail and any(n.recognition and n.recognition.hit for n in detail.nodes)),
                    viewport=[self.session.viewport.x,self.session.viewport.y,
                              self.session.viewport.width,self.session.viewport.height],
                    normalized_size=[1280,720])
