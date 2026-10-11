"""Receipts from the original free reward action chain, without extra input or captures."""
import re

SCOPED = frozenset(('house', 'patrol_rewards', 'mail', 'rank', 'battle_pass',
                    'rice', 'summon', 'launch'))

class ReceiptObserver:
    def __init__(self, session, journal, task, pairs):
        self.session, self.journal, self.task = session, journal, task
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

    def valid(self):
        if not self.enabled:
            return False
        active = self.journal.data.get('active_run')
        if (not isinstance(active, dict) or active.get('run_id') != self.run_id
                or active.get('day') != self.day or self.journal.current_day() != self.day
                or active.get('state') != 'running'
                or self.task not in active.get('request', {}).get('tasks', [])):
            return False
        self.session.ready()
        active = self.journal.data.get('active_run')
        return (self.enabled and isinstance(active, dict) and active.get('run_id') == self.run_id
                and active.get('day') == self.day and self.journal.current_day() == self.day
                and active.get('state') == 'running'
                and self.task in active.get('request', {}).get('tasks', []))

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

    def close(self):
        self.enabled = False
        self.frame = self.claim = self.claim_action = self.recognition = self.confirm_action = None
        self.summon_freeze = None


def execute_with_receipts(engine, item, execute):
    """Observe one original native execution; retain all existing event sinks."""
    task = item['id']
    if task not in SCOPED:
        return execute(item)
    from .evidence import PROOF
    observer = ReceiptObserver(engine.session, getattr(engine, 'journal', None), task, PROOF[task])
    original = getattr(engine.session, 'capture', None)
    sink_id = None
    installed = False
    try:
        try: available = observer.valid()
        except Exception as exc:
            available = False
            observer.errors.append(str(exc))
        if available and callable(original):
            from maa.context import ContextEventSink
            class Sink(ContextEventSink):
                def on_raw_notification(self, context, message, details):
                    observer.event(message, details, context)
            sink = Sink()
            try:
                sink_id = engine.tasker.add_context_sink(sink)
            except Exception as exc:
                observer.errors.append(str(exc))
            if type(sink_id) is int and sink_id > 0:
                def capture(*args, **kwargs):
                    image = original(*args, **kwargs)
                    try: observer.captured(image)
                    except Exception as exc:
                        observer.frame = observer.recognition = observer.confirm_action = None
                        observer.errors.append(str(exc))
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
            engine.session.capture = original
        if type(sink_id) is int and sink_id > 0:
            try: engine.tasker.remove_context_sink(sink_id)
            except Exception as exc: observer.errors.append(str(exc))
    result = dict(result, evidence=[*result.get('evidence', []), *observer.receipts])
    if observer.errors:
        result['evidence'].append(dict(kind='receipt_observation', success=False,
                                       reason='；'.join(observer.errors)))
    if result['state'] == 'completed' and not observer.receipts:
        result.update(state='checked_unverified', reason='已检查奖励确认分支，但没有本次奖励图像回执。')
    return result
