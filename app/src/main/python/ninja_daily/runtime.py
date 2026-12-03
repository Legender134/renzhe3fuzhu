"""Pinned native runtime; all waits are polled and bounded, no network facilities."""
import _thread
import collections
import copy
import threading
import time
import os
import weakref
from pathlib import Path
_REAL_SLEEP=time.sleep
_REAL_MONOTONIC=time.monotonic
from .bridge_controller import (
    BridgeSession,
    _DEFAULT_SESSION_STOPPED,
    make_controller,
    query_stopped_bounded,
)
from .callbacks import GuardedContext, register_callbacks
_DEFAULT_REGISTER_CALLBACKS=register_callbacks
from .evidence import classify

_LEGACY_CLOSE_LOCK=threading.RLock()

_LAUNCHER_LOCK=threading.Lock()
_LAUNCHER_COND=threading.Condition(_LAUNCHER_LOCK)
_LAUNCHER_DEQUE=collections.deque()
_IDLE_LAUNCHERS=0
_PENDING_LAUNCHES=0
_TOTAL_LAUNCHERS=0

def _launcher_worker():
    global _IDLE_LAUNCHERS, _PENDING_LAUNCHES, _TOTAL_LAUNCHERS
    while True:
        with _LAUNCHER_COND:
            if not _LAUNCHER_DEQUE and _IDLE_LAUNCHERS>=4:
                _TOTAL_LAUNCHERS=max(0,_TOTAL_LAUNCHERS-1)
                return
            _IDLE_LAUNCHERS+=1
            try:
                while not _LAUNCHER_DEQUE:
                    _LAUNCHER_COND.wait()
                item=_LAUNCHER_DEQUE.popleft()
                _PENDING_LAUNCHES=max(0,_PENDING_LAUNCHES-1)
            finally:
                _IDLE_LAUNCHERS-=1
        fn=name=holder=on_err=t=None
        try:
            fn,name,holder,on_err=item
            item=None
            t=threading.Thread(target=fn,name=name,daemon=True)
            fn=name=None
            holder[0]=t
            t.start()
            holder=t=on_err=None
        except BaseException as exc:
            _detach_exc(exc)
            if isinstance(holder,list) and holder:
                holder[0]=None
            cb=on_err
            fn=name=holder=on_err=t=item=None
            if callable(cb):
                try: cb(_clone_detached_exc(exc))
                except BaseException as cb_exc: _detach_exc(cb_exc)
                cb=None

def _start_daemon(target,name,on_start_error=None):
    global _PENDING_LAUNCHES, _TOTAL_LAUNCHERS
    holder=[None]
    try:
        with _LAUNCHER_COND:
            if _IDLE_LAUNCHERS<=_PENDING_LAUNCHES:
                _thread.start_new_thread(_launcher_worker,())
                _TOTAL_LAUNCHERS+=1
            _PENDING_LAUNCHES+=1
            _LAUNCHER_DEQUE.append((target,name,holder,on_start_error))
            _LAUNCHER_COND.notify()
    except BaseException as exc:
        _detach_exc(exc)
        if callable(on_start_error):
            on_start_error(_clone_detached_exc(exc))
        else:
            raise
    return holder

def _join_bounded(holder_or_thread,end_time=None,max_wait=0.05,*,stop_deadline_fn=None,undrained_fn=None):
    t=holder_or_thread[0] if isinstance(holder_or_thread,list) else holder_or_thread
    if t is None: return
    if callable(undrained_fn) and undrained_fn(): return
    eff_end=end_time
    if callable(stop_deadline_fn):
        sdl=stop_deadline_fn()
        if sdl is not None:
            eff_end=sdl if eff_end is None else min(eff_end,sdl)
    cap=max_wait if eff_end is None else min(max_wait,max(0.0,eff_end-time.monotonic()))
    if cap>0 and not (callable(undrained_fn) and undrained_fn()):
        try:
            t.join(cap)
        except RuntimeError:
            pass

VERSION='5.12.2'

def trial_task_cap(trial):
    """Bound every selected public run while the request deadline remains authoritative."""
    if trial.get('mode')!='public': return 180
    runs=trial.get('max_runs',0)
    per_run=trial.get('room_wait_seconds',0)+60+180+30
    return max(180,runs*per_run)

def gameplay_task_cap(plan):
    return 60+plan['max_runs']*(plan.get('room_wait_seconds',0)+660)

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

def _detach_exc(exc):
    stack=[exc]
    seen=set()
    while stack:
        cur=stack.pop()
        if cur is None or id(cur) in seen:
            continue
        seen.add(id(cur))
        try: cur.__traceback__=None
        except Exception: pass
        ctx=getattr(cur,'__context__',None)
        if ctx is not None: stack.append(ctx)
        cause=getattr(cur,'__cause__',None)
        if cause is not None: stack.append(cause)
        subs=getattr(cur,'exceptions',None)
        if isinstance(subs,(tuple,list)):
            stack.extend(subs)
    return exc

def _clone_detached_exc(exc):
    _detach_exc(exc)
    if getattr(exc,'_quarantine_engine',None) is not None:
        return exc
    if isinstance(exc,OSError) and getattr(exc,'winerror',None) is not None:
        try:
            clone=type(exc)(exc.errno,exc.strerror,exc.filename,exc.winerror,getattr(exc,'filename2',None))
            if clone is not exc and type(clone) is type(exc) and str(clone)==str(exc):
                return _detach_exc(clone)
        except Exception:
            pass
    try:
        clone=copy.copy(exc)
        if clone is not exc and type(clone) is type(exc) and str(clone)==str(exc):
            return _detach_exc(clone)
    except Exception:
        pass
    try:
        clone=type(exc)(*exc.args)
        if type(clone) is type(exc) and str(clone)==str(exc):
            return _detach_exc(clone)
    except Exception:
        pass
    return exc

def _session_stop_deadline(session):
    if session is None: return None
    fn=getattr(session,'_stop_deadline_fn',None)
    if callable(fn):
        return fn()
    stop_ev=getattr(session,'stop_event',None)
    if stop_ev is not None and stop_ev.is_set():
        stopped_at=getattr(stop_ev,'_stopped_at',None)
        if (getattr(stop_ev,'_stopped_clock',None) is time.monotonic
                and isinstance(stopped_at,(int,float)) and stopped_at<=time.monotonic()):
            return stopped_at+5.0
    return None

def _is_invalid_job(job):
    if job is None:
        return False
    jid=getattr(job,'job_id',None)
    return type(jid) is int and jid==0

def _session_stop_probe_fn(session):
    stopped_fn=getattr(session,'stopped',None)
    if not callable(stopped_fn):
        return None
    if getattr(stopped_fn,'__func__',None) is _DEFAULT_SESSION_STOPPED:
        bridge=getattr(session,'bridge',None)
        br_fn=getattr(bridge,'isStopped',None)
        if callable(br_fn):
            return br_fn
    return stopped_fn

def _session_stopped_bounded(session,deadline=None,stop_deadline_fn=None,swallow_errors=False):
    if session is None: return False
    stop_ev=getattr(session,'stop_event',None)
    if stop_ev is not None and stop_ev.is_set():
        return True
    probe_fn=_session_stop_probe_fn(session)
    if probe_fn is None:
        return False
    sd_fn=stop_deadline_fn if callable(stop_deadline_fn) else (lambda s=session: _session_stop_deadline(s))
    return query_stopped_bounded(
        probe_fn,
        stop_event=stop_ev,
        blocked_event=None,
        deadline=deadline,
        stop_deadline_fn=sd_fn,
        swallow_errors=swallow_errors,
    )

def _session_interrupted(session,deadline=None,stop_deadline_fn=None):
    if session is None: return None
    stop_ev=getattr(session,'stop_event',None)
    if stop_ev is not None and stop_ev.is_set():
        return (InterruptedError,'用户停止')
    blocked=getattr(session,'_gesture_blocked',None)
    if blocked is not None and blocked.is_set():
        return (InterruptedError,getattr(session,'_cancellation_reason','用户停止'))
    if getattr(session,'failure',None):
        return (RuntimeError,session.failure)
    probe_fn=_session_stop_probe_fn(session)
    if probe_fn is not None:
        sd_fn=stop_deadline_fn if callable(stop_deadline_fn) else (lambda s=session: _session_stop_deadline(s))
        if query_stopped_bounded(probe_fn,stop_event=stop_ev,blocked_event=blocked,deadline=deadline,stop_deadline_fn=sd_fn):
            if blocked is not None and blocked.is_set() and not (stop_ev is not None and stop_ev.is_set()):
                return (InterruptedError,getattr(session,'_cancellation_reason','用户停止'))
            return (InterruptedError,'用户停止')
    return None

def _iter_detail_nodes(detail,expired_fn):
    if detail is None: return
    cached=getattr(detail,'_nodes',None)
    if cached is not None:
        for n in cached:
            if expired_fn(): return
            yield n
        return
    fetcher=getattr(detail,'_node_detail_func',None)
    nids=getattr(detail,'node_id_list',None)
    if callable(fetcher) and nids is not None:
        for nid in nids:
            if expired_fn(): return
            node=fetcher(nid)
            if node is None:
                raise RuntimeError(f'Failed to get node detail: {nid}')
            yield node
        return
    for n in detail.nodes:
        if expired_fn(): return
        yield n

def bounded(job,seconds,session=None,require_success=True,*,deadline=None):
    deadline=deadline if deadline is not None else time.monotonic()+seconds
    if time.monotonic()>=deadline:
        raise TimeoutError('Maa操作超时')
    read_done=getattr(session,'_read_job_done',None) if session is not None else None
    read_succeeded=getattr(session,'_read_job_succeeded',None) if session is not None else None
    if not callable(read_done):
        while True:
            interrupted=_session_interrupted(session,deadline=deadline)
            if interrupted is not None: raise interrupted[0](interrupted[1])
            if job.done:
                if time.monotonic()>=deadline: raise TimeoutError('Maa操作超时')
                break
            remaining=deadline-time.monotonic()
            if remaining<=0: raise TimeoutError('Maa操作超时')
            time.sleep(min(.05,remaining))
        if require_success:
            succeeded=read_succeeded(job) if callable(read_succeeded) else job.succeeded
            if not succeeded: raise RuntimeError('Maa操作失败')
        return job
    probe_done=threading.Event()
    probe_stop=threading.Event()
    probe_exited=threading.Event()
    state_lock=threading.Lock()
    abandoned=[False]
    probe_result=[False]
    probe_succeeded=[True]
    probe_interrupted=[None]
    probe_error=[None]
    probe_completed_at=[None]
    read_done_takes_dl=bool(getattr(read_done,'_accepts_deadline',False))
    read_succ_takes_dl=bool(getattr(read_succeeded,'_accepts_deadline',False))
    def _probe():
        try:
            while not probe_stop.is_set() and not abandoned[0]:
                if time.monotonic()>=deadline:
                    probe_done.set()
                    return
                if _session_interrupted(session,deadline=deadline) is not None:
                    return
                if (read_done(job,deadline) if read_done_takes_dl else read_done(job)):
                    if require_success:
                        if probe_stop.is_set() or abandoned[0] or time.monotonic()>=deadline or _session_interrupted(session,deadline=deadline) is not None:
                            probe_done.set()
                            return
                        probe_succeeded[0]=bool((read_succeeded(job,deadline) if read_succ_takes_dl else read_succeeded(job)) if callable(read_succeeded) else job.succeeded)
                    probe_completed_at[0]=time.monotonic()
                    probe_result[0]=True
                    probe_done.set()
                    return
                stop_dl_p=_session_stop_deadline(session)
                end_p=min(deadline,stop_dl_p) if stop_dl_p is not None else deadline
                wait_p=min(0.05,max(0.0,end_p-time.monotonic()))
                if wait_p<=0:
                    probe_done.set()
                    return
                if probe_stop.wait(wait_p):
                    return
        except InterruptedError as exc:
            _detach_exc(exc)
            if time.monotonic()<deadline or _session_interrupted(session,deadline=deadline) is not None:
                with state_lock:
                    if not abandoned[0]:
                        probe_interrupted[0]=str(exc)
            probe_done.set()
        except BaseException as exc:
            cloned=_clone_detached_exc(exc)
            with state_lock:
                if not abandoned[0]:
                    probe_error[0]=cloned
            probe_done.set()
        finally:
            probe_exited.set()
    def _on_probe_start_err(exc):
        with state_lock:
            if not abandoned[0]:
                probe_error[0]=exc
        probe_done.set()
        probe_exited.set()
    holder=_start_daemon(_probe,'maa-job-probe',on_start_error=_on_probe_start_err)
    try:
        while True:
            interrupted=_session_interrupted(session,deadline=deadline)
            if interrupted is not None: raise interrupted[0](interrupted[1])
            if probe_done.is_set():
                with state_lock:
                    interrupted_msg=probe_interrupted[0]
                    if interrupted_msg is not None:
                        probe_interrupted[0]=None
                        raise InterruptedError(interrupted_msg)
                    if probe_error[0] is not None:
                        try: raise probe_error[0]
                        finally: probe_error[0]=None
                if probe_result[0]:
                    finished_at=probe_completed_at[0] if probe_completed_at[0] is not None else time.monotonic()
                    if finished_at>=deadline:
                        raise TimeoutError('Maa操作超时')
                    break
            remaining=deadline-time.monotonic()
            if remaining<=0: raise TimeoutError('Maa操作超时')
            stop_ev_b=getattr(session,'stop_event',None) if session is not None else None
            blocked_ev_b=getattr(session,'_gesture_blocked',None) if session is not None else None
            undrained_fn_b=getattr(session,'_is_undrained',None) if session is not None else None
            budget_fn_l=getattr(session,'_drain_join_budget',None) if session is not None else None
            step=min(.05,remaining)
            if callable(budget_fn_l):
                step=min(step,budget_fn_l(step))
            stop_dl_b=_session_stop_deadline(session)
            end_b=min(deadline,stop_dl_b) if stop_dl_b is not None else deadline
            wait_b=min(step,max(0.0,end_b-time.monotonic()))
            can_wait=(wait_b>0 and not probe_done.is_set()
                      and not (stop_ev_b is not None and stop_ev_b.is_set())
                      and not (blocked_ev_b is not None and blocked_ev_b.is_set())
                      and not (callable(undrained_fn_b) and undrained_fn_b()))
            if can_wait:
                if time.sleep is _REAL_SLEEP:
                    probe_done.wait(wait_b)
                else:
                    if not probe_done.wait(min(0.005,wait_b)):
                        rem_s=budget_fn_l(wait_b) if callable(budget_fn_l) else wait_b
                        stop_dl_s=_session_stop_deadline(session)
                        end_s=min(deadline,stop_dl_s) if stop_dl_s is not None else deadline
                        rem_s=min(rem_s,max(0.0,end_s-time.monotonic()))
                        if (rem_s>0 and not probe_done.is_set()
                                and not (stop_ev_b is not None and stop_ev_b.is_set())
                                and not (blocked_ev_b is not None and blocked_ev_b.is_set())
                                and not (callable(undrained_fn_b) and undrained_fn_b())):
                            time.sleep(rem_s)
    finally:
        probe_stop.set()
        with state_lock:
            abandoned[0]=True
            probe_error[0]=None
            probe_interrupted[0]=None
        join_end=deadline
        rem_join=min(0.05,max(0.0,join_end-time.monotonic()))
        budget_fn=getattr(session,'_drain_join_budget',None) if session is not None else None
        undrained_fn_f=getattr(session,'_is_undrained',None) if session is not None else None
        if callable(budget_fn):
            rem_join=min(rem_join,budget_fn(0.05))
        else:
            stop_ev=getattr(session,'stop_event',None) if session is not None else None
            if stop_ev is not None and stop_ev.is_set():
                stopped_at=getattr(stop_ev,'_stopped_at',None)
                if (getattr(stop_ev,'_stopped_clock',None) is time.monotonic
                        and isinstance(stopped_at,(int,float)) and stopped_at<=time.monotonic()):
                    join_end=min(join_end,stopped_at+5.0)
                    rem_join=min(rem_join,max(0.0,join_end-time.monotonic()))
        if rem_join>0 and not (callable(undrained_fn_f) and undrained_fn_f()):
            stop_dl_f=_session_stop_deadline(session)
            end_f=min(join_end,stop_dl_f) if stop_dl_f is not None else join_end
            stop_dl_cb=(lambda s=session: _session_stop_deadline(s)) if session is not None else None
            wait_cap=min(rem_join,max(0.0,end_f-time.monotonic()))
            if wait_cap>0:
                if probe_exited.is_set():
                    if not (callable(undrained_fn_f) and undrained_fn_f()):
                        _join_bounded(holder,end_f,wait_cap,stop_deadline_fn=stop_dl_cb,undrained_fn=undrained_fn_f)
                elif not (callable(undrained_fn_f) and undrained_fn_f()):
                    stop_dl_w=_session_stop_deadline(session)
                    end_w=min(join_end,stop_dl_w) if stop_dl_w is not None else join_end
                    wait_cap2=min(wait_cap,max(0.0,end_w-time.monotonic()))
                    if wait_cap2>0 and not (callable(undrained_fn_f) and undrained_fn_f()) and probe_exited.wait(wait_cap2):
                        if not (callable(undrained_fn_f) and undrained_fn_f()):
                            rem2=budget_fn(0.05) if callable(budget_fn) else min(0.05,max(0.0,join_end-time.monotonic()))
                            stop_dl_f2=_session_stop_deadline(session)
                            end_f2=min(join_end,stop_dl_f2) if stop_dl_f2 is not None else join_end
                            cap2=min(rem2,max(0.0,end_f2-time.monotonic()))
                            if cap2>0 and not (callable(undrained_fn_f) and undrained_fn_f()):
                                _join_bounded(holder,end_f2,cap2,stop_deadline_fn=stop_dl_cb,undrained_fn=undrained_fn_f)
    if callable(undrained_fn_f) and undrained_fn_f():
        raise RuntimeError('引擎未及时停止，请重启应用后再运行')
    if require_success and not probe_succeeded[0]:
        raise RuntimeError('Maa操作失败')
    return job

_DEFAULT_BOUNDED=bounded
_STOPPED_SENTINEL=object()
_PRE_TIMEOUT_SENTINEL=object()

class Engine:
    def __init__(self,root,library_dir,bridge,stop_event,viewport=None,notify=None,log_dir=None,ledger=None,
                 deadline=None,day=None,day_provider=None,journal=None):
        self.root=Path(root)
        self.journal=journal
        self.deadline=deadline
        self._active_job=None
        self._stop_job=None
        self._stop_lock=threading.RLock()
        self._stop_posted=False
        self._stop_in_progress=False
        self._stop_finished=threading.Event()
        self._stop_deadline=None
        self._native_ops=0
        self._posting_ops=0
        self._native_ops_zero=threading.Event()
        self._native_ops_zero.set()
        self._stop_deferred=False
        self._closed=False
        self._native_job_undrained=False
        self._retained_sinks=[]
        self.sink=None
        self.sink_id=None
        self.tasker=None
        self.controller=None
        _init_t0=_REAL_MONOTONIC()
        self.init_metrics={}
        self.session=BridgeSession(bridge,viewport,stop_event,deadline,day,day_provider)
        self._attach_session_guards()
        self.version=self._init_native(
            lambda ld=library_dir,lg=log_dir or self.root.parent/'logs': load_native(ld,lg),
            timeout=20,
        )
        _init_t1=_REAL_MONOTONIC()
        from maa.resource import Resource
        from maa.tasker import Tasker
        self.resource=self._init_native(lambda r=Resource: r(),timeout=20)
        reg_cb_dl=min(time.monotonic()+20,self.deadline) if self.deadline is not None else time.monotonic()+20
        self.callbacks=self._init_native(
            (lambda r=self.resource,s=self.session,rt=self.root,lg=ledger,jr=journal,dl=reg_cb_dl:
                register_callbacks(r,s,rt,lg,jr,deadline=dl))
            if register_callbacks is _DEFAULT_REGISTER_CALLBACKS
            else (lambda r=self.resource,s=self.session,rt=self.root,lg=ledger,jr=journal:
                register_callbacks(r,s,rt,lg,jr)),
            timeout=20,
        )
        _init_t2=_REAL_MONOTONIC()
        bundle_job=self._init_native(
            lambda r=self.resource,p=self.root/'resource': r.post_bundle(p),
            timeout=90,
        )
        self._await_init_job(bundle_job,90)
        _init_t3=_REAL_MONOTONIC()
        self.controller=self._init_native(lambda s=self.session: make_controller(s),timeout=20)
        if not self._init_native(lambda c=self.controller: c.set_screenshot_use_raw_size(True),timeout=5):
            self._abort_init(RuntimeError('无法设置原始截图尺寸'),'无法设置原始截图尺寸')
        conn_job=self._init_native(lambda c=self.controller: c.post_connection(),timeout=5)
        self._await_init_job(conn_job,5)
        self.tasker=self._init_native(lambda t=Tasker: t(),timeout=20)
        if not self._init_native(lambda t=self.tasker,r=self.resource,c=self.controller: t.bind(r,c),timeout=5):
            self._abort_init(RuntimeError('无法绑定Maa资源和控制器'),'无法绑定Maa资源和控制器')
        _init_t4=_REAL_MONOTONIC()
        self.init_metrics={
            'native_ms':round((_init_t1-_init_t0)*1000,2),
            'callbacks_ms':round((_init_t2-_init_t1)*1000,2),
            'bundle_ms':round((_init_t3-_init_t2)*1000,2),
            'bind_ms':round((_init_t4-_init_t3)*1000,2),
            'total_ms':round((_init_t4-_init_t0)*1000,2),
        }
        if notify:
            from maa.context import ContextEventSink
            class Sink(ContextEventSink):
                def __init__(self,cb):
                    super().__init__()
                    self._notify=cb
                def on_node_pipeline_node(self,context,noti_type,detail):
                    self._notify(detail.name)
            self.sink=Sink(notify)
            self.sink_id=self._init_native(lambda t=self.tasker,sk=self.sink: t.add_context_sink(sk),timeout=5)

    def _effective_stop_deadline(self):
        stop_dl=getattr(self,'_stop_deadline',None)
        stop_ev=getattr(getattr(self,'session',None),'stop_event',None)
        if stop_ev is not None and stop_ev.is_set():
            stopped_at=getattr(stop_ev,'_stopped_at',None)
            if (getattr(stop_ev,'_stopped_clock',None) is time.monotonic
                    and isinstance(stopped_at,(int,float)) and stopped_at<=time.monotonic()):
                ev_dl=stopped_at+5.0
                stop_dl=ev_dl if stop_dl is None else min(stop_dl,ev_dl)
        return stop_dl

    def _stamp_stop_deadline_locked(self):
        if getattr(self,'_stop_deadline',None) is not None:
            return
        now=time.monotonic()
        stop_ev=getattr(getattr(self,'session',None),'stop_event',None)
        stopped_at=getattr(stop_ev,'_stopped_at',None)
        if (getattr(stop_ev,'_stopped_clock',None) is time.monotonic
                and isinstance(stopped_at,(int,float)) and stopped_at<=now):
            self._stop_deadline=stopped_at+5.0
        else:
            self._stop_deadline=now+5.0

    def _abort_init(self,exc=None,reason='用户停止'):
        self.session.block_gestures(reason)
        try:
            closed=self.try_close(self._remaining_drain_budget(5))
            if closed:
                closed=bool(self.release_sink())
        except Exception:
            closed=False
        if not closed:
            self._mark_undrained()
            if exc is None:
                err=RuntimeError('引擎未及时停止，请重启应用后再运行')
                err._quarantine_engine=self
                raise err
            try: exc._quarantine_engine=self
            except Exception:
                wrapped=RuntimeError(str(exc))
                wrapped._quarantine_engine=self
                raise wrapped from exc
        if exc is None:
            raise InterruptedError(reason)
        raise exc

    def _init_native(self,fn,timeout=20):
        overall=getattr(self,'deadline',None)
        now0=time.monotonic()
        if overall is not None and now0>=overall:
            self._abort_init(TimeoutError('运行时间预算已到，已停止。'),'运行时间预算已到，已停止。')
        dl=min(now0+timeout,overall) if overall is not None else now0+timeout
        try:
            res=self._call_native_bounded(fn,allow_after_stop=False,default=_STOPPED_SENTINEL,timeout=timeout,raise_on_timeout=True,deadline=dl)
        except Exception as exc:
            self._abort_init(exc,str(exc))
        if res is _STOPPED_SENTINEL:
            self._abort_init(None,'用户停止')
        return res

    def _attach_session_guards(self):
        session=getattr(self,'session',None)
        if session is None: return
        engine_ref=weakref.ref(self)
        def read_done(job,deadline=None):
            eng=engine_ref()
            if eng is None:
                raise InterruptedError('引擎已停止')
            return eng._read_job_done(job,deadline=deadline)
        read_done._accepts_deadline=True
        def read_succeeded(job,deadline=None):
            eng=engine_ref()
            if eng is None:
                return False
            return eng._read_job_succeeded(job,deadline=deadline)
        read_succeeded._accepts_deadline=True
        def drain_join_budget(cap):
            eng=engine_ref()
            if eng is None or getattr(eng,'_native_job_undrained',False):
                return 0.0
            return min(cap,eng._remaining_drain_budget(cap))
        def stop_deadline_fn():
            eng=engine_ref()
            if eng is None:
                return time.monotonic()
            return eng._effective_stop_deadline()
        def is_undrained():
            eng=engine_ref()
            return eng is None or bool(getattr(eng,'_native_job_undrained',False))
        try:
            session._read_job_done=read_done
            session._read_job_succeeded=read_succeeded
            session._drain_join_budget=drain_join_budget
            session._stop_deadline_fn=stop_deadline_fn
            session._is_undrained=is_undrained
        except Exception:
            pass

    def _stop_signal_set(self):
        session=getattr(self,'session',None)
        if session is None: return False
        stop_ev=getattr(session,'stop_event',None)
        if stop_ev is not None and stop_ev.is_set():
            return True
        blocked=getattr(session,'_gesture_blocked',None)
        if blocked is not None and blocked.is_set():
            return True
        return False

    def _close_gate_lock(self):
        lock=getattr(self,'_stop_lock',None)
        if lock is not None:
            return lock
        try:
            return self.__dict__.setdefault('_legacy_close_lock',threading.RLock())
        except Exception:
            return _LEGACY_CLOSE_LOCK

    def _session_stopped(self,deadline=None,swallow_errors=False):
        return _session_stopped_bounded(
            getattr(self,'session',None),
            deadline=deadline,
            stop_deadline_fn=self._effective_stop_deadline,
            swallow_errors=swallow_errors,
        )

    def _remaining_drain_budget(self,seconds=5):
        if getattr(self,'_native_job_undrained',False):
            return 0.0
        stop_dl=self._effective_stop_deadline()
        if stop_dl is None:
            return seconds
        return max(0.0,min(seconds,stop_dl-time.monotonic()))

    def _mark_undrained(self):
        lock=getattr(self,'_stop_lock',None)
        if lock is not None:
            with lock: self._native_job_undrained=True
        else:
            self._native_job_undrained=True
        session=getattr(self,'session',None)
        blocker=getattr(session,'block_gestures',None)
        if callable(blocker):
            try: blocker('引擎未及时停止，请重启应用后再运行')
            except Exception: pass

    def _call_native(self,fn,*,allow_after_stop=True,default=None,deadline=None,posting=False):
        if not self._enter_native_op(allow_after_stop=allow_after_stop,posting=posting,deadline=deadline):
            return default
        try:
            if getattr(self,'_stop_lock',None) is not None and getattr(self,'_native_job_undrained',False):
                return default
            if not allow_after_stop and (getattr(self,'_stop_posted',False) or self._stop_signal_set()):
                return default
            if deadline is not None:
                stop_dl=self._effective_stop_deadline()
                cur_end=min(deadline,stop_dl) if stop_dl is not None else deadline
                if time.monotonic()>=cur_end:
                    return default
            if getattr(self,'_stop_lock',None) is not None and getattr(self,'_native_job_undrained',False):
                return default
            if not allow_after_stop and (getattr(self,'_stop_posted',False) or self._stop_signal_set()):
                return default
            return fn()
        finally:
            self._leave_native_op(wait_deferred=posting,posting=posting)

    def _wake_exec(self):
        wake=getattr(self,'_exec_wake',None)
        if wake is not None:
            try: wake.set()
            except Exception: pass

    def _call_native_bounded(self,fn,*,allow_after_stop=True,default=None,timeout=5,raise_on_timeout=False,deadline=None,pre_timeout_sentinel=None,posting=False,pre_check=None):
        lock=getattr(self,'_stop_lock',None)
        if lock is None:
            if pre_check is not None and not pre_check():
                return default
            if posting:
                return self._call_native(fn,allow_after_stop=allow_after_stop,default=default,deadline=deadline,posting=True)
            return self._call_native(fn,allow_after_stop=allow_after_stop,default=default,deadline=deadline)
        eff_dl0=deadline if deadline is not None else time.monotonic()+timeout
        with lock:
            if getattr(self,'_native_job_undrained',False):
                if raise_on_timeout:
                    raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                return default
            if getattr(self,'_closed',False):
                return default
            stop_dl0=self._effective_stop_deadline()
            final_dl0=min(eff_dl0,stop_dl0) if stop_dl0 is not None else eff_dl0
            if time.monotonic()>=final_dl0:
                if pre_timeout_sentinel is not None and not getattr(self,'_stop_in_progress',False):
                    return pre_timeout_sentinel
                self._mark_undrained()
                if raise_on_timeout:
                    raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                return default
            if (getattr(self,'_stop_in_progress',False)
                    or (not allow_after_stop and (getattr(self,'_stop_posted',False) or self._stop_signal_set()))):
                return default
        deadline=final_dl0
        if not allow_after_stop:
            pre_err=None
            try:
                pre_int=_session_interrupted(getattr(self,'session',None),deadline=deadline,stop_deadline_fn=self._effective_stop_deadline)
            except BaseException as exc:
                pre_int=None
                pre_err=_clone_detached_exc(exc)
            stop_dl1=self._effective_stop_deadline()
            cur_end1=min(deadline,stop_dl1) if stop_dl1 is not None else deadline
            if getattr(self,'_native_job_undrained',False) or time.monotonic()>=cur_end1 or getattr(self,'_native_job_undrained',False):
                self._mark_undrained()
                if raise_on_timeout:
                    raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                return default
            if pre_err is not None:
                try: raise pre_err
                finally: pre_err=None
            if pre_int is not None:
                return default
        done_ev=threading.Event()
        state_lock=threading.Lock()
        abandoned=[False]
        out=[default]
        err=[None]
        completed_at=[None]
        fn_claimed=[False]
        fn_started=[False]
        fn_box=[fn]
        engine_ref=weakref.ref(self)
        def _run():
            eng=None
            call=None
            try:
                with state_lock:
                    if abandoned[0]: return
                    call=fn_box[0]
                if call is None: return
                eng=engine_ref()
                if eng is None: return
                stop_dl_w=eng._effective_stop_deadline()
                cur_end_w=min(deadline,stop_dl_w) if stop_dl_w is not None else deadline
                if (getattr(eng,'_native_job_undrained',False)
                        or getattr(eng,'_closed',False)
                        or (not allow_after_stop and (getattr(eng,'_stop_posted',False) or eng._stop_signal_set()))
                        or time.monotonic()>=cur_end_w):
                    return
                if (getattr(eng,'_native_job_undrained',False)
                        or getattr(eng,'_closed',False)
                        or (not allow_after_stop and (getattr(eng,'_stop_posted',False) or eng._stop_signal_set()))):
                    return
                with state_lock:
                    if abandoned[0]: return
                if pre_check is not None:
                    if not pre_check():
                        return
                    with state_lock:
                        if abandoned[0]: return
                def _invoke(c=call,sl=state_lock,ab=abandoned,claimed=fn_claimed,started=fn_started,e_ref=engine_ref,dl=deadline,allow_stop=allow_after_stop,pre_sent=pre_timeout_sentinel):
                    eng_i=e_ref()
                    if eng_i is None:
                        return default
                    with sl:
                        if (ab[0]
                                or getattr(eng_i,'_native_job_undrained',False)
                                or getattr(eng_i,'_closed',False)
                                or (not allow_stop and (getattr(eng_i,'_stop_posted',False) or eng_i._stop_signal_set()))):
                            return default
                        stop_dl_i=eng_i._effective_stop_deadline()
                        cur_end_i=min(dl,stop_dl_i) if stop_dl_i is not None else dl
                        if time.monotonic()>=cur_end_i:
                            if (pre_sent is not None
                                    and not getattr(eng_i,'_stop_in_progress',False)
                                    and not getattr(eng_i,'_stop_posted',False)):
                                return pre_sent
                            return default
                        if (getattr(eng_i,'_native_job_undrained',False)
                                or getattr(eng_i,'_closed',False)
                                or (not allow_stop and (getattr(eng_i,'_stop_posted',False) or eng_i._stop_signal_set()))):
                            return default
                        claimed[0]=True
                        started[0]=True
                    return c()
                if posting:
                    res=eng._call_native(_invoke,allow_after_stop=allow_after_stop,default=default,deadline=deadline,posting=True)
                else:
                    res=eng._call_native(_invoke,allow_after_stop=allow_after_stop,default=default,deadline=deadline)
                _invoke=None
                with state_lock:
                    if not abandoned[0]:
                        out[0]=res
            except BaseException as exc:
                cloned=_clone_detached_exc(exc)
                with state_lock:
                    if not abandoned[0]:
                        err[0]=cloned
            finally:
                call=None
                eng=None
                completed_at[0]=time.monotonic()
                done_ev.set()
        def _on_run_start_err(exc):
            with state_lock:
                if not abandoned[0]:
                    err[0]=exc
            completed_at[0]=time.monotonic()
            done_ev.set()
        holder=_start_daemon(_run,'maa-native-read',on_start_error=_on_run_start_err)
        try:
            while not done_ev.is_set():
                if getattr(self,'_native_job_undrained',False):
                    if raise_on_timeout:
                        raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                    return default
                stop_dl=self._effective_stop_deadline()
                cur_end=min(deadline,stop_dl) if stop_dl is not None else deadline
                if not allow_after_stop and getattr(self,'_stop_deadline',None) is None:
                    try:
                        interrupted_loop=_session_interrupted(getattr(self,'session',None),deadline=cur_end,stop_deadline_fn=self._effective_stop_deadline)
                    except BaseException as exc:
                        cloned_loop=_clone_detached_exc(exc)
                        self._mark_undrained()
                        stop_dl_e=self._effective_stop_deadline()
                        cur_end_e=min(deadline,stop_dl_e) if stop_dl_e is not None else deadline
                        if raise_on_timeout or time.monotonic()>=cur_end_e:
                            raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                        raise cloned_loop
                    if interrupted_loop is not None:
                        self.stop_async('用户停止')
                if getattr(self,'_native_job_undrained',False):
                    if raise_on_timeout:
                        raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                    return default
                stop_dl=self._effective_stop_deadline()
                cur_end=min(deadline,stop_dl) if stop_dl is not None else deadline
                left=cur_end-time.monotonic()
                if left<=0:
                    if (pre_timeout_sentinel is not None
                            and not getattr(self,'_stop_in_progress',False)
                            and not getattr(self,'_stop_posted',False)):
                        with state_lock:
                            abandoned[0]=True
                            fn_box[0]=None
                            not_claimed=not fn_claimed[0]
                        if (not_claimed and not getattr(self,'_native_job_undrained',False)
                                and not getattr(self,'_stop_posted',False)):
                            return pre_timeout_sentinel
                    self._mark_undrained()
                    if raise_on_timeout:
                        raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                    return default
                step=min(0.02,left)
                if time.sleep is _REAL_SLEEP:
                    if not getattr(self,'_native_job_undrained',False):
                        done_ev.wait(step)
                else:
                    if not done_ev.wait(min(0.005,step)):
                        if not getattr(self,'_native_job_undrained',False):
                            time.sleep(step)
            if getattr(self,'_native_job_undrained',False):
                if raise_on_timeout:
                    raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                return default
            stop_dl=self._effective_stop_deadline()
            final_end=min(deadline,stop_dl) if stop_dl is not None else deadline
            finished_at=completed_at[0] if completed_at[0] is not None else time.monotonic()
            if finished_at>=final_end:
                if (pre_timeout_sentinel is not None and not fn_started[0]
                        and not getattr(self,'_native_job_undrained',False)
                        and not getattr(self,'_stop_in_progress',False)
                        and not getattr(self,'_stop_posted',False)):
                    return pre_timeout_sentinel
                self._mark_undrained()
                if raise_on_timeout:
                    raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                return default
            _join_bounded(
                holder,final_end,0.05,
                stop_deadline_fn=self._effective_stop_deadline,
                undrained_fn=lambda: getattr(self,'_native_job_undrained',False),
            )
            if getattr(self,'_native_job_undrained',False):
                if raise_on_timeout:
                    raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                return default
            with state_lock:
                if err[0] is not None:
                    try: raise err[0]
                    finally: err[0]=None
                return out[0]
        finally:
            with state_lock:
                abandoned[0]=True
                err[0]=None
                out[0]=None
                fn_box[0]=None

    def _guarded_post_call(self,fn,deadline,*args):
        if getattr(self,'_stop_lock',None) is not None:
            if getattr(self,'_native_job_undrained',False):
                return None
            stop_dl=self._effective_stop_deadline()
            cur_end=min(deadline,stop_dl) if (deadline is not None and stop_dl is not None) else (deadline if deadline is not None else stop_dl)
            expired=(cur_end is not None and time.monotonic()>=cur_end)
            if getattr(self,'_native_job_undrained',False) or expired:
                return None
            if getattr(self,'_closed',False) or getattr(self,'_stop_posted',False) or self._stop_signal_set():
                raise InterruptedError(getattr(getattr(self,'session',None),'_cancellation_reason','用户停止'))
        return fn(*args)

    def _post_native_job(self,post_fn,timeout=20,*,deadline=None):
        """Run a native post_task/post_recognition inside an already-entered _begin_post_task() section."""
        lock=getattr(self,'_stop_lock',None)
        if lock is None:
            job=None
            try:
                job=post_fn()
            finally:
                self._end_post_task(job)
            return job
        if getattr(self,'_native_job_undrained',False):
            self._end_post_task(None)
            raise RuntimeError('引擎未及时停止，请重启应用后再运行')
        now0=time.monotonic()
        stop_dl0=self._effective_stop_deadline()
        eff_dl0=deadline if deadline is not None else now0+timeout
        final_dl0=min(eff_dl0,stop_dl0) if stop_dl0 is not None else eff_dl0
        budget=max(0.0,final_dl0-now0)
        if budget<=0:
            self._mark_undrained()
            self._end_post_task(None)
            raise RuntimeError('引擎未及时停止，请重启应用后再运行')
        if getattr(self,'_closed',False) or getattr(self,'_stop_posted',False) or self._stop_signal_set():
            self._end_post_task(None)
            if getattr(self,'_native_job_undrained',False):
                raise RuntimeError('引擎未及时停止，请重启应用后再运行')
            raise InterruptedError(getattr(getattr(self,'session',None),'_cancellation_reason','用户停止'))
        deadline=final_dl0
        done_ev=threading.Event()
        state_lock=threading.Lock()
        abandoned=[False]
        out=[None]
        err=[None]
        completed_at=[None]
        fn_box=[post_fn]
        engine_ref=weakref.ref(self)
        def _do_post():
            job_local=None
            eng=None
            call=None
            try:
                with state_lock:
                    if abandoned[0]: return
                    call=fn_box[0]
                if call is None: return
                eng=engine_ref()
                if eng is None: return
                with lock:
                    stop_dl_w=eng._effective_stop_deadline()
                    cur_end_w=min(deadline,stop_dl_w) if stop_dl_w is not None else deadline
                    if getattr(eng,'_native_job_undrained',False) or time.monotonic()>=cur_end_w:
                        return
                    if getattr(eng,'_native_job_undrained',False):
                        return
                    if (getattr(eng,'_closed',False)
                            or getattr(eng,'_stop_posted',False)
                            or eng._stop_signal_set()):
                        with state_lock:
                            if not abandoned[0]:
                                err[0]=InterruptedError(getattr(getattr(eng,'session',None),'_cancellation_reason','用户停止'))
                        return
                stop_dl_w2=eng._effective_stop_deadline()
                cur_end_w2=min(deadline,stop_dl_w2) if stop_dl_w2 is not None else deadline
                if getattr(eng,'_native_job_undrained',False) or time.monotonic()>=cur_end_w2:
                    return
                if getattr(eng,'_native_job_undrained',False):
                    return
                if (getattr(eng,'_closed',False)
                        or getattr(eng,'_stop_posted',False)
                        or eng._stop_signal_set()):
                    with state_lock:
                        if not abandoned[0]:
                            err[0]=InterruptedError(getattr(getattr(eng,'session',None),'_cancellation_reason','用户停止'))
                    return
                job_local=call()
                with state_lock:
                    if not abandoned[0]:
                        out[0]=job_local
            except BaseException as exc:
                cloned=_clone_detached_exc(exc)
                with state_lock:
                    if not abandoned[0]:
                        err[0]=cloned
            finally:
                call=None
                eng=engine_ref()
                if eng is not None:
                    eng._end_post_task(job_local)
                eng=None
                completed_at[0]=time.monotonic()
                done_ev.set()
        def _on_post_start_err(exc):
            eng=engine_ref()
            if eng is not None:
                eng._end_post_task(None)
            eng=None
            with state_lock:
                if not abandoned[0]:
                    err[0]=exc
            completed_at[0]=time.monotonic()
            done_ev.set()
        try:
            holder=_start_daemon(_do_post,'maa-post-job',on_start_error=_on_post_start_err)
        except Exception:
            self._end_post_task(None)
            raise
        try:
            while not done_ev.is_set():
                if getattr(self,'_native_job_undrained',False):
                    raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                stop_dl=self._effective_stop_deadline()
                cur_end=min(deadline,stop_dl) if stop_dl is not None else deadline
                if getattr(self,'_stop_deadline',None) is None:
                    try:
                        interrupted_post=_session_interrupted(getattr(self,'session',None),deadline=cur_end,stop_deadline_fn=self._effective_stop_deadline)
                    except BaseException as exc:
                        _detach_exc(exc)
                        self._mark_undrained()
                        raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                    if interrupted_post is not None:
                        self.stop_async('用户停止')
                if getattr(self,'_native_job_undrained',False):
                    raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                stop_dl=self._effective_stop_deadline()
                cur_end=min(deadline,stop_dl) if stop_dl is not None else deadline
                left=cur_end-time.monotonic()
                if left<=0:
                    self._mark_undrained()
                    raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                step=min(0.02,left)
                if time.sleep is _REAL_SLEEP:
                    if not getattr(self,'_native_job_undrained',False):
                        done_ev.wait(step)
                else:
                    if not done_ev.wait(min(0.005,step)):
                        if not getattr(self,'_native_job_undrained',False):
                            time.sleep(step)
            if getattr(self,'_native_job_undrained',False):
                raise RuntimeError('引擎未及时停止，请重启应用后再运行')
            stop_dl=self._effective_stop_deadline()
            final_end=min(deadline,stop_dl) if stop_dl is not None else deadline
            finished_at=completed_at[0] if completed_at[0] is not None else time.monotonic()
            if finished_at>=final_end:
                self._mark_undrained()
                raise RuntimeError('引擎未及时停止，请重启应用后再运行')
            _join_bounded(
                holder,final_end,0.05,
                stop_deadline_fn=self._effective_stop_deadline,
                undrained_fn=lambda: getattr(self,'_native_job_undrained',False),
            )
            if getattr(self,'_native_job_undrained',False):
                raise RuntimeError('引擎未及时停止，请重启应用后再运行')
            with state_lock:
                if err[0] is not None:
                    try: raise err[0]
                    finally: err[0]=None
                return out[0]
        finally:
            with state_lock:
                abandoned[0]=True
                err[0]=None
                out[0]=None
                fn_box[0]=None

    def _enter_native_op(self,allow_after_stop=False,posting=False,deadline=None):
        lock=getattr(self,'_stop_lock',None)
        if lock is None:
            if getattr(self,'_closed',False) or getattr(self,'_stop_in_progress',False):
                return False
            if not allow_after_stop and (getattr(self,'_stop_posted',False) or self._stop_signal_set()):
                return False
            if deadline is not None:
                stop_dl=self._effective_stop_deadline()
                cur_end=min(deadline,stop_dl) if stop_dl is not None else deadline
                if time.monotonic()>=cur_end:
                    return False
                if getattr(self,'_closed',False) or getattr(self,'_stop_in_progress',False) or getattr(self,'_native_job_undrained',False):
                    return False
                if not allow_after_stop and (getattr(self,'_stop_posted',False) or self._stop_signal_set()):
                    return False
            return True
        with lock:
            zero=getattr(self,'_native_ops_zero',None)
            if zero is not None:
                zero.clear()
            if (getattr(self,'_closed',False) or getattr(self,'_stop_in_progress',False)
                    or getattr(self,'_native_job_undrained',False)):
                if zero is not None and getattr(self,'_native_ops',0)==0:
                    zero.set()
                return False
            if not allow_after_stop and (getattr(self,'_stop_posted',False) or self._stop_signal_set()):
                if zero is not None and getattr(self,'_native_ops',0)==0:
                    zero.set()
                return False
            if deadline is not None:
                stop_dl=self._effective_stop_deadline()
                cur_end=min(deadline,stop_dl) if stop_dl is not None else deadline
                expired_op=time.monotonic()>=cur_end
                if (expired_op
                        or getattr(self,'_closed',False) or getattr(self,'_stop_in_progress',False)
                        or getattr(self,'_native_job_undrained',False)
                        or (not allow_after_stop and (getattr(self,'_stop_posted',False) or self._stop_signal_set()))):
                    if zero is not None and getattr(self,'_native_ops',0)==0:
                        zero.set()
                    return False
            self._native_ops=getattr(self,'_native_ops',0)+1
            if posting:
                self._posting_ops=getattr(self,'_posting_ops',0)+1
            return True

    def _leave_native_op(self,wait_deferred=False,posting=False):
        lock=getattr(self,'_stop_lock',None)
        if lock is None: return
        deferred_done=None
        with lock:
            ops=max(0,getattr(self,'_native_ops',0)-1)
            self._native_ops=ops
            if posting:
                self._posting_ops=max(0,getattr(self,'_posting_ops',0)-1)
            if ops==0:
                zero=getattr(self,'_native_ops_zero',None)
                if zero is not None:
                    zero.set()
                if getattr(self,'_stop_deferred',False):
                    self._stop_deferred=False
                    deferred_done=getattr(self,'_stop_finished',None)
                    if deferred_done is None:
                        deferred_done=threading.Event()
                        self._stop_finished=deferred_done
        if deferred_done is not None:
            tasker=getattr(self,'tasker',None)
            if tasker is not None:
                self._launch_post_stop_thread(tasker,lock,deferred_done)
                if wait_deferred and not getattr(self,'_native_job_undrained',False):
                    rem_wait=min(0.02,self._remaining_drain_budget(0.02))
                    if rem_wait>0:
                        deferred_done.wait(rem_wait)
            else:
                with lock:
                    self._stop_in_progress=False
                deferred_done.set()

    def _read_job_done(self,job,deadline=None):
        if not self._enter_native_op(allow_after_stop=True,deadline=deadline):
            raise InterruptedError(getattr(getattr(self,'session',None),'_cancellation_reason','用户停止'))
        try:
            if _is_invalid_job(job):
                return True
            if deadline is not None:
                stop_dl=self._effective_stop_deadline()
                cur_end=min(deadline,stop_dl) if stop_dl is not None else deadline
                if time.monotonic()>=cur_end:
                    raise InterruptedError(getattr(getattr(self,'session',None),'_cancellation_reason','用户停止'))
            if getattr(self,'_native_job_undrained',False):
                raise InterruptedError(getattr(getattr(self,'session',None),'_cancellation_reason','用户停止'))
            return bool(job.done)
        finally:
            self._leave_native_op()

    def _read_job_succeeded(self,job,deadline=None):
        if not self._enter_native_op(allow_after_stop=True,deadline=deadline):
            return False
        try:
            if deadline is not None:
                stop_dl=self._effective_stop_deadline()
                cur_end=min(deadline,stop_dl) if stop_dl is not None else deadline
                if time.monotonic()>=cur_end:
                    return False
            if getattr(self,'_native_job_undrained',False):
                return False
            return bool(job.succeeded)
        finally:
            self._leave_native_op()

    def _read_job_get(self,job,deadline=None):
        if not self._enter_native_op(allow_after_stop=True,deadline=deadline):
            return None
        try:
            if deadline is not None:
                stop_dl=self._effective_stop_deadline()
                cur_end=min(deadline,stop_dl) if stop_dl is not None else deadline
                if time.monotonic()>=cur_end:
                    return None
            if getattr(self,'_native_job_undrained',False):
                return None
            return job.get()
        finally:
            self._leave_native_op()

    def _await_init_job(self,job,seconds):
        self._active_job=job
        done_observed=[False]
        engine_ref=weakref.ref(self)
        def _tracked_done(j,deadline=None):
            eng=engine_ref()
            if eng is None:
                raise InterruptedError('引擎已停止')
            res=eng._read_job_done(j,deadline=deadline)
            if j is job and res:
                done_observed[0]=True
            return res
        _tracked_done._accepts_deadline=True
        self._attach_session_guards()
        try:
            self.session._read_job_done=_tracked_done
        except Exception:
            pass
        overall=getattr(self,'deadline',None)
        init_dl=min(time.monotonic()+seconds,overall) if overall is not None else time.monotonic()+seconds
        try:
            if bounded is _DEFAULT_BOUNDED:
                bounded(job,0,self.session,deadline=init_dl)
            else:
                bounded(job,max(0.0,init_dl-time.monotonic()),self.session)
        except Exception as exc:
            self.session.block_gestures(str(exc))
            # Only a genuine done==True return from job.done with zero in-flight
            # native/controller ops proves completion; never infer completion from
            # exception message text or re-read job.done.
            lock=getattr(self,'_stop_lock',None)
            try:
                def _check_drained():
                    return (done_observed[0]
                            and not getattr(self,'_native_job_undrained',False)
                            and not getattr(self,'_stop_in_progress',False)
                            and getattr(self,'_stop_job',None) is None
                            and getattr(self,'_native_ops',0)==0
                            and getattr(self,'_posting_ops',0)==0
                            and self._controller_drained())
                if lock is not None:
                    with lock:
                        drained=_check_drained()
                        if drained:
                            self._closed=True
                            self._active_job=None
                        else:
                            self._mark_undrained()
                else:
                    drained=_check_drained()
                    if drained:
                        self._closed=True
                        self._active_job=None
                    else:
                        self._mark_undrained()
            except Exception:
                drained=False
                self._mark_undrained()
            if not drained:
                try:
                    exc._quarantine_engine=self
                except Exception:
                    wrapped=RuntimeError(str(exc))
                    wrapped._quarantine_engine=self
                    raise wrapped from exc
            raise
        finally:
            if getattr(self,'_closed',False):
                session=getattr(self,'session',None)
                if session is not None:
                    for attr in ('_read_job_done','_read_job_succeeded','_drain_join_budget','_stop_deadline_fn','_is_undrained'):
                        if hasattr(session,attr):
                            try: delattr(session,attr)
                            except Exception: pass
            else:
                self._attach_session_guards()
        self._active_job=None

    def retain_sink(self,sink_id,sink):
        lock=getattr(self,'_stop_lock',None)
        def _store():
            if not hasattr(self,'_retained_sinks'): self._retained_sinks=[]
            self._retained_sinks.append((sink_id,sink))
            return getattr(self,'_closed',False)
        if lock is None:
            already_closed=_store()
        else:
            with lock:
                already_closed=_store()
        if already_closed:
            self.release_sink()

    def unregister_sink(self,sink_id,sink,timeout=5):
        """Remove a temporary context sink safely when drained; retain on stop/busy/error."""
        tasker=getattr(self,'tasker',None)
        remove=getattr(tasker,'remove_context_sink',None)
        if not callable(remove):
            return None
        lock=getattr(self,'_stop_lock',None)
        if lock is None:
            try:
                undrained=bool(self.needs_quarantine())
            except Exception:
                undrained=True
            if undrained:
                self.retain_sink(sink_id,sink)
                return None
            try:
                remove(sink_id)
                return None
            except Exception as exc:
                self.retain_sink(sink_id,sink)
                msg=str(exc)
                _detach_exc(exc)
                return msg
        overall_dl=getattr(self,'deadline',None)
        with lock:
            stop_posted=bool(getattr(self,'_stop_posted',False))
            now0=time.monotonic()
            active=getattr(self,'_active_job',None)
            need_retain=(
                getattr(self,'_native_job_undrained',False)
                or getattr(self,'_closed',False)
                or getattr(self,'_stop_in_progress',False)
                or (active is not None and not _is_invalid_job(active))
                or (not stop_posted and overall_dl is not None and now0>=overall_dl)
            )
        if need_retain or not self._controller_drained():
            self.retain_sink(sink_id,sink)
            return None
        rm_dl=now0+timeout if (stop_posted or overall_dl is None) else min(now0+timeout,overall_dl)
        pre_sentinel=_PRE_TIMEOUT_SENTINEL if (not stop_posted and overall_dl is not None) else None
        removed_flag=[False]
        checked_stop_job=[None]
        def _pre_check(dl=rm_dl,allow_pre=pre_sentinel is not None):
            if getattr(self,'_native_job_undrained',False) or getattr(self,'_closed',False):
                return False
            active_now=getattr(self,'_active_job',None)
            if (active_now is not None and not _is_invalid_job(active_now)) or not self._controller_drained():
                return False
            stop_job=getattr(self,'_stop_job',None)
            if stop_job is not None and not _is_invalid_job(stop_job):
                if allow_pre:
                    return False
                checked_stop_job[0]=stop_job
            return True
        def _do_remove(rm=remove,sid=sink_id,dl=rm_dl,flag=removed_flag):
            if getattr(self,'_native_job_undrained',False) or getattr(self,'_closed',False):
                return _STOPPED_SENTINEL
            active_now=getattr(self,'_active_job',None)
            if active_now is not None and not _is_invalid_job(active_now):
                return _STOPPED_SENTINEL
            stop_job=getattr(self,'_stop_job',None)
            if stop_job is not None and not _is_invalid_job(stop_job):
                if stop_job is not checked_stop_job[0]:
                    return _STOPPED_SENTINEL
                stop_dl=self._effective_stop_deadline()
                cur_end=min(dl,stop_dl) if stop_dl is not None else dl
                if time.monotonic()>=cur_end or getattr(self,'_native_job_undrained',False):
                    return _STOPPED_SENTINEL
                if not getattr(stop_job,'done',False):
                    return _STOPPED_SENTINEL
                stop_dl2=self._effective_stop_deadline()
                cur_end2=min(dl,stop_dl2) if stop_dl2 is not None else dl
                if time.monotonic()>=cur_end2 or getattr(self,'_native_job_undrained',False):
                    return _STOPPED_SENTINEL
                active_now2=getattr(self,'_active_job',None)
                if (active_now2 is not None and not _is_invalid_job(active_now2)) or not self._controller_drained():
                    return _STOPPED_SENTINEL
            rm(sid)
            flag[0]=True
            return True
        try:
            if getattr(self._call_native_bounded,'__func__',None) is _DEFAULT_CALL_NATIVE_BOUNDED:
                res=self._call_native_bounded(
                    _do_remove,
                    allow_after_stop=True,
                    default=_STOPPED_SENTINEL,
                    timeout=timeout,
                    raise_on_timeout=False,
                    deadline=rm_dl,
                    pre_timeout_sentinel=pre_sentinel,
                    posting=True,
                    pre_check=_pre_check,
                )
            else:
                def _fallback_remove():
                    if not _pre_check():
                        return _STOPPED_SENTINEL
                    return _do_remove()
                res=self._call_native_bounded(
                    _fallback_remove,
                    allow_after_stop=True,
                    default=_STOPPED_SENTINEL,
                    timeout=timeout,
                    raise_on_timeout=False,
                    deadline=rm_dl,
                )
        except Exception as exc:
            self.retain_sink(sink_id,sink)
            msg=str(exc)
            _detach_exc(exc)
            return msg
        if res is not True or not removed_flag[0]:
            self.retain_sink(sink_id,sink)
        return None

    def _controller_drained(self):
        session=getattr(self,'session',None)
        checker=getattr(session,'inflight_callbacks',None)
        if not callable(checker): return True
        return checker()==0

    def _job_drained(self,job,deadline=None):
        if job is None or _is_invalid_job(job): return True
        if deadline is not None:
            stop_dl=self._effective_stop_deadline()
            cur_end=min(deadline,stop_dl) if stop_dl is not None else deadline
            if time.monotonic()>=cur_end:
                return False
        if getattr(self,'_native_job_undrained',False): return False
        if getattr(job,'done',False): return True
        stop_job=getattr(self,'_stop_job',None)
        if stop_job is not None and not _is_invalid_job(stop_job):
            if deadline is not None:
                stop_dl=self._effective_stop_deadline()
                cur_end=min(deadline,stop_dl) if stop_dl is not None else deadline
                exp1=time.monotonic()>=cur_end
                if exp1 or getattr(self,'_native_job_undrained',False):
                    return False
            elif getattr(self,'_native_job_undrained',False):
                return False
            if getattr(stop_job,'done',False):
                if deadline is not None:
                    stop_dl=self._effective_stop_deadline()
                    cur_end=min(deadline,stop_dl) if stop_dl is not None else deadline
                    exp2=time.monotonic()>=cur_end
                    if exp2 or getattr(self,'_native_job_undrained',False):
                        return False
                elif getattr(self,'_native_job_undrained',False):
                    return False
                status=getattr(job,'status',None)
                # Cancelled queued-not-started jobs transition to MaaStatusEnum.invalid
                # (neither pending nor running, while done remains False).
                if status is not None and not getattr(status,'pending',False) and not getattr(status,'running',False):
                    return True
        return False

    def _mark_drained(self):
        lock=getattr(self,'_stop_lock',None)
        def _apply():
            self._active_job=None
            if not hasattr(self,'_native_job_undrained'):
                self._native_job_undrained=False
        if lock is None:
            _apply()
            return
        with lock:
            _apply()

    def _snapshot_stop_state(self):
        lock=getattr(self,'_stop_lock',None)
        def _read():
            return (
                getattr(self,'_native_job_undrained',False),
                getattr(self,'_stop_in_progress',False),
                getattr(self,'_stop_posted',False),
                getattr(self,'_stop_job',None),
                getattr(self,'_native_ops',0),
            )
        if lock is None:
            return _read()
        with lock:
            return _read()

    def _is_drained_now(self,job):
        undrained1,in_prog1,posted1,stop_job1,ops1=self._snapshot_stop_state()
        if undrained1 or in_prog1 or ops1>0:
            return False
        if not self._enter_native_op(allow_after_stop=True):
            return False
        try:
            if stop_job1 is not None and not _is_invalid_job(stop_job1) and not getattr(stop_job1,'done',False):
                return False
            if not self._job_drained(job) or not self._controller_drained():
                return False
        finally:
            self._leave_native_op()
        undrained2,in_prog2,posted2,stop_job2,ops2=self._snapshot_stop_state()
        if undrained2 or in_prog2 or ops2>0 or posted2!=posted1 or stop_job2 is not stop_job1:
            return False
        return True

    def _wait_drain_with_snapshot(self,job,seconds=5,*,deadline=None):
        lock=getattr(self,'_stop_lock',None)
        def _set_undrained():
            self._mark_undrained()
        if getattr(self,'_native_job_undrained',False):
            return False,None
        if seconds<=0 and deadline is None:
            def _check_zero():
                if (getattr(self,'_native_job_undrained',False)
                        or getattr(self,'_stop_in_progress',False)
                        or getattr(self,'_native_ops',0)>0
                        or getattr(self,'_posting_ops',0)>0
                        or job is not None
                        or getattr(self,'_active_job',None) is not None
                        or getattr(self,'_stop_job',None) is not None):
                    return False,None
                if not self._controller_drained():
                    return False,None
                return True,(getattr(self,'_stop_posted',False),None,None)
            if lock is not None:
                with lock: return _check_zero()
            return _check_zero()
        now0=time.monotonic()
        stop_dl0=self._effective_stop_deadline()
        eff_dl0=deadline if deadline is not None else now0+seconds
        final_dl0=min(eff_dl0,stop_dl0) if stop_dl0 is not None else eff_dl0
        budget=max(0.0,final_dl0-now0)
        if budget<=0:
            _set_undrained()
            return False,None
        done_ev=threading.Event()
        abandoned=[False]
        outcome=[None]
        completed_at=[None]
        poll_end=final_dl0
        enforce_post_clock=(lock is not None or stop_dl0 is not None or deadline is not None or time.monotonic is _REAL_MONOTONIC)
        poll_dl=poll_end if enforce_post_clock else None
        def _poll():
            iters=0
            while not abandoned[0]:
                try:
                    snap=self._drain_snapshot_ready(job,deadline=poll_dl)
                except BaseException as exc:
                    _detach_exc(exc)
                    outcome[0]=None
                    if enforce_post_clock or iters>0:
                        completed_at[0]=time.monotonic()
                    done_ev.set()
                    return
                if snap is not None:
                    if enforce_post_clock or iters>0:
                        completed_at[0]=time.monotonic()
                    outcome[0]=snap
                    done_ev.set()
                    return
                iters+=1
                stop_dl=self._effective_stop_deadline()
                cur_end=min(poll_end,stop_dl) if stop_dl is not None else poll_end
                left=cur_end-time.monotonic()
                if left<=0:
                    outcome[0]=None
                    completed_at[0]=time.monotonic()
                    done_ev.set()
                    return
                time.sleep(min(.05,left))
        def _on_drain_start_err(exc):
            outcome[0]=None
            completed_at[0]=time.monotonic()
            done_ev.set()
        holder=_start_daemon(_poll,'maa-drain-check',on_start_error=_on_drain_start_err)
        try:
            left=budget
            while not done_ev.is_set():
                if getattr(self,'_native_job_undrained',False):
                    abandoned[0]=True
                    return False,None
                if enforce_post_clock:
                    stop_dl=self._effective_stop_deadline()
                    cur_end=min(poll_end,stop_dl) if stop_dl is not None else poll_end
                    left=cur_end-time.monotonic()
                    if left<=0:
                        abandoned[0]=True
                        _set_undrained()
                        return False,None
                done_ev.wait(min(0.02,left))
                if done_ev.is_set():
                    break
                if getattr(self,'_native_job_undrained',False):
                    abandoned[0]=True
                    return False,None
                stop_dl=self._effective_stop_deadline()
                cur_end=min(poll_end,stop_dl) if stop_dl is not None else poll_end
                left=cur_end-time.monotonic()
                if left<=0:
                    abandoned[0]=True
                    _set_undrained()
                    return False,None
            if getattr(self,'_native_job_undrained',False):
                return False,None
            stop_dl=self._effective_stop_deadline()
            final_end=min(poll_end,stop_dl) if stop_dl is not None else poll_end
            if outcome[0] is None:
                if completed_at[0] is not None and completed_at[0]>=final_end:
                    _set_undrained()
                return False,None
            if completed_at[0] is not None or stop_dl is not None:
                finished_at=completed_at[0] if completed_at[0] is not None else time.monotonic()
                if finished_at>=final_end:
                    _set_undrained()
                    return False,None
            if getattr(self,'_native_job_undrained',False):
                return False,None
            _join_bounded(
                holder,final_end,0.05,
                stop_deadline_fn=self._effective_stop_deadline,
                undrained_fn=lambda: getattr(self,'_native_job_undrained',False),
            )
            if getattr(self,'_native_job_undrained',False):
                return False,None
            return True,outcome[0]
        finally:
            abandoned[0]=True

    def _wait_drain(self,job,seconds=5,*,deadline=None):
        ok,_=self._wait_drain_with_snapshot(job,seconds,deadline=deadline)
        return ok

    def needs_quarantine(self):
        try:
            if not hasattr(self,'_native_job_undrained'): return True
            job=getattr(self,'_active_job',None)
            return not self._is_drained_now(job)
        except Exception:
            return True

    def release_sink(self,timeout=5):
        remove=getattr(getattr(self,'tasker',None),'remove_context_sink',None)
        lock=getattr(self,'_stop_lock',None)
        def _clear_refs():
            if hasattr(self,'invitation_callback'):
                self.invitation_callback=None
            session=getattr(self,'session',None)
            if session is not None:
                for attr in ('_read_job_done','_read_job_succeeded','_drain_join_budget','_stop_deadline_fn','_is_undrained'):
                    if hasattr(session,attr):
                        try: delattr(session,attr)
                        except Exception: pass
        def _set_undrained():
            self._mark_undrained()
        now0=time.monotonic() if lock is not None else None
        if lock is not None:
            with lock:
                if getattr(self,'_native_job_undrained',False):
                    return False
                stop_dl_i=self._effective_stop_deadline()
                end_i=min(now0+timeout,stop_dl_i) if stop_dl_i is not None else now0+timeout
                if time.monotonic()>=end_i:
                    self._mark_undrained()
                    return False
                primary_id=getattr(self,'sink_id',None)
                retained=list(getattr(self,'_retained_sinks',None) or ())
                if primary_id is None and not retained:
                    _clear_refs()
                    return True
                if not callable(remove):
                    self.sink_id=None
                    if hasattr(self,'_retained_sinks'): self._retained_sinks=[]
                    _clear_refs()
                    return True
        else:
            gate=self._close_gate_lock()
            with gate:
                if getattr(self,'_native_job_undrained',False):
                    return False
                primary_id=getattr(self,'sink_id',None)
                retained=list(getattr(self,'_retained_sinks',None) or ())
                if primary_id is None and not retained:
                    _clear_refs()
                    return True
                if not callable(remove):
                    self.sink_id=None
                    if hasattr(self,'_retained_sinks'): self._retained_sinks=[]
                    _clear_refs()
                    return True
        if now0 is None:
            now0=time.monotonic()
        stop_dl0=self._effective_stop_deadline()
        eff_dl0=now0+timeout
        deadline=min(eff_dl0,stop_dl0) if stop_dl0 is not None else eff_dl0
        if time.monotonic()>=deadline:
            _set_undrained()
            return False
        sids=[]
        if primary_id is not None:
            sids.append(('primary',primary_id))
        for retained_id,_ in retained:
            sids.append(('retained',retained_id))
        done_ev=threading.Event()
        abandoned=[False]
        ok_flags=[False]*len(sids)
        raw_ids=[item[1] for item in sids]
        completed_at=[None]
        engine_ref=weakref.ref(self)
        def _do_remove():
            eng=None
            try:
                if abandoned[0]: return
                eng=engine_ref()
                if eng is None: return
                for idx,sid in enumerate(raw_ids):
                    if abandoned[0] or getattr(eng,'_native_job_undrained',False): return
                    stop_dl_r=eng._effective_stop_deadline()
                    cur_end_r=min(deadline,stop_dl_r) if stop_dl_r is not None else deadline
                    if time.monotonic()>=cur_end_r: return
                    if abandoned[0] or getattr(eng,'_native_job_undrained',False): return
                    try:
                        remove(sid)
                        ok_flags[idx]=True
                    except BaseException as exc:
                        _detach_exc(exc)
            finally:
                eng=None
                completed_at[0]=time.monotonic()
                done_ev.set()
        def _on_remove_start_err(exc):
            completed_at[0]=time.monotonic()
            done_ev.set()
        holder=_start_daemon(_do_remove,'maa-release-sink',on_start_error=_on_remove_start_err)
        try:
            while not done_ev.is_set():
                if getattr(self,'_native_job_undrained',False):
                    abandoned[0]=True
                    return False
                stop_dl=self._effective_stop_deadline()
                cur_end=min(deadline,stop_dl) if stop_dl is not None else deadline
                left=cur_end-time.monotonic()
                if left<=0:
                    abandoned[0]=True
                    _set_undrained()
                    return False
                step=min(0.05,left)
                if time.sleep is _REAL_SLEEP:
                    if not getattr(self,'_native_job_undrained',False):
                        done_ev.wait(step)
                else:
                    if not done_ev.wait(min(0.005,step)):
                        if not getattr(self,'_native_job_undrained',False):
                            time.sleep(step)
            if getattr(self,'_native_job_undrained',False):
                return False
            stop_dl=self._effective_stop_deadline()
            final_end=min(deadline,stop_dl) if stop_dl is not None else deadline
            finished_at=completed_at[0] if completed_at[0] is not None else time.monotonic()
            if finished_at>=final_end:
                _set_undrained()
                return False
            _join_bounded(
                holder,final_end,0.05,
                stop_deadline_fn=self._effective_stop_deadline,
                undrained_fn=lambda: getattr(self,'_native_job_undrained',False),
            )
            if getattr(self,'_native_job_undrained',False):
                return False
        finally:
            abandoned[0]=True
        def _apply_updates():
            if getattr(self,'_native_job_undrained',False):
                return False
            stop_dl_a=self._effective_stop_deadline()
            end_a=min(deadline,stop_dl_a) if stop_dl_a is not None else deadline
            if time.monotonic()>=end_a:
                self._mark_undrained()
                return False
            removed_retained=set()
            for idx,(kind,sid) in enumerate(sids):
                if kind=='primary':
                    if ok_flags[idx] and getattr(self,'sink_id',None)==sid:
                        self.sink_id=None
                elif ok_flags[idx]:
                    removed_retained.add(sid)
            if removed_retained and hasattr(self,'_retained_sinks'):
                self._retained_sinks=[(rid,robj) for rid,robj in self._retained_sinks if rid not in removed_retained]
            if not all(ok_flags):
                self._mark_undrained()
                return False
            _clear_refs()
            return True
        if lock is not None:
            with lock:
                return _apply_updates()
        with self._close_gate_lock():
            return _apply_updates()

    def _drain_snapshot_ready(self,job,deadline=None):
        undrained1,in_prog1,posted1,stop_job1,ops1=self._snapshot_stop_state()
        if undrained1 or in_prog1 or ops1>0:
            return None
        if not self._enter_native_op(allow_after_stop=True,deadline=deadline):
            return None
        try:
            if stop_job1 is not None and not _is_invalid_job(stop_job1):
                if deadline is not None:
                    stop_dl=self._effective_stop_deadline()
                    cur_end=min(deadline,stop_dl) if stop_dl is not None else deadline
                    if time.monotonic()>=cur_end:
                        return None
                if getattr(self,'_native_job_undrained',False):
                    return None
                if not getattr(stop_job1,'done',False):
                    return None
                if deadline is not None:
                    stop_dl=self._effective_stop_deadline()
                    cur_end=min(deadline,stop_dl) if stop_dl is not None else deadline
                    exp_s=time.monotonic()>=cur_end
                    if exp_s or getattr(self,'_native_job_undrained',False):
                        return None
                elif getattr(self,'_native_job_undrained',False):
                    return None
            if not self._job_drained(job,deadline=deadline) or not self._controller_drained():
                return None
        finally:
            self._leave_native_op()
        undrained2,in_prog2,posted2,stop_job2,ops2=self._snapshot_stop_state()
        if undrained2 or in_prog2 or ops2>0 or posted2!=posted1 or stop_job2 is not stop_job1:
            return None
        return (posted2,stop_job2,job)

    def try_close(self,wait_seconds=5):
        """Atomically mark the engine closed for release if drained, blocking late post_stop()."""
        lock=getattr(self,'_stop_lock',None)
        gate=self._close_gate_lock()
        def _inflight_zero():
            sess=getattr(self,'session',None)
            if sess is None: return True
            fn=getattr(sess,'inflight_callbacks',None)
            return fn()==0 if callable(fn) else True
        def _try_mark_closed_fast(fast_deadline=None):
            # Compute _controller_drained() outside gate so hooks cannot deadlock on gate,
            # then re-check all pure-in-memory fields + inflight callbacks atomically under gate.
            ctrl_ok=self._controller_drained()
            with gate:
                if not ctrl_ok or not _inflight_zero():
                    return False
                if getattr(self,'_native_job_undrained',True) is not False:
                    return False
                if (getattr(self,'_stop_in_progress',False) or getattr(self,'_native_ops',0)>0
                        or getattr(self,'_posting_ops',0)>0):
                    return False
                if getattr(self,'_active_job',None) is not None or getattr(self,'_stop_job',None) is not None:
                    return False
                stop_dl_f=self._effective_stop_deadline()
                eff_dl_f=(min(fast_deadline,stop_dl_f) if (fast_deadline is not None and stop_dl_f is not None)
                          else (fast_deadline if fast_deadline is not None else stop_dl_f))
                if eff_dl_f is not None and time.monotonic()>=eff_dl_f:
                    return False
                self._closed=True
                return True
        if lock is None:
            start_ts_u=time.monotonic() if wait_seconds>0 else None
            if _try_mark_closed_fast(start_ts_u+wait_seconds if start_ts_u is not None else None): return True
            if getattr(self,'_native_job_undrained',True) is not False:
                return False
            if wait_seconds<=0:
                return False
            stop_dl0_u=self._effective_stop_deadline()
            deadline=min(start_ts_u+wait_seconds,stop_dl0_u) if stop_dl0_u is not None else start_ts_u+wait_seconds
            if time.monotonic()>=deadline:
                with gate:
                    self._mark_undrained()
                return False
            while True:
                stop_dl=self._effective_stop_deadline()
                cur_end=min(deadline,stop_dl) if stop_dl is not None else deadline
                remaining=cur_end-time.monotonic()
                if remaining<=0:
                    with gate:
                        self._mark_undrained()
                    return False
                ok,snap=self._wait_drain_with_snapshot(getattr(self,'_active_job',None),remaining,deadline=cur_end)
                if not ok or snap is None:
                    with gate:
                        self._mark_undrained()
                    return False
                posted_s,stop_job_s,active_job_s=snap
                ctrl_ok=self._controller_drained()
                with gate:
                    stop_dl2=self._effective_stop_deadline()
                    end2=min(deadline,stop_dl2) if stop_dl2 is not None else deadline
                    if (ctrl_ok and _inflight_zero()
                            and getattr(self,'_native_job_undrained',True) is False
                            and not getattr(self,'_stop_in_progress',False)
                            and getattr(self,'_native_ops',0)==0
                            and getattr(self,'_posting_ops',0)==0
                            and getattr(self,'_stop_posted',False)==posted_s
                            and getattr(self,'_stop_job',None) is stop_job_s
                            and getattr(self,'_active_job',None) is active_job_s
                            and time.monotonic()<end2):
                        self._closed=True
                        return True
        start_ts=time.monotonic()
        if _try_mark_closed_fast(start_ts+wait_seconds if wait_seconds>0 else None): return True
        if getattr(self,'_native_job_undrained',True) is not False:
            return False
        if wait_seconds<=0:
            return False
        stop_dl0=self._effective_stop_deadline()
        deadline=min(start_ts+wait_seconds,stop_dl0) if stop_dl0 is not None else start_ts+wait_seconds
        if time.monotonic()>=deadline:
            with lock:
                self._mark_undrained()
                return False
        while True:
            stop_dl=self._effective_stop_deadline()
            cur_end=min(deadline,stop_dl) if stop_dl is not None else deadline
            remaining=cur_end-time.monotonic()
            if remaining<=0:
                with lock:
                    self._mark_undrained()
                    return False
            ok,snap=self._wait_drain_with_snapshot(getattr(self,'_active_job',None),remaining,deadline=cur_end)
            if not ok or snap is None:
                with lock:
                    self._mark_undrained()
                    return False
            posted_s,stop_job_s,active_job_s=snap
            ctrl_ok=self._controller_drained()
            with lock:
                stop_dl2=self._effective_stop_deadline()
                end2=min(deadline,stop_dl2) if stop_dl2 is not None else deadline
                if (ctrl_ok and _inflight_zero()
                        and getattr(self,'_native_job_undrained',True) is False
                        and not getattr(self,'_stop_in_progress',False)
                        and getattr(self,'_native_ops',0)==0
                        and getattr(self,'_posting_ops',0)==0
                        and getattr(self,'_stop_posted',False)==posted_s
                        and getattr(self,'_stop_job',None) is stop_job_s
                        and getattr(self,'_active_job',None) is active_job_s
                        and time.monotonic()<end2):
                    self._closed=True
                    return True

    def _launch_post_stop_thread(self,tasker,lock,done):
        gate=lock if lock is not None else self._close_gate_lock()
        def _runner():
            try:
                stop_job=tasker.post_stop()
            except BaseException as exc:
                _detach_exc(exc)
                with gate:
                    self._mark_undrained()
                    self._stop_in_progress=False
                self._wake_exec()
                done.set()
                return
            with gate:
                if stop_job is not None and not _is_invalid_job(stop_job):
                    self._stop_job=stop_job
                self._stop_in_progress=False
            self._wake_exec()
            done.set()
        def _on_stop_start_err(exc):
            with gate:
                self._mark_undrained()
                self._stop_in_progress=False
            self._wake_exec()
            done.set()
        _start_daemon(_runner,'maa-post-stop',on_start_error=_on_stop_start_err)

    def _begin_post_task(self,deadline=None):
        """Check stop/budget/day boundaries and atomically enter the post_task section.
        Returns None when posting is allowed, or (state, reason) when posting must be skipped."""
        lock=getattr(self,'_stop_lock',None)
        if lock is None:
            # Preserve direct Engine.__new__() legacy test doubles without _stop_lock.
            if getattr(self,'_stop_posted',False):
                return ('stopped','用户停止')
            return None
        # Check external boundaries outside _stop_lock first.
        overall_deadline=getattr(self,'deadline',None)
        eff_deadline=min(deadline,overall_deadline) if (deadline is not None and overall_deadline is not None) else (deadline if deadline is not None else overall_deadline)
        session=getattr(self,'session',None)
        if session is not None:
            blocked=getattr(session,'_gesture_blocked',None)
            if blocked is not None and blocked.is_set():
                return ('stopped',getattr(session,'_cancellation_reason','用户停止'))
            stop_ev=getattr(session,'stop_event',None)
            if stop_ev is not None and stop_ev.is_set():
                return ('stopped','用户停止')
        now_pre=time.monotonic()
        if overall_deadline is not None and now_pre>=overall_deadline:
            return ('stopped','运行时间预算已到，已停止。')
        if deadline is not None and now_pre>=deadline:
            return ('failed','单项任务超时，已停止。')
        if session is not None:
            if self._session_stopped(deadline=eff_deadline):
                return ('stopped','用户停止')
            if getattr(session,'failure',None):
                return ('failed',session.failure)
            day=getattr(session,'day',None)
            day_provider=getattr(session,'day_provider',None)
            if day is not None and callable(day_provider) and day_provider()!=day:
                return ('stopped','运行跨越每日边界，已停止。')
        now_post=time.monotonic()
        if overall_deadline is not None and now_post>=overall_deadline:
            return ('stopped','运行时间预算已到，已停止。')
        if deadline is not None and now_post>=deadline:
            return ('failed','单项任务超时，已停止。')
        if not self._enter_native_op(allow_after_stop=False,posting=True,deadline=eff_deadline):
            if getattr(self,'_stop_posted',False) or self._stop_signal_set():
                return ('stopped','用户停止')
            now_late=time.monotonic()
            if overall_deadline is not None and now_late>=overall_deadline:
                return ('stopped','运行时间预算已到，已停止。')
            if deadline is not None and now_late>=deadline:
                return ('failed','单项任务超时，已停止。')
            return ('stopped','用户停止')
        return None

    def _end_post_task(self,job):
        lock=getattr(self,'_stop_lock',None)
        if lock is None:
            if job is not None and not _is_invalid_job(job):
                self._active_job=job
            return
        with lock:
            if job is not None and not _is_invalid_job(job):
                self._active_job=job
        self._leave_native_op(wait_deferred=True,posting=True)

    def _watch_deferred_read_stop(self,tasker,lock,done):
        # For normal fast native reads (<1ms), _leave_native_op() fires post_stop() first.
        # If a status read hangs (>50ms) and no post_task is in flight, fire post_stop() anyway.
        zero=getattr(self,'_native_ops_zero',None)
        def _watchdog():
            wait_w=min(0.05,self._remaining_drain_budget(0.05))
            if wait_w>0:
                if zero is not None:
                    if zero.wait(wait_w):
                        return
                else:
                    _REAL_SLEEP(wait_w)
            elif zero is not None and zero.is_set():
                return
            should_fire=False
            with lock:
                if getattr(self,'_stop_deferred',False) and getattr(self,'_posting_ops',0)==0:
                    self._stop_deferred=False
                    should_fire=True
            if should_fire:
                self._launch_post_stop_thread(tasker,lock,done)
        def _on_watchdog_start_err(exc):
            should_wake=False
            with lock:
                if getattr(self,'_stop_deferred',False):
                    self._stop_deferred=False
                    self._mark_undrained()
                    self._stop_in_progress=False
                    should_wake=True
            if should_wake:
                self._wake_exec()
                done.set()
        _start_daemon(_watchdog,'maa-stop-watchdog',on_start_error=_on_watchdog_start_err)

    def stop(self,reason='引擎已停止'):
        # Close the Python gate BEFORE invoking native cancellation, even if the
        # native call raises, hangs, or subsequently invokes a retained callback.
        self.session.block_gestures(reason)
        self._wake_exec()
        lock=getattr(self,'_stop_lock',None)
        if lock is not None:
            with lock:
                self._stamp_stop_deadline_locked()
        tasker=getattr(self,'tasker',None)
        if tasker is None: return
        done=getattr(self,'_stop_finished',None)
        if lock is None:
            gate=self._close_gate_lock()
            with gate:
                if getattr(self,'_closed',False) or getattr(self,'_stop_posted',False):
                    return
                self._stop_posted=True
                self._stop_in_progress=True
            try:
                stop_job=tasker.post_stop()
            except Exception:
                with gate:
                    self._mark_undrained()
                    self._stop_in_progress=False
                if done is not None: done.set()
                raise
            with gate:
                if stop_job is not None and not _is_invalid_job(stop_job):
                    self._stop_job=stop_job
                self._stop_in_progress=False
            if done is not None: done.set()
            return
        deferred=False
        with lock:
            # Post at most one native stop job per Engine; a second post_stop()
            # clears Maa's queue and turns the first stop job invalid.
            if getattr(self,'_closed',False) or getattr(self,'_stop_posted',False):
                return
            self._stop_posted=True
            self._stop_in_progress=True
            self._stamp_stop_deadline_locked()
            if getattr(self,'_native_ops',0)>0:
                self._stop_deferred=True
                deferred=True
        if deferred:
            if getattr(self,'_posting_ops',0)==0:
                if done is None:
                    with lock:
                        done=getattr(self,'_stop_finished',None) or threading.Event()
                        self._stop_finished=done
                self._watch_deferred_read_stop(tasker,lock,done)
            return
        # Never hold _stop_lock across the native post_stop() call so try_close()
        # remains strictly bounded even if native cancellation stalls.
        try:
            stop_job=tasker.post_stop()
        except Exception:
            with lock:
                self._mark_undrained()
                self._stop_in_progress=False
            if done is not None: done.set()
            raise
        with lock:
            if stop_job is not None and not _is_invalid_job(stop_job):
                self._stop_job=stop_job
            self._stop_in_progress=False
        if done is not None: done.set()

    def stop_async(self,reason='引擎已停止',grace=0.02):
        """Close gesture gate synchronously and post native cancellation off-thread."""
        if 'stop' in getattr(self,'__dict__',{}):
            self.stop(reason)
            return
        self.session.block_gestures(reason)
        self._wake_exec()
        lock=getattr(self,'_stop_lock',None)
        if lock is not None:
            with lock:
                self._stamp_stop_deadline_locked()
        tasker=getattr(self,'tasker',None)
        if tasker is None: return
        def _claim():
            if getattr(self,'_closed',False) or getattr(self,'_stop_posted',False):
                return None,False
            self._stop_posted=True
            self._stop_in_progress=True
            if lock is not None:
                self._stamp_stop_deadline_locked()
            done=getattr(self,'_stop_finished',None)
            if done is None:
                done=threading.Event()
                self._stop_finished=done
            if getattr(self,'_native_ops',0)>0:
                self._stop_deferred=True
                return done,True
            return done,False
        gate=self._close_gate_lock()
        with gate:
            done,deferred=_claim()
        if done is None: return
        if deferred:
            if lock is not None and getattr(self,'_posting_ops',0)==0:
                self._watch_deferred_read_stop(tasker,lock,done)
            return
        self._launch_post_stop_thread(tasker,lock,done)
        if grace>0:
            rem_grace=min(grace,self._remaining_drain_budget(grace))
            if rem_grace>0:
                done.wait(rem_grace)

    def _stop_and_drain(self,job,reason='引擎已停止',seconds=5):
        if getattr(self,'_stop_lock',None) is None:
            self.stop_async(reason)
            return self._wait_drain(job,seconds)
        fallback_deadline=time.monotonic()+seconds
        self.stop_async(reason)
        if self._effective_stop_deadline() is not None:
            remaining=self._remaining_drain_budget(seconds)
        else:
            remaining=max(0.0,fallback_deadline-time.monotonic())
        return self._wait_drain(job,remaining)

    def stop_and_try_close(self,reason='引擎已停止',wait_seconds=5):
        if getattr(self,'_stop_lock',None) is None:
            self.stop_async(reason)
            return self.try_close(wait_seconds)
        fallback_deadline=time.monotonic()+wait_seconds
        self.stop_async(reason)
        if self._effective_stop_deadline() is not None:
            remaining=self._remaining_drain_budget(wait_seconds)
        else:
            remaining=max(0.0,fallback_deadline-time.monotonic())
        return self.try_close(remaining)

    def invitation_settings(self,lease,command):
        """One bounded native callback; cancellation uses the same gesture gate."""
        from maa.custom_action import CustomAction
        from .duel_modes import GameplayFlow
        from .invite_settings import InvitationUI
        from .visual_flow import FlowStopped, local_deadline
        if command not in ('begin','restore'):raise ValueError('未知邀请设置操作')
        overall_deadline=getattr(self,'deadline',None)
        inv_deadline=time.monotonic()+90
        if overall_deadline is not None:
            inv_deadline=min(inv_deadline,overall_deadline)
        session=self.session;journal=getattr(self,'journal',None);outcome={}
        def lease_pending():
            try: return bool(lease.pending())
            except Exception: return True
        class Settings(CustomAction):
            def __init__(self,sess,jrn,ls,cmd,out,pending_fn,step_deadline):
                super().__init__()
                self._session=sess; self._journal=jrn; self._lease=ls
                self._command=cmd; self._outcome=out; self._pending=pending_fn
                self._deadline=step_deadline
            def run(self,context,args):
                flow=GameplayFlow(self._session,GuardedContext(context,self._session).run_recognition,journal=self._journal)
                try:
                    step_end=flow.now()+max(0.0,self._deadline-time.monotonic())
                    with local_deadline(flow,step_end,'邀请设置超时'):
                        self._outcome['value']=getattr(self._lease,self._command)(InvitationUI(flow))
                    if flow.evidence:self._outcome['value']['evidence']=flow.evidence
                except Exception as exc:
                    self._outcome['value']=dict(state='failed',reason=str(exc),restore_pending=self._pending())
                    if flow.evidence:self._outcome['value']['evidence']=flow.evidence
                    if self._journal and flow.image is not None:
                        try: self._outcome['value']['diagnostic']=self._journal.record_diagnostic(flow.image)
                        except Exception: pass
                return True
        callback=Settings(session,journal,lease,command,outcome,lease_pending,inv_deadline)
        reg_dl=min(time.monotonic()+20,inv_deadline)
        reg=self._call_native_bounded(
            lambda r=self.resource,cb=callback: r.register_custom_action('InvitationSettings',cb),
            allow_after_stop=False,default=_STOPPED_SENTINEL,timeout=20,raise_on_timeout=True,deadline=reg_dl)
        if reg is _STOPPED_SENTINEL:
            self._mark_drained()
            return dict(state='failed',reason='用户停止',restore_pending=lease_pending())
        if not reg:
            raise RuntimeError('邀请设置回调注册失败')
        # Retain the callback if native cancellation cannot drain immediately.
        self.invitation_callback=callback
        payload={'InvitationSettings':dict(
            action=dict(type='Custom',param=dict(custom_action='InvitationSettings')),
            next=[],pre_delay=0,post_delay=0)}
        blocked_before=self._begin_post_task(deadline=inv_deadline)
        if blocked_before is not None:
            blocker=getattr(self.session,'block_gestures',None)
            if callable(blocker): blocker(blocked_before[1])
            self._mark_drained()
            return dict(state='failed',reason=blocked_before[1],restore_pending=lease_pending())
        post_task_fn=self.tasker.post_task
        try:
            job=self._post_native_job(
                lambda pfn=post_task_fn,pl=payload: self._guarded_post_call(pfn,inv_deadline,'InvitationSettings',pl),
                timeout=90,
                deadline=inv_deadline,
            )
        except InterruptedError as exc:
            blocker=getattr(self.session,'block_gestures',None)
            if callable(blocker): blocker(str(exc) or '用户停止')
            if not self._wait_drain(None,self._remaining_drain_budget(5)):
                self._mark_undrained()
                raise RuntimeError('引擎未及时停止，请重启应用后再运行') from exc
            self._mark_drained()
            return dict(state='failed',reason=str(exc) or '用户停止',restore_pending=lease_pending())
        self._attach_session_guards()
        try:
            if bounded is _DEFAULT_BOUNDED:
                bounded(job,0,self.session,deadline=inv_deadline)
            else:
                bounded(job,90,self.session)
        except Exception as exc:
            fallback_deadline=time.monotonic()+5
            is_isolation_exc=isinstance(exc,RuntimeError) and '引擎未及时停止' in str(exc)
            was_undrained=bool(getattr(self,'_native_job_undrained',False))
            self.stop_async(str(exc))
            if is_isolation_exc or was_undrained or getattr(self,'_native_job_undrained',False):
                self._mark_undrained()
                if is_isolation_exc:
                    raise
                raise RuntimeError('引擎未及时停止，请重启应用后再运行') from exc
            drain_deadline=self._effective_stop_deadline()
            if drain_deadline is None:
                drain_deadline=fallback_deadline
            # Only a drained, permanently gesture-blocked session may be
            # released for a later explicit run. A drain timeout propagates
            # with engine ownership intact so api.run quarantines it.
            if bounded is _DEFAULT_BOUNDED:
                rem=max(0.0,drain_deadline-time.monotonic())
                if not self._wait_drain(job,rem):
                    self._mark_undrained()
                    if time.monotonic()<drain_deadline:
                        raise RuntimeError('引擎未及时停止，请重启应用后再运行') from exc
                    raise TimeoutError('Maa操作超时') from exc
            else:
                waited_stop=False
                while getattr(self,'_stop_in_progress',False):
                    waited_stop=True
                    rem=drain_deadline-time.monotonic()
                    if rem<=0:
                        self._mark_undrained()
                        raise TimeoutError('Maa操作超时') from exc
                    time.sleep(min(.05,rem))
                try:
                    bounded(job,max(0.0,drain_deadline-time.monotonic()) if waited_stop else 5,require_success=False)
                except TimeoutError:
                    if not self._wait_drain(job,0):
                        self._mark_undrained()
                        raise
                except Exception:
                    self._mark_undrained()
                    raise
                if not self._wait_drain(None,max(0.0,drain_deadline-time.monotonic())):
                    self._mark_undrained()
                    raise TimeoutError('Maa操作超时') from exc
            self._mark_drained()
            return dict(state='failed',reason=str(exc),restore_pending=lease_pending())
        drain_target=job if bounded is _DEFAULT_BOUNDED else None
        if bounded is _DEFAULT_BOUNDED:
            drain_dl=min(time.monotonic()+5,inv_deadline)
            drained_ok,_=self._wait_drain_with_snapshot(drain_target,self._remaining_drain_budget(5),deadline=drain_dl)
        else:
            drained_ok=self._wait_drain(drain_target,self._remaining_drain_budget(5))
        if not drained_ok or getattr(self,'_native_job_undrained',False):
            self._mark_undrained()
            raise RuntimeError('引擎未及时停止，请重启应用后再运行')
        self._mark_drained()
        if 'value' not in outcome:raise RuntimeError('邀请设置回调未执行')
        return outcome['value']

    def execute(self,item):
        from .free_reward_receipts import execute_with_receipts
        return execute_with_receipts(self,item,self._execute)

    def _execute(self,item):
        self.session.gameplay_failure=None  # Evidence belongs to this execution only.
        if item['id']=='quiz':self.session.quiz_weekly_result=None
        if item['id']=='family_blessing':self.session.family_blessing_result=None
        trial=item.get('trial') or {}
        task_cap=gameplay_task_cap(item['gameplay']) if 'gameplay' in item and not trial and not (item['id']=='treasure' and item['gameplay']['mode']=='readonly') else trial_task_cap(trial)
        now_start=time.monotonic()
        task_deadline=now_start+task_cap
        overall_deadline=getattr(self,'deadline',None)
        deadline=min(task_deadline,overall_deadline) if overall_deadline is not None else task_deadline
        entry=item['entry']; overrides=item['overrides']
        blocked_before=self._begin_post_task(deadline=deadline)
        if blocked_before is not None:
            blocker=getattr(self.session,'block_gestures',None)
            if callable(blocker): blocker(blocked_before[1])
            self._mark_drained()
            return dict(id=item['id'],name=item['name'],state=blocked_before[0],reason=blocked_before[1],evidence=[])
        post_task_fn=self.tasker.post_task
        try:
            job=self._post_native_job(
                lambda pfn=post_task_fn,en=entry,ov=overrides: self._guarded_post_call(pfn,deadline,en,ov),
                timeout=task_cap,
                deadline=deadline,
            )
        except InterruptedError as exc:
            blocker=getattr(self.session,'block_gestures',None)
            if callable(blocker): blocker(str(exc) or '用户停止')
            if not self._wait_drain(None,self._remaining_drain_budget(5)):
                self._mark_undrained()
                raise RuntimeError('引擎未及时停止，请重启应用后再运行') from exc
            self._mark_drained()
            return dict(id=item['id'],name=item['name'],state='stopped',reason=str(exc) or '用户停止',evidence=[])
        timed_out=False
        overall_timeout=False
        crossed_day=False
        def _crossed_day():
            day=getattr(self.session,'day',None)
            day_provider=getattr(self.session,'day_provider',None)
            return bool(day is not None and callable(day_provider) and day_provider()!=day)
        if getattr(self,'_stop_lock',None) is None:
            wake_u=threading.Event()
            self._exec_wake=wake_u
            stop_ev_u=getattr(self.session,'stop_event',None)
            blocked_ev_u=getattr(self.session,'_gesture_blocked',None)
            try:
                first_poll=True
                now_loop=now_start
                while True:
                    if getattr(self,'_native_job_undrained',False) or getattr(self,'_stop_in_progress',False) or getattr(self,'_stop_posted',False):
                        if getattr(self,'_native_job_undrained',False) or not self._stop_and_drain(job,self.session.failure or '已停止',5):
                            self._mark_undrained()
                            raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                        break
                    if not first_poll:
                        crossed_day=_crossed_day()
                        now_loop=time.monotonic()
                        if self._session_stopped(deadline=deadline) or self.session.failure or now_loop>=deadline or crossed_day:
                            timed_out=not crossed_day and now_loop>=deadline
                            overall_timeout=timed_out and overall_deadline is not None and deadline==overall_deadline
                            reason=('运行跨越每日边界，已停止' if crossed_day else ('运行时间预算已到' if overall_timeout else ('单项任务超时' if timed_out else (self.session.failure or '已停止'))))
                            if not self._stop_and_drain(job,reason,5):
                                self._mark_undrained()
                                raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                            break
                    try:
                        job_done=self._read_job_done(job)
                    except InterruptedError:
                        if not self._stop_and_drain(job,self.session.failure or '已停止',5):
                            self._mark_undrained()
                            raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                        break
                    if job_done:
                        now_done=time.monotonic()
                        crossed_day=_crossed_day()
                        if now_done>=deadline or crossed_day:
                            timed_out=not crossed_day and now_done>=deadline
                            overall_timeout=timed_out and overall_deadline is not None and deadline==overall_deadline
                            reason='运行跨越每日边界，已停止' if crossed_day else ('运行时间预算已到' if overall_timeout else '单项任务超时')
                            if not self._stop_and_drain(job,reason,5):
                                self._mark_undrained()
                                raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                        break
                    if first_poll:
                        first_poll=False
                        crossed_day=_crossed_day()
                        now_loop=time.monotonic()
                        if self._session_stopped(deadline=deadline) or self.session.failure or now_loop>=deadline or crossed_day:
                            timed_out=not crossed_day and now_loop>=deadline
                            overall_timeout=timed_out and overall_deadline is not None and deadline==overall_deadline
                            reason=('运行跨越每日边界，已停止' if crossed_day else ('运行时间预算已到' if overall_timeout else ('单项任务超时' if timed_out else (self.session.failure or '已停止'))))
                            if not self._stop_and_drain(job,reason,5):
                                self._mark_undrained()
                                raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                            break
                    step_u=min(.05,self._remaining_drain_budget(.05),max(0.0,deadline-now_loop))
                    if (step_u>0 and not wake_u.is_set()
                            and not getattr(self,'_native_job_undrained',False)
                            and not getattr(self,'_stop_in_progress',False)
                            and not getattr(self,'_stop_posted',False)
                            and not (stop_ev_u is not None and stop_ev_u.is_set())
                            and not (blocked_ev_u is not None and blocked_ev_u.is_set())):
                        if time.sleep is _REAL_SLEEP:
                            wake_u.wait(step_u)
                        else:
                            time.sleep(step_u)
            finally:
                self._exec_wake=None
        else:
            probe_done=threading.Event()
            probe_stop=threading.Event()
            probe_exited=threading.Event()
            state_lock=threading.Lock()
            abandoned=[False]
            probe_result=[False]
            probe_interrupted=[False]
            probe_error=[None]
            probe_completed_at=[None]
            engine_ref=weakref.ref(self)
            def _probe_exec():
                eng=None
                try:
                    while not probe_stop.is_set() and not abandoned[0]:
                        eng=engine_ref()
                        if eng is None or getattr(eng,'_native_job_undrained',False) or getattr(eng,'_closed',False):
                            return
                        if time.monotonic()>=deadline:
                            probe_done.set()
                            return
                        if eng._read_job_done(job,deadline=deadline):
                            probe_completed_at[0]=time.monotonic()
                            probe_result[0]=True
                            probe_done.set()
                            return
                        stop_dl_p=eng._effective_stop_deadline()
                        end_p=min(deadline,stop_dl_p) if stop_dl_p is not None else deadline
                        wait_p=min(0.05,max(0.0,end_p-time.monotonic()))
                        if wait_p<=0:
                            probe_done.set()
                            return
                        if probe_stop.wait(wait_p):
                            return
                except InterruptedError as exc:
                    _detach_exc(exc)
                    with state_lock:
                        if not abandoned[0]:
                            probe_interrupted[0]=True
                    probe_done.set()
                except BaseException as exc:
                    cloned=_clone_detached_exc(exc)
                    with state_lock:
                        if not abandoned[0]:
                            probe_error[0]=cloned
                    probe_done.set()
                finally:
                    eng=None
                    probe_exited.set()
            def _on_exec_probe_start_err(exc):
                with state_lock:
                    if not abandoned[0]:
                        probe_error[0]=exc
                probe_done.set()
                probe_exited.set()
            if getattr(self,'_native_job_undrained',False):
                raise RuntimeError('引擎未及时停止，请重启应用后再运行')
            self._exec_wake=probe_done
            probe_holder=_start_daemon(_probe_exec,'maa-exec-probe',on_start_error=_on_exec_probe_start_err)
            try:
                first_poll=True
                stop_ev=getattr(self.session,'stop_event',None)
                blocked_ev=getattr(self.session,'_gesture_blocked',None)
                while True:
                    if (getattr(self,'_native_job_undrained',False)
                            or getattr(self,'_stop_in_progress',False)
                            or getattr(self,'_stop_posted',False)):
                        probe_stop.set()
                        if getattr(self,'_native_job_undrained',False) or not self._stop_and_drain(job,self.session.failure or '已停止',5):
                            self._mark_undrained()
                            raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                        break
                    if first_poll:
                        first_poll=False
                        first_wait=min(0.05,self._remaining_drain_budget(0.05),max(0.0,deadline-time.monotonic()))
                        stop_dl_fp=self._effective_stop_deadline()
                        end_fp=min(deadline,stop_dl_fp) if stop_dl_fp is not None else deadline
                        first_wait=min(first_wait,max(0.0,end_fp-time.monotonic()))
                        if (first_wait>0 and not probe_done.is_set()
                                and not getattr(self,'_native_job_undrained',False)
                                and not getattr(self,'_stop_in_progress',False)
                                and not getattr(self,'_stop_posted',False)
                                and not (stop_ev is not None and stop_ev.is_set())
                                and not (blocked_ev is not None and blocked_ev.is_set())):
                            probe_done.wait(first_wait)
                    if probe_done.is_set():
                        with state_lock:
                            was_interrupted=probe_interrupted[0]
                            if was_interrupted:
                                probe_interrupted[0]=False
                            has_err=probe_error[0] is not None
                            if not was_interrupted and has_err:
                                try: raise probe_error[0]
                                finally: probe_error[0]=None
                        if was_interrupted:
                            probe_stop.set()
                            now_int=time.monotonic()
                            crossed_day=_crossed_day()
                            timed_out=not crossed_day and now_int>=deadline
                            overall_timeout=timed_out and overall_deadline is not None and deadline==overall_deadline
                            reason=('运行跨越每日边界，已停止' if crossed_day else ('运行时间预算已到' if overall_timeout else ('单项任务超时' if timed_out else (self.session.failure or '已停止'))))
                            if not self._stop_and_drain(job,reason,5):
                                self._mark_undrained()
                                raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                            break
                        if probe_result[0]:
                            finished_at=probe_completed_at[0] if probe_completed_at[0] is not None else time.monotonic()
                            crossed_day=_crossed_day()
                            now_after_day=time.monotonic()
                            if finished_at>=deadline or crossed_day or now_after_day>=deadline:
                                timed_out=not crossed_day and (finished_at>=deadline or now_after_day>=deadline)
                                overall_timeout=timed_out and overall_deadline is not None and deadline==overall_deadline
                                reason='运行跨越每日边界，已停止' if crossed_day else ('运行时间预算已到' if overall_timeout else '单项任务超时')
                                probe_stop.set()
                                if not self._stop_and_drain(job,reason,5):
                                    self._mark_undrained()
                                    raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                            break
                    now_loop=time.monotonic()
                    stop_dl_loop=self._effective_stop_deadline()
                    stop_expired=stop_dl_loop is not None and now_loop>=stop_dl_loop
                    crossed_day=_crossed_day()
                    sess_stopped=(stop_ev is not None and stop_ev.is_set()) or (False if (now_loop>=deadline or stop_expired) else self._session_stopped(deadline=deadline))
                    if not sess_stopped and not stop_expired and now_loop<deadline:
                        now_loop=time.monotonic()
                        stop_dl_loop=self._effective_stop_deadline()
                        stop_expired=stop_dl_loop is not None and now_loop>=stop_dl_loop
                    if sess_stopped or self.session.failure or now_loop>=deadline or crossed_day or stop_expired:
                        timed_out=not crossed_day and now_loop>=deadline
                        overall_timeout=timed_out and overall_deadline is not None and deadline==overall_deadline
                        reason=('运行跨越每日边界，已停止' if crossed_day else ('运行时间预算已到' if overall_timeout else ('单项任务超时' if timed_out else (self.session.failure or '已停止'))))
                        probe_stop.set()
                        if not self._stop_and_drain(job,reason,5):
                            self._mark_undrained()
                            raise RuntimeError('引擎未及时停止，请重启应用后再运行')
                        break
                    step=min(0.05,self._remaining_drain_budget(0.05),max(0.0,deadline-now_loop))
                    stop_dl_w=self._effective_stop_deadline()
                    end_w=min(deadline,stop_dl_w) if stop_dl_w is not None else deadline
                    step=min(step,max(0.0,end_w-time.monotonic()))
                    if (step<=0 or probe_done.is_set()
                            or getattr(self,'_native_job_undrained',False)
                            or getattr(self,'_stop_in_progress',False)
                            or getattr(self,'_stop_posted',False)
                            or (stop_ev is not None and stop_ev.is_set())
                            or (blocked_ev is not None and blocked_ev.is_set())):
                        continue
                    if time.sleep is _REAL_SLEEP:
                        probe_done.wait(step)
                    else:
                        if not probe_done.wait(min(0.005,step)):
                            rem_sleep=min(step,self._remaining_drain_budget(step),max(0.0,deadline-time.monotonic()))
                            if (rem_sleep>0 and not probe_done.is_set()
                                    and not getattr(self,'_native_job_undrained',False)
                                    and not getattr(self,'_stop_in_progress',False)
                                    and not getattr(self,'_stop_posted',False)
                                    and not (stop_ev is not None and stop_ev.is_set())
                                    and not (blocked_ev is not None and blocked_ev.is_set())):
                                time.sleep(rem_sleep)
            finally:
                try:
                    probe_stop.set()
                    with state_lock:
                        abandoned[0]=True
                        probe_error[0]=None
                        probe_interrupted[0]=False
                    if not getattr(self,'_native_job_undrained',False):
                        rem_join=min(0.05,self._remaining_drain_budget(0.05),max(0.0,deadline-time.monotonic()))
                        if (rem_join>0 and not getattr(self,'_native_job_undrained',False)
                                and not getattr(self,'_stop_in_progress',False)):
                            stop_dl_j=self._effective_stop_deadline()
                            end_j=min(deadline,stop_dl_j) if stop_dl_j is not None else deadline
                            wait_j=min(rem_join,max(0.0,end_j-time.monotonic()))
                            if wait_j>0:
                                if probe_exited.is_set():
                                    _join_bounded(
                                        probe_holder,end_j,wait_j,
                                        stop_deadline_fn=self._effective_stop_deadline,
                                        undrained_fn=lambda: getattr(self,'_native_job_undrained',False),
                                    )
                                elif not getattr(self,'_native_job_undrained',False):
                                    stop_dl_jw=self._effective_stop_deadline()
                                    end_jw=min(deadline,stop_dl_jw) if stop_dl_jw is not None else deadline
                                    wait_j2=min(wait_j,max(0.0,end_jw-time.monotonic()))
                                    if wait_j2>0 and not getattr(self,'_native_job_undrained',False) and probe_exited.wait(wait_j2):
                                        rem_j2=min(0.05,self._remaining_drain_budget(0.05))
                                        stop_dl_j2=self._effective_stop_deadline()
                                        end_j2=min(deadline,stop_dl_j2) if stop_dl_j2 is not None else deadline
                                        cap_j2=min(rem_j2,max(0.0,end_j2-time.monotonic()))
                                        if cap_j2>0 and not getattr(self,'_native_job_undrained',False):
                                            _join_bounded(
                                                probe_holder,end_j2,cap_j2,
                                                stop_deadline_fn=self._effective_stop_deadline,
                                                undrained_fn=lambda: getattr(self,'_native_job_undrained',False),
                                            )
                finally:
                    self._exec_wake=None
        if (getattr(self,'_stop_lock',None) is not None
                and not timed_out and not crossed_day
                and time.monotonic()>=deadline):
            timed_out=True
            overall_timeout=overall_deadline is not None and deadline==overall_deadline
            reason='运行时间预算已到' if overall_timeout else '单项任务超时'
            if not self._stop_and_drain(job,reason,5):
                self._mark_undrained()
                raise RuntimeError('引擎未及时停止，请重启应用后再运行')
        if not self._wait_drain(job,self._remaining_drain_budget(5)):
            self._mark_undrained()
            raise RuntimeError('引擎未及时停止，请重启应用后再运行')
        self._mark_drained()
        now_before_read=time.monotonic() if getattr(self,'_stop_lock',None) is not None else None
        skip_read=(timed_out or crossed_day
                   or (now_before_read is not None and now_before_read>=deadline))
        if skip_read:
            if not timed_out and not crossed_day and now_before_read is not None and now_before_read>=deadline:
                timed_out=True
                overall_timeout=overall_deadline is not None and deadline==overall_deadline
            nodes,job_ok=[],False
        else:
            if getattr(self,'_stop_lock',None) is not None:
                stop_dl_res=self._effective_stop_deadline()
                now_res=time.monotonic()
                if now_res>=deadline:
                    timed_out=True
                    overall_timeout=overall_deadline is not None and deadline==overall_deadline
                    skip_read=True
                    read_res_dl=None
                else:
                    base_res_dl=min(now_res+5,deadline)
                    read_res_dl=min(base_res_dl,stop_dl_res) if stop_dl_res is not None else base_res_dl
            else:
                read_res_dl=None
            if skip_read:
                nodes,job_ok=[],False
            else:
                def _read_expired(dl_cap):
                    if getattr(self,'_native_job_undrained',False): return True
                    if dl_cap is None: return False
                    sdl=self._effective_stop_deadline()
                    eff=min(dl_cap,sdl) if sdl is not None else dl_cap
                    exp=time.monotonic()>=eff
                    return bool(exp or getattr(self,'_native_job_undrained',False))
                def _read_result(j=job,dl_cap=read_res_dl):
                    detail=j.get()
                    if _read_expired(dl_cap):
                        return [],False
                    parsed=[]
                    for n in _iter_detail_nodes(detail,lambda: _read_expired(dl_cap)):
                        parsed.append(dict(name=n.name,success=n.completed and (n.action is None or n.action.success)))
                    if _read_expired(dl_cap):
                        return parsed,False
                    return parsed,bool(j.succeeded)
                if getattr(self._call_native_bounded,'__func__',None) is _DEFAULT_CALL_NATIVE_BOUNDED:
                    res_pair=self._call_native_bounded(_read_result,allow_after_stop=True,default=_STOPPED_SENTINEL,timeout=5,raise_on_timeout=True,deadline=read_res_dl,pre_timeout_sentinel=_PRE_TIMEOUT_SENTINEL)
                else:
                    res_pair=self._call_native_bounded(_read_result,allow_after_stop=True,default=_STOPPED_SENTINEL,timeout=5,raise_on_timeout=True,deadline=read_res_dl)
                if res_pair is _PRE_TIMEOUT_SENTINEL:
                    timed_out=True
                    overall_timeout=overall_deadline is not None and deadline==overall_deadline
                    nodes,job_ok=[],False
                else:
                    nodes,job_ok=([],False) if res_pair is _STOPPED_SENTINEL else res_pair
        stop_ev_end=getattr(self.session,'stop_event',None)
        user_stopped_end=(stop_ev_end is not None and stop_ev_end.is_set()) or (False if (timed_out or crossed_day) else self._session_stopped(deadline=deadline))
        result=classify(item['id'],nodes,job_ok and not self.session.failure and not timed_out and not crossed_day,user_stopped_end)
        from .budget import TASK_COSTS
        if item['id'] in set(TASK_COSTS)|{'bounty','treasure','3v3','narrow','weekly_summon','weekly_summon_ssplus','weekly_prepare','weekly_abyss'} and result['state'] not in ('failed','stopped'):
            result=getattr(self.session,'resource_result',dict(state='checked_unverified',reason='没有限定消费回执。',evidence=[]))
        if item['id']=='quiz' and result['state'] not in ('failed','stopped'):
            result=self.session.quiz_weekly_result or dict(state='checked_unverified',
                reason='未确认问答累计蓝箱检查及返回主页。',evidence=result['evidence'])
        if item['id']=='family_blessing' and result['state'] not in ('failed','stopped'):
            result=self.session.family_blessing_result or dict(state='checked_unverified',
                reason='未确认本次家族首次免费祈福检查及返回主页。',evidence=result['evidence'])
        failure=getattr(self.session,'gameplay_failure',None)
        if result['state'] in ('failed','stopped') and failure and failure['task']==item['id']:
            result['evidence'].extend(failure['evidence'])
        if self.session.failure: result['reason']=self.session.failure
        if crossed_day: result['reason']='运行跨越每日边界，已停止。'
        if timed_out:
            result['reason']='运行时间预算已到，已停止。' if overall_timeout else (
                '单项任务超过180秒，已停止。' if task_cap==180 else '单项试运行超过限定时间，已停止。')
        # A checked observation can still end on an unknown page. Preserve its
        # diagnostic/pending evidence, but stop the plan and enable explicit retry.
        if result.get('continuation_blocked') is True and result['state']=='checked_unverified':
            result=dict(result,state='failed')
        if 'continuation_blocked' in result:
            result={key:value for key,value in result.items() if key!='continuation_blocked'}
        return dict(id=item['id'],name=item['name'],**result)

    def diagnose(self):
        cap_dl=time.monotonic()+20 if getattr(self,'_stop_lock',None) is not None else None
        cap_fn=self.session.capture
        if cap_dl is not None and getattr(cap_fn,'__func__',None) is BridgeSession.capture:
            cap_call=lambda s=self.session,dl=cap_dl: s.capture(diagnostic=True,deadline=dl)
        else:
            cap_call=lambda s=self.session: s.capture(diagnostic=True)
        image=self._call_native_bounded(
            cap_call,
            allow_after_stop=False,default=_STOPPED_SENTINEL,timeout=20,raise_on_timeout=True,deadline=cap_dl)
        if image is _STOPPED_SENTINEL:
            self._mark_drained()
            raise InterruptedError('用户停止')
        if image is None: raise RuntimeError(self.session.failure)
        if self.session.viewport is None:
            self._mark_drained()
            return dict(version=self.version,resource_loaded=True,screenshot=True,
                        home_recognized=False,viewport=None,physical_size=[image.shape[1],image.shape[0]],
                        calibration_required=True)
        # Recognition only: this API never posts an action or task pipeline.
        from maa.pipeline import JTemplateMatch
        node=self._call_native_bounded(
            lambda r=self.resource: r.get_node_data('主页面检测_back'),
            allow_after_stop=False,default=_STOPPED_SENTINEL,timeout=20,raise_on_timeout=True)
        if node is _STOPPED_SENTINEL:
            self._mark_drained()
            raise InterruptedError('用户停止')
        match_param=JTemplateMatch(**node['recognition']['param'])
        diag_deadline=time.monotonic()+20
        blocked_before=self._begin_post_task(deadline=diag_deadline)
        if blocked_before is not None:
            blocker=getattr(self.session,'block_gestures',None)
            if callable(blocker): blocker(blocked_before[1])
            self._mark_drained()
            raise InterruptedError(blocked_before[1])
        post_rec_fn=self.tasker.post_recognition
        job=self._post_native_job(
            lambda pfn=post_rec_fn,p=match_param,img=image: self._guarded_post_call(pfn,diag_deadline,'TemplateMatch',p,img),
            timeout=20,
            deadline=diag_deadline,
        )
        self._attach_session_guards()
        try:
            if bounded is _DEFAULT_BOUNDED:
                bounded(job,0,session=self.session,require_success=False,deadline=diag_deadline)
            else:
                bounded(job,max(0.0,diag_deadline-time.monotonic()),session=self.session,require_success=False)
        except Exception:
            stop_dl_d=self._effective_stop_deadline()
            stop_reason='用户停止' if self._session_stopped(deadline=stop_dl_d if stop_dl_d is not None else time.monotonic()+5.0,swallow_errors=True) else '诊断超时'
            if not self._stop_and_drain(job,stop_reason,5):
                self._mark_undrained()
            else:
                self._mark_drained()
            raise
        if getattr(self,'_stop_lock',None) is not None and time.monotonic()>=diag_deadline:
            if not self._stop_and_drain(job,'诊断超时',5):
                self._mark_undrained()
                raise RuntimeError('引擎未及时停止，请重启应用后再运行')
            self._mark_drained()
            raise TimeoutError('诊断超时')
        if not self._wait_drain(job,self._remaining_drain_budget(5)):
            self._mark_undrained()
            raise RuntimeError('引擎未及时停止，请重启应用后再运行')
        self._mark_drained()
        if getattr(self,'_stop_lock',None) is not None:
            now_home=time.monotonic()
            if now_home>=diag_deadline:
                raise TimeoutError('诊断超时')
            diag_normal_dl=min(now_home+5,diag_deadline)
        else:
            diag_normal_dl=None
        def _read_home(j=job,dl_cap=diag_normal_dl):
            detail=j.get()
            if detail is None: return False
            def _diag_exp():
                if getattr(self,'_native_job_undrained',False): return True
                if dl_cap is None: return False
                sdl=self._effective_stop_deadline()
                eff=min(dl_cap,sdl) if sdl is not None else dl_cap
                exp=time.monotonic()>=eff
                return bool(exp or getattr(self,'_native_job_undrained',False))
            if _diag_exp():
                return False
            for n in _iter_detail_nodes(detail,_diag_exp):
                if n.recognition and n.recognition.hit:
                    return True
            return False
        if getattr(self._call_native_bounded,'__func__',None) is _DEFAULT_CALL_NATIVE_BOUNDED:
            home_recognized=self._call_native_bounded(_read_home,allow_after_stop=True,default=_STOPPED_SENTINEL,timeout=5,raise_on_timeout=True,deadline=diag_normal_dl,pre_timeout_sentinel=_PRE_TIMEOUT_SENTINEL)
        else:
            home_recognized=self._call_native_bounded(_read_home,allow_after_stop=True,default=_STOPPED_SENTINEL,timeout=5,raise_on_timeout=True,deadline=diag_normal_dl)
        if home_recognized is _STOPPED_SENTINEL:
            raise InterruptedError('用户停止')
        if home_recognized is _PRE_TIMEOUT_SENTINEL:
            raise TimeoutError('诊断超时')
        return dict(version=self.version,resource_loaded=True,screenshot=True,
                    home_recognized=home_recognized,
                    viewport=[self.session.viewport.x,self.session.viewport.y,
                              self.session.viewport.width,self.session.viewport.height],
                    normalized_size=[1280,720])

_DEFAULT_CALL_NATIVE_BOUNDED=Engine._call_native_bounded
