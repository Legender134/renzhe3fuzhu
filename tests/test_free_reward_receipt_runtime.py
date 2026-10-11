"""One native execution owns its observer; other sinks and actions are preserved."""
import sys
from types import SimpleNamespace
import numpy as np
import pytest
from ninja_daily.free_reward_receipts import execute_with_receipts
from ninja_daily.evidence import PROOF
from test_free_reward_receipts import Journal,setup,claimed,confirm,event

def test_current_day_changed_without_active_mutation_refuses_receipt():
    o,s,j=setup();claimed(o,s)
    j.current_day=lambda:'2026-10-08'
    confirm(o);assert not j.saved

def test_observer_closed_during_ready_cannot_persist_retained_image():
    o,s,j=setup();claimed(o,s)
    s.ready=o.close
    confirm(o);assert not j.saved and o.frame is None

@pytest.mark.parametrize('field',['day','run_id','state','request'])
def test_ready_side_effect_cannot_cross_source_before_persistence(field):
    o,s,j=setup();claimed(o,s)
    def changed():
        j.data['active_run'][field]={'day':'2026-10-08','run_id':'b'*32,
                                    'state':'finished','request':{'tasks':[]}}[field]
    s.ready=changed;confirm(o);assert not j.saved

def test_replayed_whole_native_action_identity_does_not_save_twice():
    o,s,j=setup();claimed(o,s);confirm(o)
    claimed(o,s);confirm(o);assert len(j.saved)==1

def test_persistence_failure_cannot_retry_from_duplicate_ack():
    o,s,j=setup();claimed(o,s)
    def failed(*a): raise OSError('synthetic write failure')
    j.record_receipt=failed;confirm(o)
    j.record_receipt=lambda *a:pytest.fail('retired acknowledgment must not retry')
    claimed(o,s);confirm(o)
    assert o.errors==['synthetic write failure'] and not j.saved

class Tasker:
    def __init__(self):self.sinks={9:object()};self.removed=[]
    def add_context_sink(self,sink):self.sinks[10]=sink;return 10
    def remove_context_sink(self,ident):self.removed.append(ident);self.sinks.pop(ident)
    def event(self,msg,name,action=1,success=True):
        self.sinks[10].on_raw_notification(None,'Node.'+msg,dict(
            name=name,task_id=100,action_id=action,action_details={'success':success}))

def engine(monkeypatch):
    monkeypatch.setitem(sys.modules,'maa.context',SimpleNamespace(ContextEventSink=object))
    o,s,j=setup();s.capture=lambda:np.full((720,1280,3),50,np.uint8)
    return SimpleNamespace(session=s,journal=j,tasker=Tasker())

@pytest.mark.parametrize('failure',['none','confirm_ack','stop','new_frame','current_day'])
def test_runtime_preserves_original_action_chain_and_immutable_reward(monkeypatch,failure):
    e=engine(monkeypatch);original=e.session.capture;count=[]
    def execute(item):
        count.append(item)
        e.session.capture();e.tasker.event('Action.Starting',PROOF['mail'][0][0])
        e.tasker.event('Action.Succeeded',PROOF['mail'][0][0])
        e.session.now=e.session.frame_at=10.2
        # The controller obtains the next image through the scoped wrapper.
        original_image=np.full((720,1280,3),100,np.uint8)
        # Feed the same original callable through a mutable source below.
        source['image']=original_image
        e.session.capture();e.tasker.event('Recognition.Succeeded',PROOF['mail'][0][1],0)
        e.tasker.event('Action.Starting',PROOF['mail'][0][1],2)
        if failure=='new_frame':source['image']=np.full((720,1280,3),200,np.uint8);e.session.capture()
        if failure=='stop':e.journal.data['active_run']['state']='stopped'
        if failure=='current_day':e.journal.current_day=lambda:'2026-10-08'
        e.tasker.event('Action.Succeeded',PROOF['mail'][0][1],2,failure!='confirm_ack')
        return dict(state='failed' if failure=='stop' else 'completed',reason='original',evidence=[])
    source={'image':np.full((720,1280,3),50,np.uint8)}
    e.session.capture=lambda:source['image'];original=e.session.capture
    result=execute_with_receipts(e,{'id':'mail'},execute)
    assert len(count)==1 and e.session.capture is original
    assert e.tasker.removed==[10] and set(e.tasker.sinks)=={9}
    if failure=='none':
        assert result['state']=='completed' and len(e.journal.saved)==1
        assert np.all(e.journal.saved[0][1]==100) and not e.journal.saved[0][1].flags.writeable
    else:
        assert result['state']==('failed' if failure=='stop' else 'checked_unverified')
        assert not e.journal.saved

def test_exception_restores_capture_and_removes_only_own_sink(monkeypatch):
    e=engine(monkeypatch);original=e.session.capture
    def execute(item):raise RuntimeError('original engine failure')
    with pytest.raises(RuntimeError,match='original engine failure'):
        execute_with_receipts(e,{'id':'mail'},execute)
    assert e.session.capture is original and e.tasker.removed==[10] and set(e.tasker.sinks)=={9}

def test_missing_journal_does_not_manufacture_completed_reward(monkeypatch):
    e=engine(monkeypatch);e.journal=None;original=e.session.capture
    r=execute_with_receipts(e,{'id':'mail'},lambda item:dict(state='completed',reason='old',evidence=[]))
    assert r['state']=='checked_unverified' and not e.tasker.removed and e.session.capture is original

@pytest.mark.parametrize('journal_present',[False,True])
def test_missing_capture_preserves_original_execution_and_never_owns_receipt(monkeypatch,journal_present):
    e=engine(monkeypatch);del e.session.capture
    if not journal_present:e.journal=None
    calls=[]
    def execute(item):calls.append(item);return dict(state='checked_unverified',reason='original',evidence=[])
    r=execute_with_receipts(e,{'id':'mail'},execute)
    assert len(calls)==1 and r['state']=='checked_unverified' and r['reason']=='original'
    assert not e.tasker.removed and set(e.tasker.sinks)=={9} and not hasattr(e.session,'capture')

def test_non_free_task_is_exact_original_execution(monkeypatch):
    e=engine(monkeypatch);expected=dict(state='completed')
    assert execute_with_receipts(e,{'id':'arena'},lambda item:expected) is expected
    assert not e.tasker.removed

@pytest.mark.parametrize('failure',['exception',None,0,-1,True])
def test_observer_connection_failure_preserves_original_execution(monkeypatch,failure):
    e=engine(monkeypatch);original=e.session.capture;calls=[]
    def add(sink):
        if failure=='exception':raise RuntimeError('synthetic sink connection failed')
        return failure
    e.tasker.add_context_sink=add
    def execute(item):calls.append(item);return dict(state='completed',evidence=[])
    result=execute_with_receipts(e,{'id':'mail'},execute)
    assert calls==[{'id':'mail'}] and e.session.capture is original
    assert result['state']=='checked_unverified' and not e.journal.saved
    assert not e.tasker.removed and set(e.tasker.sinks)=={9}
    assert result['evidence'][-1]['kind']=='receipt_observation'


@pytest.mark.parametrize('task,index',[(task,index) for task in ['rice','summon','launch']
    for index in range(len(PROOF[task]))])
@pytest.mark.parametrize('fault',['none','missing_claim_ack','wrong_confirm','failed_confirm_ack'])
def test_original_daily_free_pair_requires_its_own_acknowledged_chain(monkeypatch,task,index,fault):
    e=engine(monkeypatch);e.journal.data['active_run']['request']['tasks']=[task]
    first,second=PROOF[task][index];calls=[]
    source={'image':np.full((720,1280,3),50,np.uint8)}
    e.session.capture=lambda:source['image'];original=e.session.capture
    def execute(item):
        calls.append(item);e.session.capture();e.tasker.event('Action.Starting',first)
        if fault!='missing_claim_ack':e.tasker.event('Action.Succeeded',first)
        e.session.now=e.session.frame_at=10.2
        source['image']=np.full((720,1280,3),100,np.uint8);e.session.capture()
        name='确定' if fault=='wrong_confirm' and second!='确定' else 'Other' if fault=='wrong_confirm' else second
        e.tasker.event('Recognition.Succeeded',name,0);e.tasker.event('Action.Starting',name,2)
        e.tasker.event('Action.Succeeded',name,2,fault!='failed_confirm_ack')
        return dict(state='completed',reason='original',evidence=[])
    result=execute_with_receipts(e,{'id':task},execute)
    assert calls==[{'id':task}] and e.session.capture is original
    assert e.tasker.removed==[10] and set(e.tasker.sinks)=={9}
    if fault=='none':
        assert result['state']=='completed' and len(e.journal.saved)==1
        assert e.journal.saved[0][0]==task and np.all(e.journal.saved[0][1]==100)
        proof=next(row for row in result['evidence'] if row.get('kind')=='reward_receipt')
        assert proof['claim']==first and proof['confirmation']==second
    else:
        assert result['state']=='checked_unverified' and not e.journal.saved
