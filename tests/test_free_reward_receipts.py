"""Receipt source and acknowledgment contract checks. No device input."""
from types import SimpleNamespace
import numpy as np
import pytest
from ninja_daily.free_reward_receipts import ReceiptObserver

class Journal:
    def __init__(self):
        self.data = {'active_run': dict(run_id='a'*32, day='2026-10-07', state='running',
                                       request={'tasks':['mail']})}
        self.saved = []
    def current_day(self): return "2026-10-07"
    def record_receipt(self, task, image, label):
        self.saved.append((task, image, label))
        return dict(run_id='a'*32, task_id=task, label=label, path='synthetic.png')

def setup():
    j=Journal(); s=SimpleNamespace(frame_at=10., now=10.)
    s.clock=lambda:s.now
    s.ready=lambda:None
    o=ReceiptObserver(s,j,'mail',[('Claim','Confirm')])
    return o,s,j

def event(o, stage, name, action=1, task=100, success=True):
    o.event('Node.'+stage, dict(name=name, task_id=task, action_id=action,
                              action_details={'success':success}))

def claimed(o,s):
    o.captured(np.full((720,1280,3),50,np.uint8))
    event(o,'Action.Starting','Claim')
    event(o,'Action.Succeeded','Claim')
    s.now=s.frame_at=10.2
    o.captured(np.full((720,1280,3),100,np.uint8))

def confirm(o):
    event(o,'Recognition.Succeeded','Confirm',action=0)
    event(o,'Action.Starting','Confirm',action=2)
    event(o,'Action.Succeeded','Confirm',action=2)

def test_ack_saves_exact_reward_frame_once():
    o,s,j=setup();claimed(o,s);confirm(o)
    assert len(j.saved)==1 and np.all(j.saved[0][1]==100)
    assert not j.saved[0][1].flags.writeable
    event(o,'Action.Succeeded','Confirm',action=2)
    assert len(j.saved)==1

@pytest.mark.parametrize('mutation', ['stale','future','changed_run','changed_day','task_removed',
    'stopped_run','permission','capture_after_reco','capture_during_action','wrong_action',
    'wrong_native_task','missing_reco','missing_start','failed_ack','false_success','cancelled',
    'wrong_confirmation','bad_task_id','bad_action_id'])
def test_uncertain_chains_never_save(mutation):
    o,s,j=setup();claimed(o,s)
    event(o,'Recognition.Succeeded','Confirm',action=0)
    if mutation=='stale':s.now=12.
    if mutation=='future':s.now=9.
    if mutation=='changed_run':j.data['active_run']['run_id']='b'*32
    if mutation=='changed_day':j.data['active_run']['day']='2026-10-08'
    if mutation=='task_removed':j.data['active_run']['request']['tasks']=[]
    if mutation=='stopped_run':j.data['active_run']['state']='failed'
    if mutation=='permission':
        def denied():raise RuntimeError('not ready')
        s.ready=denied
    if mutation=='capture_after_reco':o.captured(np.full((720,1280,3),200,np.uint8))
    if mutation=='missing_reco':o.recognition=None
    if mutation=='cancelled':o.close()
    name='Other' if mutation=='wrong_confirmation' else 'Confirm'
    task=101 if mutation=='wrong_native_task' else True if mutation=='bad_task_id' else 100
    action=True if mutation=='bad_action_id' else 2
    if mutation!='missing_start':event(o,'Action.Starting',name,action=action,task=task)
    if mutation=='capture_during_action':o.captured(np.full((720,1280,3),200,np.uint8))
    event(o,'Action.Failed' if mutation=='failed_ack' else 'Action.Succeeded',name,
          action=3 if mutation=='wrong_action' else action, task=task,success=mutation!='false_success')
    assert not j.saved

@pytest.mark.parametrize('missing', ['claim_start','claim_ack','claim_failed','same_epoch'])
def test_confirmation_without_successful_prior_claim_rejected(missing):
    o,s,j=setup();o.captured(np.full((720,1280,3),50,np.uint8))
    if missing!='claim_start':event(o,'Action.Starting','Claim')
    if missing!='claim_ack':event(o,'Action.Failed' if missing=='claim_failed' else 'Action.Succeeded','Claim')
    if missing!='same_epoch':
        s.now=s.frame_at=10.2;o.captured(np.full((720,1280,3),100,np.uint8))
    confirm(o);assert not j.saved

def test_close_releases_images():
    o,s,j=setup();claimed(o,s);o.close()
    assert o.frame is None and o.claim is None
    confirm(o);assert not j.saved

def test_original_freeze_capture_with_identical_pixels_keeps_recognition():
    o,s,j=setup();claimed(o,s)
    event(o,'Recognition.Succeeded','Confirm',action=0)
    o.captured(np.full((720,1280,3),100,np.uint8))
    event(o,'Action.Starting','Confirm',action=2)
    event(o,'Action.Succeeded','Confirm',action=2)
    assert len(j.saved)==1 and np.all(j.saved[0][1]==100)

def test_false_success_event_cannot_be_reused_for_later_ack():
    o,s,j=setup();claimed(o,s)
    event(o,'Recognition.Succeeded','Confirm',action=0)
    event(o,'Action.Starting','Confirm',action=2)
    event(o,'Action.Succeeded','Confirm',action=2,success=False)
    event(o,'Action.Succeeded','Confirm',action=2)
    assert not j.saved

@pytest.mark.parametrize('task',['arena','quiz','rice','family_blessing','summon'])
def test_unselected_tasks_cannot_retain_or_save(task):
    o,s,j=setup();o.task=task;o.enabled=False
    claimed(o,s);confirm(o)
    assert o.frame is None and not j.saved
