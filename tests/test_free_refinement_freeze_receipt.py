"""Changed animation frames need a fresh proof, never an inherited acknowledgment."""
from types import SimpleNamespace
import numpy as np
import pytest
from ninja_daily.free_reward_receipts import ReceiptObserver
from test_free_reward_receipts import Journal


def chain():
    j = Journal(); j.data['active_run']['request']['tasks'] = ['summon']
    s = SimpleNamespace(frame_at=10., now=10., ready=lambda: None)
    s.clock = lambda: s.now
    o = ReceiptObserver(s, j, 'summon', [('免费炼化', '炼化确定')])
    def event(stage, name='炼化确定', **extra):
        detail = dict(name=name, task_id=100, action_id=2,
                      action_details={'success': True})
        detail.update(extra); o.event('Node.' + stage, detail)
    o.captured(np.full((720,1280,3),50,np.uint8))
    event('Action.Starting', '免费炼化', action_id=1)
    event('Action.Succeeded', '免费炼化', action_id=1)
    s.now = s.frame_at = 10.2
    o.captured(np.full((720,1280,3),100,np.uint8))
    event('Recognition.Succeeded')
    wait = dict(phase='pre', wf_id=600,
                param=dict(method=5, rate_limit=1000, threshold=.85, time=300, timeout=20000))
    return o,s,j,event,wait


def test_latest_immutable_frame_is_reproved_without_capture_or_input():
    o,s,j,event,wait = chain()
    event('WaitFreezes.Starting', **wait)
    image = np.full((720,1280,3),100,np.uint8); image[500,500] = 101
    o.captured(image); event('WaitFreezes.Succeeded', **wait)
    calls = []
    def prove(name, frame):
        calls.append((name,frame)); return SimpleNamespace(hit=True)
    o.event('Node.Action.Starting', dict(name='炼化确定',task_id=100,action_id=2),
            SimpleNamespace(run_recognition=prove))
    event('Action.Succeeded')
    assert len(calls) == len(j.saved) == 1 and calls[0][0] == '炼化确定'
    assert calls[0][1] is j.saved[0][1] and not calls[0][1].flags.writeable
    assert j.saved[0][1][500,500,0] == 101
    event('Action.Succeeded'); assert len(j.saved) == 1


@pytest.mark.parametrize('bad', ['missing_start','missing_success','failed_freeze','wrong_wf',
    'wrong_phase','wrong_param','wrong_task','stale','future','changed_run','changed_day',
    'removed_task','stopped','missing_context','false_hit','non_bool_hit','error',
    'capture_during_proof','stop_during_proof','failed_ack','no_ack','wrong_ack','other_pair'])
def test_uncertain_refinement_never_creates_a_receipt(bad):
    o,s,j,event,wait = chain()
    if bad == 'other_pair': o.task = 'rice'; j.data['active_run']['request']['tasks'] = ['rice']
    start = dict(wait)
    if bad == 'wrong_phase': start['phase'] = 'post'
    if bad == 'wrong_param': start['param'] = dict(wait['param'], threshold=.8)
    if bad != 'missing_start': event('WaitFreezes.Starting', **start)
    o.captured(np.full((720,1280,3),101,np.uint8))
    success = dict(wait)
    if bad == 'wrong_wf': success['wf_id'] = 601
    if bad != 'missing_success': event('WaitFreezes.Failed' if bad == 'failed_freeze' else 'WaitFreezes.Succeeded', **success)
    if bad == 'stale': s.now = 12.
    if bad == 'future': s.now = 9.
    if bad == 'changed_run': j.data['active_run']['run_id'] = 'b'*32
    if bad == 'changed_day': j.data['active_run']['day'] = '2026-10-08'
    if bad == 'removed_task': j.data['active_run']['request']['tasks'] = []
    if bad == 'stopped': j.data['active_run']['state'] = 'failed'
    def prove(name, frame):
        if bad == 'error': raise RuntimeError('recognition failed')
        if bad == 'capture_during_proof': o.captured(np.full((720,1280,3),102,np.uint8))
        if bad == 'stop_during_proof': j.data['active_run']['state'] = 'failed'
        return SimpleNamespace(hit=False if bad == 'false_hit' else 1 if bad == 'non_bool_hit' else True)
    o.event('Node.Action.Starting',dict(name='炼化确定',task_id=101 if bad == 'wrong_task' else 100,action_id=2),
            None if bad == 'missing_context' else SimpleNamespace(run_recognition=prove))
    if bad != 'no_ack': event('Action.Succeeded', action_id=3 if bad == 'wrong_ack' else 2,
                               action_details={'success':bad != 'failed_ack'})
    assert not j.saved
