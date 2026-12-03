"""Receipts from the original free reward action chain, without extra input or captures."""
import re
import time

SCOPED = frozenset(('house', 'patrol_rewards', 'mail', 'rank', 'battle_pass',
                    'rice', 'summon', 'launch'))

def _detach_exc(exc):
    stack = [exc]
    seen = set()
    while stack:
        cur = stack.pop()
        if cur is None or id(cur) in seen:
            continue
        seen.add(id(cur))
        try: cur.__traceback__ = None
        except Exception: pass
        ctx = getattr(cur, '__context__', None)
        if ctx is not None: stack.append(ctx)
        cause = getattr(cur, '__cause__', None)
        if cause is not None: stack.append(cause)
        subs = getattr(cur, 'exceptions', None)
        if isinstance(subs, (tuple, list)):
            stack.extend(subs)

class ReceiptObserver:
    def __init__(self, session, journal, task, pairs, deadline=None):
        self.session, self.journal, self.task = session, journal, task
        self.deadline = deadline
        self.pairs = tuple(pairs)
        self.frame = None
        self.epoch = 0
        self.claim = None
        self.claim_action = None
        self.recognition = None
        self.confirm_action = None
        self.summon_freeze = None
        self.receipts = []
        self.errors = []
        self.confirmed = set()
        active = journal.data.get('active_run') if journal else None
        self.run_id = active.get('run_id') if isinstance(active, dict) else None
        self.day = active.get('day') if isinstance(active, dict) else None
        self.enabled = task in SCOPED and bool(re.fullmatch('[a-f0-9]{32}', str(self.run_id)))

    def _session_halted(self):
        session = self.session
        if session is None:
            return True
        blocked = getattr(session, '_gesture_blocked', None)
        if blocked is not None and blocked.is_set():
            return True
        stop_ev = getattr(session, 'stop_event', None)
        if stop_ev is not None and stop_ev.is_set():
            return True
        is_undrained = getattr(session, '_is_undrained', None)
        if callable(is_undrained) and is_undrained():
            return True
        return False

    def valid(self, step_deadline=None):
        if not self.enabled or self._session_halted():
            return False
        eff_dl = self.deadline
        if step_deadline is not None:
            eff_dl = step_deadline if eff_dl is None else min(eff_dl, step_deadline)
        if eff_dl is not None and time.monotonic() >= eff_dl:
            return False
        if self._session_halted():
            return False
        active = self.journal.data.get('active_run')
        if (not isinstance(active, dict) or active.get('run_id') != self.run_id
                or active.get('day') != self.day or self.journal.current_day() != self.day
                or active.get('state') != 'running'
                or self.task not in active.get('request', {}).get('tasks', [])):
            return False
        if eff_dl is not None and time.monotonic() >= eff_dl:
            return False
        if self._session_halted():
            return False
        ready_fn = self.session.ready
        accepts_mono = bool(
            getattr(ready_fn, '_accepts_mono_deadline', False)
            or (getattr(ready_fn, '__func__', None) is not None
                and '_mono_deadline' in getattr(getattr(ready_fn, '__code__', None), 'co_varnames', ())))
        try:
            if eff_dl is not None and accepts_mono:
                ready_fn(_mono_deadline=eff_dl, _mono_clock=time.monotonic)
            else:
                ready_fn()
        except TimeoutError:
            return False
        if eff_dl is not None and time.monotonic() >= eff_dl:
            return False
        if self._session_halted():
            return False
        active = self.journal.data.get('active_run')
        ok = (self.enabled and isinstance(active, dict) and active.get('run_id') == self.run_id
              and active.get('day') == self.day and self.journal.current_day() == self.day
              and active.get('state') == 'running'
              and self.task in active.get('request', {}).get('tasks', []))
        if not ok or (eff_dl is not None and time.monotonic() >= eff_dl):
            return False
        if self._session_halted():
            return False
        return True

    def captured(self, image):
        import numpy as np
        unchanged = (self.recognition is not None and self.frame is not None
                     and getattr(image, 'shape', None) == (720, 1280, 3)
                     and np.array_equal(image, self.frame))
        self.epoch += 1
        self.frame = None
        self.recognition = ((self.recognition[0], self.recognition[1], self.epoch)
                            if unchanged else None)
        if (self.enabled and image is not None and getattr(image, 'shape', None) == (720, 1280, 3)):
            self.frame = image.copy()
            self.frame.flags.writeable = False
            self.frame_at = self.session.frame_at

    def fresh(self):
        age = self.session.clock() - self.frame_at if self.frame is not None else -1
        return self.frame is not None and 0 <= age <= 1.7

    def _summon_wait(self, message, detail, task_id, name):
        """Retain only the original free-refinement pre-freeze acknowledgment."""
        param = detail.get('param', {})
        wf_id = detail.get('wf_id')
        identity = (task_id, name, wf_id, self.claim)
        expected = (self.task == 'summon' and self.claim is not None
                    and self.claim[:2] == (task_id, '免费炼化') and name == '炼化确定'
                    and detail.get('phase') == 'pre' and type(wf_id) is int and wf_id > 0
                    and param == dict(method=5, rate_limit=1000, threshold=.85,
                                      time=300, timeout=20000))
        if message == 'Node.WaitFreezes.Starting':
            self.summon_freeze = None
            if expected and self.recognition == (task_id, name, self.epoch) and self.fresh():
                self.summon_freeze = (identity, self.epoch, False)
        elif message == 'Node.WaitFreezes.Succeeded':
            pending = self.summon_freeze
            self.summon_freeze = None
            if expected and pending and pending[0] == identity and not pending[2]:
                self.summon_freeze = (identity, pending[1], True)
        else:
            self.summon_freeze = None

    def _reprove_summon(self, context, task_id, name):
        # Background animation can invalidate the old whole-frame proof during the
        # original freeze. Re-run its exact node on the latest retained frame only.
        pending, self.summon_freeze = self.summon_freeze, None
        recognize = getattr(context, 'run_recognition', None)
        if (not pending or not pending[2] or pending[0][:2] != (task_id, name)
                or pending[0][3] != self.claim or self.epoch <= pending[1]
                or not callable(recognize) or not self.fresh() or not self.valid()):
            return
        epoch, frame, claim = self.epoch, self.frame, self.claim
        if self._session_halted():
            return
        proof = recognize(name, frame)
        if (getattr(proof, 'hit', None) is True and self.epoch == epoch
                and self.frame is frame and self.claim == claim and self.fresh() and self.valid()):
            self.recognition = (task_id, name, epoch)

    def event(self, message, detail, context=None):
        # Exceptions must never escape a ctypes callback or affect the original action.
        try:
            if not self.valid():
                self.confirm_action = self.recognition = self.claim_action = self.claim = None
                self.summon_freeze = None
                return
            name, task_id = detail.get('name'), detail.get('task_id')
            if type(task_id) is not int or task_id <= 0:
                return
            key = (task_id, detail.get('action_id'), name)
            first = {p[0] for p in self.pairs}
            second = {p[1] for p in self.pairs}
            if message.startswith('Node.WaitFreezes.') and name == '炼化确定':
                self._summon_wait(message, detail, task_id, name)
                return
            if message == 'Node.Recognition.Succeeded' and name in second:
                if self.claim and task_id == self.claim[0] and self.fresh() and self.epoch > self.claim[2]:
                    self.recognition = (task_id, name, self.epoch)
                return
            if not message.startswith('Node.Action.') or type(key[1]) is not int or key[1] <= 0:
                return
            if message == 'Node.Action.Starting':
                if name in first:
                    self.claim = self.claim_action = self.recognition = self.confirm_action = None
                    self.summon_freeze = None
                    if self.fresh():
                        self.claim_action = (key, self.epoch)
                elif name in second:
                    self.confirm_action = None
                    if self.recognition != (task_id, name, self.epoch):
                        self._reprove_summon(context, task_id, name)
                    self.summon_freeze = None
                    if (self.claim and (self.claim[1], name) in self.pairs
                            and self.recognition == (task_id, name, self.epoch) and self.fresh()):
                        self.confirm_action = (key, self.epoch, self.frame, self.claim[1])
            elif message == 'Node.Action.Succeeded' and detail.get('action_details', {}).get('success') is not True:
                if name in first | second:
                    self.claim = self.claim_action = self.recognition = self.confirm_action = None
                    self.summon_freeze = None
            elif message == 'Node.Action.Succeeded' and detail.get('action_details', {}).get('success') is True:
                if self.claim_action and key == self.claim_action[0]:
                    self.claim = (task_id, name, self.claim_action[1])
                    self.claim_action = None
                elif self.confirm_action and key == self.confirm_action[0]:
                    pending = self.confirm_action
                    self.confirm_action = self.recognition = self.claim = None
                    self.summon_freeze = None
                    if key not in self.confirmed and pending[1] == self.epoch and self.fresh() and self.valid():
                        self.confirmed.add(key)  # Never retry persistence from the same acknowledgment.
                        receipt = self.journal.record_receipt(self.task, pending[2], 'reward')
                        self.receipts.append(dict(kind='reward_receipt', success=True, receipt=receipt,
                                                  claim=pending[3],
                                                  confirmation=name))
            elif message == 'Node.Action.Failed' and name in first | second:
                self.claim = self.claim_action = self.recognition = self.confirm_action = None
                self.summon_freeze = None
        except Exception as exc:
            self.errors.append(str(exc))
            self.claim = self.claim_action = self.recognition = self.confirm_action = None
            self.summon_freeze = None
            _detach_exc(exc)

    def close(self):
        self.enabled = False
        self.session = None
        self.journal = None
        self.frame = self.claim = self.claim_action = self.recognition = self.confirm_action = None
        self.summon_freeze = None


def execute_with_receipts(engine, item, execute):
    """Observe one original native execution; retain all existing event sinks."""
    task = item['id']
    if task not in SCOPED:
        return execute(item)
    from .evidence import PROOF
    overall_deadline = getattr(engine, 'deadline', None)
    has_lock = getattr(engine, '_stop_lock', None) is not None
    def _receipt_deadline():
        if not has_lock:
            return None
        step_dl = time.monotonic() + 20
        return min(step_dl, overall_deadline) if overall_deadline is not None else step_dl
    if has_lock and overall_deadline is not None and time.monotonic() >= overall_deadline:
        return execute(item)
    valid_dl = _receipt_deadline()
    observer = ReceiptObserver(engine.session, getattr(engine, 'journal', None), task, PROOF[task],
                               deadline=overall_deadline if has_lock else None)
    had_instance_capture = 'capture' in getattr(engine.session, '__dict__', {})
    original = getattr(engine.session, 'capture', None)
    sink = None
    sink_id = None
    installed = False
    try:
        try:
            call_bounded = getattr(engine, '_call_native_bounded', None)
            if callable(call_bounded):
                available = call_bounded(lambda obs=observer, dl=valid_dl: obs.valid(step_deadline=dl),
                                         allow_after_stop=False, default=False,
                                         timeout=20, raise_on_timeout=True, deadline=valid_dl)
            else:
                available = observer.valid(step_deadline=valid_dl)
        except Exception as exc:
            if getattr(engine, '_native_job_undrained', False):
                raise
            available = False
            observer.errors.append(str(exc))
            _detach_exc(exc)
        if has_lock and overall_deadline is not None and time.monotonic() >= overall_deadline:
            return execute(item)
        if available and callable(original):
            from maa.context import ContextEventSink
            class Sink(ContextEventSink):
                def __init__(self, obs):
                    super().__init__()
                    self._observer = obs
                def on_raw_notification(self, context, message, details):
                    self._observer.event(message, details, context)
            sink = Sink(observer)
            try:
                call_bounded = getattr(engine, '_call_native_bounded', None)
                call_native = getattr(engine, '_call_native', None)
                if callable(call_bounded):
                    sink_dl = _receipt_deadline()
                    sink_id = call_bounded(lambda t=engine.tasker, s=sink: t.add_context_sink(s),
                                           allow_after_stop=False, default=None, timeout=20,
                                           raise_on_timeout=True, deadline=sink_dl)
                elif callable(call_native):
                    sink_id = call_native(lambda: engine.tasker.add_context_sink(sink),
                                          allow_after_stop=False, default=None)
                else:
                    sink_id = engine.tasker.add_context_sink(sink)
            except Exception as exc:
                if getattr(engine, '_native_job_undrained', False):
                    raise
                observer.errors.append(str(exc))
                _detach_exc(exc)
            if type(sink_id) is int and sink_id > 0:
                def capture(*args, **kwargs):
                    image = original(*args, **kwargs)
                    try: observer.captured(image)
                    except Exception as exc:
                        observer.frame = observer.recognition = observer.confirm_action = None
                        observer.errors.append(str(exc))
                        _detach_exc(exc)
                    return image
                engine.session.capture = capture
                installed = True
            else:
                observer.errors.append('奖励回执事件监听未连接。')
        elif available:
            observer.errors.append('奖励回执截图接口未连接。')
        result = execute(item)
    finally:
        observer.close()
        if installed:
            if had_instance_capture:
                engine.session.capture = original
            else:
                try: delattr(engine.session, 'capture')
                except Exception: engine.session.capture = original
        if type(sink_id) is int and sink_id > 0:
            was_undrained = bool(getattr(engine, '_native_job_undrained', False))
            unregister = getattr(engine, 'unregister_sink', None)
            if callable(unregister):
                rm_err = unregister(sink_id, sink)
                if rm_err:
                    observer.errors.append(rm_err)
                if not was_undrained and getattr(engine, '_native_job_undrained', False):
                    raise RuntimeError('引擎未及时停止，请重启应用后再运行')
            else:
                retain = getattr(engine, 'retain_sink', None)
                try:
                    checker = getattr(engine, 'needs_quarantine', None)
                    undrained = bool(checker()) if callable(checker) else False
                except Exception:
                    undrained = True
                if undrained:
                    if callable(retain): retain(sink_id, sink)
                else:
                    try: engine.tasker.remove_context_sink(sink_id)
                    except Exception as exc:
                        if callable(retain): retain(sink_id, sink)
                        observer.errors.append(str(exc))
                        _detach_exc(exc)
    result = dict(result, evidence=[*result.get('evidence', []), *observer.receipts])
    if observer.errors:
        result['evidence'].append(dict(kind='receipt_observation', success=False,
                                       reason='；'.join(observer.errors)))
    if result['state'] == 'completed' and not observer.receipts:
        result.update(state='checked_unverified', reason='已检查奖励确认分支，但没有本次奖励图像回执。')
    return result
