"""Small fresh-frame primitives shared by bounded local gameplay flows."""
import contextlib
import time

class FlowStopped(Exception):
    """Known non-completion; leave the current page untouched for the user."""

class LocalStepTimeout(FlowStopped):
    """A bounded local step timed out without tripping the total run budget latch."""

def clamp_local_deadline(flow, end):
    """Clamp a flow-clock deadline to session.deadline without mixing heterogeneous clocks."""
    session=flow.session
    deadline=getattr(session,'deadline',None)
    if deadline is None: return end
    session_clock=getattr(session,'clock',None)
    if not callable(session_clock) or session_clock==flow.now:
        return min(end,deadline)
    remaining=deadline-session_clock()
    return min(end,flow.now()+max(0.0,remaining))

@contextlib.contextmanager
def local_deadline(flow, end, reason='局部操作达到有界时限。'):
    """Enforce a local step deadline via session.ready without mutating session.deadline."""
    session=flow.session
    had_instance_ready='ready' in getattr(session,'__dict__',{})
    original_ready=session.ready
    same_clock=getattr(session,'clock',None)==flow.now
    has_hook=bool(
        getattr(original_ready,'_accepts_local_check',False) or
        (getattr(original_ready,'__func__',None) is not None and
         '_local_check' in getattr(getattr(original_ready,'__code__',None),'co_varnames',())))
    has_over_age=bool(
        getattr(original_ready,'_accepts_local_over_age',False) or
        (getattr(original_ready,'__func__',None) is not None and
         '_local_over_age' in getattr(getattr(original_ready,'__code__',None),'co_varnames',())))
    def guarded_ready(*args, _local_check=None, _local_over_age=False, **kwargs):
        def check(now):
            cur=now if same_clock else flow.now()
            if end is not None and cur>=end:
                raise LocalStepTimeout(reason)
            if _local_check is not None:
                _local_check(now)
        if has_hook:
            if has_over_age:
                original_ready(*args, _local_check=check, _local_over_age=_local_over_age, **kwargs)
            else:
                try:
                    original_ready(*args, _local_check=check, **kwargs)
                except RuntimeError as exc:
                    if _local_over_age and str(exc)=='截图已过期':
                        check(flow.now())
                    raise
        else:
            try:
                original_ready(*args, **kwargs)
            except RuntimeError as exc:
                if _local_over_age and str(exc)=='截图已过期':
                    check(flow.now())
                raise
            check(flow.now())
    parent_check_local=getattr(original_ready,'_check_local',None)
    def check_local(now=None):
        cur=now if (now is not None and same_clock) else flow.now()
        if end is not None and cur>=end:
            raise LocalStepTimeout(reason)
        if callable(parent_check_local):
            parent_check_local(now)
    guarded_ready._accepts_local_check=has_hook
    guarded_ready._accepts_local_over_age=True
    guarded_ready._check_local=check_local
    guarded_ready._accepts_mono_deadline=bool(
        getattr(original_ready,'_accepts_mono_deadline',False) or
        (getattr(original_ready,'__func__',None) is not None and
         '_mono_deadline' in getattr(getattr(original_ready,'__code__',None),'co_varnames',())))
    guarded_ready._local_deadline=True
    session.ready=guarded_ready
    try:
        yield end
    finally:
        if had_instance_ready:
            session.ready=original_ready
        else:
            try: delattr(session,'ready')
            except Exception: session.ready=original_ready

class BlankCapture(FlowStopped):
    """Three all-zero buffers; no frame can authorize recognition or input."""

class MissingProof(FlowStopped):
    """A read-only predicate missed before any reservation or gesture."""

class MissingPreActionProof(MissingProof):
    """Only the fresh action's required target/page proof was absent."""

class StalePreAction(RuntimeError):
    """Analysis aged a frame before any reservation or gesture was attempted."""

class RecognizerScope:
    """Stack-safe scoped override for GuardedVisualFlow recognize/capture/act hooks."""

    def __init__(
        self,
        flow,
        *,
        recognize=None,
        capture=None,
        act=None,
        clear_cache=True,
        consume_frame=False,
        invalidate_keys=(),
    ):
        self._flow = flow
        self._recognize = recognize
        self._capture = capture
        self._act = act
        self._clear_cache = bool(clear_cache)
        self._consume_frame = bool(consume_frame)
        self._invalidate_keys = tuple(invalidate_keys)
        self._saved = []

    def _invalidate(self):
        flow = self._flow
        if self._clear_cache:
            flow.cache.clear()
            flow.details.clear()
        elif self._invalidate_keys:
            for key in self._invalidate_keys:
                flow.cache.pop(key, None)
                flow.details.pop(key, None)
        if self._consume_frame:
            flow.frame_consumed = True

    def __enter__(self):
        flow = self._flow
        self._saved = []
        for attr, override in (("recognize", self._recognize), ("capture", self._capture), ("act", self._act)):
            if override is None:
                continue
            had_instance = attr in flow.__dict__
            prev = flow.__dict__[attr] if had_instance else getattr(flow, attr)
            self._saved.append((attr, had_instance, prev))
            setattr(flow, attr, override)
        self._invalidate()
        return self

    def __exit__(self, exc_type, exc, tb):
        flow = self._flow
        for attr, had_instance, prev in reversed(self._saved):
            if had_instance:
                setattr(flow, attr, prev)
            else:
                try:
                    delattr(flow, attr)
                except AttributeError:
                    setattr(flow, attr, prev)
        self._saved = []
        self._invalidate()
        return False


class GuardedVisualFlow:
    def __init__(self, session, recognize, journal=None, pause=None, now=None):
        self.session=session; self.recognize=recognize; self.journal=journal
        session_clock=getattr(session,'clock',None)
        self.pause=pause or (lambda:time.sleep(.4))
        self.now=now or (session_clock if callable(session_clock) else time.monotonic)
        self.evidence=[]; self.image=None; self.cache={}; self.details={}; self.captured_at=0
        self.battle_active=False
        self.frame_epoch=0; self.frame_consumed=True
        self.frame_timings={}; self.capture_ms=0

    def local_deadline(self, end, reason='局部操作达到有界时限。'):
        return local_deadline(self, end, reason)

    def scoped(self, *, recognize=None, capture=None, act=None, clear_cache=True, consume_frame=False, invalidate_keys=()):
        return RecognizerScope(self, recognize=recognize, capture=capture, act=act,
                               clear_cache=clear_cache, consume_frame=consume_frame, invalidate_keys=invalidate_keys)

    def capture(self):
        # Accessibility can return a wholly black buffer between valid frames.
        # It cannot authorize a gesture. Recapture at most twice, never reuse
        # the preceding image/proofs, and keep cancellation/deadline checks.
        for attempt in range(3):
            self.frame_consumed=True; self.cache={}; self.details={}
            self.frame_timings={}
            self.session.ready(); self.captured_at=self.now()
            self.frame_epoch+=1
            self.image=self.session.capture()
            self.capture_ms=round((self.now()-self.captured_at)*1000,1)
            if self.image is None: raise RuntimeError('玩法截图失败')
            if getattr(self.image,'ndim',0)!=3 or self.image.any():
                self.frame_consumed=False
                return self.image
            if attempt<2:self.pause()
        raise BlankCapture('连续获取到空白游戏画面，未发出动作。')

    def hit(self, name): return self.box(name) is not None

    def box(self, name):
        if name not in self.cache:
            started=self.now()
            detail=self.recognize('玩法_'+name,self.image)
            self.frame_timings[name]=round((self.now()-started)*1000,1)
            if type(getattr(detail,'hit',None)) is not bool:
                raise FlowStopped('玩法识别未能执行：'+name)
            self.details[name]=detail
            box=None if not detail or not detail.hit or detail.box is None else [int(x) for x in detail.box]
            if box is not None and (len(box)!=4 or box[0]<0 or box[1]<0 or box[2]<=0 or box[3]<=0 or box[0]+box[2]>1280 or box[1]+box[3]>720): box=None
            self.cache[name]=box
        return self.cache[name]

    def text(self, name):
        self.require(name)
        values=getattr(self.details[name],'filtered_results',None) or []
        texts=[getattr(value,'text','').strip() for value in values]
        if len(texts)!=1 or not texts[0]: raise FlowStopped('识别文字为空或有歧义：'+name)
        return texts[0]

    def require(self, *names):
        if any(not self.hit(name) for name in names): raise MissingProof('当前画面缺少授权证明：'+'/'.join(names))

    def _check_stale_priority(self, now):
        # Pure in-memory priority check so expired total/local deadlines, stop, quarantine,
        # or day boundary still win over stale-frame age without starting another JNI round.
        sess=self.session
        blocked=getattr(sess,'_gesture_blocked',None)
        stop_ev=getattr(sess,'stop_event',None)
        check_undrained=getattr(sess,'_check_undrained',None)
        def _mem_stop():
            if blocked is not None and blocked.is_set():
                raise RuntimeError(getattr(sess,'_cancellation_reason','引擎已停止'))
            if stop_ev is not None and stop_ev.is_set():
                raise RuntimeError('已停止')
            if callable(check_undrained):
                check_undrained()
        def _check_total(cur_flow_now):
            deadline=getattr(sess,'deadline',None)
            if deadline is None:
                return
            sess_clock=getattr(sess,'clock',None)
            sess_now=cur_flow_now if (not callable(sess_clock) or sess_clock==self.now) else sess_clock()
            _mem_stop()
            if sess_now>=deadline:
                blocker=getattr(sess,'block_gestures',None)
                if callable(blocker):
                    blocker('运行时间预算已到，已停止')
                    raise RuntimeError(getattr(sess,'_cancellation_reason','运行时间预算已到，已停止'))
                raise RuntimeError('运行时间预算已到，已停止')
        _mem_stop()
        _check_total(now)
        day=getattr(sess,'day',None)
        day_provider=getattr(sess,'day_provider',None)
        if day is not None and callable(day_provider):
            if day_provider()!=day:
                _mem_stop()
                blocker=getattr(sess,'block_gestures',None)
                if callable(blocker):
                    blocker('运行跨越每日边界，已停止')
                    raise RuntimeError(getattr(sess,'_cancellation_reason','运行跨越每日边界，已停止'))
                raise RuntimeError('运行跨越每日边界，已停止')
            now=self.now()
            _mem_stop()
            _check_total(now)
        else:
            _mem_stop()
        check_local=getattr(getattr(sess,'ready',None),'_check_local',None)
        if callable(check_local):
            try:
                check_local(now)
            except LocalStepTimeout:
                _mem_stop()
                raise
            _check_total(now)
        _mem_stop()

    def fresh_ready(self,pre_action=False):
        self.session.ready()  # Cancellation/permission/deadline errors win over age.
        # Stricter than the session's 2 s limit; leave Java's 1800 ms gate intact.
        now1=self.now()
        if now1-self.captured_at>1.7:
            self._check_stale_priority(now1)
            self._record_stale_frame()
            raise (StalePreAction if pre_action else RuntimeError)('玩法截图已过期')
        ready_fn=self.session.ready
        accepts_over_age=bool(
            getattr(ready_fn,'_accepts_local_over_age',False)
            or (getattr(ready_fn,'__func__',None) is not None
                and '_local_over_age' in getattr(getattr(ready_fn,'__code__',None),'co_varnames',())))
        if accepts_over_age:
            ready_fn(True,_local_over_age=True)
        else:
            try:
                ready_fn(True)
            except RuntimeError as exc:
                if str(exc)=='截图已过期':
                    self._check_stale_priority(self.now())
                raise
        now2=self.now()
        if now2-self.captured_at>1.7:
            self._check_stale_priority(now2)
            self._record_stale_frame()
            raise (StalePreAction if pre_action else RuntimeError)('玩法截图已过期')

    def _record_stale_frame(self):
        # Diagnostic only: never extends freshness or authorizes an action.
        # Retain at most three distinct slow frames per flow.
        if not self.battle_active:return
        rows=[e for e in self.evidence if e.get('kind')=='stale_frame_timing']
        if len(rows)>=3 or any(e['epoch']==self.frame_epoch for e in rows):return
        self.evidence.append(dict(name='玩法_stale_frame_timing',kind='stale_frame_timing',
            success=False,epoch=self.frame_epoch,age_ms=round((self.now()-self.captured_at)*1000,1),
            capture_ms=self.capture_ms,recognition_ms=dict(self.frame_timings)))

    def act(self, target, authorizers=(), reserve=None, combat=False, swipe=False, text_guard=None, priority_guard=None):
        self.capture()
        # False hands this exact captured frame back to the caller's state loop.
        # The classifier is read-only and must share the loop's task priorities.
        if priority_guard and priority_guard[0]() != priority_guard[1]: return False
        if combat: self.safe_combat()
        try:self.require(*authorizers,target)
        except MissingProof as error:raise MissingPreActionProof(str(error)) from error
        if text_guard and self.text(text_guard[0])!=text_guard[1]: raise FlowStopped('操作前选卡身份发生变化。')
        box=self.box(target); self.fresh_ready(pre_action=True)
        if reserve: reserve()
        self.fresh_ready()
        self.frame_consumed=True
        return self._dispatch(box,swipe)

    def _act_battle_frame(self,target,epoch,classify,swipe=False,deadline=None):
        # BattleFlow owns this freshly captured/classified frame. Spending and
        # navigation keep act()'s separate capture/reservation boundary.
        if (target not in ('jump','slide','drop','flip','weapon_left','weapon_right','ultimate')
            or not self.battle_active or self.image is None or epoch!=self.frame_epoch or self.frame_consumed):
            raise FlowStopped('战斗操作没有可用的新截图授权。')
        if classify()!='combat':return False
        self.safe_combat()
        try:self.require('hud',target)
        except MissingProof as error:raise MissingPreActionProof(str(error)) from error
        box=self.box(target);self.fresh_ready(pre_action=True)
        if deadline is not None and self.now()>=deadline:
            raise FlowStopped('单局战斗达到有界时长，未发出动作。')
        self.frame_consumed=True  # Consume before dispatch, including failures.
        return self._dispatch(box,swipe)

    def _act_arena_weapon_frame(self,target,epoch,classify,*,hud_established,deadline=None):
        """Use one gray-control arena frame for a proved ready weapon only."""
        if (target not in ('weapon_left','weapon_right') or hud_established is not True
            or not self.battle_active or self.image is None or epoch!=self.frame_epoch
            or self.frame_consumed):
            raise FlowStopped('竞技场武器操作没有本局可用的新截图授权。')
        if classify()!='arena_controls_wait':return False
        try:self.require('arena_surface')
        except MissingProof as error:raise MissingPreActionProof(str(error)) from error
        # Target selection already evaluated the complete surface-and-ring
        # proof on this exact image epoch.  The image is immutable and still
        # unconsumed, so reuse that strict result instead of recognizing the
        # same composite a second time before the freshness gate.
        try:self.require(target)
        except MissingProof as error:raise MissingPreActionProof(str(error)) from error
        box=self.box(target);self.fresh_ready(pre_action=True)
        if deadline is not None and self.now()>=deadline:
            raise FlowStopped('单局战斗达到有界时长，未发出动作。')
        self.fresh_ready()
        self.frame_consumed=True  # Consume before dispatch, including failures.
        return self._dispatch(box,False)

    def _dispatch(self,box,swipe):
        x,y,w,h=box; x+=w//2; y+=h//2
        if swipe:
            dx,dy,duration=(0,35,80) if swipe is True else swipe
            if not (0<=x+dx<1280 and 0<=y+dy<720): raise FlowStopped('滑动目标超出视口。')
            ok=self.session.swipe(x,y,x+dx,y+dy,duration)
        else: ok=self.session.click(x,y)
        if not ok:
            self.session.block_gestures('动作结果不确定，已停止；已预留预算不退回。')
            raise RuntimeError('动作结果不确定，已停止；已预留预算不退回。')
        self.pause()
        return True

    def safe_combat(self):
        for name in ('death','revive','relay_selector','pause_dialog','unknown_dialog','friend_overlay'):
            if self.hit(name): raise FlowStopped('战斗出现'+name+'，未点击复活或接力。')
        self.require('hud')

    def wait(self, names, seconds=12, allowed=()):
        names=(names,) if isinstance(names,str) else names
        end=self.now()+seconds
        for _ in range(max(1,int(seconds/.35)+1)):
            self.capture()
            if any(self.hit(name) for name in names): return self.image
            if self.now()>=end: break
            if not any(self.hit(name) for name in (*allowed,'loading')):
                raise FlowStopped('等待过程中出现未知页面：'+'/'.join(names))
            self.pause()
        raise FlowStopped('等待超时：'+'/'.join(names))

    def save(self, task, predicate, label='settlement'):
        # Caller must have reached this exact objective; fresh reproof before save.
        self.capture(); self.require(predicate)
        if self.journal is None: raise FlowStopped('结算无法持久化，保留页面供人工确认。')
        receipt=self.journal.record_receipt(task,self.image,label)
        self.evidence.append(dict(name='玩法_'+predicate,success=True,kind=label,receipt=receipt))
        return receipt
