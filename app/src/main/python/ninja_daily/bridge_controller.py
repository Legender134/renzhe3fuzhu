"""Maa receives a normalized 1280x720 crop; Accessibility uses physical pixels."""
import _thread
import collections
import contextlib
import copy
import time
import threading
from .viewport import Viewport
from .visual_flow import LocalStepTimeout

_REAL_MONOTONIC=time.monotonic

_STOP_PROBE_LOCK=threading.Lock()
_STOP_PROBE_COND=threading.Condition(_STOP_PROBE_LOCK)
_STOP_PROBE_DEQUE=collections.deque()
_IDLE_STOP_PROBERS=0
_PENDING_STOP_PROBES=0
_TOTAL_STOP_PROBERS=0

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
        cause=getattr(cur,'__cause__',None)
        if cause is not None: stack.append(cause)
        ctx=getattr(cur,'__context__',None)
        if ctx is not None: stack.append(ctx)
        sub=getattr(cur,'exceptions',None)
        if isinstance(sub,(tuple,list)):
            for child in sub:
                if child is not None: stack.append(child)
    return exc

def _clone_detached_exc(exc):
    _detach_exc(exc)
    if isinstance(exc,OSError):
        winerr=getattr(exc,'winerror',None)
        if winerr is not None:
            try:
                clone=type(exc)(exc.errno,exc.strerror,exc.filename,winerr,exc.filename2)
                if type(clone) is type(exc) and str(clone)==str(exc):
                    return _detach_exc(clone)
            except Exception:
                pass
        if getattr(exc,'filename',None) is not None or getattr(exc,'filename2',None) is not None:
            try:
                clone=copy.copy(exc)
                if type(clone) is type(exc) and str(clone)==str(exc):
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

def _stop_probe_worker():
    global _IDLE_STOP_PROBERS, _PENDING_STOP_PROBES, _TOTAL_STOP_PROBERS
    while True:
        with _STOP_PROBE_COND:
            if not _STOP_PROBE_DEQUE and _IDLE_STOP_PROBERS>=4:
                _TOTAL_STOP_PROBERS=max(0,_TOTAL_STOP_PROBERS-1)
                return
            _IDLE_STOP_PROBERS+=1
            try:
                while not _STOP_PROBE_DEQUE:
                    _STOP_PROBE_COND.wait()
                entry=_STOP_PROBE_DEQUE.popleft()
                _PENDING_STOP_PROBES=max(0,_PENDING_STOP_PROBES-1)
            finally:
                _IDLE_STOP_PROBERS-=1
        fn=done_lock=state_lock=abandoned=out=err=stop_ev=blocked_ev=dl=sd_fn=expired=None
        try:
            if not entry:
                continue
            fn,done_lock,state_lock,abandoned,out,err,stop_ev,blocked_ev,dl,sd_fn,expired=entry
            entry=None
            with state_lock:
                skip=abandoned[0]
            if not skip:
                if (stop_ev is not None and stop_ev.is_set()) or (blocked_ev is not None and blocked_ev.is_set()):
                    skip=True
                else:
                    eff_w=dl
                    if callable(sd_fn):
                        sd_w=sd_fn()
                        if sd_w is not None:
                            eff_w=sd_w if eff_w is None else min(eff_w,sd_w)
                    with state_lock:
                        if abandoned[0]:
                            skip=True
                    if not skip and ((stop_ev is not None and stop_ev.is_set()) or (blocked_ev is not None and blocked_ev.is_set()) or abandoned[0]):
                        skip=True
                    elif not skip and eff_w is not None and time.monotonic()>=eff_w:
                        expired[0]=True
                        skip=True
                    elif not skip:
                        stop_std=(stop_ev is None or type(stop_ev) is threading.Event)
                        blk_std=(blocked_ev is None or type(blocked_ev) is threading.Event)
                        if ((stop_ev is not None and (stop_ev._flag if stop_std else stop_ev.is_set()))
                                or (blocked_ev is not None and (blocked_ev._flag if blk_std else blocked_ev.is_set()))
                                or abandoned[0]):
                            skip=True
                        elif not (stop_std and blk_std):
                            if eff_w is not None and time.monotonic()>=eff_w:
                                expired[0]=True
                                skip=True
                            elif abandoned[0]:
                                skip=True
            if not skip:
                res=bool(fn())
                fn=None
                with state_lock:
                    if not abandoned[0]:
                        out[0]=res
            else:
                fn=None
        except BaseException as exc:
            fn=None
            cloned=_clone_detached_exc(exc)
            with state_lock:
                if not abandoned[0]:
                    err[0]=cloned
            cloned=None
        finally:
            sig=done_lock
            entry=fn=done_lock=state_lock=abandoned=out=err=stop_ev=blocked_ev=dl=sd_fn=expired=None
            if sig is not None:
                try: sig.release()
                except RuntimeError: pass
            sig=None

def query_stopped_bounded(fn,*,stop_event=None,blocked_event=None,deadline=None,stop_deadline_fn=None,swallow_errors=False,check_deadline_before_enqueue=True,report_expired=False):
    """Call bridge.isStopped()/session.stopped() off-thread so a hung JNI call cannot hold _operation past stop/deadline."""
    global _PENDING_STOP_PROBES, _TOTAL_STOP_PROBERS
    if stop_event is not None and stop_event.is_set():
        return (True,False) if report_expired else True
    if blocked_event is not None and blocked_event.is_set():
        return (True,False) if report_expired else True
    done_lock=_thread.allocate_lock()
    done_lock.acquire()
    state_lock=threading.Lock()
    abandoned=[False]
    out=[False]
    err=[None]
    expired=[False]
    entry=[fn,done_lock,state_lock,abandoned,out,err,stop_event,blocked_event,deadline,stop_deadline_fn,expired]
    try:
        with _STOP_PROBE_COND:
            if stop_event is not None and stop_event.is_set():
                entry.clear()
                return (True,False) if report_expired else True
            if blocked_event is not None and blocked_event.is_set():
                entry.clear()
                return (True,False) if report_expired else True
            sd0=stop_deadline_fn() if callable(stop_deadline_fn) else None
            eff0=sd0
            if check_deadline_before_enqueue and deadline is not None:
                eff0=deadline if eff0 is None else min(eff0,deadline)
            if eff0 is not None and time.monotonic()>=eff0:
                entry.clear()
                return (False,True) if report_expired else False
            if _IDLE_STOP_PROBERS<=_PENDING_STOP_PROBES:
                _thread.start_new_thread(_stop_probe_worker,())
                _TOTAL_STOP_PROBERS+=1
            _PENDING_STOP_PROBES+=1
            _STOP_PROBE_DEQUE.append(entry)
            _STOP_PROBE_COND.notify()
    except BaseException as exc:
        entry.clear()
        _detach_exc(exc)
        if swallow_errors:
            return (False,False) if report_expired else False
        raise
    res_val=False
    res_exp=False
    try:
        # Fast path: check non-blocking first, then bound the short fast wait by deadline.
        if done_lock.acquire(blocking=False):
            done_lock.release()
        else:
            eff_fast=deadline
            if callable(stop_deadline_fn):
                sd_f=stop_deadline_fn()
                if sd_f is not None:
                    eff_fast=sd_f if eff_fast is None else min(eff_fast,sd_f)
            if eff_fast is not None:
                fast_left=eff_fast-time.monotonic()
                if fast_left<=0:
                    res_exp=True
                else:
                    fast_wait=min(0.005,fast_left)
            else:
                fast_wait=0.005
            if not res_exp:
                if done_lock.acquire(timeout=fast_wait):
                    done_lock.release()
                else:
                    while True:
                        if stop_event is not None and stop_event.is_set():
                            res_val=True; break
                        if blocked_event is not None and blocked_event.is_set():
                            res_val=True; break
                        eff=deadline
                        if callable(stop_deadline_fn):
                            sd=stop_deadline_fn()
                            if sd is not None:
                                eff=sd if eff is None else min(eff,sd)
                        if eff is not None:
                            left=eff-time.monotonic()
                            if left<=0:
                                res_exp=True; break
                            step=min(0.01,left)
                        else:
                            step=0.01
                        if done_lock.acquire(timeout=step):
                            done_lock.release()
                            break
        if not res_val and not res_exp:
            if stop_event is not None and stop_event.is_set():
                res_val=True
            elif blocked_event is not None and blocked_event.is_set():
                res_val=True
            elif expired[0]:
                res_exp=True
            else:
                with state_lock:
                    if err[0] is not None:
                        if swallow_errors:
                            err[0]=None
                            res_val=False
                        else:
                            try: raise err[0]
                            finally: err[0]=None
                    else:
                        res_val=bool(out[0])
    finally:
        with state_lock:
            abandoned[0]=True
            err[0]=None
        with _STOP_PROBE_COND:
            try:
                _STOP_PROBE_DEQUE.remove(entry)
                _PENDING_STOP_PROBES=max(0,_PENDING_STOP_PROBES-1)
                entry.clear()
            except ValueError:
                pass
    # Perform final stop/expiry gate AFTER finally cleanup releases all locks.
    if stop_event is not None and stop_event.is_set():
        return (True,False) if report_expired else True
    if blocked_event is not None and blocked_event.is_set():
        return (True,False) if report_expired else True
    if res_exp:
        return (False,True) if report_expired else False
    if not res_val:
        eff_ret=deadline
        if callable(stop_deadline_fn):
            sd_ret=stop_deadline_fn()
            if sd_ret is not None:
                eff_ret=sd_ret if eff_ret is None else min(eff_ret,sd_ret)
        if eff_ret is not None:
            ret_expired=time.monotonic()>=eff_ret
            if stop_event is not None and stop_event.is_set():
                return (True,False) if report_expired else True
            if blocked_event is not None and blocked_event.is_set():
                return (True,False) if report_expired else True
            if ret_expired:
                return (False,True) if report_expired else False
    return (res_val,False) if report_expired else res_val

class BridgeSession:
    def __init__(self,bridge,viewport=None,stop_event=None,deadline=None,day=None,day_provider=None,clock=None):
        self.bridge=bridge; self.rect=viewport; self.stop_event=stop_event
        self.viewport=None; self.frame_at=0; self.clock=clock or time.monotonic; self.failure=''
        self.deadline=deadline; self.day=day; self.day_provider=day_provider
        self.frame_seq=0
        self.capture_metrics={}
        self._frame_timings=collections.deque(maxlen=16)
        self._capture_stats={'count':0,'total_ms':0.0,'max_total_ms':0.0,'max_bridge_ms':0.0,
                             'max_decode_ms':0.0,'max_resize_ms':0.0,'max_java_callback_ms':-1.0,'max_java_encode_ms':-1.0}
        self._gesture_blocked=threading.Event()
        self._cancellation_reason='引擎已停止'
        self._callback_lock=threading.Lock()
        self._inflight_callbacks=0

    @contextlib.contextmanager
    def track_callback(self):
        with self._callback_lock: self._inflight_callbacks+=1
        try: yield
        finally:
            with self._callback_lock: self._inflight_callbacks-=1

    def inflight_callbacks(self):
        with self._callback_lock: return self._inflight_callbacks

    def block_gestures(self,reason='引擎已停止'):
        # Irreversible for this session, independent of the resettable user event.
        if not self._gesture_blocked.is_set(): self._cancellation_reason=reason
        self._gesture_blocked.set()

    def stopped(self):
        return bool((self.stop_event and self.stop_event.is_set()) or self.bridge.isStopped())

    def _probe_stopped(self):
        stopped_fn=self.stopped
        if getattr(stopped_fn,'__func__',None) is _DEFAULT_SESSION_STOPPED:
            return bool(self.bridge.isStopped())
        return bool(stopped_fn())

    def _check_undrained(self):
        is_undrained=getattr(self,'_is_undrained',None)
        if callable(is_undrained) and is_undrained():
            self.block_gestures('引擎未及时停止，请重启应用后再运行')
            raise RuntimeError('引擎未及时停止，请重启应用后再运行')

    def _ready_gate(self,sample_always=False,_mono_deadline=None,_mono_clock=None):
        if self._gesture_blocked.is_set(): raise RuntimeError(self._cancellation_reason)
        if self.stop_event and self.stop_event.is_set(): raise RuntimeError('已停止')
        self._check_undrained()
        now_val=None
        if sample_always or self.deadline is not None:
            now_val=self.clock()
            if self._gesture_blocked.is_set(): raise RuntimeError(self._cancellation_reason)
            if self.stop_event and self.stop_event.is_set(): raise RuntimeError('已停止')
            self._check_undrained()
            if self.deadline is not None and now_val >= self.deadline:
                self.block_gestures('运行时间预算已到，已停止'); raise RuntimeError(self._cancellation_reason)
        if _mono_deadline is not None:
            mono_now=(_mono_clock or time.monotonic)()
            if self._gesture_blocked.is_set(): raise RuntimeError(self._cancellation_reason)
            if self.stop_event and self.stop_event.is_set(): raise RuntimeError('已停止')
            self._check_undrained()
            if mono_now >= _mono_deadline:
                raise TimeoutError('局部操作超时')
        return now_val

    def _check_memory_stop(self):
        if self._gesture_blocked.is_set(): raise RuntimeError(self._cancellation_reason)
        if self.stop_event and self.stop_event.is_set(): raise RuntimeError('已停止')
        self._check_undrained()

    def _check_before_probe(self,gesture,_local_check,_local_over_age,_mono_deadline,_mono_clock):
        # Sample fresh clock AFTER _ready_gate()'s stop_event.is_set(), verify memory
        # stop/quarantine, then re-sample clock so a pause inside Event.is_set() cannot
        # launch a post-deadline bridge.isStopped() call.
        fresh=self.clock()
        self._check_memory_stop()
        if self.deadline is not None and fresh >= self.deadline:
            self.block_gestures('运行时间预算已到，已停止'); raise RuntimeError(self._cancellation_reason)
        if _mono_deadline is not None:
            mono_now=(_mono_clock or time.monotonic)()
            self._check_memory_stop()
            if mono_now >= _mono_deadline:
                raise TimeoutError('局部操作超时')
        fresh2=self.clock()
        if fresh2 != fresh:
            fresh=fresh2
            if self.deadline is not None and fresh >= self.deadline:
                self._check_memory_stop()
                self.block_gestures('运行时间预算已到，已停止'); raise RuntimeError(self._cancellation_reason)
        if _mono_deadline is not None and (_mono_clock or time.monotonic)() >= _mono_deadline:
            self._check_memory_stop()
            raise TimeoutError('局部操作超时')
        if _local_check is not None:
            if not _local_over_age and gesture and (self.viewport is None or fresh-self.frame_at>2):
                self._check_memory_stop()
                raise RuntimeError('截图已过期')
            try:
                _local_check(fresh)
            except LocalStepTimeout:
                self._check_memory_stop()
                raise
            if self.deadline is not None:
                fresh_post=self.clock()
                if fresh_post >= self.deadline:
                    self._check_memory_stop()
                    self.block_gestures('运行时间预算已到，已停止'); raise RuntimeError(self._cancellation_reason)
                fresh=fresh_post
            if _mono_deadline is not None and (_mono_clock or time.monotonic)() >= _mono_deadline:
                self._check_memory_stop()
                raise TimeoutError('局部操作超时')
            if _local_over_age and gesture and (self.viewport is None or fresh-self.frame_at>2):
                self._check_memory_stop()
                raise RuntimeError('截图已过期')
        return fresh

    def ready(self,gesture=False,_local_check=None,_mono_deadline=None,_mono_clock=None,_local_over_age=False):
        self._ready_gate(_mono_deadline=_mono_deadline,_mono_clock=_mono_clock)
        if self._probe_stopped(): raise RuntimeError('已停止')
        self._ready_gate(_mono_deadline=_mono_deadline,_mono_clock=_mono_clock)
        if not self.bridge.isReady(): raise RuntimeError('无障碍权限不可用')
        self._ready_gate(_mono_deadline=_mono_deadline,_mono_clock=_mono_clock)
        if not self.bridge.isGameForeground(): raise RuntimeError('游戏不在前台')
        if self.failure: raise RuntimeError(self.failure)
        # Sample clock AFTER external checks return so cross-JNI latency is included
        # and no post-deadline bridge.isStopped() call is started.
        now=self._ready_gate(sample_always=True,_mono_deadline=_mono_deadline,_mono_clock=_mono_clock)
        # Re-check cancellation and quarantine gate AFTER every blocking JNI/bridge call,
        # placing pure in-memory Event checks LAST so a blocking bridge.isStopped() cannot
        # return a stale False after quarantine or stop_event already closed the gate.
        day_checked=bool(self.day is not None and self.day_provider)
        if _local_check is not None:
            # If the local step window already expired during isStopped/isReady/isGameForeground,
            # preserve higher-priority checks (day boundary, gesture age, in-memory stop/quarantine)
            # and abort immediately WITHOUT starting a second JNI bridge.isStopped() call.
            # Keep day_checked intact so if we proceed past the 2nd probe, a midnight
            # crossing during that blocking JNI call is still caught before returning.
            if day_checked:
                if self.day_provider() != self.day:
                    self.block_gestures('运行跨越每日边界，已停止'); raise RuntimeError(self._cancellation_reason)
                now=self._ready_gate(sample_always=True,_mono_deadline=_mono_deadline,_mono_clock=_mono_clock)
        if _local_check is not None or self.deadline is not None or _mono_deadline is not None:
            now=self._check_before_probe(gesture,_local_check,_local_over_age,_mono_deadline,_mono_clock)
        if self._probe_stopped(): raise RuntimeError('已停止')
        now=self._ready_gate(sample_always=True,_mono_deadline=_mono_deadline,_mono_clock=_mono_clock)
        if day_checked:
            if self.day_provider() != self.day:
                self.block_gestures('运行跨越每日边界，已停止'); raise RuntimeError(self._cancellation_reason)
            # Re-sample BEFORE the 3rd stop probe so latency during day_provider() cannot
            # launch a post-deadline bridge.isStopped() call or slip past freshness.
            now=self._ready_gate(sample_always=True,_mono_deadline=_mono_deadline,_mono_clock=_mono_clock)
            if _local_check is not None or self.deadline is not None or _mono_deadline is not None:
                now=self._check_before_probe(gesture,_local_check,_local_over_age,_mono_deadline,_mono_clock)
            if self._probe_stopped(): raise RuntimeError('已停止')
            now=self._ready_gate(sample_always=True,_mono_deadline=_mono_deadline,_mono_clock=_mono_clock)
            if self.day_provider() != self.day:
                self.block_gestures('运行跨越每日边界，已停止'); raise RuntimeError(self._cancellation_reason)
            now=self._ready_gate(sample_always=True,_mono_deadline=_mono_deadline,_mono_clock=_mono_clock)
        if _local_check is not None or self.deadline is not None or _mono_deadline is not None:
            now=self._check_before_probe(gesture,_local_check,_local_over_age,_mono_deadline,_mono_clock)
        if gesture and (self.viewport is None or now-self.frame_at>2):
            self._check_memory_stop()
            raise RuntimeError('截图已过期')
        # Final pure in-memory gate check with zero external calls after it.
        if self._gesture_blocked.is_set(): raise RuntimeError(self._cancellation_reason)
        if self.stop_event and self.stop_event.is_set(): raise RuntimeError('已停止')
        self._check_undrained()

    def _diag_capture_gate(self,deadline=None,now_val=None):
        if self._gesture_blocked.is_set(): raise RuntimeError(self._cancellation_reason)
        if self.stop_event and self.stop_event.is_set(): raise RuntimeError('已停止')
        self._check_undrained()
        eff_dl=self.deadline
        if deadline is not None:
            eff_dl=deadline if eff_dl is None else min(eff_dl,deadline)
        if eff_dl is not None:
            ts=now_val if now_val is not None else self.clock()
            if ts >= eff_dl:
                if self.deadline is not None and ts >= self.deadline:
                    self.block_gestures('运行时间预算已到，已停止')
                    raise RuntimeError(self._cancellation_reason)
                raise TimeoutError('Maa操作超时')

    def _read_java_timing(self):
        out={}
        for attr,key in (('lastFrameId','java_frame_id'),('lastCallbackMs','java_callback_ms'),
                         ('lastEncodeMs','java_encode_ms'),('lastCaptureTotalMs','java_total_ms')):
            fn=getattr(self.bridge,attr,None)
            if callable(fn):
                try:
                    val=fn()
                    if isinstance(val,(int,float)) and not isinstance(val,bool):
                        out[key]=val
                except Exception:
                    pass
        return out

    def _record_capture_timing(self,metrics):
        if not isinstance(metrics,dict): return
        entry=dict(metrics)
        self._frame_timings.append(entry)
        st=self._capture_stats
        st['count']+=1
        tot=float(entry.get('total_ms',0.0) or 0.0)
        st['total_ms']=round(st['total_ms']+tot,2)
        if tot>st['max_total_ms']: st['max_total_ms']=round(tot,2)
        for src,dst in (('bridge_ms','max_bridge_ms'),('decode_ms','max_decode_ms'),
                        ('resize_ms','max_resize_ms'),('java_callback_ms','max_java_callback_ms'),
                        ('java_encode_ms','max_java_encode_ms')):
            val=entry.get(src)
            if isinstance(val,(int,float)) and not isinstance(val,bool) and float(val)>st[dst]:
                st[dst]=round(float(val),2)

    def telemetry_snapshot(self):
        st=self._capture_stats
        cnt=st['count']
        return {
            'count':cnt,
            'avg_total_ms':round(st['total_ms']/cnt,2) if cnt else 0.0,
            'max_total_ms':st['max_total_ms'],
            'max_bridge_ms':st['max_bridge_ms'],
            'max_decode_ms':st['max_decode_ms'],
            'max_resize_ms':st['max_resize_ms'],
            'max_java_callback_ms':st['max_java_callback_ms'],
            'max_java_encode_ms':st['max_java_encode_ms'],
            'recent_frames':list(self._frame_timings),
        }

    def capture(self,diagnostic=False,deadline=None):
        import cv2
        import numpy as np
        try:
            if diagnostic:
                self._diag_capture_gate(deadline)
            else:
                self.ready()
            started=self.clock()
            if diagnostic:
                self._diag_capture_gate(deadline,started)
            else:
                if self._gesture_blocked.is_set(): raise RuntimeError(self._cancellation_reason)
                if self.stop_event and self.stop_event.is_set(): raise RuntimeError('已停止')
                self._check_undrained()
                if self.deadline is not None and started >= self.deadline:
                    self.block_gestures('运行时间预算已到，已停止'); raise RuntimeError(self._cancellation_reason)
            self.frame_seq+=1
            frame_id=self.frame_seq
            raw=self.bridge.capture()
            received=self.clock()
            self.capture_metrics={'frame_id':frame_id,'bridge_ms':round((received-started)*1000,2)}
            java_timing=self._read_java_timing()
            if java_timing:
                self.capture_metrics.update(java_timing)
            if raw is None: raise RuntimeError('截图返回空数据')
            # Chaquopy primitive arrays expose the buffer protocol: one bulk copy
            # preserves signed byte bits without millions of per-element JNI calls.
            try:
                encoded=bytes(raw)
            finally:
                self.bridge.releaseCapture()
                del raw
            converted=self.clock()
            self.capture_metrics.update(bytes=len(encoded),conversion_ms=round((converted-received)*1000,2))
            image=cv2.imdecode(np.frombuffer(encoded,dtype=np.uint8),cv2.IMREAD_COLOR)
            self.capture_metrics.update(decode_ms=round((self.clock()-converted)*1000,2),total_ms=round((self.clock()-started)*1000,2))
            if image is None or self.clock()-started>2: raise RuntimeError('截图失败或超时')
            h,w=image.shape[:2]
            try: viewport=Viewport.resolve(w,h,self.rect)
            except ValueError:
                if diagnostic:
                    self.viewport=None
                    self._record_capture_timing(self.capture_metrics)
                    return image
                raise
            if self.viewport and viewport!=self.viewport: raise RuntimeError('截图尺寸发生变化，请重新校准')
            if not diagnostic: self.ready()
            self.viewport=viewport; self.frame_at=started
            x,y,cw,ch=viewport.x,viewport.y,viewport.width,viewport.height
            resize_started=_REAL_MONOTONIC()
            resized=cv2.resize(image[y:y+ch,x:x+cw],(1280,720),interpolation=cv2.INTER_AREA)
            resize_ms=round((_REAL_MONOTONIC()-resize_started)*1000,2)
            self.capture_metrics['resize_ms']=resize_ms
            self.capture_metrics['total_ms']=round(float(self.capture_metrics.get('total_ms',0.0))+resize_ms,2)
            self._record_capture_timing(self.capture_metrics)
            return resized
        except LocalStepTimeout:
            raise
        except Exception as exc:
            self.failure=str(exc)
            return None

    def _pre_gesture_ready(self):
        ready_fn=self.ready
        accepts_over_age=bool(
            getattr(ready_fn,'_accepts_local_over_age',False)
            or getattr(ready_fn,'__func__',None) is _DEFAULT_SESSION_READY
            or (getattr(ready_fn,'__func__',None) is not None
                and '_local_over_age' in getattr(getattr(ready_fn,'__code__',None),'co_varnames',())))
        if accepts_over_age:
            ready_fn(True,_local_over_age=True)
            return
        try:
            ready_fn(True)
        except LocalStepTimeout:
            raise
        except RuntimeError as exc:
            # If gesture age and local step timeout expired together BEFORE any OS gesture
            # was dispatched, surface LocalStepTimeout so recovery gestures stay unlatched.
            if str(exc)=='截图已过期':
                ready_fn(False)
            raise

    def click(self,x,y):
        try:
            self._pre_gesture_ready(); point=self.viewport.point(x,y)
            self._pre_gesture_ready()
            if not self.bridge.tap(*point): raise RuntimeError('点击失败')
            return True
        except LocalStepTimeout: raise
        except Exception as exc: self.failure=str(exc); return False

    def swipe(self,x1,y1,x2,y2,duration):
        try:
            self._pre_gesture_ready()
            if not 1<=duration<=1500: raise ValueError('滑动时长超限')
            start=self.viewport.point(x1,y1); end=self.viewport.point(x2,y2)
            self._pre_gesture_ready()
            if not self.bridge.swipe(*start,*end,duration): raise RuntimeError('滑动失败')
            return True
        except LocalStepTimeout: raise
        except Exception as exc: self.failure=str(exc); return False

_DEFAULT_SESSION_STOPPED=BridgeSession.stopped
_DEFAULT_SESSION_READY=BridgeSession.ready

def _track_callback(sess):
    tracker=getattr(sess,'track_callback',None)
    return tracker() if callable(tracker) else contextlib.nullcontext()

def make_controller(session):
    from maa.controller import CustomController
    class AccessibilityController(CustomController):
        def __init__(self,sess):
            super().__init__()
            self._session=sess
        def get_features(self): return 0
        def connect(self):
            sess=self._session
            with _track_callback(sess): return bool(sess.bridge.isReady())
        def connected(self):
            sess=self._session
            with _track_callback(sess): return bool(sess.bridge.isReady())
        def request_uuid(self): return 'android-local-accessibility'
        def start_app(self,intent): return False  # User enters game; no task launches other apps.
        def stop_app(self,intent): return False
        def screencap(self):
            import numpy as np
            sess=self._session
            with _track_callback(sess):
                try: result=sess.capture()
                except LocalStepTimeout: return np.zeros((0,0,3),dtype=np.uint8)
                except Exception as exc: sess.failure=str(exc); return np.zeros((0,0,3),dtype=np.uint8)
                return result if result is not None else np.zeros((0,0,3),dtype=np.uint8)
        def click(self,x,y):
            sess=self._session
            with _track_callback(sess):
                try: return bool(sess.click(x,y))
                except LocalStepTimeout: return False
                except Exception as exc: sess.failure=str(exc); return False
        def swipe(self,x1,y1,x2,y2,duration):
            sess=self._session
            with _track_callback(sess):
                try: return bool(sess.swipe(x1,y1,x2,y2,duration))
                except LocalStepTimeout: return False
                except Exception as exc: sess.failure=str(exc); return False
        def touch_down(self,contact,x,y,pressure): return False
        def touch_move(self,contact,x,y,pressure): return False
        def touch_up(self,contact): return False
        def click_key(self,keycode):
            sess=self._session
            with _track_callback(sess):
                try:
                    sess._pre_gesture_ready()
                    return keycode in (3,4) and bool(sess.bridge.key(keycode))
                except LocalStepTimeout: return False
                except Exception as exc: sess.failure=str(exc); return False
        def input_text(self,text): return False
        def key_down(self,keycode): return False
        def key_up(self,keycode): return False
    return AccessibilityController(session)
