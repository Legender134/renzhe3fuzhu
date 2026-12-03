import json
import threading
import pytest
from pathlib import Path
from ninja_daily import api, runtime
from ninja_daily.bridge_controller import BridgeSession
from ninja_daily.viewport import Viewport

ROOT=str(Path(__file__).resolve().parents[1]/'vendor/mr3a')

class Bridge:
    def __init__(self): self.actions=[]
    def isReady(self): return True
    def isGameForeground(self): return True
    def isStopped(self): return False
    def onStatus(self,value): pass
    def tap(self,*args): self.actions.append(args); return True
    def swipe(self,*args): self.actions.append(args); return True

class HungJob:
    done=False

class HungTasker:
    def __init__(self): self.cancellations=0
    def post_task(self,*args): return HungJob()
    def post_stop(self): self.cancellations+=1

def engine():
    e=runtime.Engine.__new__(runtime.Engine); b=Bridge()
    e.session=BridgeSession(b,stop_event=threading.Event())
    e.session.viewport=Viewport.resolve(1280,720)
    e.session.frame_at=e.session.clock()
    e.tasker=HungTasker()
    return e,b

def assert_late_gestures_blocked(e,b):
    # A fresh capture timestamp must not reopen a quarantined engine's gate.
    e.session.frame_at=e.session.clock()
    assert not e.session.click(640,360)
    e.session.failure=''  # The irreversible gate also protects a later callback.
    assert not e.session.swipe(100,100,900,600,300)
    assert b.actions==[]
    assert not e.session.stopped()  # Engine failure is distinct from user stop.

def test_timeout_quarantine_blocks_late_click_and_swipe(monkeypatch):
    e,b=engine()
    ticks=iter(range(0,10000,200))
    monkeypatch.setattr(runtime.time,'monotonic',lambda:next(ticks))
    monkeypatch.setattr(runtime.time,'sleep',lambda _:None)
    monkeypatch.setattr(runtime,'Engine',lambda *args,**kwargs:e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    result=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    assert result['state']=='failed'
    assert '引擎未及时停止' in result['message']
    assert quarantined==[e]
    assert e.tasker.cancellations>=1
    assert_late_gestures_blocked(e,b)

def test_diagnostic_exception_retains_and_blocks_engine(monkeypatch):
    e,b=engine()
    def fail(): raise TimeoutError('diagnostic timeout')
    e.diagnose=fail
    monkeypatch.setattr(runtime,'Engine',lambda *args,**kwargs:e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    assert json.loads(api.diagnose(ROOT,'unused',b))['state']=='failed'
    assert quarantined==[e]
    assert_late_gestures_blocked(e,b)

def test_stop_latches_before_native_cancellation_can_raise_or_call_back():
    e,b=engine()
    def cancel():
        assert not e.session.click(640,360)
        raise RuntimeError('native cancel failed')
    e.tasker.post_stop=cancel
    with pytest.raises(RuntimeError,match='native cancel failed'): e.stop()
    assert_late_gestures_blocked(e,b)

def test_drained_timeout_reports_failure_instead_of_user_stopped(monkeypatch):
    e,b=engine()
    class Job:
        done=False
        succeeded=True
        def get(self): return None
    job=Job()
    e.tasker.post_task=lambda *args:job
    e.tasker.post_stop=lambda:setattr(job,'done',True)
    ticks=iter(range(0,10000,200))
    monkeypatch.setattr(runtime.time,'monotonic',lambda:next(ticks))
    result=e.execute({'id':'rice','name':'领取饭团','entry':'unused','overrides':{}})
    assert result['state']=='failed'
    assert '180秒' in result['reason']
    assert_late_gestures_blocked(e,b)


def test_diagnose_capture_failure_before_native_job_does_not_quarantine_and_allows_retry(monkeypatch):
    RealEngine=runtime.Engine
    calls=[0]
    removed=[]
    def make_engine(*args,**kwargs):
        calls[0]+=1
        e=RealEngine.__new__(RealEngine); b=Bridge()
        e.version='5.12.2'
        e._active_job=None
        e._native_job_undrained=False
        e.sink=object()
        e.sink_id=100+calls[0]
        e.session=BridgeSession(b,stop_event=threading.Event())
        e.session.capture=lambda diagnostic=False: (setattr(e.session,'failure','截图返回空数据') or None) if calls[0]==1 else __import__('numpy').ones((720,1280,3),dtype='uint8')
        e.tasker=HungTasker()
        e.tasker.remove_context_sink=lambda sid: removed.append(sid)
        return e
    monkeypatch.setattr(runtime,'Engine',make_engine)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    first=json.loads(api.diagnose(ROOT,'unused',Bridge()))
    assert first['state']=='failed' and first['resource_loaded'] is True
    assert quarantined==[]
    assert removed==[101]
    second=json.loads(api.diagnose(ROOT,'unused',Bridge()))
    assert second['state']=='diagnosed' and second['screenshot'] is True
    assert quarantined==[]
    assert removed==[101,102]


def test_drained_task_followed_by_journal_io_error_does_not_quarantine_engine(monkeypatch,tmp_path):
    RealEngine=runtime.Engine
    removed=[]
    def make_engine(*args,**kwargs):
        e=RealEngine.__new__(RealEngine); b=Bridge()
        e._active_job=None
        e._native_job_undrained=False
        e.sink=object()
        e.sink_id=77
        e.session=BridgeSession(b,stop_event=threading.Event())
        class DoneJob:
            done=True
            succeeded=True
            def get(self): return None
        e.tasker=HungTasker()
        e.tasker.post_task=lambda *a,**kw: DoneJob()
        e.tasker.remove_context_sink=lambda sid: removed.append(sid)
        e.execute=e._execute
        return e
    monkeypatch.setattr(runtime,'Engine',make_engine)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    from ninja_daily.journal import Journal
    original_record=Journal.record_outcome
    fail_once=[True]
    def flaky_record(self,run_id,result):
        if fail_once[0]:
            fail_once[0]=False
            raise OSError('transient disk error')
        return original_record(self,run_id,result)
    monkeypatch.setattr(Journal,'record_outcome',flaky_record)
    first=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["rice"]}',str(tmp_path)))
    assert first['state']=='failed' and 'transient disk error' in first['message']
    assert quarantined==[]
    assert removed==[77]
    # Next run must NOT be blocked by false quarantine!
    second=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["rice"]}',str(tmp_path)))
    assert second['state']=='finished'
    assert quarantined==[]
    assert removed==[77,77]


def test_hung_task_keeps_sink_and_quarantines_engine(monkeypatch):
    RealEngine=runtime.Engine
    removed=[]
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None
    e._native_job_undrained=False
    e.sink=object()
    e.sink_id=88
    e.session=BridgeSession(b,stop_event=threading.Event())
    e.session.viewport=Viewport.resolve(1280,720)
    e.session.frame_at=e.session.clock()
    e.tasker=HungTasker()
    e.tasker.remove_context_sink=lambda sid: removed.append(sid)
    ticks=iter(range(0,10000,200))
    monkeypatch.setattr(runtime.time,'monotonic',lambda:next(ticks))
    monkeypatch.setattr(runtime.time,'sleep',lambda _:None)
    monkeypatch.setattr(runtime,'Engine',lambda *args,**kwargs:e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    result=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    assert result['state']=='failed' and '引擎未及时停止' in result['message']
    assert quarantined==[e]
    assert removed==[]  # Undrained native job retains sink ownership to avoid UAF.
    assert_late_gestures_blocked(e,b)


def test_invitation_settings_diagnostic_write_failure_does_not_escape_callback(monkeypatch):
    import sys, types
    RealEngine=runtime.Engine
    class FakeCustomAction:
        def __init__(self): pass
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=FakeCustomAction))
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None
    e._native_job_undrained=False
    e.session=BridgeSession(b,stop_event=threading.Event())
    e.session.capture=lambda diagnostic=False: __import__('numpy').ones((720,1280,3),dtype='uint8')
    e.journal=types.SimpleNamespace(record_diagnostic=lambda img: (_ for _ in ()).throw(OSError('disk full')))
    registered={}
    e.resource=types.SimpleNamespace(register_custom_action=lambda name,cb: (registered.__setitem__(name,cb),True)[1])
    def post_task(entry,overrides):
        cb=registered[entry]
        ctx=types.SimpleNamespace(run_recognition=lambda *a,**kw: types.SimpleNamespace(hit=False,box=None))
        cb.run(ctx,None)
        return types.SimpleNamespace(done=True,succeeded=True)
    e.tasker=types.SimpleNamespace(post_task=post_task,post_stop=lambda:None)
    class FailingLease:
        def begin(self,ui):
            ui.f.capture()
            raise RuntimeError('settings open failed')
        def pending(self): return True
    res=e.invitation_settings(FailingLease(),'begin')
    assert res['state']=='failed' and 'settings open failed' in res['reason']
    assert res['restore_pending'] is True
    assert e.needs_quarantine() is False


def test_diagnose_capture_failure_does_not_call_tasker_post_stop(monkeypatch):
    RealEngine=runtime.Engine
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._native_job_undrained=False; e.sink=None; e.sink_id=None
    e.session=BridgeSession(b,stop_event=threading.Event())
    e.session.capture=lambda diagnostic=False: (setattr(e.session,'failure','空截图') or None)
    e.tasker=HungTasker()
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    res=json.loads(api.diagnose(ROOT,'unused',b))
    assert res['state']=='failed' and quarantined==[]
    assert e.tasker.cancellations==0  # Never spawns an untracked native stop job.
    assert e.session._gesture_blocked.is_set()


def test_queued_invalid_job_after_stop_done_drains_without_quarantine(monkeypatch):
    RealEngine=runtime.Engine
    class InvalidAfterStopJob:
        done=False
        succeeded=False
        status=type('S',(),{'done':False,'pending':False,'running':False})()
        def get(self): return None
    class DoneStopJob:
        done=True
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._native_job_undrained=False; e.sink=None; e.sink_id=None
    def make_engine(data_root,lib,bridge,stop_event,*a,**kw):
        e.session=BridgeSession(bridge,stop_event=stop_event)
        def post_task(*args,**kwargs):
            stop_event.set()
            return InvalidAfterStopJob()
        e.tasker=HungTasker()
        e.tasker.post_task=post_task
        e.tasker.post_stop=lambda: DoneStopJob()
        e.execute=e._execute
        return e
    monkeypatch.setattr(runtime,'Engine',make_engine)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    res=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    assert res['state']=='stopped' and res['results'][0]['state']=='stopped' and quarantined==[]


def test_job_done_query_exception_fails_closed_into_quarantine(monkeypatch):
    RealEngine=runtime.Engine
    class BrokenJob:
        @property
        def done(self): raise OSError('native status failed')
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=BrokenJob(); e._stop_job=None; e._native_job_undrained=False; e.sink=None; e.sink_id=None
    e.session=BridgeSession(b,stop_event=threading.Event())
    e.tasker=HungTasker()
    e.tasker.post_task=lambda *a,**kw: e._active_job
    e.execute=e._execute
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    res=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    assert res['state']=='failed' and quarantined==[e]


def test_undrained_free_reward_retains_receipt_sink_instead_of_removing(monkeypatch,tmp_path):
    import sys, types
    from ninja_daily.free_reward_receipts import execute_with_receipts
    from ninja_daily.journal import Journal
    RealEngine=runtime.Engine
    class FakeContextEventSink: pass
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=FakeContextEventSink))
    removed=[]
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=HungJob(); e._stop_job=None; e._native_job_undrained=True; e._retained_sinks=[]
    e.session=BridgeSession(b,stop_event=threading.Event())
    journal=Journal(tmp_path); journal.start_run({'tasks':['mail']})
    e.journal=journal
    e.tasker=types.SimpleNamespace(add_context_sink=lambda s: 55, remove_context_sink=lambda sid: removed.append(sid))
    with pytest.raises(RuntimeError,match='undrained'):
        execute_with_receipts(e,{'id':'mail'},lambda item: (_ for _ in ()).throw(RuntimeError('undrained')))
    assert removed==[] and len(e._retained_sinks)==1 and e._retained_sinks[0][0]==55


def test_release_sink_preserves_id_when_removal_fails():
    RealEngine=runtime.Engine
    e=RealEngine.__new__(RealEngine)
    e.sink_id=99
    e.tasker=type('T',(),{'remove_context_sink':lambda self,sid: (_ for _ in ()).throw(OSError('busy'))})()
    e.release_sink()
    assert e.sink_id==99


def test_inflight_controller_callback_keeps_needs_quarantine_true():
    RealEngine=runtime.Engine
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._native_job_undrained=False
    e.session=BridgeSession(b,stop_event=threading.Event())
    assert e.needs_quarantine() is False
    with e.session.track_callback():
        assert e.needs_quarantine() is True
    assert e.needs_quarantine() is False


def test_corrupted_lease_pending_in_invitation_settings_preserves_original_error(monkeypatch):
    import sys, types
    RealEngine=runtime.Engine
    class FakeCustomAction:
        def __init__(self): pass
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=FakeCustomAction))
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._native_job_undrained=False
    e.session=BridgeSession(b,stop_event=threading.Event())
    e.journal=None
    registered={}
    e.resource=types.SimpleNamespace(register_custom_action=lambda name,cb: (registered.__setitem__(name,cb),True)[1])
    def post_task(entry,overrides):
        cb=registered[entry]
        ctx=types.SimpleNamespace(run_recognition=lambda *a,**kw: types.SimpleNamespace(hit=False,box=None))
        cb.run(ctx,None)
        return types.SimpleNamespace(done=True,succeeded=True)
    e.tasker=types.SimpleNamespace(post_task=post_task,post_stop=lambda:None)
    class BrokenLease:
        def begin(self,ui): raise RuntimeError('primary failure')
        def pending(self): raise ValueError('corrupted lease json')
    res=e.invitation_settings(BrokenLease(),'begin')
    assert res['state']=='failed' and 'primary failure' in res['reason'] and res['restore_pending'] is True


def test_duplicate_stop_calls_post_native_stop_once_preventing_queue_invalidation(monkeypatch):
    RealEngine=runtime.Engine
    class QueuedStopJob:
        def __init__(self): self.done=False; self.invalidated=False
    class Maa512Tasker:
        def __init__(self):
            self.stop_jobs=[]
            self.task_job=type('TaskJob',(),{
                'done':False,
                'succeeded':False,
                'status':type('S',(),{'done':False,'pending':False,'running':False})(),
                'get':lambda self: None,
            })()
        def post_task(self,*args,**kwargs):
            # Simulate user stop arriving concurrently while task is queued, then
            # _execute() also calls self.stop().
            api.stop()
            return self.task_job
        def post_stop(self):
            # Maa 5.12.2 clears prior queued jobs on a second post_stop().
            for prior in self.stop_jobs:
                prior.done=False
                prior.invalidated=True
            job=QueuedStopJob()
            self.stop_jobs.append(job)
            # First stop job completes normally unless invalidated by a second post_stop().
            job.done=True
            return job
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None
    def make_engine(data_root,lib,bridge,stop_event,*a,**kw):
        e.session=BridgeSession(bridge,stop_event=stop_event)
        e.tasker=Maa512Tasker()
        e.execute=e._execute
        return e
    monkeypatch.setattr(runtime,'Engine',make_engine)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    res=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    assert res['state']=='stopped' and res['results'][0]['state']=='stopped'
    assert len(e.tasker.stop_jobs)==1 and not e.tasker.stop_jobs[0].invalidated
    assert quarantined==[]


def test_late_stop_after_execute_and_diagnose_return_quarantines_hung_stop_job(monkeypatch):
    RealEngine=runtime.Engine
    monkeypatch.setattr(runtime.time,'sleep',lambda _:None)
    # Part A: api.run() receives a late stop with hung _stop_job right as execute() returns.
    ticks=iter(range(0,10000,10))
    monkeypatch.setattr(runtime.time,'monotonic',lambda:next(ticks))
    e1=RealEngine.__new__(RealEngine); b1=Bridge()
    e1._active_job=None; e1._stop_job=None; e1._stop_lock=threading.RLock()
    e1._stop_posted=False; e1._closed=False; e1._native_job_undrained=False
    e1.sink=None; e1.sink_id=None
    e1.session=BridgeSession(b1,stop_event=api._stop)
    e1.tasker=type('T',(),{'post_stop':lambda self: HungJob()})()
    def execute_then_late_stop(item):
        api.stop()  # arrives after _execute()'s own drain check, right as execute returns
        return dict(id=item['id'],name=item['name'],state='stopped',reason='用户停止',evidence=[])
    e1.execute=execute_then_late_stop
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e1)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    r1=json.loads(api.run(ROOT,'unused',b1,'{"tasks":["rice"]}'))
    assert r1['state']=='failed' and quarantined==[e1]
    r2=json.loads(api.run(ROOT,'unused',b1,'{"tasks":["rice"]}'))
    assert r2['state']=='failed' and '先前引擎未停止' in r2['message']

    # Part B: api.diagnose() receives a late stop with hung _stop_job right as diagnose() returns.
    e2=RealEngine.__new__(RealEngine); b2=Bridge()
    e2._active_job=None; e2._stop_job=None; e2._stop_lock=threading.RLock()
    e2._stop_posted=False; e2._closed=False; e2._native_job_undrained=False
    e2.sink=None; e2.sink_id=None
    e2.session=BridgeSession(b2,stop_event=api._stop)
    e2.tasker=type('T',(),{'post_stop':lambda self: HungJob()})()
    def diagnose_then_late_stop():
        api.stop()
        return dict(version='5.12.2',resource_loaded=True,screenshot=True,home_recognized=True)
    e2.diagnose=diagnose_then_late_stop
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e2)
    quarantined2=[]; monkeypatch.setattr(api,'_quarantined',quarantined2)
    d1=json.loads(api.diagnose(ROOT,'unused',b2))
    assert d1['state']=='failed' and '未及时停止' in d1['message'] and quarantined2==[e2]
    d2=json.loads(api.diagnose(ROOT,'unused',b2))
    assert d2['state']=='failed' and '先前引擎未停止' in d2['message']

    # Part C: after clean try_close(), a late engine.stop() never posts a zombie native stop job.
    monkeypatch.setattr(runtime.time,'monotonic',lambda: 100.0)
    e3=RealEngine.__new__(RealEngine); b3=Bridge()
    e3._active_job=None; e3._stop_job=None; e3._stop_lock=threading.RLock()
    e3._stop_posted=False; e3._closed=False; e3._native_job_undrained=False
    e3.session=BridgeSession(b3,stop_event=threading.Event())
    e3.tasker=HungTasker()
    assert e3.try_close(5) is True
    e3.stop('late')
    assert e3.tasker.cancellations==0 and e3.session._gesture_blocked.is_set()


def test_init_job_done_exception_quarantines_engine_and_blocks_second_diagnose(monkeypatch):
    import sys, types
    bundle_posts=[0]
    class BrokenInitJob:
        @property
        def done(self): raise OSError('native status read failed')
    class FakeResource:
        def post_bundle(self,path):
            bundle_posts[0]+=1
            return BrokenInitJob()
    class FakeTasker: pass
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.resource',types.SimpleNamespace(Resource=FakeResource))
    monkeypatch.setitem(sys.modules,'maa.tasker',types.SimpleNamespace(Tasker=FakeTasker))
    monkeypatch.setattr(runtime,'load_native',lambda *a,**kw: '5.12.2')
    monkeypatch.setattr(runtime,'register_callbacks',lambda *a,**kw: [])
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    first=json.loads(api.diagnose(ROOT,'unused',Bridge()))
    assert first['state']=='failed' and 'native status read failed' in first['message']
    assert len(quarantined)==1 and bundle_posts[0]==1
    second=json.loads(api.diagnose(ROOT,'unused',Bridge()))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    assert bundle_posts[0]==1  # Second diagnose must NOT submit another native bundle job!


def test_mark_drained_never_overwrites_undrained_flag_from_failed_stop():
    RealEngine=runtime.Engine
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._closed=False
    e._native_job_undrained=False
    e.session=BridgeSession(b,stop_event=threading.Event())
    e.tasker=type('T',(),{'post_stop':lambda self: (_ for _ in ()).throw(OSError('native stop failed'))})()
    with pytest.raises(OSError,match='native stop failed'):
        e.stop('stop')
    assert e._native_job_undrained is True
    e._mark_drained()
    assert e._native_job_undrained is True
    assert e.needs_quarantine() is True
    assert e.try_close(0) is False


def test_quarantined_invitation_engine_blocks_subsequent_task_in_same_run(monkeypatch,tmp_path):
    RealEngine=runtime.Engine
    monkeypatch.setattr(runtime.time,'sleep',lambda _:None)
    ticks=iter(range(0,10000,10))
    monkeypatch.setattr(runtime.time,'monotonic',lambda:next(ticks))
    constructed=[]; task_posts=[]
    def make_engine(data_root,lib,bridge,stop_event,*a,**kw):
        e=RealEngine.__new__(RealEngine)
        e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
        e._stop_posted=False; e._stop_in_progress=False; e._closed=False
        e._native_job_undrained=False; e.sink=None; e.sink_id=None
        e.session=BridgeSession(bridge,stop_event=stop_event)
        e.tasker=type('T',(),{
            'post_stop':lambda self: HungJob(),
            'post_task':lambda self,entry,overrides: (task_posts.append(entry),HungJob())[1],
        })()
        def inv(lease,cmd):
            api.stop()  # late stop arrives right as invitation_settings returns
            return dict(state='blocked',restore_pending=True)
        e.invitation_settings=inv
        e.execute=e._execute
        constructed.append(e)
        return e
    monkeypatch.setattr(runtime,'Engine',make_engine)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    req=json.dumps({'tasks':['rice'],'block_invitations':True})
    report=json.loads(api.run(ROOT,'unused',Bridge(),req,str(tmp_path)))
    assert report['state']=='failed' and '先前引擎未停止' in report['message']
    assert len(quarantined)==1 and len(constructed)==1 and task_posts==[]
    assert report['results'][0]['id']=='rice' and report['results'][0]['unstarted'] is True


def test_init_job_frozen_slotted_exception_still_quarantines_engine(monkeypatch):
    import dataclasses, sys, types
    @dataclasses.dataclass(frozen=True,slots=True)
    class FrozenSlotError(Exception):
        msg:str
    bundle_posts=[0]
    class BrokenInitJob:
        @property
        def done(self): raise FrozenSlotError('slotted native read failure')
    class FakeResource:
        def post_bundle(self,path):
            bundle_posts[0]+=1
            return BrokenInitJob()
    class FakeTasker: pass
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.resource',types.SimpleNamespace(Resource=FakeResource))
    monkeypatch.setitem(sys.modules,'maa.tasker',types.SimpleNamespace(Tasker=FakeTasker))
    monkeypatch.setattr(runtime,'load_native',lambda *a,**kw: '5.12.2')
    monkeypatch.setattr(runtime,'register_callbacks',lambda *a,**kw: [])
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    first=json.loads(api.diagnose(ROOT,'unused',Bridge()))
    assert first['state']=='failed' and len(quarantined)==1 and bundle_posts[0]==1
    second=json.loads(api.diagnose(ROOT,'unused',Bridge()))
    assert second['state']=='failed' and '先前引擎未停止' in second['message'] and bundle_posts[0]==1


def test_try_close_stays_bounded_even_when_native_post_stop_blocks():
    import time as real_time
    RealEngine=runtime.Engine
    entered=threading.Event()
    release=threading.Event()
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._closed=False
    e._native_job_undrained=False
    e.session=BridgeSession(b,stop_event=threading.Event())
    def blocking_post_stop():
        entered.set()
        release.wait(5)
        return HungJob()
    e.tasker=type('T',(),{'post_stop':staticmethod(blocking_post_stop)})()
    t=threading.Thread(target=e.stop,args=('blocked stop',),daemon=True)
    t.start()
    assert entered.wait(2)
    started=real_time.monotonic()
    closed=e.try_close(0.15)
    elapsed=real_time.monotonic()-started
    release.set()
    t.join(2)
    assert closed is False
    assert elapsed<1.0  # Never blocked waiting for post_stop() on _stop_lock.


def test_retained_receipt_sink_is_removed_when_stop_job_drains_before_close(monkeypatch,tmp_path):
    import sys, types
    from ninja_daily.free_reward_receipts import execute_with_receipts
    from ninja_daily.journal import Journal
    RealEngine=runtime.Engine
    class FakeContextEventSink: pass
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=FakeContextEventSink))
    removed=[]
    stop_job=types.SimpleNamespace(done=False)
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._closed=False
    e._native_job_undrained=False; e._retained_sinks=[]; e.sink=object(); e.sink_id=10
    e.session=BridgeSession(b,stop_event=threading.Event())
    e.session.capture=lambda diagnostic=False: None
    journal=Journal(tmp_path); journal.start_run({'tasks':['mail']})
    e.journal=journal
    e.tasker=types.SimpleNamespace(add_context_sink=lambda s: 55, remove_context_sink=lambda sid: removed.append(sid))
    def exec_with_pending_stop(item):
        e._stop_posted=True
        e._stop_job=stop_job
        return dict(id='mail',name='领取邮件',state='stopped',reason='stop',evidence=[])
    execute_with_receipts(e,{'id':'mail'},exec_with_pending_stop)
    # While stop_job is still pending, receipt sink was retained (not removed mid-flight).
    assert removed==[] and len(e._retained_sinks)==1 and e._retained_sinks[0][0]==55
    # Once stop_job drains before final close, release_sink removes BOTH primary and retained sinks!
    stop_job.done=True
    assert e.try_close(5) is True
    e.release_sink()
    assert removed==[10,55] and e.sink_id is None and e._retained_sinks==[]


def test_run_thread_blocking_post_stop_quarantines_and_releases_operation_lock(monkeypatch):
    import time as real_time
    RealEngine=runtime.Engine
    entered=threading.Event()
    release=threading.Event()
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._closed=False; e._native_job_undrained=False; e.sink=None; e.sink_id=None
    e.session=BridgeSession(b,stop_event=api._stop)
    e.session.failure='截图返回空数据'
    class Job:
        done=False
        def get(self): return None
    def blocking_post_stop():
        entered.set()
        release.wait(10)
        return HungJob()
    e.tasker=type('T',(),{
        'post_task':lambda self,*a,**kw: Job(),
        'post_stop':staticmethod(blocking_post_stop),
    })()
    e.execute=e._execute
    # Trigger failure after post_task so _execute enters _stop_and_drain().
    def post_task_then_fail(*a,**kw):
        e.session.failure='任务中截图失败'
        return Job()
    e.session.failure=''
    e.tasker.post_task=post_task_then_fail
    # Use small bounded drain window (0.15s) to prove run thread does NOT hang on post_stop().
    orig_stop_and_drain=RealEngine._stop_and_drain
    monkeypatch.setattr(RealEngine,'_stop_and_drain',lambda self,job,reason='引擎已停止',seconds=5: orig_stop_and_drain(self,job,reason,0.15))
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    started=real_time.monotonic()
    first=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    elapsed=real_time.monotonic()-started
    assert entered.wait(2)
    assert elapsed<1.5
    assert first['state']=='failed' and quarantined==[e]
    # _operation lock MUST be released so the next run sees quarantine, NOT 'busy'!
    second=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    release.set()


def test_wait_drain_skips_job_done_while_stop_in_progress_and_never_overshoots_budget(monkeypatch):
    RealEngine=runtime.Engine
    # Part A: while _stop_in_progress=True, _wait_drain must NEVER query job.done.
    touched=[]
    class ForbiddenJob:
        @property
        def done(self):
            touched.append(True)
            raise AssertionError('must not read job.done while stop is in progress')
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=ForbiddenJob(); e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=True; e._stop_in_progress=True; e._closed=False; e._native_job_undrained=False
    e.session=BridgeSession(b,stop_event=threading.Event())
    now=[0.0]
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'sleep',lambda dt: now.__setitem__(0,now[0]+dt))
    assert e.try_close(5.0) is False
    assert touched==[] and now[0]==pytest.approx(5.0,abs=1e-6)

    # Part B: with 3ms per query and non-blocked job, min(.05, remaining) avoids 50ms overshoot.
    now2=[0.0]
    class SlowQueryJob:
        @property
        def done(self):
            now2[0]+=0.003
            return False
    e2=RealEngine.__new__(RealEngine)
    e2._active_job=SlowQueryJob(); e2._stop_job=None; e2._stop_lock=threading.RLock()
    e2._stop_posted=False; e2._stop_in_progress=False; e2._closed=False; e2._native_job_undrained=False
    e2.session=BridgeSession(b,stop_event=threading.Event())
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now2[0])
    monkeypatch.setattr(runtime.time,'sleep',lambda dt: now2.__setitem__(0,now2[0]+dt))
    assert e2.try_close(5.0) is False
    assert now2[0]<=5.010  # Never overshoots by a fixed 50ms sleep (e.g. 5.038s).


@pytest.mark.parametrize('with_invite',[False,True])
def test_stop_during_engine_construction_never_posts_native_task(monkeypatch,tmp_path,with_invite):
    RealEngine=runtime.Engine
    posted=[]
    def make_engine(data_root,lib,bridge,stop_event,*a,**kw):
        api.stop()  # user clicks stop while Engine(...) is still constructing!
        e=RealEngine.__new__(RealEngine)
        e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
        e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
        e._closed=False; e._native_job_undrained=False; e.sink=None; e.sink_id=None
        e.session=BridgeSession(bridge,stop_event=stop_event)
        e.tasker=type('T',(),{
            'post_task':lambda self,entry,ov: (posted.append(entry),HungJob())[1],
            'post_stop':lambda self: None,
        })()
        return e
    monkeypatch.setattr(runtime,'Engine',make_engine)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    req=json.dumps({'tasks':['rice'],'block_invitations':with_invite})
    report=json.loads(api.run(ROOT,'unused',Bridge(),req,str(tmp_path)))
    assert report['state']=='stopped'
    assert posted==[] and quarantined==[]
    assert report['results'][0]['id']=='rice' and report['results'][0]['unstarted'] is True


def test_receipt_sink_unregister_serializes_with_concurrent_stop_and_retains_on_busy_or_hang(monkeypatch,tmp_path):
    import sys, time, types
    from ninja_daily.free_reward_receipts import execute_with_receipts
    from ninja_daily.journal import Journal
    RealEngine=runtime.Engine
    class FakeContextEventSink: pass
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=FakeContextEventSink))

    # 1) Concurrent stop() arriving DURING remove_context_sink() defers post_stop() until remove finishes!
    events=[]
    entered_rm=threading.Event()
    release_rm=threading.Event()
    stop_done=threading.Event()
    stop_job=types.SimpleNamespace(done=False)
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e._retained_sinks=[]; e.sink=None; e.sink_id=None
    e.session=BridgeSession(b,stop_event=threading.Event())
    e.session.capture=lambda diagnostic=False: None
    journal=Journal(tmp_path/'c1'); journal.start_run({'tasks':['mail']})
    e.journal=journal
    def slow_remove(sid):
        events.append(('remove_enter',sid))
        entered_rm.set()
        release_rm.wait(5)
        events.append(('remove_exit',sid))
    def post_stop():
        events.append(('post_stop',))
        stop_done.set()
        return stop_job
    e.tasker=types.SimpleNamespace(add_context_sink=lambda s: 66,remove_context_sink=slow_remove,post_stop=post_stop)
    def trigger_stop():
        assert entered_rm.wait(2)
        e.stop('concurrent')
        # Even after stop() returns, post_stop() must NOT have overlapped with slow_remove!
        assert ('post_stop',) not in events
        release_rm.set()
    t=threading.Thread(target=trigger_stop,daemon=True); t.start()
    try:
        execute_with_receipts(e,{'id':'mail'},lambda item: dict(id='mail',name='领取邮件',state='completed',reason='ok',evidence=[]))
        assert stop_done.wait(2)
    finally:
        release_rm.set()
        t.join(2)
    assert events==[('remove_enter',66),('remove_exit',66),('post_stop',)]
    assert e._retained_sinks==[]
    assert e.try_close(0) is False
    stop_job.done=True
    assert e.try_close(5) is True

    # 2) Drained stop_job (done=True, matching fail=True native path) removes sink immediately!
    removed2=[]
    e2=RealEngine.__new__(RealEngine); b2=Bridge()
    e2._active_job=None; e2._stop_job=None; e2._stop_lock=threading.RLock()
    e2._stop_posted=False; e2._stop_in_progress=False; e2._stop_finished=threading.Event()
    e2._stop_deadline=None; e2._native_ops=0; e2._posting_ops=0
    e2._native_ops_zero=threading.Event(); e2._native_ops_zero.set()
    e2._stop_deferred=False; e2._closed=False; e2._native_job_undrained=False
    e2._retained_sinks=[]; e2.sink=None; e2.sink_id=None
    e2.session=BridgeSession(b2,stop_event=threading.Event())
    e2.session.capture=lambda diagnostic=False: None
    journal2=Journal(tmp_path/'c2'); journal2.start_run({'tasks':['mail']})
    e2.journal=journal2
    e2.tasker=types.SimpleNamespace(add_context_sink=lambda s: 77,remove_context_sink=lambda sid: removed2.append(sid))
    def exec_failed_drained(item):
        e2._stop_posted=True
        e2._stop_job=types.SimpleNamespace(done=True)
        return dict(id='mail',name='领取邮件',state='failed',reason='click failed',evidence=[])
    execute_with_receipts(e2,{'id':'mail'},exec_failed_drained)
    assert removed2==[77] and e2._retained_sinks==[]

    # 3) Hung remove_context_sink quarantines engine, retains sink (no UAF), and raises!
    hang_release=threading.Event()
    e3=RealEngine.__new__(RealEngine); b3=Bridge()
    e3._active_job=None; e3._stop_job=None; e3._stop_lock=threading.RLock()
    e3._stop_posted=False; e3._stop_in_progress=False; e3._stop_finished=threading.Event()
    e3._stop_deadline=None; e3._native_ops=0; e3._posting_ops=0
    e3._native_ops_zero=threading.Event(); e3._native_ops_zero.set()
    e3._stop_deferred=False; e3._closed=False; e3._native_job_undrained=False
    e3._retained_sinks=[]; e3.sink=None; e3.sink_id=None
    e3.deadline=time.monotonic()+0.12
    e3.session=BridgeSession(b3,stop_event=threading.Event())
    e3.session.capture=lambda diagnostic=False: None
    journal3=Journal(tmp_path/'c3'); journal3.start_run({'tasks':['mail']})
    e3.journal=journal3
    e3.tasker=types.SimpleNamespace(
        add_context_sink=lambda s: 88,
        remove_context_sink=lambda sid: hang_release.wait(5),
    )
    try:
        with pytest.raises(RuntimeError,match='引擎未及时停止'):
            execute_with_receipts(e3,{'id':'mail'},lambda item: dict(id='mail',name='领取邮件',state='completed',reason='ok',evidence=[]))
        assert e3._native_job_undrained is True
        assert len(e3._retained_sinks)==1 and e3._retained_sinks[0][0]==88
    finally:
        hang_release.set()


def test_stop_during_final_invitation_restore_reports_stopped_not_finished(monkeypatch,tmp_path):
    from ninja_daily.journal import Journal
    RealEngine=runtime.Engine
    class UI:
        def __init__(self): self.state=False
        def read(self): return self.state
        def set(self,v): self.state=v
        def close(self): pass
    ui=UI()
    def make_engine(data_root,lib,bridge,stop_event,*a,**kw):
        e=RealEngine.__new__(RealEngine)
        e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
        e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
        e._closed=False; e._native_job_undrained=False; e.sink=None; e.sink_id=None
        e.session=BridgeSession(bridge,stop_event=stop_event)
        e.tasker=type('T',(),{'post_stop':lambda self: None})()
        def inv(lease,cmd):
            res=getattr(lease,cmd)(ui)
            if cmd=='restore':
                api.stop()  # stop arrives right during final restore teardown!
            return res
        e.invitation_settings=inv
        e.execute=lambda item: dict(id=item['id'],name=item['name'],state='completed',reason='ok',evidence=[])
        return e
    monkeypatch.setattr(runtime,'Engine',make_engine)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    req=json.dumps({'tasks':['mail'],'block_invitations':True})
    report=json.loads(api.run(ROOT,'unused',Bridge(),req,str(tmp_path)))
    assert report['state']=='stopped'
    assert Journal(tmp_path,recover=False).data['recent_runs'][-1]['state']=='stopped'


def test_stop_between_polls_never_blocks_on_native_mutex_held_by_post_stop(monkeypatch):
    import time as real_time
    RealEngine=runtime.Engine
    native_lock=threading.Lock()
    stop_entered=threading.Event()
    release=threading.Event()
    class MutexJob:
        @property
        def done(self):
            with native_lock:
                return False
        def get(self): return None
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._posting_task=False; e._stop_deferred=False; e._closed=False
    e._native_job_undrained=False; e.sink=None; e.sink_id=None
    e.session=BridgeSession(b,stop_event=api._stop)
    def blocking_post_stop():
        with native_lock:
            stop_entered.set()
            release.wait(10)
            return HungJob()
    e.tasker=type('T',(),{
        'post_task':lambda self,*a,**kw: MutexJob(),
        'post_stop':staticmethod(blocking_post_stop),
    })()
    e.execute=e._execute
    orig_sleep=real_time.sleep
    stopped_once=[False]
    def sleep_and_stop(dt):
        if not stopped_once[0]:
            stopped_once[0]=True
            api.stop()
            assert stop_entered.wait(2)
        else:
            orig_sleep(dt)
    orig_stop_and_drain=RealEngine._stop_and_drain
    monkeypatch.setattr(runtime.time,'sleep',sleep_and_stop)
    monkeypatch.setattr(RealEngine,'_stop_and_drain',lambda self,job,reason='引擎已停止',seconds=5: orig_stop_and_drain(self,job,reason,0.15))
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    started=real_time.monotonic()
    first=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    elapsed=real_time.monotonic()-started
    assert elapsed<1.5 and first['state']=='failed' and quarantined==[e]
    second=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    release.set()


def test_diagnose_interrupts_immediately_on_stop_without_waiting_20s(monkeypatch):
    import sys, types, time as real_time
    import numpy as np
    RealEngine=runtime.Engine
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.pipeline',types.SimpleNamespace(JTemplateMatch=lambda **kw: kw))
    release=threading.Event()
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e.version='5.12.2'
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._posting_task=False; e._stop_deferred=False; e._closed=False
    e._native_job_undrained=False; e.sink=None; e.sink_id=None
    e.session=BridgeSession(b,stop_event=api._stop)
    e.session.viewport=Viewport.resolve(1280,720)
    e.session.capture=lambda diagnostic=False: np.ones((720,1280,3),dtype='uint8')
    e.resource=types.SimpleNamespace(get_node_data=lambda name: {'recognition':{'param':{}}})
    e.tasker=types.SimpleNamespace(
        post_recognition=lambda *a,**kw: HungJob(),
        post_stop=lambda: (release.wait(10),HungJob())[1],
    )
    orig_sleep=real_time.sleep
    triggered=[False]
    def sleep_then_stop(dt):
        if not triggered[0]:
            triggered[0]=True
            api.stop()
        else:
            orig_sleep(dt)
    orig_stop_and_drain=RealEngine._stop_and_drain
    monkeypatch.setattr(runtime.time,'sleep',sleep_then_stop)
    monkeypatch.setattr(RealEngine,'_stop_and_drain',lambda self,job,reason='引擎已停止',seconds=5: orig_stop_and_drain(self,job,reason,0.15))
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    started=real_time.monotonic()
    res=json.loads(api.diagnose(ROOT,'unused',b))
    elapsed=real_time.monotonic()-started
    assert elapsed<1.5 and res['state']=='failed' and quarantined==[e]
    second=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    release.set()


def test_is_drained_seqlock_rejects_concurrent_stop_during_job_done_read():
    RealEngine=runtime.Engine
    release=threading.Event()
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._posting_task=False; e._stop_deferred=False; e._closed=False
    e._native_job_undrained=False
    e.session=BridgeSession(b,stop_event=threading.Event())
    e.tasker=type('T',(),{'post_stop':lambda self: (release.wait(5),HungJob())[1]})()
    class RacingJob:
        @property
        def done(self):
            e.stop_async('race',grace=0)
            return True
    job=RacingJob()
    e._active_job=job
    assert e._wait_drain(job,0) is False
    assert e.needs_quarantine() is True
    release.set()


@pytest.mark.parametrize('boundary',['bridge_stop','deadline','day_boundary','deferred_stop'])
def test_post_task_boundaries_and_never_ordered_after_post_stop(monkeypatch,boundary):
    import sys, types
    RealEngine=runtime.Engine
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=object))
    events=[]
    now=[10.0]
    day=['2026-10-01']
    bridge_stopped=[False]
    class B(Bridge):
        def isStopped(self): return bridge_stopped[0]
    e=RealEngine.__new__(RealEngine); b=B()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._posting_task=False; e._stop_deferred=False; e._closed=False
    e._native_job_undrained=False; e.deadline=100.0; e.journal=None
    e.session=BridgeSession(b,stop_event=threading.Event(),deadline=100.0,day='2026-10-01',day_provider=lambda:day[0])
    class DoneJob:
        done=True; succeeded=True
        def get(self): return None
    def post_task(entry,overrides):
        if boundary=='deferred_stop':
            # Concurrent stop arriving while inside post_task must be deferred until AFTER post_task returns!
            e.stop_async('mid-post',grace=0)
        events.append(('task',entry))
        return DoneJob()
    def post_stop():
        events.append(('stop',))
        return DoneJob()
    e.tasker=types.SimpleNamespace(post_task=post_task,post_stop=post_stop)
    monkeypatch.setattr(runtime.time,'monotonic',lambda:now[0])
    if boundary=='bridge_stop': bridge_stopped[0]=True
    elif boundary=='deadline': now[0]=100.0
    elif boundary=='day_boundary': day[0]='2026-10-02'
    res=e._execute(dict(id='mail',name='领取邮件',entry='entry',overrides={}))
    if boundary=='deferred_stop':
        assert e._stop_finished.wait(2)
        assert events==[('task','entry'),('stop',)]
    else:
        assert events==[] and res['state']=='stopped'


@pytest.mark.parametrize('scenario',['bridge_stop','deadline','day_boundary','user_stop_and_quarantine'])
def test_final_invitation_restore_failure_maps_stop_limit_and_quarantine_accurately(monkeypatch,tmp_path,scenario):
    from ninja_daily.journal import Journal
    RealEngine=runtime.Engine
    now=[10.0]
    monkeypatch.setattr(runtime.time,'sleep',lambda dt: now.__setitem__(0,now[0]+dt))
    monkeypatch.setattr(api.time,'monotonic',lambda:now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda:now[0])
    bridge_stopped=[False]
    class B(Bridge):
        def isStopped(self): return bridge_stopped[0]
    day=[Journal(tmp_path,recover=False).current_day()]
    monkeypatch.setattr(Journal,'current_day',lambda self: day[0])
    class UI:
        def __init__(self): self.state=False
        def read(self): return self.state
        def set(self,v): self.state=v
        def close(self): pass
    ui=UI()
    restore_called=[]
    def make_engine(data_root,lib,bridge,stop_event,*a,**kw):
        e=RealEngine.__new__(RealEngine)
        e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
        e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
        e._posting_task=False; e._stop_deferred=False; e._closed=False
        e._native_job_undrained=False; e.sink=None; e.sink_id=None
        e.session=BridgeSession(bridge,stop_event=stop_event)
        e.tasker=type('T',(),{'post_stop':lambda self: HungJob() if scenario=='user_stop_and_quarantine' else None})()
        def inv(lease,cmd):
            if cmd=='begin': return lease.begin(ui)
            restore_called.append(True)
            if scenario=='bridge_stop':
                bridge_stopped[0]=True
                return dict(state='failed',reason='用户停止',restore_pending=True)
            if scenario=='deadline':
                now[0]=2000.0
                return dict(state='failed',reason='运行时间预算已到',restore_pending=True)
            if scenario=='day_boundary':
                day[0]='2099-01-01'
                return dict(state='failed',reason='跨越每日边界',restore_pending=True)
            if scenario=='user_stop_and_quarantine':
                api.stop()
                return dict(state='failed',reason='用户停止',restore_pending=True)
        e.invitation_settings=inv
        e.execute=lambda item: dict(id=item['id'],name=item['name'],state='completed',reason='ok',evidence=[])
        return e
    monkeypatch.setattr(runtime,'Engine',make_engine)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    req=json.dumps({'tasks':['mail'],'block_invitations':True})
    report=json.loads(api.run(ROOT,'unused',B(),req,str(tmp_path)))
    expected='failed' if scenario=='user_stop_and_quarantine' else 'stopped'
    assert restore_called==[True]
    assert report['results'][0]['id']=='mail' and report['results'][0]['state']=='completed'
    assert report['state']==expected
    assert Journal(tmp_path,recover=False).data['recent_runs'][-1]['state']==expected
    if scenario=='user_stop_and_quarantine':
        assert len(quarantined)==1
    else:
        assert quarantined==[]


def test_native_op_gate_defers_blocking_post_stop_during_drain_and_job_reads():
    import time as real_time
    RealEngine=runtime.Engine
    native_lock=threading.Lock()
    release=threading.Event()
    post_stop_started=threading.Event()
    events=[]
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._native_ops=0; e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.session=BridgeSession(b,stop_event=threading.Event())
    def blocking_post_stop():
        with native_lock:
            events.append('post_stop_enter')
            post_stop_started.set()
            release.wait(10)
            return HungJob()
    e.tasker=type('T',(),{'post_stop':staticmethod(blocking_post_stop)})()
    class ContendedJob:
        @property
        def done(self):
            # Trigger stop_async right as job.done starts reading native state!
            e.stop_async('contended',grace=0)
            # If post_stop had started immediately and grabbed native_lock, this would deadlock!
            acquired=native_lock.acquire(timeout=1.0)
            assert acquired, 'post_stop contended with in-flight job.done!'
            try:
                events.append('job_done_read')
                return True
            finally:
                native_lock.release()
        @property
        def succeeded(self):
            acquired=native_lock.acquire(timeout=0.05)
            if not acquired: raise AssertionError('contended succeeded')
            native_lock.release()
            return True
    job=ContendedJob()
    e._active_job=job
    # 1) Direct needs_quarantine() completes immediately without deadlocking on native_lock,
    #    defers post_stop until after job.done returns, then reports True (quarantine needed).
    started=real_time.monotonic()
    assert e.needs_quarantine() is True
    assert real_time.monotonic()-started<1.0
    assert post_stop_started.wait(2)
    assert events==['job_done_read','post_stop_enter']
    # 2) While post_stop holds native_lock, subsequent _wait_drain / needs_quarantine / _read_job_succeeded
    #    NEVER touch native_lock and stay strictly bounded.
    started2=real_time.monotonic()
    assert e._wait_drain(job,0.1) is False
    assert e.needs_quarantine() is True
    assert e._read_job_succeeded(job) is False
    assert real_time.monotonic()-started2<1.0
    release.set()


def test_init_job_resource_load_interrupts_promptly_on_api_stop_and_quarantines(monkeypatch):
    import sys, types, time as real_time
    bundle_posted=threading.Event()
    class FakeResource:
        def post_bundle(self,path):
            bundle_posted.set()
            return HungJob()
    class FakeTasker: pass
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.resource',types.SimpleNamespace(Resource=FakeResource))
    monkeypatch.setitem(sys.modules,'maa.tasker',types.SimpleNamespace(Tasker=FakeTasker))
    monkeypatch.setattr(runtime,'load_native',lambda *a,**kw: '5.12.2')
    monkeypatch.setattr(runtime,'register_callbacks',lambda *a,**kw: [])
    orig_sleep=real_time.sleep
    triggered=[False]
    def sleep_then_stop(dt):
        if bundle_posted.is_set() and not triggered[0]:
            triggered[0]=True
            api.stop()
        else:
            orig_sleep(dt)
    monkeypatch.setattr(runtime.time,'sleep',sleep_then_stop)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    started=real_time.monotonic()
    first=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["rice"]}'))
    elapsed=real_time.monotonic()-started
    assert elapsed<1.5  # Must NOT wait 90s for resource load!
    assert first['state']=='failed' and len(quarantined)==1
    # _operation lock is released and next run sees quarantine (not 'busy').
    second=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["rice"]}'))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']


def test_exception_path_snapshots_stop_state_once_for_consistent_state_and_reason(monkeypatch,tmp_path):
    from ninja_daily.journal import Journal
    RealEngine=runtime.Engine
    in_except=[False]
    except_reads=[0]
    class RacingStopBridge(Bridge):
        def isStopped(self):
            if in_except[0]:
                except_reads[0]+=1
                # First read in except sees False; any illegal second read would see True!
                return except_reads[0]>=2
            return False
    class UI:
        def __init__(self): self.state=False
        def read(self): return self.state
        def set(self,v): self.state=v
        def close(self): pass
    ui=UI()
    def make_engine(data_root,lib,bridge,stop_event,*a,**kw):
        e=RealEngine.__new__(RealEngine)
        e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
        e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
        e._native_ops=0; e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
        e.sink=None; e.sink_id=None
        e.session=BridgeSession(bridge,stop_event=stop_event)
        e.tasker=type('T',(),{'post_stop':lambda self: None})()
        def inv(lease,cmd):
            if cmd=='begin': return lease.begin(ui)
            in_except[0]=True
            raise RuntimeError('restore ui exploded')
        e.invitation_settings=inv
        e.execute=lambda item: dict(id=item['id'],name=item['name'],state='completed',reason='ok',evidence=[])
        return e
    monkeypatch.setattr(runtime,'Engine',make_engine)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    req=json.dumps({'tasks':['mail'],'block_invitations':True})
    report=json.loads(api.run(ROOT,'unused',RacingStopBridge(),req,str(tmp_path)))
    # except must snapshot stop state exactly once: state='failed' AND real error preserved!
    assert except_reads[0]==1
    assert report['state']=='failed' and 'restore ui exploded' in report['message']
    assert Journal(tmp_path,recover=False).data['recent_runs'][-1]['state']=='failed'


def test_lazy_detail_nodes_and_pre_post_native_calls_respect_native_op_gate(monkeypatch,tmp_path):
    import sys, types
    import numpy as np
    from ninja_daily.free_reward_receipts import execute_with_receipts
    from ninja_daily.journal import Journal
    RealEngine=runtime.Engine
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=object))
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=object))
    monkeypatch.setitem(sys.modules,'maa.pipeline',types.SimpleNamespace(JTemplateMatch=lambda **kw: kw))

    # 1) Lazy detail.nodes inside _execute() and diagnose() runs with _native_ops >= 1.
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e.version='5.12.2'
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._native_ops=0; e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.session=BridgeSession(b,stop_event=threading.Event())
    e.session.viewport=Viewport.resolve(1280,720)
    e.session.capture=lambda diagnostic=False: np.ones((720,1280,3),dtype='uint8')
    seen_ops=[]
    class LazyDetail:
        @property
        def nodes(self):
            seen_ops.append(e._native_ops)
            return [types.SimpleNamespace(name='n',completed=True,action=None,recognition=types.SimpleNamespace(hit=True))]
    class DoneJob:
        done=True; succeeded=True
        def get(self): return LazyDetail()
    e.resource=types.SimpleNamespace(get_node_data=lambda name: (seen_ops.append(e._native_ops),{'recognition':{'param':{}}})[1])
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: DoneJob(),
        post_recognition=lambda *a,**kw: DoneJob(),
        post_stop=lambda: None,
    )
    e._execute({'id':'rice','name':'饭团','entry':'e','overrides':{}})
    assert seen_ops==[1] and e._native_ops==0
    seen_ops.clear()
    diag=e.diagnose()
    assert diag['home_recognized'] is True and seen_ops==[1,1] and e._native_ops==0

    # 2) When _stop_in_progress=True, add_context_sink / register_custom_action / get_node_data are NEVER entered.
    touched=[]
    e._stop_in_progress=True; e._stop_posted=True
    e.journal=Journal(tmp_path); e.journal.start_run({'tasks':['mail']})
    e.tasker=types.SimpleNamespace(add_context_sink=lambda s: (touched.append('sink'),1)[1])
    execute_with_receipts(e,{'id':'mail'},lambda item: dict(id='mail',name='邮件',state='stopped',reason='stop',evidence=[]))
    e.resource=types.SimpleNamespace(
        register_custom_action=lambda *a: (touched.append('reg'),True)[1],
        get_node_data=lambda *a: (touched.append('node'),{'recognition':{'param':{}}})[1],
    )
    inv_res=e.invitation_settings(types.SimpleNamespace(pending=lambda: True),'begin')
    assert inv_res['state']=='failed'
    with pytest.raises(InterruptedError):
        e.diagnose()
    assert touched==[]


def test_await_init_job_does_not_reread_job_done_after_stop(monkeypatch):
    import sys, types
    reads=[0]
    class SingleReadJob:
        @property
        def done(self):
            reads[0]+=1
            if reads[0]>=2:
                raise AssertionError('must not re-read job.done after stop!')
            api.stop()
            return False
    class FakeResource:
        def post_bundle(self,path): return SingleReadJob()
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.resource',types.SimpleNamespace(Resource=FakeResource))
    monkeypatch.setitem(sys.modules,'maa.tasker',types.SimpleNamespace(Tasker=object))
    monkeypatch.setattr(runtime,'load_native',lambda *a,**kw: '5.12.2')
    monkeypatch.setattr(runtime,'register_callbacks',lambda *a,**kw: [])
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    res=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["rice"]}'))
    assert res['state']=='failed' and len(quarantined)==1 and reads[0]==1


def test_invitation_settings_invalid_cancelled_job_drains_immediately(monkeypatch):
    import sys, types, time as real_time
    RealEngine=runtime.Engine
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=object))
    done_reads=[0]
    class InvalidQueuedJob:
        status=types.SimpleNamespace(done=False,pending=False,running=False)
        @property
        def done(self):
            done_reads[0]+=1
            return False
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._native_ops=0; e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    stop_ev=threading.Event()
    e.session=BridgeSession(b,stop_event=stop_ev)
    e.resource=types.SimpleNamespace(register_custom_action=lambda *a: True)
    def post_task(*a,**kw):
        stop_ev.set()
        return InvalidQueuedJob()
    e.tasker=types.SimpleNamespace(post_task=post_task,post_stop=lambda: types.SimpleNamespace(done=True))
    started=real_time.monotonic()
    res=e.invitation_settings(types.SimpleNamespace(pending=lambda: True),'begin')
    elapsed=real_time.monotonic()-started
    assert res['state']=='failed' and elapsed<1.0 and done_reads[0]<=3 and e.needs_quarantine() is False


def test_failing_bridge_is_stopped_in_except_still_publishes_failed_report_and_releases_lock(monkeypatch):
    class BrokenStopBridge(Bridge):
        def isStopped(self): raise OSError('binder dead')
    monkeypatch.setattr(api,'_quarantined',[])
    raw=api.run(ROOT,'unused',BrokenStopBridge(),'{"tasks":["rice"]}')
    report=json.loads(raw)
    assert report['state']=='failed' and 'binder dead' in report['message']
    assert json.loads(api.status())['state']=='failed'
    assert not api._operation.locked()


def test_closed_engine_has_no_strong_reference_cycle_and_frees_without_gc(monkeypatch):
    import gc, weakref
    RealEngine=runtime.Engine
    refs=[]
    def make_engine(data_root,lib,bridge,stop_event,*a,**kw):
        e=RealEngine.__new__(RealEngine)
        e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
        e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
        e._native_ops=0; e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
        e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
        e.session=BridgeSession(bridge,stop_event=stop_event)
        e._attach_session_guards()
        e.tasker=type('T',(),{'post_task':lambda self,*a,**kw: type('J',(),{'done':True,'succeeded':True,'get':lambda self:None})()})()
        refs.append(weakref.ref(e))
        return e
    monkeypatch.setattr(runtime,'Engine',make_engine)
    monkeypatch.setattr(api,'_quarantined',[])
    gc.disable()
    try:
        for _ in range(3):
            res=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["rice"]}'))
            assert res['state']=='finished'
        # With GC disabled, ALL 3 engines must already be freed purely via refcount=0!
        assert all(r() is None for r in refs)
    finally:
        gc.enable()


def test_try_close_stays_bounded_when_stop_job_done_blocks(monkeypatch):
    import time as real_time
    RealEngine=runtime.Engine
    entered=threading.Event()
    release=threading.Event()
    class BlockingDoneJob:
        @property
        def done(self):
            entered.set()
            release.wait(10)
            return False
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=BlockingDoneJob(); e._stop_lock=threading.RLock()
    e._stop_posted=True; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._native_ops=0; e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]
    e.session=BridgeSession(b,stop_event=threading.Event())
    e.diagnose=lambda: dict(version='5.12.2',resource_loaded=True,screenshot=True,home_recognized=True)
    orig_try_close=RealEngine.try_close
    monkeypatch.setattr(RealEngine,'try_close',lambda self,wait_seconds=5: orig_try_close(self,0.15))
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    started=real_time.monotonic()
    first=json.loads(api.diagnose(ROOT,'unused',b))
    elapsed=real_time.monotonic()-started
    assert entered.wait(2)
    assert elapsed<1.5 and first['state']=='failed' and '未及时停止' in first['message'] and quarantined==[e]
    assert e._native_job_undrained is True
    # _operation must be released so next diagnose sees quarantine, not 'busy'!
    second=json.loads(api.diagnose(ROOT,'unused',b))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    release.set()


def test_init_job_done_raising_maa_failure_text_still_quarantines(monkeypatch):
    import sys, types
    bundle_posts=[0]
    class ForgedFailureJob:
        @property
        def done(self): raise RuntimeError('Maa操作失败')
    class FakeResource:
        def post_bundle(self,path):
            bundle_posts[0]+=1
            return ForgedFailureJob()
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.resource',types.SimpleNamespace(Resource=FakeResource))
    monkeypatch.setitem(sys.modules,'maa.tasker',types.SimpleNamespace(Tasker=object))
    monkeypatch.setattr(runtime,'load_native',lambda *a,**kw: '5.12.2')
    monkeypatch.setattr(runtime,'register_callbacks',lambda *a,**kw: [])
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    first=json.loads(api.diagnose(ROOT,'unused',Bridge()))
    assert first['state']=='failed' and len(quarantined)==1 and bundle_posts[0]==1
    second=json.loads(api.diagnose(ROOT,'unused',Bridge()))
    assert second['state']=='failed' and '先前引擎未停止' in second['message'] and bundle_posts[0]==1


def test_invitation_and_multitask_engines_free_before_next_task_without_gc(monkeypatch,tmp_path):
    import gc, sys, types, weakref
    from ninja_daily.invite_settings import InvitationLease
    RealEngine=runtime.Engine
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=object))
    class UI:
        def __init__(self): self.state=False
        def read(self): return self.state
        def set(self,v): self.state=v
        def close(self): pass
    ui=UI()
    # Patch InvitationUI to return our lightweight UI double without capturing Engine.
    from ninja_daily import invite_settings
    monkeypatch.setattr(invite_settings,'InvitationUI',lambda flow: ui)
    refs=[]
    alive_when_next_constructed=[]
    def make_engine(data_root,lib,bridge,stop_event,*a,**kw):
        # Every previously finalized Engine must ALREADY be freed before the next Engine is constructed!
        alive_when_next_constructed.append([r() is not None for r in refs])
        e=RealEngine.__new__(RealEngine)
        e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
        e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
        e._native_ops=0; e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
        e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
        e.session=BridgeSession(bridge,stop_event=stop_event)
        e._attach_session_guards()
        # Mirror vendored Maa SDK Resource._custom_action_holder retaining registered callbacks!
        holder={}
        e.resource=types.SimpleNamespace(
            _custom_action_holder=holder,
            register_custom_action=lambda name,cb: (holder.__setitem__(name,cb),True)[1],
        )
        def post_task(entry,overrides):
            if entry=='InvitationSettings':
                holder['InvitationSettings'].run(types.SimpleNamespace(run_recognition=lambda *a,**kw: types.SimpleNamespace(hit=False,box=None)),None)
            return types.SimpleNamespace(done=True,succeeded=True,get=lambda:None)
        e.tasker=types.SimpleNamespace(post_task=post_task,post_stop=lambda:None)
        refs.append(weakref.ref(e))
        return e
    monkeypatch.setattr(runtime,'Engine',make_engine)
    monkeypatch.setattr(api,'_quarantined',[])
    req=json.dumps({'tasks':['rice','mail'],'block_invitations':True})
    gc.disable()
    try:
        res=json.loads(api.run(ROOT,'unused',Bridge(),req,str(tmp_path)))
        assert res['state']=='finished' and len(refs)==4
        assert all(not any(flags) for flags in alive_when_next_constructed)
        assert all(r() is None for r in refs)
    finally:
        gc.enable()


@pytest.mark.parametrize('mode',['task_cancel','diagnose_reco_cancel','diagnose_capture_fail'])
def test_blocking_stop_job_done_across_real_paths_quarantines_and_releases_lock(monkeypatch,mode):
    import sys, types, time as real_time
    import numpy as np
    RealEngine=runtime.Engine
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.pipeline',types.SimpleNamespace(JTemplateMatch=lambda **kw: kw))
    release=threading.Event()
    class BlockingStopJob:
        @property
        def done(self):
            release.wait(10)
            return False
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e.version='5.12.2'
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._native_ops=0; e._posting_ops=0; e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=api._stop)
    e.session.viewport=Viewport.resolve(1280,720)
    e.resource=types.SimpleNamespace(get_node_data=lambda name: {'recognition':{'param':{}}})
    if mode=='diagnose_capture_fail':
        def fail_cap(diagnostic=False):
            api.stop()
            e.session.failure='空截图'
            return None
        e.session.capture=fail_cap
        e.tasker=types.SimpleNamespace(post_stop=lambda: BlockingStopJob())
    else:
        e.session.capture=lambda diagnostic=False: np.ones((720,1280,3),dtype='uint8')
        def post_and_stop(*a,**kw):
            threading.Timer(0.02,api.stop).start()
            return HungJob()
        e.tasker=types.SimpleNamespace(
            post_task=post_and_stop,
            post_recognition=post_and_stop,
            post_stop=lambda: BlockingStopJob(),
        )
    orig_drain=RealEngine._wait_drain_with_snapshot
    orig_close=RealEngine.try_close
    monkeypatch.setattr(RealEngine,'_wait_drain_with_snapshot',lambda self,job,seconds=5: orig_drain(self,job,min(seconds,0.15)))
    monkeypatch.setattr(RealEngine,'try_close',lambda self,wait_seconds=5: orig_close(self,min(wait_seconds,0.15)))
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    started=real_time.monotonic()
    if mode=='task_cancel':
        first=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    else:
        first=json.loads(api.diagnose(ROOT,'unused',b))
    elapsed=real_time.monotonic()-started
    assert elapsed<1.5 and first['state']=='failed' and quarantined==[e]
    second=json.loads(api.diagnose(ROOT,'unused',b))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    release.set()


def test_hung_first_job_done_still_delivers_post_stop_and_releases_operation_lock(monkeypatch):
    import time as real_time
    RealEngine=runtime.Engine
    done_entered=threading.Event()
    release_done=threading.Event()
    post_stop_called=threading.Event()
    post_stop_count=[0]
    class HungDoneJob:
        @property
        def done(self):
            done_entered.set()
            release_done.wait(10)
            return False
        def get(self): return None
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._native_ops=0; e._posting_ops=0; e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=api._stop)
    def post_stop():
        post_stop_count[0]+=1
        post_stop_called.set()
        return HungJob()
    e.tasker=type('T',(),{'post_task':lambda self,*a,**kw: HungDoneJob(),'post_stop':staticmethod(post_stop)})()
    orig_drain=RealEngine._wait_drain_with_snapshot
    orig_close=RealEngine.try_close
    monkeypatch.setattr(RealEngine,'_wait_drain_with_snapshot',lambda self,job,seconds=5: orig_drain(self,job,min(seconds,0.15)))
    monkeypatch.setattr(RealEngine,'try_close',lambda self,wait_seconds=5: orig_close(self,min(wait_seconds,0.15)))
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    def trigger_stop():
        assert done_entered.wait(2)
        api.stop()
    stopper=threading.Thread(target=trigger_stop,daemon=True)
    stopper.start()
    started=real_time.monotonic()
    first=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    elapsed=real_time.monotonic()-started
    stopper.join(2)
    assert post_stop_called.wait(1.0) and post_stop_count[0]==1
    assert elapsed<1.5 and first['state']=='failed' and quarantined==[e]
    # Next run MUST see quarantine (not 'busy') even while job.done is still hung!
    second=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    release_done.set()


def test_try_close_timeout_latches_native_job_undrained_permanently():
    RealEngine=runtime.Engine
    stop_job=type('SJ',(),{'done':False})()
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=stop_job; e._stop_lock=threading.RLock()
    e._stop_posted=True; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._native_ops=0; e._posting_ops=0; e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.session=BridgeSession(b,stop_event=threading.Event())
    assert e.try_close(0.1) is False
    assert e._native_job_undrained is True
    # Even if stop_job later flips to done=True, the timed-out Engine stays permanently latched!
    stop_job.done=True
    assert e.try_close(5.0) is False
    assert e.needs_quarantine() is True


def test_wait_drain_zero_budget_never_synchronously_reads_blocking_stop_job_done():
    import time as real_time
    RealEngine=runtime.Engine
    touched=[]
    class ForbiddenBlockingStopJob:
        @property
        def done(self):
            touched.append(True)
            raise AssertionError('seconds<=0 must never read blocking stop_job.done!')
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=ForbiddenBlockingStopJob(); e._stop_lock=threading.RLock()
    e._stop_posted=True; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.session=BridgeSession(b,stop_event=threading.Event())
    started=real_time.monotonic()
    assert e._wait_drain(None,0.0) is False
    assert touched==[] and real_time.monotonic()-started<0.1


def test_shared_stop_deadline_caps_total_drain_and_close_budget(monkeypatch):
    import time as real_time
    RealEngine=runtime.Engine
    release=threading.Event()
    reads=[0]
    class SlowThenHungStopJob:
        @property
        def done(self):
            reads[0]+=1
            if reads[0]==1:
                real_time.sleep(0.15)
                return True
            release.wait(10)
            return False
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=api._stop)
    def post_stop():
        return SlowThenHungStopJob()
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: type('J',(),{'done':False,'succeeded':False,'status':type('S',(),{'done':False,'pending':False,'running':False})(),'get':lambda self:None})(),
        post_stop=post_stop,
    ) if False else type('T',(),{
        'post_task':lambda self,*a,**kw: type('J',(),{'done':False,'succeeded':False,'status':type('S',(),{'done':False,'pending':False,'running':False})(),'get':lambda self:None})(),
        'post_stop':staticmethod(post_stop),
    })()
    # Set shared stop budget to 0.30s once api.stop() fires; 1st read takes 0.15s, 2nd blocks,
    # so total time across _stop_and_drain + post-loop _wait_drain + try_close MUST stay <= 0.45s (not 0.15 + 0.30 + 0.30)!
    orig_stop_async=RealEngine.stop_async
    def stop_with_short_budget(self,reason='引擎已停止',grace=0.02):
        with self._stop_lock:
            if getattr(self,'_stop_deadline',None) is None:
                self._stop_deadline=real_time.monotonic()+0.30
        return orig_stop_async(self,reason,grace)
    monkeypatch.setattr(RealEngine,'stop_async',stop_with_short_budget)
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    threading.Timer(0.02,api.stop).start()
    started=real_time.monotonic()
    first=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    elapsed=real_time.monotonic()-started
    assert elapsed<0.65 and first['state']=='failed' and quarantined==[e]
    release.set()


@pytest.mark.parametrize('path',['execute','invitation'])
def test_hung_job_succeeded_delivers_post_stop_and_releases_operation_lock(monkeypatch,tmp_path,path):
    import sys, types, time as real_time
    RealEngine=runtime.Engine
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=object))
    succ_entered=threading.Event()
    release_succ=threading.Event()
    post_stop_called=threading.Event()
    class HungSucceededJob:
        done=True
        def get(self): return None
        @property
        def succeeded(self):
            succ_entered.set()
            release_succ.wait(10)
            return True
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=api._stop)
    e.resource=types.SimpleNamespace(register_custom_action=lambda *a: True)
    def post_stop():
        post_stop_called.set()
        return types.SimpleNamespace(done=True)
    e.tasker=types.SimpleNamespace(post_task=lambda *a,**kw: HungSucceededJob(),post_stop=post_stop)
    orig_stop_async=RealEngine.stop_async
    def short_stop(self,reason='引擎已停止',grace=0.02):
        with self._stop_lock:
            if getattr(self,'_stop_deadline',None) is None:
                self._stop_deadline=real_time.monotonic()+0.20
        return orig_stop_async(self,reason,grace)
    monkeypatch.setattr(RealEngine,'stop_async',short_stop)
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    def trigger():
        assert succ_entered.wait(2)
        api.stop()
    t=threading.Thread(target=trigger,daemon=True); t.start()
    started=real_time.monotonic()
    req=json.dumps({'tasks':['rice'],'block_invitations':path=='invitation'})
    first=json.loads(api.run(ROOT,'unused',b,req,str(tmp_path)))
    elapsed=real_time.monotonic()-started
    t.join(2)
    assert post_stop_called.wait(1.0)
    assert elapsed<1.5 and first['state']=='failed' and quarantined==[e]
    second=json.loads(api.diagnose(ROOT,'unused',b))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    release_succ.set()


def test_late_probe_cannot_reenter_native_read_after_engine_closed():
    RealEngine=runtime.Engine
    touched=[]
    class ForbiddenJob:
        @property
        def done(self):
            touched.append(True)
            return True
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.session=BridgeSession(b,stop_event=threading.Event())
    assert e.try_close(5) is True and e._closed is True
    with pytest.raises(InterruptedError):
        e._read_job_done(ForbiddenJob())
    assert e._call_native(lambda: touched.append('call'),allow_after_stop=True,default='blocked')=='blocked'
    assert touched==[] and e._native_ops==0


@pytest.mark.parametrize('kind',['probe_error','concurrent_interrupt'])
def test_probe_error_and_interrupt_free_closed_engine_without_gc(monkeypatch,kind):
    import gc, weakref
    RealEngine=runtime.Engine
    refs=[]
    def make_engine(data_root,lib,bridge,stop_event,*a,**kw):
        e=RealEngine.__new__(RealEngine)
        e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
        e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
        e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
        e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
        e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
        e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
        e.session=BridgeSession(bridge,stop_event=stop_event)
        e._attach_session_guards()
        calls=[0]
        class ProbeJob:
            succeeded=False
            status=type('S',(),{'done':False,'pending':False,'running':False})()
            def get(self): return None
            @property
            def done(self):
                calls[0]+=1
                if kind=='probe_error':
                    if calls[0]==1: raise OSError('transient read error')
                    return True
                api.stop()
                return False
        e.tasker=type('T',(),{
            'post_task':lambda self,*a,**kw: ProbeJob(),
            'post_stop':lambda self: type('SJ',(),{'done':True})(),
        })()
        refs.append((weakref.ref(e),weakref.ref(e.session)))
        return e
    monkeypatch.setattr(runtime,'Engine',make_engine)
    monkeypatch.setattr(api,'_quarantined',[])
    gc.disable()
    try:
        res=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["rice"]}'))
        assert res['state']==('failed' if kind=='probe_error' else 'stopped')
        assert api._quarantined==[]
        assert refs[0][0]() is None and refs[0][1]() is None
    finally:
        gc.enable()


def test_init_job_hung_succeeded_quarantines_and_blocks_next_diagnose(monkeypatch):
    import sys, types, time as real_time
    succ_entered=threading.Event()
    release_succ=threading.Event()
    bundle_posts=[0]
    class HungSucceededInitJob:
        done=True
        @property
        def succeeded(self):
            succ_entered.set()
            release_succ.wait(10)
            return True
    class FakeResource:
        def post_bundle(self,path):
            bundle_posts[0]+=1
            return HungSucceededInitJob()
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.resource',types.SimpleNamespace(Resource=FakeResource))
    monkeypatch.setitem(sys.modules,'maa.tasker',types.SimpleNamespace(Tasker=object))
    monkeypatch.setattr(runtime,'load_native',lambda *a,**kw: '5.12.2')
    monkeypatch.setattr(runtime,'register_callbacks',lambda *a,**kw: [])
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    def trigger():
        assert succ_entered.wait(2)
        api.stop()
    t=threading.Thread(target=trigger,daemon=True); t.start()
    started=real_time.monotonic()
    first=json.loads(api.diagnose(ROOT,'unused',Bridge()))
    elapsed=real_time.monotonic()-started
    t.join(2)
    assert elapsed<1.5 and first['state']=='failed' and len(quarantined)==1
    # While the init succeeded probe is still blocked, the next diagnose MUST see quarantine!
    second=json.loads(api.diagnose(ROOT,'unused',Bridge()))
    assert second['state']=='failed' and '先前引擎未停止' in second['message'] and bundle_posts[0]==1
    release_succ.set()


@pytest.mark.parametrize('scenario',['diagnose_capture','diagnose_get_node_data','run_post_task'])
def test_blocked_capture_get_node_data_and_post_task_release_operation_within_stop_budget(monkeypatch,scenario):
    import sys, types, time as real_time
    import numpy as np
    RealEngine=runtime.Engine
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.pipeline',types.SimpleNamespace(JTemplateMatch=lambda **kw: kw))
    entered=threading.Event()
    release=threading.Event()
    post_stop_called=threading.Event()
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e.version='5.12.2'
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=api._stop)
    e.session.viewport=Viewport.resolve(1280,720)
    def blocking_cap(diagnostic=False):
        entered.set(); release.wait(10)
        return np.ones((720,1280,3),dtype='uint8')
    def blocking_node(name):
        entered.set(); release.wait(10)
        return {'recognition':{'param':{}}}
    def blocking_post(*a,**kw):
        entered.set(); release.wait(10)
        return HungJob()
    e.session.capture=blocking_cap if scenario=='diagnose_capture' else (lambda diagnostic=False: np.ones((720,1280,3),dtype='uint8'))
    e.resource=types.SimpleNamespace(get_node_data=blocking_node if scenario=='diagnose_get_node_data' else (lambda name: {'recognition':{'param':{}}}))
    def post_stop():
        post_stop_called.set()
        return types.SimpleNamespace(done=True)
    e.tasker=types.SimpleNamespace(
        post_task=blocking_post if scenario=='run_post_task' else (lambda *a,**kw: HungJob()),
        post_recognition=lambda *a,**kw: HungJob(),
        post_stop=post_stop,
    )
    orig_stop_async=RealEngine.stop_async
    def short_stop(self,reason='引擎已停止',grace=0.02):
        with self._stop_lock:
            if getattr(self,'_stop_deadline',None) is None:
                self._stop_deadline=real_time.monotonic()+0.20
        return orig_stop_async(self,reason,grace)
    monkeypatch.setattr(RealEngine,'stop_async',short_stop)
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    def trigger():
        assert entered.wait(2)
        api.stop()
    t=threading.Thread(target=trigger,daemon=True); t.start()
    started=real_time.monotonic()
    if scenario=='run_post_task':
        first=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    else:
        first=json.loads(api.diagnose(ROOT,'unused',b))
    elapsed=real_time.monotonic()-started
    t.join(2)
    assert elapsed<1.5 and first['state']=='failed' and quarantined==[e]
    if scenario!='run_post_task':
        assert post_stop_called.wait(1.0)
    second=json.loads(api.diagnose(ROOT,'unused',b))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    release.set()


@pytest.mark.parametrize('kind',['primary_sink','mail_receipt_sink'])
def test_blocked_remove_context_sink_quarantines_and_releases_operation_within_stop_budget(monkeypatch,tmp_path,kind):
    import sys, types, time as real_time
    from ninja_daily.journal import Journal
    RealEngine=runtime.Engine
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=object))
    remove_entered=threading.Event()
    release_remove=threading.Event()
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e._retained_sinks=[]; e.sink=object() if kind=='primary_sink' else None
    e.sink_id=10 if kind=='primary_sink' else None
    e.session=BridgeSession(b,stop_event=api._stop)
    e.session.capture=lambda diagnostic=False: None
    journal=Journal(tmp_path); journal.start_run({'tasks':['mail']})
    e.journal=journal if kind=='mail_receipt_sink' else None
    def blocking_remove(sid):
        remove_entered.set()
        release_remove.wait(10)
    def post_task(*a,**kw):
        api.stop()
        return types.SimpleNamespace(done=True,succeeded=False,get=lambda:None)
    e.tasker=types.SimpleNamespace(
        add_context_sink=lambda s: 55,
        remove_context_sink=blocking_remove,
        post_task=post_task,
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    orig_stop_async=RealEngine.stop_async
    def short_stop(self,reason='引擎已停止',grace=0.02):
        with self._stop_lock:
            if getattr(self,'_stop_deadline',None) is None:
                self._stop_deadline=real_time.monotonic()+0.20
        return orig_stop_async(self,reason,grace)
    monkeypatch.setattr(RealEngine,'stop_async',short_stop)
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    started=real_time.monotonic()
    task_id='mail' if kind=='mail_receipt_sink' else 'rice'
    first=json.loads(api.run(ROOT,'unused',b,json.dumps({'tasks':[task_id]}),str(tmp_path)))
    elapsed=real_time.monotonic()-started
    assert remove_entered.is_set()
    assert elapsed<1.5 and first['state']=='failed' and quarantined==[e]
    second=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    release_remove.set()


def test_session_guards_never_read_native_job_after_engine_freed():
    import gc, weakref
    RealEngine=runtime.Engine
    reads=[]
    class ForbiddenJob:
        @property
        def done(self):
            reads.append('done')
            return True
        @property
        def succeeded(self):
            reads.append('succeeded')
            return True
    e=RealEngine.__new__(RealEngine)
    e.session=BridgeSession(Bridge(),stop_event=threading.Event())
    e._attach_session_guards()
    read_done=e.session._read_job_done
    read_succeeded=e.session._read_job_succeeded
    eref=weakref.ref(e)
    del e
    gc.collect()
    assert eref() is None
    with pytest.raises(InterruptedError):
        read_done(ForbiddenJob())
    assert read_succeeded(ForbiddenJob()) is False
    assert reads==[]


def test_diagnose_detail_nodes_timeout_reports_failed_not_diagnosed(monkeypatch):
    import sys, types, time as real_time
    import numpy as np
    RealEngine=runtime.Engine
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.pipeline',types.SimpleNamespace(JTemplateMatch=lambda **kw: kw))
    nodes_entered=threading.Event()
    release_nodes=threading.Event()
    class HungNodesDetail:
        @property
        def nodes(self):
            nodes_entered.set()
            release_nodes.wait(10)
            return []
    class DoneHungNodesJob:
        done=True; succeeded=True
        def get(self): return HungNodesDetail()
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e.version='5.12.2'
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=api._stop)
    e.session.viewport=Viewport.resolve(1280,720)
    e.session.capture=lambda diagnostic=False: np.ones((720,1280,3),dtype='uint8')
    e.resource=types.SimpleNamespace(get_node_data=lambda name: {'recognition':{'param':{}}})
    e.tasker=types.SimpleNamespace(
        post_recognition=lambda *a,**kw: DoneHungNodesJob(),
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    orig_stop_async=RealEngine.stop_async
    def short_stop(self,reason='引擎已停止',grace=0.02):
        with self._stop_lock:
            if getattr(self,'_stop_deadline',None) is None:
                self._stop_deadline=real_time.monotonic()+0.20
        return orig_stop_async(self,reason,grace)
    monkeypatch.setattr(RealEngine,'stop_async',short_stop)
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    def trigger():
        assert nodes_entered.wait(2)
        api.stop()
    t=threading.Thread(target=trigger,daemon=True); t.start()
    started=real_time.monotonic()
    first=json.loads(api.diagnose(ROOT,'unused',b))
    elapsed=real_time.monotonic()-started
    t.join(2)
    assert elapsed<1.5 and first['state']=='failed' and first['home_recognized'] is False
    assert quarantined==[e]
    second=json.loads(api.diagnose(ROOT,'unused',b))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    release_nodes.set()


@pytest.mark.parametrize('kind',['diagnose_interrupt','execute_late_probe_error','call_native_bounded_late_error'])
def test_diagnose_interrupt_and_late_probe_exceptions_free_engine_and_session_without_gc(monkeypatch,kind):
    import gc, sys, types, weakref
    import numpy as np
    RealEngine=runtime.Engine
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.pipeline',types.SimpleNamespace(JTemplateMatch=lambda **kw: kw))
    refs=[]
    release_late=threading.Event()
    late_done=threading.Event()
    def make_engine(data_root,lib,bridge,stop_event,*a,**kw):
        e=RealEngine.__new__(RealEngine)
        e.version='5.12.2'
        e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
        e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
        e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
        e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
        e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
        e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
        e.session=BridgeSession(bridge,stop_event=stop_event)
        e.session.viewport=Viewport.resolve(1280,720)
        e._attach_session_guards()
        if kind=='diagnose_interrupt':
            e.session.capture=lambda diagnostic=False: np.ones((720,1280,3),dtype='uint8')
            e.resource=types.SimpleNamespace(get_node_data=lambda name: {'recognition':{'param':{}}})
            class StopJob:
                status=types.SimpleNamespace(done=False,pending=False,running=False)
                @property
                def done(self):
                    api.stop()
                    return False
                def get(self): return None
            e.tasker=types.SimpleNamespace(
                post_recognition=lambda *a,**kw: StopJob(),
                post_stop=lambda: types.SimpleNamespace(done=True),
            )
        elif kind=='execute_late_probe_error':
            first_read=threading.Event()
            class LateRaiseJob:
                status=types.SimpleNamespace(done=False,pending=False,running=False)
                @property
                def done(self):
                    if not first_read.is_set():
                        first_read.set()
                        api.stop()
                        release_late.wait(2)
                        late_done.set()
                        raise OSError('late probe error after close')
                    return True
                def get(self): return None
            e.tasker=types.SimpleNamespace(
                post_task=lambda *a,**kw: LateRaiseJob(),
                post_stop=lambda: types.SimpleNamespace(done=True),
            )
        refs.append((weakref.ref(e),weakref.ref(e.session)))
        return e
    monkeypatch.setattr(api,'_quarantined',[])
    gc.disable()
    try:
        if kind=='call_native_bounded_late_error':
            e=make_engine(ROOT,'unused',Bridge(),threading.Event())
            started_fn=threading.Event()
            def slow_fail():
                started_fn.set()
                release_late.wait(2)
                late_done.set()
                raise OSError('late native read error')
            res=e._call_native_bounded(slow_fail,allow_after_stop=True,default='timed_out',timeout=0.05)
            assert res=='timed_out' and started_fn.wait(1)
            del e
            release_late.set()
            assert late_done.wait(2)
            # Wait briefly for daemon thread exit.
            import time as real_time
            deadline=real_time.monotonic()+1.0
            while (refs[0][0]() is not None or refs[0][1]() is not None) and real_time.monotonic()<deadline:
                real_time.sleep(0.01)
            assert refs[0][0]() is None and refs[0][1]() is None
        elif kind=='diagnose_interrupt':
            monkeypatch.setattr(runtime,'Engine',make_engine)
            res=json.loads(api.diagnose(ROOT,'unused',Bridge()))
            assert res['state']=='failed' and api._quarantined==[]
            assert refs[0][0]() is None and refs[0][1]() is None
        else:
            monkeypatch.setattr(runtime,'Engine',make_engine)
            # Release late probe error cleanly after api.run finishes (or while draining).
            def rel():
                import time as real_time
                real_time.sleep(0.12)
                release_late.set()
            rt=threading.Thread(target=rel,daemon=True); rt.start()
            res=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["rice"]}'))
            rt.join(2)
            assert late_done.wait(2)
            assert res['state']=='stopped' and api._quarantined==[]
            import time as real_time
            deadline=real_time.monotonic()+1.0
            while (refs[0][0]() is not None or refs[0][1]() is not None) and real_time.monotonic()<deadline:
                real_time.sleep(0.01)
            assert refs[0][0]() is None and refs[0][1]() is None
    finally:
        release_late.set()
        gc.enable()


def test_mail_receipt_wrapper_frees_bridge_session_without_gc(monkeypatch,tmp_path):
    import gc, sys, types, weakref
    RealEngine=runtime.Engine
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=object))
    refs=[]
    def make_engine(data_root,lib,bridge,stop_event,*a,**kw):
        e=RealEngine.__new__(RealEngine)
        e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
        e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
        e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
        e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
        e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
        e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=kw.get('journal')
        e.session=BridgeSession(bridge,stop_event=stop_event)
        e._attach_session_guards()
        calls=[0]
        class FailFirstDoneJob:
            succeeded=False
            status=types.SimpleNamespace(done=False,pending=False,running=False)
            def get(self): return None
            @property
            def done(self):
                calls[0]+=1
                if calls[0]==1: raise OSError('transient read error')
                return True
        e.tasker=types.SimpleNamespace(
            add_context_sink=lambda s: 88,
            remove_context_sink=lambda sid: None,
            post_task=lambda *a,**kw: FailFirstDoneJob(),
            post_stop=lambda: types.SimpleNamespace(done=True),
        )
        refs.append((weakref.ref(e),weakref.ref(e.session)))
        return e
    monkeypatch.setattr(runtime,'Engine',make_engine)
    monkeypatch.setattr(api,'_quarantined',[])
    gc.disable()
    try:
        res=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["mail"]}',str(tmp_path)))
        assert res['state']=='failed' and api._quarantined==[]
        assert refs[0][0]() is None and refs[0][1]() is None
    finally:
        gc.enable()


def test_zero_budget_drain_checks_active_job_legacy_stop_job_and_invitation_path(monkeypatch):
    import sys, types
    RealEngine=runtime.Engine
    # 1) With _stop_lock: active job present + (job=None, seconds=0) returns (False, None).
    e=RealEngine.__new__(RealEngine)
    e._active_job=HungJob(); e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._native_ops=0; e._posting_ops=0; e._closed=False; e._native_job_undrained=False
    e.session=BridgeSession(Bridge(),stop_event=threading.Event())
    assert e._wait_drain_with_snapshot(None,0)==(False,None)

    # 2) Legacy lock=None branch: seconds<=0 never synchronously reads stop_job.done!
    touched=[]
    class ForbiddenStopJob:
        @property
        def done(self):
            touched.append(True)
            raise AssertionError('legacy zero-budget must not read stop_job.done')
    legacy=RealEngine.__new__(RealEngine)
    legacy._active_job=None; legacy._stop_job=ForbiddenStopJob(); legacy._native_job_undrained=False
    legacy.session=BridgeSession(Bridge(),stop_event=threading.Event())
    assert legacy._wait_drain_with_snapshot(None,0)==(False,None) and touched==[]

    # 3) Production invitation_settings exception path with expired stop deadline calls _wait_drain once (never 0).
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=object))
    wait_calls=[]
    inv_e=RealEngine.__new__(RealEngine)
    inv_e._active_job=None; inv_e._stop_job=None; inv_e._stop_lock=threading.RLock()
    inv_e._stop_posted=False; inv_e._stop_in_progress=False; inv_e._stop_finished=threading.Event()
    inv_e._stop_deadline=None; inv_e._native_ops=0; inv_e._posting_ops=0
    inv_e._native_ops_zero=threading.Event(); inv_e._native_ops_zero.set()
    inv_e._stop_deferred=False; inv_e._closed=False; inv_e._native_job_undrained=False
    stop_ev=threading.Event()
    inv_e.session=BridgeSession(Bridge(),stop_event=stop_ev)
    inv_e.resource=types.SimpleNamespace(register_custom_action=lambda *a: True)
    def post_and_stop(*a,**kw):
        class StopOnPollJob(HungJob):
            @property
            def done(self):
                stop_ev.set()
                return False
        return StopOnPollJob()
    inv_e.tasker=types.SimpleNamespace(post_task=post_and_stop,post_stop=lambda: types.SimpleNamespace(done=True))
    orig_stop_async=RealEngine.stop_async
    def expired_stop_async(self,reason='引擎已停止',grace=0.02):
        with self._stop_lock:
            self._stop_deadline=0.0
        return orig_stop_async(self,reason,grace)
    monkeypatch.setattr(RealEngine,'stop_async',expired_stop_async)
    orig_wait=RealEngine._wait_drain
    def spy_wait(self,job,seconds=5):
        wait_calls.append(seconds)
        return orig_wait(self,job,seconds)
    monkeypatch.setattr(RealEngine,'_wait_drain',spy_wait)
    with pytest.raises(TimeoutError):
        inv_e.invitation_settings(types.SimpleNamespace(pending=lambda: True),'begin')
    assert len(wait_calls)==1 and wait_calls[0]==0.0 and inv_e._native_job_undrained is True


@pytest.mark.parametrize('block_at',['register_reset_count','add_notify_sink'])
def test_engine_init_blocked_register_action_and_add_sink_release_operation_within_stop_budget(monkeypatch,block_at):
    import sys, types, time as real_time
    import ninja_daily
    RealEngine=runtime.Engine
    entered=threading.Event()
    release=threading.Event()
    class FakeDoneJob:
        done=True; succeeded=True
        def get(self): return None
    class FakeResource:
        def register_custom_recognition(self,name,cb): return True
        def register_custom_action(self,name,cb):
            if block_at=='register_reset_count' and name=='ResetCount':
                entered.set()
                release.wait(10)
            return True
        def post_bundle(self,path): return FakeDoneJob()
    class FakeCustomController:
        def set_screenshot_use_raw_size(self,v): return True
        def post_connection(self): return FakeDoneJob()
    class FakeTasker:
        def bind(self,r,c): return True
        def add_context_sink(self,sink):
            if block_at=='add_notify_sink':
                entered.set()
                release.wait(10)
            return 10
        def post_stop(self): return FakeDoneJob()
    class DummyAction:
        RunResult=staticmethod(lambda success=True: types.SimpleNamespace(success=success))
    class DummyCount:
        @staticmethod
        def reset_count(): pass
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.resource',types.SimpleNamespace(Resource=FakeResource))
    monkeypatch.setitem(sys.modules,'maa.tasker',types.SimpleNamespace(Tasker=FakeTasker))
    monkeypatch.setitem(sys.modules,'maa.controller',types.SimpleNamespace(CustomController=FakeCustomController))
    monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=object))
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=DummyAction))
    monkeypatch.setitem(sys.modules,'maa.custom_recognition',types.SimpleNamespace(CustomRecognition=type('CR',(),{'AnalyzeResult':staticmethod(lambda **kw: types.SimpleNamespace(**kw))})))
    monkeypatch.setitem(sys.modules,'maa.define',types.SimpleNamespace(OCRResult=object))
    registry=types.SimpleNamespace(recognitions={'Count':DummyCount},actions={'ResetCount':DummyAction})
    monkeypatch.setitem(sys.modules,'mr3a_registry',types.SimpleNamespace(Registry=registry))
    upstream=types.SimpleNamespace(Count=DummyCount)
    monkeypatch.setitem(sys.modules,'ninja_daily.upstream_callbacks',upstream)
    monkeypatch.setattr(ninja_daily,'upstream_callbacks',upstream,raising=False)
    monkeypatch.setattr(runtime,'load_native',lambda *a,**kw: '5.12.2')
    def short_stamp(self):
        if getattr(self,'_stop_deadline',None) is None:
            self._stop_deadline=real_time.monotonic()+0.20
    monkeypatch.setattr(RealEngine,'_stamp_stop_deadline_locked',short_stamp)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    def trigger():
        assert entered.wait(2)
        api.stop()
    t=threading.Thread(target=trigger,daemon=True); t.start()
    started=real_time.monotonic()
    first=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["rice"]}'))
    elapsed=real_time.monotonic()-started
    t.join(2)
    assert elapsed<1.5 and first['state']=='failed' and len(quarantined)==1
    second=json.loads(api.diagnose(ROOT,'unused',Bridge()))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    release.set()


def test_diagnose_detail_nodes_completing_after_deadline_still_fails_and_quarantines(monkeypatch):
    import sys, types, time as real_time
    import numpy as np
    RealEngine=runtime.Engine
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.pipeline',types.SimpleNamespace(JTemplateMatch=lambda **kw: kw))
    class LateNodesDetail:
        @property
        def nodes(self):
            real_time.sleep(0.16)
            return [types.SimpleNamespace(recognition=types.SimpleNamespace(hit=True))]
    class DoneLateNodesJob:
        done=True; succeeded=True
        def get(self): return LateNodesDetail()
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e.version='5.12.2'
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=api._stop)
    e.session.viewport=Viewport.resolve(1280,720)
    e.session.capture=lambda diagnostic=False: np.ones((720,1280,3),dtype='uint8')
    e.resource=types.SimpleNamespace(get_node_data=lambda name: {'recognition':{'param':{}}})
    e.tasker=types.SimpleNamespace(
        post_recognition=lambda *a,**kw: DoneLateNodesJob(),
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    orig_bounded_call=RealEngine._call_native_bounded
    def short_read(self,fn,*,allow_after_stop=True,default=None,timeout=5,raise_on_timeout=False,deadline=None,**kw):
        cap=0.08 if timeout==5 else timeout
        eff_dl=real_time.monotonic()+cap if timeout==5 else deadline
        return orig_bounded_call(self,fn,allow_after_stop=allow_after_stop,default=default,timeout=cap,raise_on_timeout=raise_on_timeout,deadline=eff_dl,**kw)
    monkeypatch.setattr(RealEngine,'_call_native_bounded',short_read)
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    first=json.loads(api.diagnose(ROOT,'unused',b))
    assert first['state']=='failed' and first['home_recognized'] is False
    assert quarantined==[e]
    second=json.loads(api.diagnose(ROOT,'unused',b))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']


@pytest.mark.parametrize('kind',['primary_sink','mail_receipt_sink'])
def test_release_sink_completing_after_stop_deadline_still_quarantines(monkeypatch,tmp_path,kind):
    import sys, types, time as real_time
    from ninja_daily.journal import Journal
    RealEngine=runtime.Engine
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=object))
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e._retained_sinks=[]; e.sink=object() if kind=='primary_sink' else None
    e.sink_id=10 if kind=='primary_sink' else None
    e.session=BridgeSession(b,stop_event=api._stop)
    e.session.capture=lambda diagnostic=False: None
    journal=Journal(tmp_path); journal.start_run({'tasks':['mail']})
    e.journal=journal if kind=='mail_receipt_sink' else None
    def late_remove(sid):
        # Sleep slightly past the shared stop deadline, then return normally!
        while e._stop_deadline is not None and real_time.monotonic()<e._stop_deadline+0.055:
            real_time.sleep(0.01)
    def post_task(*a,**kw):
        api.stop()
        return types.SimpleNamespace(done=True,succeeded=False,get=lambda:None)
    e.tasker=types.SimpleNamespace(
        add_context_sink=lambda s: 55,
        remove_context_sink=late_remove,
        post_task=post_task,
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    def short_stamp(self):
        if getattr(self,'_stop_deadline',None) is None:
            self._stop_deadline=real_time.monotonic()+0.12
    monkeypatch.setattr(RealEngine,'_stamp_stop_deadline_locked',short_stamp)
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    task_id='mail' if kind=='mail_receipt_sink' else 'rice'
    first=json.loads(api.run(ROOT,'unused',b,json.dumps({'tasks':[task_id]}),str(tmp_path)))
    assert first['state']=='failed' and quarantined==[e]
    if kind=='primary_sink':
        assert e.sink_id==10
    else:
        assert len(e._retained_sinks)==1 and e._retained_sinks[0][0]==55


def test_remove_context_sink_exception_quarantines_and_blocks_second_run(monkeypatch):
    import types
    RealEngine=runtime.Engine
    registered=[]
    def make_engine(*a,**kw):
        e=RealEngine.__new__(RealEngine)
        e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
        e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
        e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
        e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
        e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
        e._retained_sinks=[]; e.sink=object(); e.sink_id=len(registered)+1; e.journal=None
        registered.append(e.sink_id)
        e.session=BridgeSession(Bridge(),stop_event=api._stop)
        e.tasker=types.SimpleNamespace(
            post_task=lambda *a,**kw: types.SimpleNamespace(done=True,succeeded=True,get=lambda:None),
            remove_context_sink=lambda sid: (_ for _ in ()).throw(OSError('native remove failed')),
            post_stop=lambda: types.SimpleNamespace(done=True),
        )
        return e
    monkeypatch.setattr(runtime,'Engine',make_engine)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    first=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["rice"]}'))
    assert first['state']=='failed' and len(quarantined)==1 and len(registered)==1
    second=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["rice"]}'))
    assert second['state']=='failed' and '先前引擎未停止' in second['message'] and len(registered)==1


@pytest.mark.parametrize('kind',['dual_cause_context','abandoned_cached_oserror'])
def test_dual_branch_cause_context_and_abandoned_cached_exception_free_without_gc(monkeypatch,kind):
    import gc, weakref, time as real_time
    RealEngine=runtime.Engine
    cached_exc_holder=[OSError('backend cached error')]
    release_late=threading.Event()
    late_done=threading.Event()
    e=RealEngine.__new__(RealEngine)
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(Bridge(),stop_event=threading.Event())
    e._attach_session_guards()
    eref=weakref.ref(e); sref=weakref.ref(e.session)
    gc.disable()
    try:
        if kind=='dual_cause_context':
            def raise_dual():
                try:
                    raise ValueError('context branch')
                except ValueError:
                    raise RuntimeError('outer') from KeyError('cause branch')
            with pytest.raises(RuntimeError,match='outer'):
                e._call_native_bounded(raise_dual,allow_after_stop=True,default=None,timeout=5)
            e.release_sink()
            del e
            assert eref() is None and sref() is None
        else:
            started_fn=threading.Event()
            def slow_cached_fail():
                started_fn.set()
                release_late.wait(2)
                late_done.set()
                raise cached_exc_holder[0]
            res=e._call_native_bounded(slow_cached_fail,allow_after_stop=True,default='timed_out',timeout=0.05)
            assert res=='timed_out' and started_fn.wait(1)
            e.release_sink()
            del e
            release_late.set()
            assert late_done.wait(2)
            deadline=real_time.monotonic()+1.0
            while (eref() is not None or sref() is not None) and real_time.monotonic()<deadline:
                real_time.sleep(0.01)
            assert eref() is None and sref() is None
    finally:
        release_late.set()
        gc.enable()


def test_real_engine_init_mail_with_receipts_frees_bridge_session_without_gc(monkeypatch,tmp_path):
    import gc, sys, types, weakref
    import ninja_daily
    RealEngine=runtime.Engine
    removed=[]
    refs=[]
    class FakeDoneJob:
        done=True; succeeded=True
        def get(self): return None
    class FailFirstDoneJob:
        def __init__(self): self.calls=0
        succeeded=False
        status=types.SimpleNamespace(done=False,pending=False,running=False)
        def get(self): return None
        @property
        def done(self):
            self.calls+=1
            if self.calls==1: raise OSError('transient read error')
            return True
    class FakeResource:
        def __init__(self): self._r={}; self._a={}
        def register_custom_recognition(self,name,cb): self._r[name]=cb; return True
        def register_custom_action(self,name,cb): self._a[name]=cb; return True
        def post_bundle(self,path): return FakeDoneJob()
    class FakeCustomController:
        def set_screenshot_use_raw_size(self,v): return True
        def post_connection(self): return FakeDoneJob()
    class FakeTasker:
        def __init__(self): self._sinks={}; self._next_id=1
        def bind(self,r,c): self._r=r; self._c=c; return True
        def add_context_sink(self,sink):
            sid=self._next_id; self._next_id+=1
            self._sinks[sid]=sink
            return sid
        def remove_context_sink(self,sid):
            removed.append(sid)
            self._sinks.pop(sid)
        def post_task(self,*a,**kw): return FailFirstDoneJob()
        def post_stop(self): return FakeDoneJob()
    class DummyAction:
        RunResult=staticmethod(lambda success=True: types.SimpleNamespace(success=success))
    class DummyCount:
        @staticmethod
        def reset_count(): pass
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.resource',types.SimpleNamespace(Resource=FakeResource))
    monkeypatch.setitem(sys.modules,'maa.tasker',types.SimpleNamespace(Tasker=FakeTasker))
    monkeypatch.setitem(sys.modules,'maa.controller',types.SimpleNamespace(CustomController=FakeCustomController))
    monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=object))
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=DummyAction))
    monkeypatch.setitem(sys.modules,'maa.custom_recognition',types.SimpleNamespace(CustomRecognition=type('CR',(),{'AnalyzeResult':staticmethod(lambda **kw: types.SimpleNamespace(**kw))})))
    monkeypatch.setitem(sys.modules,'maa.define',types.SimpleNamespace(OCRResult=object))
    registry=types.SimpleNamespace(recognitions={'Count':DummyCount},actions={'ResetCount':DummyAction})
    monkeypatch.setitem(sys.modules,'mr3a_registry',types.SimpleNamespace(Registry=registry))
    upstream=types.SimpleNamespace(Count=DummyCount)
    monkeypatch.setitem(sys.modules,'ninja_daily.upstream_callbacks',upstream)
    monkeypatch.setattr(ninja_daily,'upstream_callbacks',upstream,raising=False)
    monkeypatch.setattr(runtime,'load_native',lambda *a,**kw: '5.12.2')
    def tracked_engine(*a,**kw):
        eng=RealEngine(*a,**kw)
        refs.append((weakref.ref(eng),weakref.ref(eng.session)))
        return eng
    monkeypatch.setattr(runtime,'Engine',tracked_engine)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    gc.disable()
    try:
        res=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["mail"]}',str(tmp_path)))
        assert res['state']=='failed' and quarantined==[]
        assert removed==[1,2]
        assert len(refs)==1 and refs[0][0]() is None and refs[0][1]() is None
    finally:
        gc.enable()


@pytest.mark.parametrize('mode',['blocking_post_stop_then_bind_true','unfinished_stop_job_then_bind_oserror'])
def test_init_bind_abort_drains_or_quarantines_in_flight_post_stop_and_stop_job(monkeypatch,mode):
    import sys, types, time as real_time
    import ninja_daily
    RealEngine=runtime.Engine
    bind_entered=threading.Event()
    release_bind=threading.Event()
    stop_started=threading.Event()
    release_stop=threading.Event()
    tasks_posted=[]
    class FakeDoneJob:
        done=True; succeeded=True
        def get(self): return None
    class FakeResource:
        def register_custom_recognition(self,name,cb): return True
        def register_custom_action(self,name,cb): return True
        def post_bundle(self,path): return FakeDoneJob()
    class FakeCustomController:
        def set_screenshot_use_raw_size(self,v): return True
        def post_connection(self): return FakeDoneJob()
    class FakeTasker:
        def bind(self,r,c):
            bind_entered.set()
            release_bind.wait(10)
            if mode=='unfinished_stop_job_then_bind_oserror':
                raise OSError('bind failed after stop')
            return True
        def add_context_sink(self,sink): return 10
        def post_task(self,*a,**kw):
            tasks_posted.append(a)
            return FakeDoneJob()
        def post_stop(self):
            stop_started.set()
            if mode=='blocking_post_stop_then_bind_true':
                release_stop.wait(10)
            return HungJob()
    class DummyAction:
        RunResult=staticmethod(lambda success=True: types.SimpleNamespace(success=success))
    class DummyCount:
        @staticmethod
        def reset_count(): pass
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.resource',types.SimpleNamespace(Resource=FakeResource))
    monkeypatch.setitem(sys.modules,'maa.tasker',types.SimpleNamespace(Tasker=FakeTasker))
    monkeypatch.setitem(sys.modules,'maa.controller',types.SimpleNamespace(CustomController=FakeCustomController))
    monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=object))
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=DummyAction))
    monkeypatch.setitem(sys.modules,'maa.custom_recognition',types.SimpleNamespace(CustomRecognition=type('CR',(),{'AnalyzeResult':staticmethod(lambda **kw: types.SimpleNamespace(**kw))})))
    monkeypatch.setitem(sys.modules,'maa.define',types.SimpleNamespace(OCRResult=object))
    registry=types.SimpleNamespace(recognitions={'Count':DummyCount},actions={'ResetCount':DummyAction})
    monkeypatch.setitem(sys.modules,'mr3a_registry',types.SimpleNamespace(Registry=registry))
    upstream=types.SimpleNamespace(Count=DummyCount)
    monkeypatch.setitem(sys.modules,'ninja_daily.upstream_callbacks',upstream)
    monkeypatch.setattr(ninja_daily,'upstream_callbacks',upstream,raising=False)
    monkeypatch.setattr(runtime,'load_native',lambda *a,**kw: '5.12.2')
    def short_stamp(self):
        if getattr(self,'_stop_deadline',None) is None:
            self._stop_deadline=real_time.monotonic()+0.20
    monkeypatch.setattr(RealEngine,'_stamp_stop_deadline_locked',short_stamp)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    def driver():
        assert bind_entered.wait(2)
        api.stop()
        assert stop_started.wait(2)
        release_bind.set()
    t=threading.Thread(target=driver,daemon=True); t.start()
    first=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["rice"]}'))
    t.join(2)
    assert first['state']=='failed' and len(quarantined)==1
    # While first post_stop/stop_job is still undrained, 2nd run MUST refuse without posting a task!
    second=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["rice"]}'))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    assert tasks_posted==[]
    release_stop.set()


@pytest.mark.parametrize('block_at',['load_native','Resource','make_controller','Tasker'])
def test_engine_init_blocked_load_native_resource_controller_tasker_release_operation(monkeypatch,block_at):
    import sys, types, time as real_time
    import ninja_daily
    RealEngine=runtime.Engine
    entered=threading.Event()
    release=threading.Event()
    class FakeDoneJob:
        done=True; succeeded=True
        def get(self): return None
    class FakeResource:
        def __init__(self):
            if block_at=='Resource':
                entered.set(); release.wait(10)
        def register_custom_recognition(self,name,cb): return True
        def register_custom_action(self,name,cb): return True
        def post_bundle(self,path): return FakeDoneJob()
    class FakeCustomController:
        def set_screenshot_use_raw_size(self,v): return True
        def post_connection(self): return FakeDoneJob()
    class FakeTasker:
        def __init__(self):
            if block_at=='Tasker':
                entered.set(); release.wait(10)
        def bind(self,r,c): return True
        def add_context_sink(self,sink): return 10
        def post_stop(self): return FakeDoneJob()
    class DummyAction:
        RunResult=staticmethod(lambda success=True: types.SimpleNamespace(success=success))
    class DummyCount:
        @staticmethod
        def reset_count(): pass
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.resource',types.SimpleNamespace(Resource=FakeResource))
    monkeypatch.setitem(sys.modules,'maa.tasker',types.SimpleNamespace(Tasker=FakeTasker))
    monkeypatch.setitem(sys.modules,'maa.controller',types.SimpleNamespace(CustomController=FakeCustomController))
    monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=object))
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=DummyAction))
    monkeypatch.setitem(sys.modules,'maa.custom_recognition',types.SimpleNamespace(CustomRecognition=type('CR',(),{'AnalyzeResult':staticmethod(lambda **kw: types.SimpleNamespace(**kw))})))
    monkeypatch.setitem(sys.modules,'maa.define',types.SimpleNamespace(OCRResult=object))
    registry=types.SimpleNamespace(recognitions={'Count':DummyCount},actions={'ResetCount':DummyAction})
    monkeypatch.setitem(sys.modules,'mr3a_registry',types.SimpleNamespace(Registry=registry))
    upstream=types.SimpleNamespace(Count=DummyCount)
    monkeypatch.setitem(sys.modules,'ninja_daily.upstream_callbacks',upstream)
    monkeypatch.setattr(ninja_daily,'upstream_callbacks',upstream,raising=False)
    def fake_load(*a,**kw):
        if block_at=='load_native':
            entered.set(); release.wait(10)
        return '5.12.2'
    orig_make_ctrl=runtime.make_controller
    def fake_make_ctrl(sess):
        if block_at=='make_controller':
            entered.set(); release.wait(10)
        return orig_make_ctrl(sess)
    monkeypatch.setattr(runtime,'load_native',fake_load)
    monkeypatch.setattr(runtime,'make_controller',fake_make_ctrl)
    def short_stamp(self):
        if getattr(self,'_stop_deadline',None) is None:
            self._stop_deadline=real_time.monotonic()+0.20
    monkeypatch.setattr(RealEngine,'_stamp_stop_deadline_locked',short_stamp)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    def trigger():
        assert entered.wait(2)
        api.stop()
    t=threading.Thread(target=trigger,daemon=True); t.start()
    started=real_time.monotonic()
    first=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["rice"]}'))
    elapsed=real_time.monotonic()-started
    t.join(2)
    assert elapsed<1.5 and first['state']=='failed' and len(quarantined)==1
    second=json.loads(api.diagnose(ROOT,'unused',Bridge()))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    release.set()


@pytest.mark.parametrize('op',['call_native_bounded','post_native_job','release_sink'])
def test_deadline_anchored_before_worker_thread_start_rejects_overshoot(monkeypatch,op):
    import types, time as real_time
    RealEngine=runtime.Engine
    e=RealEngine.__new__(RealEngine)
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=object(); e.sink_id=10; e._retained_sinks=[]
    e.session=BridgeSession(Bridge(),stop_event=threading.Event())
    # Simulate delayed return from Thread.start() (e.g. worker hogging GIL at startup):
    # total work is 0.14s with 0.10s budget -> must STILL be rejected because deadline was stamped BEFORE start()!
    orig_start=threading.Thread.start
    def slow_start(self):
        orig_start(self)
        real_time.sleep(0.08)
    monkeypatch.setattr(threading.Thread,'start',slow_start)
    if op=='call_native_bounded':
        def slow_read():
            real_time.sleep(0.14)
            return True
        with pytest.raises(RuntimeError,match='引擎未及时停止'):
            e._call_native_bounded(slow_read,allow_after_stop=True,default=False,timeout=0.10,raise_on_timeout=True)
        assert e._native_job_undrained is True
    elif op=='post_native_job':
        assert e._begin_post_task() is None
        def slow_post():
            real_time.sleep(0.14)
            return types.SimpleNamespace(done=True)
        with pytest.raises(RuntimeError,match='引擎未及时停止'):
            e._post_native_job(slow_post,timeout=0.10)
        assert e._native_job_undrained is True
    else:
        e.tasker=types.SimpleNamespace(remove_context_sink=lambda sid: real_time.sleep(0.14))
        assert e.release_sink(timeout=0.10) is False
        assert e._native_job_undrained is True and e.sink_id==10


@pytest.mark.parametrize('kind',['primary_sink','mail_receipt_sink','legacy_no_lock'])
def test_stop_during_teardown_after_clearing_engine_shares_deadline_with_release_sink(monkeypatch,tmp_path,kind):
    import sys, types, time as real_time
    from ninja_daily.journal import Journal
    RealEngine=runtime.Engine
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=object))
    if kind=='legacy_no_lock':
        e=RealEngine.__new__(RealEngine)
        e.sink=object(); e.sink_id=10; e._retained_sinks=[]
        e._native_job_undrained=False
        e._stop_deadline=real_time.monotonic()+0.08
        e.session=BridgeSession(Bridge(),stop_event=threading.Event())
        e.tasker=types.SimpleNamespace(remove_context_sink=lambda sid: real_time.sleep(0.14))
        assert e.release_sink(5) is False
        assert e._native_job_undrained is True and e.sink_id==10
        return
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e._retained_sinks=[]; e.sink=object() if kind=='primary_sink' else None
    e.sink_id=10 if kind=='primary_sink' else None
    e.session=BridgeSession(b,stop_event=api._stop)
    e.session.capture=lambda diagnostic=False: None
    journal=Journal(tmp_path); journal.start_run({'tasks':['mail']})
    e.journal=journal if kind=='mail_receipt_sink' else None
    cb_entered=threading.Event()
    cb_release=threading.Event()
    def holder():
        with e.session.track_callback():
            cb_entered.set()
            cb_release.wait(5)
    cb_thread=threading.Thread(target=holder,daemon=True)
    def post_task(*a,**kw):
        return types.SimpleNamespace(done=True,succeeded=True,get=lambda:None)
    orig_exec=e.execute
    def exec_then_teardown_cb(item):
        res=orig_exec(item)
        cb_thread.start()
        assert cb_entered.wait(2)
        return res
    e.execute=exec_then_teardown_cb
    # Use a 0.25s effective stop window via _effective_stop_deadline so test finishes fast.
    orig_eff=RealEngine._effective_stop_deadline
    def short_eff(self):
        ev=getattr(getattr(self,'session',None),'stop_event',None)
        if ev is not None and ev.is_set() and getattr(ev,'_stopped_at',None) is not None:
            return ev._stopped_at+0.25
        return orig_eff(self)
    monkeypatch.setattr(RealEngine,'_effective_stop_deadline',short_eff)
    def late_remove(sid):
        # Return 0.055s AFTER the shared stop deadline (0.25s after api.stop())!
        target=api._stop._stopped_at+0.305
        rem=target-real_time.monotonic()
        if rem>0: real_time.sleep(rem)
    e.tasker=types.SimpleNamespace(
        add_context_sink=lambda s: 55,
        remove_context_sink=late_remove,
        post_task=post_task,
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    def stop_during_teardown():
        # Wait until _engine is cleared to None (teardown in try_close waiting for callback!).
        deadline_w=real_time.monotonic()+2.0
        while (not cb_entered.is_set() or api._engine is not None) and real_time.monotonic()<deadline_w:
            real_time.sleep(0.005)
        assert api._engine is None
        api.stop()
        real_time.sleep(0.08)
        cb_release.set()
    st=threading.Thread(target=stop_during_teardown,daemon=True); st.start()
    task_id='mail' if kind=='mail_receipt_sink' else 'rice'
    first=json.loads(api.run(ROOT,'unused',b,json.dumps({'tasks':[task_id]}),str(tmp_path)))
    st.join(2); cb_thread.join(2)
    assert first['state']=='failed' and quarantined==[e]
    if kind=='primary_sink': assert e.sink_id==10
    else: assert len(e._retained_sinks)==1 and e._retained_sinks[0][0]==55


def test_bounded_rejects_late_job_done_completion_after_deadline(monkeypatch):
    import sys, types, time as real_time
    import ninja_daily
    RealEngine=runtime.Engine
    tasks_posted=[]
    class FastDoneJob:
        done=True; succeeded=True
        def get(self): return None
    class LateConnJob:
        succeeded=True
        @property
        def done(self):
            real_time.sleep(0.14)
            return True
    class FakeResource:
        def register_custom_recognition(self,name,cb): return True
        def register_custom_action(self,name,cb): return True
        def post_bundle(self,path): return FastDoneJob()
    class FakeCustomController:
        def set_screenshot_use_raw_size(self,v): return True
        def post_connection(self): return LateConnJob()
    class FakeTasker:
        def bind(self,r,c): return True
        def add_context_sink(self,sink): return 10
        def post_task(self,*a,**kw):
            tasks_posted.append(a)
            return FastDoneJob()
        def post_stop(self): return FastDoneJob()
    class DummyAction:
        RunResult=staticmethod(lambda success=True: types.SimpleNamespace(success=success))
    class DummyCount:
        @staticmethod
        def reset_count(): pass
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.resource',types.SimpleNamespace(Resource=FakeResource))
    monkeypatch.setitem(sys.modules,'maa.tasker',types.SimpleNamespace(Tasker=FakeTasker))
    monkeypatch.setitem(sys.modules,'maa.controller',types.SimpleNamespace(CustomController=FakeCustomController))
    monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=object))
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=DummyAction))
    monkeypatch.setitem(sys.modules,'maa.custom_recognition',types.SimpleNamespace(CustomRecognition=type('CR',(),{'AnalyzeResult':staticmethod(lambda **kw: types.SimpleNamespace(**kw))})))
    monkeypatch.setitem(sys.modules,'maa.define',types.SimpleNamespace(OCRResult=object))
    registry=types.SimpleNamespace(recognitions={'Count':DummyCount},actions={'ResetCount':DummyAction})
    monkeypatch.setitem(sys.modules,'mr3a_registry',types.SimpleNamespace(Registry=registry))
    upstream=types.SimpleNamespace(Count=DummyCount)
    monkeypatch.setitem(sys.modules,'ninja_daily.upstream_callbacks',upstream)
    monkeypatch.setattr(ninja_daily,'upstream_callbacks',upstream,raising=False)
    monkeypatch.setattr(runtime,'load_native',lambda *a,**kw: '5.12.2')
    orig_await=RealEngine._await_init_job
    monkeypatch.setattr(RealEngine,'_await_init_job',lambda self,job,seconds: orig_await(self,job,0.08 if seconds==5 else seconds))
    # Force caller wait to wake up slightly AFTER probe finishes at 0.14s (> 0.08s deadline)!
    orig_wait=threading.Event.wait
    def delayed_wait(self,timeout=None):
        if timeout is not None and 0<timeout<=0.05:
            real_time.sleep(0.18)
        return orig_wait(self,timeout)
    monkeypatch.setattr(threading.Event,'wait',delayed_wait)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    res=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["rice"]}'))
    assert res['state']=='failed' and '超时' in res['message'] and tasks_posted==[]


def test_diagnose_teardown_quarantine_reports_failed_on_first_call(monkeypatch):
    import sys, types, time as real_time
    import numpy as np
    RealEngine=runtime.Engine
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.pipeline',types.SimpleNamespace(JTemplateMatch=lambda **kw: kw))
    stop_entered=threading.Event()
    release_stop=threading.Event()
    class TriggerStopThenReturnNodes:
        @property
        def nodes(self):
            api.stop()
            assert stop_entered.wait(1.0)
            return [types.SimpleNamespace(recognition=types.SimpleNamespace(hit=True))]
    class Job:
        done=True; succeeded=True
        def get(self): return TriggerStopThenReturnNodes()
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e.version='5.12.2'
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=api._stop)
    e.session.viewport=Viewport.resolve(1280,720)
    e.session.capture=lambda diagnostic=False: np.ones((720,1280,3),dtype='uint8')
    e.resource=types.SimpleNamespace(get_node_data=lambda name: {'recognition':{'param':{}}})
    def blocking_post_stop():
        stop_entered.set()
        release_stop.wait(10)
        return HungJob()
    e.tasker=types.SimpleNamespace(post_recognition=lambda *a,**kw: Job(),post_stop=blocking_post_stop)
    def short_stamp(self):
        if getattr(self,'_stop_deadline',None) is None:
            self._stop_deadline=real_time.monotonic()+0.20
    monkeypatch.setattr(RealEngine,'_stamp_stop_deadline_locked',short_stamp)
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    first=json.loads(api.diagnose(ROOT,'unused',b))
    assert first['state']=='failed' and first['home_recognized'] is False
    assert quarantined==[e]
    second=json.loads(api.diagnose(ROOT,'unused',b))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    release_stop.set()


@pytest.mark.parametrize('path',['mail_real_init','call_native_bounded','post_native_job'])
def test_backend_cached_exception_raised_during_wait_frees_engine_and_session_without_gc(monkeypatch,tmp_path,path):
    import gc, sys, types, weakref
    import ninja_daily
    RealEngine=runtime.Engine
    # Hold the exact OSError instance alive in backend cache for the entire test!
    backend_cached=[OSError('backend persistent error')]
    if path=='mail_real_init':
        removed=[]; refs=[]
        class FakeDoneJob:
            done=True; succeeded=True
            def get(self): return None
        class CachedErrJob:
            def __init__(self): self.calls=0
            succeeded=False
            status=types.SimpleNamespace(done=False,pending=False,running=False)
            def get(self): return None
            @property
            def done(self):
                self.calls+=1
                if self.calls==1: raise backend_cached[0]
                return True
        class FakeResource:
            def __init__(self): self._r={}; self._a={}
            def register_custom_recognition(self,name,cb): self._r[name]=cb; return True
            def register_custom_action(self,name,cb): self._a[name]=cb; return True
            def post_bundle(self,path): return FakeDoneJob()
        class FakeCustomController:
            def set_screenshot_use_raw_size(self,v): return True
            def post_connection(self): return FakeDoneJob()
        class FakeTasker:
            def __init__(self): self._sinks={}; self._next_id=1
            def bind(self,r,c): self._r=r; self._c=c; return True
            def add_context_sink(self,sink):
                sid=self._next_id; self._next_id+=1
                self._sinks[sid]=sink
                return sid
            def remove_context_sink(self,sid):
                removed.append(sid); self._sinks.pop(sid)
            def post_task(self,*a,**kw): return CachedErrJob()
            def post_stop(self): return FakeDoneJob()
        class DummyAction:
            RunResult=staticmethod(lambda success=True: types.SimpleNamespace(success=success))
        class DummyCount:
            @staticmethod
            def reset_count(): pass
        maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
        monkeypatch.setitem(sys.modules,'maa',maa_pkg)
        monkeypatch.setitem(sys.modules,'maa.resource',types.SimpleNamespace(Resource=FakeResource))
        monkeypatch.setitem(sys.modules,'maa.tasker',types.SimpleNamespace(Tasker=FakeTasker))
        monkeypatch.setitem(sys.modules,'maa.controller',types.SimpleNamespace(CustomController=FakeCustomController))
        monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=object))
        monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=DummyAction))
        monkeypatch.setitem(sys.modules,'maa.custom_recognition',types.SimpleNamespace(CustomRecognition=type('CR',(),{'AnalyzeResult':staticmethod(lambda **kw: types.SimpleNamespace(**kw))})))
        monkeypatch.setitem(sys.modules,'maa.define',types.SimpleNamespace(OCRResult=object))
        registry=types.SimpleNamespace(recognitions={'Count':DummyCount},actions={'ResetCount':DummyAction})
        monkeypatch.setitem(sys.modules,'mr3a_registry',types.SimpleNamespace(Registry=registry))
        upstream=types.SimpleNamespace(Count=DummyCount)
        monkeypatch.setitem(sys.modules,'ninja_daily.upstream_callbacks',upstream)
        monkeypatch.setattr(ninja_daily,'upstream_callbacks',upstream,raising=False)
        monkeypatch.setattr(runtime,'load_native',lambda *a,**kw: '5.12.2')
        def tracked_engine(*a,**kw):
            eng=RealEngine(*a,**kw)
            refs.append((weakref.ref(eng),weakref.ref(eng.session)))
            return eng
        monkeypatch.setattr(runtime,'Engine',tracked_engine)
        quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
        gc.disable()
        try:
            res=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["mail"]}',str(tmp_path)))
            assert res['state']=='failed' and quarantined==[] and removed==[1,2]
            assert backend_cached[0].__traceback__ is None
            assert refs[0][0]() is None and refs[0][1]() is None
        finally:
            gc.enable()
        return
    e=RealEngine.__new__(RealEngine)
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(Bridge(),stop_event=threading.Event())
    e._attach_session_guards()
    eref=weakref.ref(e); sref=weakref.ref(e.session)
    gc.disable()
    try:
        if path=='call_native_bounded':
            with pytest.raises(OSError,match='backend persistent error'):
                e._call_native_bounded(lambda: (_ for _ in ()).throw(backend_cached[0]),allow_after_stop=True,default=None,timeout=5)
        else:
            assert e._begin_post_task() is None
            with pytest.raises(OSError,match='backend persistent error'):
                e._post_native_job(lambda: (_ for _ in ()).throw(backend_cached[0]),timeout=5)
        e.release_sink()
        del e
        assert backend_cached[0].__traceback__ is None
        assert eref() is None and sref() is None
    finally:
        gc.enable()


def test_stop_timestamp_older_than_60s_on_same_clock_expires_immediately(monkeypatch):
    RealEngine=runtime.Engine
    now=[100.0]
    clock=lambda: now[0]
    monkeypatch.setattr(api.time,'monotonic',clock)
    monkeypatch.setattr(runtime.time,'monotonic',clock)
    api._stop.clear()
    api._stop._stopped_at=None; api._stop._stopped_clock=None
    api.stop()
    assert api._stop._stopped_at==100.0
    # Simulate wait thread waking 61 seconds later on the same monotonic clock!
    now[0]=161.0
    e=RealEngine.__new__(RealEngine)
    e._stop_lock=threading.RLock(); e._stop_deadline=None
    e.session=BridgeSession(Bridge(),stop_event=api._stop)
    with e._stop_lock:
        e._stamp_stop_deadline_locked()
    assert e._stop_deadline==105.0
    assert e._effective_stop_deadline()==105.0
    assert e._remaining_drain_budget(5)==0.0


def test_wait_drain_with_snapshot_respects_deadline_across_slow_thread_start(monkeypatch):
    import time as real_time
    RealEngine=runtime.Engine
    release=threading.Event()
    class BlockingStopJob:
        @property
        def done(self):
            release.wait(10)
            return False
    e=RealEngine.__new__(RealEngine)
    e._active_job=None; e._stop_job=BlockingStopJob(); e._stop_lock=threading.RLock()
    e._stop_posted=True; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.session=BridgeSession(Bridge(),stop_event=threading.Event())
    orig_start=threading.Thread.start
    def slow_drain_start(self):
        orig_start(self)
        if self.name=='maa-drain-check':
            real_time.sleep(0.14)
    monkeypatch.setattr(threading.Thread,'start',slow_drain_start)
    started=real_time.monotonic()
    ok,snap=e._wait_drain_with_snapshot(None,0.22)
    elapsed=real_time.monotonic()-started
    assert ok is False and snap is None and e._native_job_undrained is True
    # Must NOT overshoot to 0.22 + 0.14 = 0.36s; wall time stays bounded near 0.22s!
    assert elapsed<0.31
    release.set()


def test_rejected_second_run_never_reopens_quarantined_engine_gestures(monkeypatch):
    import types, time as real_time
    RealEngine=runtime.Engine
    e=RealEngine.__new__(RealEngine); b=Bridge()
    b.capture=lambda: b'fake'
    b.releaseCapture=lambda: None
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=api._stop)
    e.session.viewport=Viewport.resolve(1280,720)
    e.session.frame_at=e.session.clock()
    cb_entered=threading.Event()
    cb_release=threading.Event()
    cb_actions=[]
    def stale_callback():
        with e.session.track_callback():
            cb_entered.set()
            cb_release.wait(5)
            # After quarantine and a rejected 2nd api.run(), old session MUST reject capture & tap!
            e.session.frame_at=e.session.clock()
            cb_actions.append(('capture',e.session.capture()))
            cb_actions.append(('click',e.session.click(640,360)))
    cb_thread=threading.Thread(target=stale_callback,daemon=True)
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: types.SimpleNamespace(done=True,succeeded=True,get=lambda:None),
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    orig_exec=e.execute
    def exec_then_cb(item):
        res=orig_exec(item)
        cb_thread.start()
        assert cb_entered.wait(2)
        return res
    e.execute=exec_then_cb
    orig_eff=RealEngine._effective_stop_deadline
    def short_eff(self):
        ev=getattr(getattr(self,'session',None),'stop_event',None)
        if ev is not None and ev.is_set() and getattr(ev,'_stopped_at',None) is not None:
            return ev._stopped_at+0.12
        return orig_eff(self)
    monkeypatch.setattr(RealEngine,'_effective_stop_deadline',short_eff)
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    def trigger_stop_after_clear():
        dl=real_time.monotonic()+2.0
        while (not cb_entered.is_set() or api._engine is not None) and real_time.monotonic()<dl:
            real_time.sleep(0.005)
        api.stop()
    st=threading.Thread(target=trigger_stop_after_clear,daemon=True); st.start()
    r1=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    st.join(2)
    assert r1['state']=='failed' and quarantined==[e]
    assert e.session._gesture_blocked.is_set() is True
    # Rejected 2nd run must NOT clear _stop or reopen old quarantined session!
    r2=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    assert r2['state']=='failed' and '先前引擎未停止' in r2['message']
    assert api._stop.is_set() is True
    cb_release.set()
    cb_thread.join(2)
    assert cb_actions==[('capture',None),('click',False)]
    assert b.actions==[]


def test_legacy_no_lock_try_close_rejects_expired_stop_deadline_during_diagnose(monkeypatch):
    RealEngine=runtime.Engine
    now=[100.0]
    clock=lambda: now[0]
    monkeypatch.setattr(api.time,'monotonic',clock)
    monkeypatch.setattr(runtime.time,'monotonic',clock)
    e=RealEngine.__new__(RealEngine); b=Bridge()
    # Explicitly NO _stop_lock (legacy branch)!
    e._active_job=None; e._stop_job=None; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]
    e.session=BridgeSession(b,stop_event=api._stop)
    def diag_stop_and_expire():
        api.stop()  # stamps _stopped_at=100.0 -> effective deadline 105.0
        now[0]=161.0  # clock jumped past deadline!
        e.session._inflight_callbacks=1  # controller callback still in flight!
        return dict(version='5.12.2',resource_loaded=True,screenshot=True,home_recognized=True)
    e.diagnose=diag_stop_and_expire
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    res=json.loads(api.diagnose(ROOT,'unused',b))
    assert res['state']=='failed' and res['home_recognized'] is False
    assert quarantined==[e] and e._native_job_undrained is True


@pytest.mark.parametrize('path',['call_native_bounded','post_native_job','mail_add_sink_swallowed'])
def test_cached_oserror_with_filename_frees_engine_and_session_without_gc(monkeypatch,tmp_path,path):
    import gc, sys, types, weakref
    import ninja_daily
    RealEngine=runtime.Engine
    # OSError with filename: .args drops 'native.dat', testing full copy-clone & detach!
    backend_cached=[OSError(5,'read failed','native.dat')]
    if path=='mail_add_sink_swallowed':
        removed=[]; refs=[]; add_calls=[0]
        class FakeDoneJob:
            done=True; succeeded=True
            def get(self): return None
        class FakeResource:
            def __init__(self): self._r={}; self._a={}
            def register_custom_recognition(self,name,cb): self._r[name]=cb; return True
            def register_custom_action(self,name,cb): self._a[name]=cb; return True
            def post_bundle(self,path): return FakeDoneJob()
        class FakeCustomController:
            def set_screenshot_use_raw_size(self,v): return True
            def post_connection(self): return FakeDoneJob()
        class FakeTasker:
            def __init__(self): self._sinks={}
            def bind(self,r,c): self._r=r; self._c=c; return True
            def add_context_sink(self,sink):
                add_calls[0]+=1
                if add_calls[0]==2:
                    raise backend_cached[0]
                self._sinks[1]=sink
                return 1
            def remove_context_sink(self,sid):
                removed.append(sid); self._sinks.pop(sid)
            def post_task(self,*a,**kw): return FakeDoneJob()
            def post_stop(self): return FakeDoneJob()
        class DummyAction:
            RunResult=staticmethod(lambda success=True: types.SimpleNamespace(success=success))
        class DummyCount:
            @staticmethod
            def reset_count(): pass
        maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
        monkeypatch.setitem(sys.modules,'maa',maa_pkg)
        monkeypatch.setitem(sys.modules,'maa.resource',types.SimpleNamespace(Resource=FakeResource))
        monkeypatch.setitem(sys.modules,'maa.tasker',types.SimpleNamespace(Tasker=FakeTasker))
        monkeypatch.setitem(sys.modules,'maa.controller',types.SimpleNamespace(CustomController=FakeCustomController))
        monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=object))
        monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=DummyAction))
        monkeypatch.setitem(sys.modules,'maa.custom_recognition',types.SimpleNamespace(CustomRecognition=type('CR',(),{'AnalyzeResult':staticmethod(lambda **kw: types.SimpleNamespace(**kw))})))
        monkeypatch.setitem(sys.modules,'maa.define',types.SimpleNamespace(OCRResult=object))
        registry=types.SimpleNamespace(recognitions={'Count':DummyCount},actions={'ResetCount':DummyAction})
        monkeypatch.setitem(sys.modules,'mr3a_registry',types.SimpleNamespace(Registry=registry))
        upstream=types.SimpleNamespace(Count=DummyCount)
        monkeypatch.setitem(sys.modules,'ninja_daily.upstream_callbacks',upstream)
        monkeypatch.setattr(ninja_daily,'upstream_callbacks',upstream,raising=False)
        monkeypatch.setattr(runtime,'load_native',lambda *a,**kw: '5.12.2')
        def tracked_engine(*a,**kw):
            eng=RealEngine(*a,**kw)
            refs.append((weakref.ref(eng),weakref.ref(eng.session)))
            return eng
        monkeypatch.setattr(runtime,'Engine',tracked_engine)
        quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
        gc.disable()
        try:
            res=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["mail"]}',str(tmp_path)))
            assert res['state']=='finished' and quarantined==[] and removed==[1]
            assert backend_cached[0].__traceback__ is None
            assert refs[0][0]() is None and refs[0][1]() is None
        finally:
            gc.enable()
        return
    e=RealEngine.__new__(RealEngine)
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(Bridge(),stop_event=threading.Event())
    e._attach_session_guards()
    eref=weakref.ref(e); sref=weakref.ref(e.session)
    gc.disable()
    try:
        if path=='call_native_bounded':
            with pytest.raises(OSError) as ei:
                e._call_native_bounded(lambda: (_ for _ in ()).throw(backend_cached[0]),allow_after_stop=True,default=None,timeout=5)
        else:
            assert e._begin_post_task() is None
            with pytest.raises(OSError) as ei:
                e._post_native_job(lambda: (_ for _ in ()).throw(backend_cached[0]),timeout=5)
        assert ei.value is not backend_cached[0] and ei.value.filename=='native.dat'
        e.release_sink()
        del e, ei
        assert backend_cached[0].__traceback__ is None
        assert eref() is None and sref() is None
    finally:
        gc.enable()


def test_concurrent_api_stop_never_overwrites_first_stop_timestamp(monkeypatch):
    RealEngine=runtime.Engine
    now=[100.0]
    clock=lambda: now[0]
    monkeypatch.setattr(api.time,'monotonic',clock)
    monkeypatch.setattr(runtime.time,'monotonic',clock)
    api._clear_stop_state()
    barrier=threading.Barrier(2)
    def stopper_first():
        barrier.wait(2)
        api.stop()
    def stopper_second():
        barrier.wait(2)
        with api._stop_state_lock:
            now[0]=161.0
        api.stop()
    # Deterministic ordering: first stop acquires lock at 100.0, then clock jumps to 161.0 and 2nd stop runs.
    api.stop()
    assert api._stop._stopped_at==100.0
    now[0]=161.0
    api.stop()
    assert api._stop._stopped_at==100.0
    # Also test lock-contended simultaneous threads: lock serializes timestamp + set() atomically.
    api._clear_stop_state()
    now[0]=100.0
    t1=threading.Thread(target=stopper_first,daemon=True)
    t2=threading.Thread(target=stopper_second,daemon=True)
    t1.start(); t2.start()
    t1.join(2); t2.join(2)
    e=RealEngine.__new__(RealEngine)
    e._stop_lock=threading.RLock(); e._stop_deadline=None
    e.session=BridgeSession(Bridge(),stop_event=api._stop)
    # Whichever won first set _stopped_at atomically before setting _stop, and subsequent stops cannot overwrite it!
    recorded=api._stop._stopped_at
    now[0]=recorded+61.0
    api.stop()
    assert api._stop._stopped_at==recorded
    assert e._effective_stop_deadline()==recorded+5.0


def test_blocked_is_game_foreground_callback_rejects_capture_and_tap_after_quarantine(monkeypatch):
    import types, time as real_time
    import cv2, numpy as np
    RealEngine=runtime.Engine
    ok_enc,buf=cv2.imencode('.png',np.full((720,1280,3),128,dtype=np.uint8))
    assert ok_enc
    png_bytes=buf.tobytes()
    fg_entered=threading.Event()
    fg_release=threading.Event()
    block_fg=[False]
    class BlockingFgBridge(Bridge):
        def isGameForeground(self):
            if block_fg[0]:
                fg_entered.set()
                fg_release.wait(5)
            return True
        def capture(self): return png_bytes
        def releaseCapture(self): pass
    e=RealEngine.__new__(RealEngine); b=BlockingFgBridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=api._stop)
    e.session.viewport=Viewport.resolve(1280,720)
    e.session.frame_at=e.session.clock()
    cb_results=[]
    def stale_cb():
        with e.session.track_callback():
            block_fg[0]=True
            # Both capture() and click() enter isGameForeground() BEFORE stop/quarantine!
            cb_results.append(('capture',e.session.capture()))
            e.session.failure=''
            e.session.frame_at=e.session.clock()
            cb_results.append(('click',e.session.click(640,360)))
    cb_thread=threading.Thread(target=stale_cb,daemon=True)
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: types.SimpleNamespace(done=True,succeeded=True,get=lambda:None),
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    orig_exec=e.execute
    def exec_then_fg_cb(item):
        res=orig_exec(item)
        cb_thread.start()
        assert fg_entered.wait(2)
        return res
    e.execute=exec_then_fg_cb
    orig_eff=RealEngine._effective_stop_deadline
    def short_eff(self):
        ev=getattr(getattr(self,'session',None),'stop_event',None)
        if ev is not None and ev.is_set() and getattr(ev,'_stopped_at',None) is not None:
            return ev._stopped_at+0.12
        return orig_eff(self)
    monkeypatch.setattr(RealEngine,'_effective_stop_deadline',short_eff)
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    def trigger():
        dl=real_time.monotonic()+2.0
        while (not fg_entered.is_set() or api._engine is not None) and real_time.monotonic()<dl:
            real_time.sleep(0.005)
        api.stop()
    st=threading.Thread(target=trigger,daemon=True); st.start()
    r1=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    st.join(2)
    assert r1['state']=='failed' and quarantined==[e]
    r2=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    assert r2['state']=='failed' and '先前引擎未停止' in r2['message'] and api._stop.is_set()
    fg_release.set()
    cb_thread.join(2)
    assert cb_results==[('capture',None),('click',False)]
    assert b.actions==[]


def test_drain_with_small_remaining_budget_and_slow_thread_start_never_exceeds_deadline(monkeypatch):
    import time as real_time
    RealEngine=runtime.Engine
    release=threading.Event()
    class BlockingStopJob:
        @property
        def done(self):
            release.wait(10)
            return False
    e=RealEngine.__new__(RealEngine)
    e._active_job=None; e._stop_job=BlockingStopJob(); e._stop_lock=threading.RLock()
    e._stop_posted=True; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=real_time.monotonic()+0.15
    e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.session=BridgeSession(Bridge(),stop_event=threading.Event())
    orig_start=threading.Thread.start
    def delayed_start(self):
        if self.name=='maa-drain-check':
            real_time.sleep(0.50)
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',delayed_start)
    started=real_time.monotonic()
    ok,snap=e._wait_drain_with_snapshot(None,0.15)
    elapsed=real_time.monotonic()-started
    assert ok is False and snap is None and e._native_job_undrained is True
    # Must exit right at the 0.15s deadline — NEVER wait for the 0.50s Thread.start() delay!
    assert elapsed<0.28
    release.set()


def test_legacy_no_lock_try_close_bounds_blocking_done_read_before_deadline(monkeypatch):
    import time as real_time
    RealEngine=runtime.Engine
    now=[100.0]
    clock=lambda: now[0]
    monkeypatch.setattr(api.time,'monotonic',clock)
    monkeypatch.setattr(runtime.time,'monotonic',clock)
    done_entered=threading.Event()
    done_release=threading.Event()
    class BlockingDoneStopJob:
        @property
        def done(self):
            done_entered.set()
            done_release.wait(10)
            return False
    e=RealEngine.__new__(RealEngine); b=Bridge()
    # Explicitly NO _stop_lock (legacy branch)!
    e._active_job=None; e._stop_job=BlockingDoneStopJob(); e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]
    e.session=BridgeSession(b,stop_event=api._stop)
    def diag_stop_at_100_close_at_104():
        api.stop()  # stamps _stopped_at=100.0 -> effective deadline 105.0
        now[0]=104.0
        return dict(version='5.12.2',resource_loaded=True,screenshot=True,home_recognized=True)
    e.diagnose=diag_stop_at_100_close_at_104
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    def advance_clock_past_deadline():
        assert done_entered.wait(2)
        now[0]=106.0
    adv=threading.Thread(target=advance_clock_past_deadline,daemon=True); adv.start()
    first=json.loads(api.diagnose(ROOT,'unused',b))
    adv.join(2)
    assert first['state']=='failed' and quarantined==[e] and e._native_job_undrained is True
    # While BlockingDoneStopJob.done is STILL blocked, 2nd diagnose MUST see quarantine, NOT 'busy'!
    second=json.loads(api.diagnose(ROOT,'unused',b))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    done_release.set()


def test_receipt_observer_valid_cached_oserror_with_cause_frees_without_gc(monkeypatch,tmp_path):
    import gc, sys, types, weakref
    import ninja_daily
    RealEngine=runtime.Engine
    # Pre-cached OSError with a chained __cause__ raised from observer.valid() -> session.ready()!
    cached_cause=ValueError('root cause')
    cached_err=OSError(5,'bridge valid failed','native.dat')
    cached_err.__cause__=cached_cause
    refs=[]; fail_ready=[True]
    class FakeDoneJob:
        done=True; succeeded=True
        def get(self): return None
    class FakeResource:
        def __init__(self): self._r={}; self._a={}
        def register_custom_recognition(self,name,cb): self._r[name]=cb; return True
        def register_custom_action(self,name,cb): self._a[name]=cb; return True
        def post_bundle(self,path): return FakeDoneJob()
    class FakeCustomController:
        def set_screenshot_use_raw_size(self,v): return True
        def post_connection(self): return FakeDoneJob()
    class FakeTasker:
        def __init__(self): self._sinks={}
        def bind(self,r,c): self._r=r; self._c=c; return True
        def add_context_sink(self,sink): self._sinks[1]=sink; return 1
        def remove_context_sink(self,sid): self._sinks.pop(sid)
        def post_task(self,*a,**kw): return FakeDoneJob()
        def post_stop(self): return FakeDoneJob()
    class CauseBridge(Bridge):
        def isReady(self):
            if fail_ready[0]:
                fail_ready[0]=False
                try: raise cached_cause
                except ValueError: raise cached_err from cached_cause
            return True
    class DummyAction:
        RunResult=staticmethod(lambda success=True: types.SimpleNamespace(success=success))
    class DummyCount:
        @staticmethod
        def reset_count(): pass
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.resource',types.SimpleNamespace(Resource=FakeResource))
    monkeypatch.setitem(sys.modules,'maa.tasker',types.SimpleNamespace(Tasker=FakeTasker))
    monkeypatch.setitem(sys.modules,'maa.controller',types.SimpleNamespace(CustomController=FakeCustomController))
    monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=object))
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=DummyAction))
    monkeypatch.setitem(sys.modules,'maa.custom_recognition',types.SimpleNamespace(CustomRecognition=type('CR',(),{'AnalyzeResult':staticmethod(lambda **kw: types.SimpleNamespace(**kw))})))
    monkeypatch.setitem(sys.modules,'maa.define',types.SimpleNamespace(OCRResult=object))
    registry=types.SimpleNamespace(recognitions={'Count':DummyCount},actions={'ResetCount':DummyAction})
    monkeypatch.setitem(sys.modules,'mr3a_registry',types.SimpleNamespace(Registry=registry))
    upstream=types.SimpleNamespace(Count=DummyCount)
    monkeypatch.setitem(sys.modules,'ninja_daily.upstream_callbacks',upstream)
    monkeypatch.setattr(ninja_daily,'upstream_callbacks',upstream,raising=False)
    monkeypatch.setattr(runtime,'load_native',lambda *a,**kw: '5.12.2')
    def tracked_engine(*a,**kw):
        eng=RealEngine(*a,**kw)
        refs.append((weakref.ref(eng),weakref.ref(eng.session)))
        return eng
    monkeypatch.setattr(runtime,'Engine',tracked_engine)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    gc.disable()
    try:
        res=json.loads(api.run(ROOT,'unused',CauseBridge(),'{"tasks":["mail"]}',str(tmp_path)))
        assert res['state']=='finished' and quarantined==[]
        assert cached_err.__traceback__ is None and cached_cause.__traceback__ is None
        assert refs[0][0]() is None and refs[0][1]() is None
    finally:
        gc.enable()


def test_clone_detached_exc_preserves_windows_winerror_and_filenames():
    import sys
    if sys.platform=='win32':
        orig=OSError(5,'read failed','native.dat',5,'target.dat')
    else:
        orig=OSError(5,'read failed','native.dat')
    try:
        raise orig
    except OSError as exc:
        cloned=runtime._clone_detached_exc(exc)
    assert cloned is not orig and type(cloned) is type(orig)
    assert str(cloned)==str(orig)
    assert cloned.filename=='native.dat'
    if sys.platform=='win32':
        assert cloned.winerror==5 and cloned.filename2=='target.dat'
    assert orig.__traceback__ is None and cloned.__traceback__ is None


def test_separate_threads_blocked_in_final_is_stopped_reject_capture_and_tap_after_quarantine(monkeypatch):
    import types, time as real_time
    import cv2, numpy as np
    RealEngine=runtime.Engine
    ok_enc,buf=cv2.imencode('.png',np.full((720,1280,3),128,dtype=np.uint8))
    assert ok_enc
    png_bytes=buf.tobytes()
    cap_in_stopped=threading.Event()
    click_in_stopped=threading.Event()
    release_stopped=threading.Event()
    cap_tid=[None]; click_tid=[None]
    cap_calls=[0]; click_calls=[0]
    class BlockingStoppedBridge(Bridge):
        def isStopped(self):
            tid=threading.get_ident()
            if tid==cap_tid[0]:
                cap_calls[0]+=1
                # Block inside the 2nd isStopped() call (after isGameForeground() returned)!
                if cap_calls[0]==2:
                    cap_in_stopped.set()
                    release_stopped.wait(5)
                    return False  # stale False read before quarantine!
            elif tid==click_tid[0]:
                click_calls[0]+=1
                # Block inside the 2nd isStopped() of the first ready(True) (after isGameForeground())!
                if click_calls[0]==2:
                    click_in_stopped.set()
                    release_stopped.wait(5)
                    return False
            return False
        def capture(self): return png_bytes
        def releaseCapture(self): pass
    e=RealEngine.__new__(RealEngine); b=BlockingStoppedBridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=api._stop)
    e.session.viewport=Viewport.resolve(1280,720)
    e.session.frame_at=e.session.clock()
    cap_out=[]; click_out=[]
    def run_cap():
        cap_tid[0]=threading.get_ident()
        with e.session.track_callback():
            cap_out.append(e.session.capture())
    def run_click():
        click_tid[0]=threading.get_ident()
        with e.session.track_callback():
            click_out.append(e.session.click(640,360))
    t_cap=threading.Thread(target=run_cap,daemon=True)
    t_click=threading.Thread(target=run_click,daemon=True)
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: types.SimpleNamespace(done=True,succeeded=True,get=lambda:None),
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    orig_exec=e.execute
    def exec_then_block_both(item):
        res=orig_exec(item)
        t_cap.start(); t_click.start()
        assert cap_in_stopped.wait(2) and click_in_stopped.wait(2)
        return res
    e.execute=exec_then_block_both
    orig_eff=RealEngine._effective_stop_deadline
    def short_eff(self):
        ev=getattr(getattr(self,'session',None),'stop_event',None)
        if ev is not None and ev.is_set() and getattr(ev,'_stopped_at',None) is not None:
            return ev._stopped_at+0.12
        return orig_eff(self)
    monkeypatch.setattr(RealEngine,'_effective_stop_deadline',short_eff)
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    def trigger():
        dl=real_time.monotonic()+2.0
        while (not cap_in_stopped.is_set() or api._engine is not None) and real_time.monotonic()<dl:
            real_time.sleep(0.005)
        api.stop()
    st=threading.Thread(target=trigger,daemon=True); st.start()
    r1=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    st.join(2)
    assert r1['state']=='failed' and quarantined==[e]
    r2=json.loads(api.diagnose(ROOT,'unused',b))
    assert r2['state']=='failed' and '先前引擎未停止' in r2['message']
    release_stopped.set()
    t_cap.join(2); t_click.join(2)
    assert cap_out==[None] and click_out==[False] and b.actions==[]


@pytest.mark.parametrize('target_thread',['maa-exec-probe','maa-job-probe'])
def test_hung_thread_start_on_probes_never_blocks_operation_lock(monkeypatch,target_thread):
    import sys, types, time as real_time
    import numpy as np
    RealEngine=runtime.Engine
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.pipeline',types.SimpleNamespace(JTemplateMatch=lambda **kw: kw))
    start_entered=threading.Event()
    release_start=threading.Event()
    orig_start=threading.Thread.start
    def hung_probe_start(self):
        if self.name==target_thread:
            start_entered.set()
            release_start.wait(10)
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',hung_probe_start)
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e.version='5.12.2'
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=api._stop)
    e.session.viewport=Viewport.resolve(1280,720)
    e.session.capture=lambda diagnostic=False: np.ones((720,1280,3),dtype='uint8')
    e.resource=types.SimpleNamespace(get_node_data=lambda name: {'recognition':{'param':{}}})
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: HungJob(),
        post_recognition=lambda *a,**kw: HungJob(),
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    def short_stamp(self):
        if getattr(self,'_stop_deadline',None) is None:
            self._stop_deadline=real_time.monotonic()+0.15
    monkeypatch.setattr(RealEngine,'_stamp_stop_deadline_locked',short_stamp)
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    def trigger():
        assert start_entered.wait(2)
        api.stop()
    st=threading.Thread(target=trigger,daemon=True); st.start()
    started=real_time.monotonic()
    if target_thread=='maa-exec-probe':
        first=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    else:
        first=json.loads(api.diagnose(ROOT,'unused',b))
    elapsed=real_time.monotonic()-started
    st.join(2)
    assert elapsed<1.5 and first['state']=='failed' and quarantined==[e]
    second=json.loads(api.diagnose(ROOT,'unused',b))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    release_start.set()


def test_quarantined_run_error_path_never_blocks_on_bridge_is_stopped(monkeypatch):
    import time as real_time
    blocked=threading.Event()
    called=[0]
    class BlockingStopBridge(Bridge):
        def isStopped(self):
            called[0]+=1
            blocked.wait(10)
            return True
    dummy_q=runtime.Engine.__new__(runtime.Engine)
    dummy_q._native_job_undrained=True
    monkeypatch.setattr(api,'_quarantined',[dummy_q])
    api.stop()
    started=real_time.monotonic()
    res=json.loads(api.run(ROOT,'unused',BlockingStopBridge(),'{"tasks":["rice"]}'))
    elapsed=real_time.monotonic()-started
    assert elapsed<0.5 and res['state']=='failed' and '先前引擎未停止' in res['message']
    assert called[0]==0
    # _operation is released immediately so next diagnose does NOT return 'busy'!
    diag=json.loads(api.diagnose(ROOT,'unused',BlockingStopBridge()))
    assert diag['state']=='failed' and '先前引擎未停止' in diag['message']
    blocked.set()


def test_legacy_no_lock_try_close_rejects_concurrent_blocking_post_stop_after_snapshot(monkeypatch):
    import types, time as real_time
    RealEngine=runtime.Engine
    stop_entered=threading.Event()
    release_stop=threading.Event()
    removed=[]
    e=RealEngine.__new__(RealEngine); b=Bridge()
    # Explicitly NO _stop_lock (legacy branch)!
    e._active_job=None; e._stop_job=None; e._stop_posted=False; e._stop_in_progress=False
    e._stop_finished=threading.Event(); e._native_job_undrained=False; e._closed=False
    e.sink=object(); e.sink_id=10; e._retained_sinks=[]
    e.session=BridgeSession(b,stop_event=api._stop)
    def blocking_post_stop():
        stop_entered.set()
        release_stop.wait(10)
        return HungJob()
    e.tasker=types.SimpleNamespace(
        post_stop=blocking_post_stop,
        remove_context_sink=lambda sid: removed.append(sid),
    )
    e.diagnose=lambda: dict(version='5.12.2',resource_loaded=True,screenshot=True,home_recognized=True)
    orig_wait=RealEngine._wait_drain_with_snapshot
    fired=[False]
    def wait_then_race_stop(self,job,seconds=5,*,deadline=None):
        ok,snap=orig_wait(self,job,min(seconds,0.12),deadline=deadline)
        if ok and not fired[0]:
            fired[0]=True
            # Concurrent stop enters blocking post_stop right AFTER drain snapshot returned!
            self.stop_async('race',grace=0)
            assert stop_entered.wait(2)
        return ok,snap
    orig_try_close=RealEngine.try_close
    monkeypatch.setattr(RealEngine,'_wait_drain_with_snapshot',wait_then_race_stop)
    monkeypatch.setattr(RealEngine,'try_close',lambda self,wait_seconds=5: orig_try_close(self,min(wait_seconds,0.15)))
    # Force legacy path past fast check using a done active job.
    e._active_job=types.SimpleNamespace(done=True)
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    first=json.loads(api.diagnose(ROOT,'unused',b))
    assert first['state']=='failed' and quarantined==[e]
    assert e._closed is False and e._stop_in_progress is True and removed==[]
    release_stop.set()


def test_post_task_thread_start_failure_releases_ops_and_does_not_quarantine(monkeypatch):
    import types
    RealEngine=runtime.Engine
    posted=[]
    orig_start=threading.Thread.start
    def fail_post_start(self):
        if self.name=='maa-post-job':
            raise RuntimeError("can't start new thread")
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',fail_post_start)
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=api._stop)
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: (posted.append(a),HungJob())[1],
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    res=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    assert res['state']=='failed' and "can't start new thread" in res['message']
    assert posted==[] and e._native_ops==0 and e._posting_ops==0 and quarantined==[]


def test_expired_deadline_skips_fixed_waits_in_bounded_finally_and_post_task_end(monkeypatch):
    import types
    RealEngine=runtime.Engine
    now=[106.0]
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    # 1) bounded() finally skips wait(0.05) when engine._stop_deadline (105.0) already expired!
    release=threading.Event()
    class BlockingJob:
        @property
        def done(self):
            release.wait(10)
            return False
    e=RealEngine.__new__(RealEngine)
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=True; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=105.0; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    stop_ev=threading.Event(); stop_ev.set()
    e.session=BridgeSession(Bridge(),stop_event=stop_ev)
    e._attach_session_guards()
    main_tid=threading.get_ident()
    waits=[]
    orig_wait=threading.Event.wait
    def spy_wait(self,timeout=None):
        if threading.get_ident()==main_tid and timeout is not None and timeout>0:
            waits.append(timeout)
        return orig_wait(self,timeout)
    monkeypatch.setattr(threading.Event,'wait',spy_wait)
    with pytest.raises(InterruptedError):
        runtime.bounded(BlockingJob(),20,e.session)
    assert waits==[]
    release.set()

    # 2) _post_native_job() budget<=0 with deferred stop skips deferred_done.wait(0.02)!
    e2=RealEngine.__new__(RealEngine)
    e2._active_job=None; e2._stop_job=None; e2._stop_lock=threading.RLock()
    e2._stop_posted=False; e2._stop_in_progress=False; e2._stop_finished=threading.Event()
    e2._stop_deadline=None; e2._native_ops=0; e2._posting_ops=0
    e2._native_ops_zero=threading.Event(); e2._native_ops_zero.set()
    e2._stop_deferred=False; e2._closed=False; e2._native_job_undrained=False
    e2.session=BridgeSession(Bridge(),stop_event=threading.Event())
    stop_rel=threading.Event()
    e2.tasker=types.SimpleNamespace(post_stop=lambda: (stop_rel.wait(10),HungJob())[1])
    assert e2._begin_post_task() is None
    e2._stop_deadline=105.0
    e2._stop_deferred=True
    waits.clear()
    with pytest.raises(RuntimeError,match='引擎未及时停止'):
        e2._post_native_job(lambda: HungJob(),timeout=20)
    assert waits==[] and e2._native_job_undrained is True
    stop_rel.set()


def test_cold_runtime_import_and_first_launch_never_sync_call_thread_start(monkeypatch):
    import importlib.util, time as real_time
    started_threads=[]
    release_start=threading.Event()
    orig_start=threading.Thread.start
    def block_all_thread_start(self):
        started_threads.append((threading.get_ident(),self.name))
        release_start.wait(10)
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',block_all_thread_start)
    main_tid=threading.get_ident()
    # Loading runtime.py fresh must NOT call Thread.start() at import time!
    spec=importlib.util.spec_from_file_location('ninja_daily._runtime_cold_test',runtime.__file__)
    fresh=importlib.util.module_from_spec(spec)
    fresh.__package__='ninja_daily'
    try:
        spec.loader.exec_module(fresh)
        assert started_threads==[]
        # First _start_daemon on fresh module also must NOT call Thread.start() on main thread!
        t0=real_time.monotonic()
        fresh._start_daemon(lambda: None,'maa-cold-probe')
        assert real_time.monotonic()-t0<0.5
        assert all(tid!=main_tid for tid,_ in started_threads)
    finally:
        release_start.set()


def test_legacy_no_lock_try_close_rejects_stop_entering_during_controller_drained_check(monkeypatch):
    import types
    RealEngine=runtime.Engine
    stop_entered=threading.Event()
    release_stop=threading.Event()
    removed=[]
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=types.SimpleNamespace(done=True)
    e._stop_job=None; e._stop_posted=False; e._stop_in_progress=False
    e._stop_finished=threading.Event(); e._native_job_undrained=False; e._closed=False
    e.sink=object(); e.sink_id=10; e._retained_sinks=[]
    e.session=BridgeSession(b,stop_event=api._stop)
    def blocking_post_stop():
        stop_entered.set()
        release_stop.wait(10)
        return HungJob()
    e.tasker=types.SimpleNamespace(
        post_stop=blocking_post_stop,
        remove_context_sink=lambda sid: removed.append(sid),
    )
    e.diagnose=lambda: dict(version='5.12.2',resource_loaded=True,screenshot=True,home_recognized=True)
    orig_ctrl=e._controller_drained
    fired=[False]
    def ctrl_then_race_stop():
        # Fire real api.stop() right during the post-snapshot _controller_drained() check!
        if e._active_job is not None and not fired[0]:
            # Only fire on the try_close() post-snapshot verification (when stack is try_close)
            import sys
            if sys._getframe(1).f_code.co_name=='try_close':
                fired[0]=True
                api._engine=e
                api.stop()
                api._engine=None
                assert stop_entered.wait(2)
        return orig_ctrl()
    e._controller_drained=ctrl_then_race_stop
    orig_try_close=RealEngine.try_close
    monkeypatch.setattr(RealEngine,'try_close',lambda self,wait_seconds=5: orig_try_close(self,min(wait_seconds,0.15)))
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    first=json.loads(api.diagnose(ROOT,'unused',b))
    assert fired[0] is True
    assert first['state']=='failed' and quarantined==[e]
    assert e._closed is False and e._stop_in_progress is True and removed==[]
    release_stop.set()


@pytest.mark.parametrize('mode',['exception_skip_completed','normal_exit'])
def test_quarantined_run_with_journal_never_calls_current_day_on_exception_or_normal_exit(monkeypatch,tmp_path,mode):
    import types, time as real_time
    from ninja_daily.journal import Journal
    RealEngine=runtime.Engine
    j=Journal(tmp_path)
    if mode=='exception_skip_completed':
        j.set_task_state('mail','completed')
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    day_blocked=threading.Event()
    release_day=threading.Event()
    orig_day=Journal.current_day
    def blocking_day_after_quarantine(self):
        if api._quarantined:
            day_blocked.set()
            release_day.wait(10)
        return orig_day(self)
    monkeypatch.setattr(Journal,'current_day',blocking_day_after_quarantine)
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None; e.tasker=None
    e.session=BridgeSession(b,stop_event=api._stop)
    def exec_task(item):
        api.stop()
        now[0]=106.0
        e._native_job_undrained=True
        if mode=='exception_skip_completed':
            raise RuntimeError('rice exploded')
        return dict(id=item['id'],name=item['name'],state='checked_unverified',reason='observed',evidence=[])
    e.execute=exec_task
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    req={'tasks':['mail','rice'],'skip_completed':True} if mode=='exception_skip_completed' else {'tasks':['rice']}
    started=real_time.perf_counter()
    first=json.loads(api.run(ROOT,'unused',b,json.dumps(req),str(tmp_path)))
    elapsed=real_time.perf_counter()-started
    assert elapsed<1.5 and first['state']=='failed' and quarantined==[e]
    assert not day_blocked.is_set()
    second=json.loads(api.diagnose(ROOT,'unused',b))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    release_day.set()


def test_quarantined_run_never_blocks_on_budget_ledger_lock_held_by_zombie_reserve(monkeypatch,tmp_path):
    import time as real_time
    from ninja_daily.journal import Journal
    RealEngine=runtime.Engine
    write_entered=threading.Event()
    release_write=threading.Event()
    orig_write=Journal._write
    def hang_reserve_write(self):
        active=self.data.get('active_run')
        day_row=self.data.get('days',{}).get(active['day'],{}) if active else {}
        if day_row.get('actions'):
            write_entered.set()
            release_write.wait(10)
        return orig_write(self)
    monkeypatch.setattr(Journal,'_write',hang_reserve_write)
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None; e.tasker=None
    e.session=BridgeSession(b,stop_event=api._stop)
    zombie_holder=[]
    def make_eng(*a,**kw):
        e.ledger=kw['ledger']
        return e
    def exec_patrol(item):
        t=threading.Thread(target=lambda: e.ledger.reserve('patrol','patrol_rations',2),daemon=True)
        zombie_holder.append(t)
        t.start()
        assert write_entered.wait(2)
        api.stop()
        now[0]=106.0
        e._native_job_undrained=True
        raise RuntimeError('引擎未及时停止，请重启应用后再运行')
    e.execute=exec_patrol
    monkeypatch.setattr(runtime,'Engine',make_eng)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    req={'tasks':['patrol'],'budgets':{'patrol_rations':2},'daily_budgets':{'patrol_rations':2}}
    started=real_time.perf_counter()
    first=json.loads(api.run(ROOT,'unused',b,json.dumps(req),str(tmp_path)))
    elapsed=real_time.perf_counter()-started
    assert elapsed<1.5 and first['state']=='failed' and quarantined==[e]
    second=json.loads(api.diagnose(ROOT,'unused',b))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    release_write.set()
    zombie_holder[0].join(2)


@pytest.mark.parametrize('scenario',['invalid_json_except','post_native_job_wait'])
def test_stop_arriving_after_entering_bridge_is_stopped_releases_operation_lock(monkeypatch,scenario):
    import types, time as real_time
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    stopped_entered=threading.Event()
    release_stopped=threading.Event()
    post_entered=threading.Event()
    release_post=threading.Event()
    arm_block=[scenario=='invalid_json_except']
    class BlockingLaterStopBridge(Bridge):
        def isStopped(self):
            if arm_block[0] and not stopped_entered.is_set():
                stopped_entered.set()
                release_stopped.wait(10)
            return False
    b=BlockingLaterStopBridge()
    if scenario=='invalid_json_except':
        def trigger():
            assert stopped_entered.wait(2)
            api.stop()
            now[0]=106.0
        st=threading.Thread(target=trigger,daemon=True); st.start()
        started=real_time.perf_counter()
        res=json.loads(api.run(ROOT,'unused',b,'{invalid json'))
        elapsed=real_time.perf_counter()-started
        st.join(2)
        assert elapsed<1.5 and res['state'] in ('stopped','failed')
        # _operation must be released -> next run/diagnose must NOT return 'busy'!
        monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: types.SimpleNamespace(
            session=types.SimpleNamespace(capture_metrics={}),
            diagnose=lambda: dict(version='5.12.2',resource_loaded=True,screenshot=True,home_recognized=True),
            try_close=lambda w=5: True, release_sink=lambda: True,
        ))
        diag=json.loads(api.diagnose(ROOT,'unused',Bridge()))
        assert diag['state']=='diagnosed'
        release_stopped.set()
        return
    e=RealEngine.__new__(RealEngine)
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=api._stop)
    def post_task(*a,**kw):
        arm_block[0]=True
        post_entered.set()
        release_post.wait(10)
        return types.SimpleNamespace(done=True,succeeded=True,get=lambda:None)
    e.tasker=types.SimpleNamespace(post_task=post_task,post_stop=lambda: types.SimpleNamespace(done=True))
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    def trigger():
        assert post_entered.wait(2)
        assert stopped_entered.wait(2)
        release_post.set()
        dl=real_time.perf_counter()+2.0
        while (e._native_ops>0 or e._posting_ops>0) and real_time.perf_counter()<dl:
            real_time.sleep(0.005)
        api.stop()
        now[0]=106.0
    st=threading.Thread(target=trigger,daemon=True); st.start()
    started=real_time.perf_counter()
    first=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    elapsed=real_time.perf_counter()-started
    st.join(2)
    assert elapsed<1.5 and first['state']=='failed' and quarantined==[e]
    second=json.loads(api.diagnose(ROOT,'unused',Bridge()))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    release_stopped.set()


def test_execute_rejects_job_done_completion_past_task_deadline_and_stops_plan(monkeypatch):
    import sys, types
    from ninja_daily.evidence import PROOF
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    launches=[]
    wait_in_probe=threading.Event()
    can_complete=threading.Event()
    class LateJob:
        succeeded=True
        def __init__(self,name): self.name=name
        @property
        def done(self):
            if self.name=='rice' and threading.current_thread().name=='maa-exec-probe':
                wait_in_probe.set()
                assert can_complete.wait(2)
                now[0]=281.0  # past task deadline 100 + 180 = 280!
            return True
        def get(self):
            return types.SimpleNamespace(nodes=[types.SimpleNamespace(name=n,completed=True,action=None) for n in PROOF[self.name][0]])
    def make_eng(*a,**kw):
        e=RealEngine.__new__(RealEngine)
        e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
        e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
        e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
        e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
        e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
        e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
        e.deadline=kw.get('deadline')
        e.session=BridgeSession(Bridge(),stop_event=api._stop)
        name=['rice','mail'][len(launches)]
        e.tasker=types.SimpleNamespace(
            post_task=lambda *pa,**pk: (launches.append(name),LateJob(name))[1],
            post_stop=lambda: types.SimpleNamespace(done=True),
        )
        return e
    monkeypatch.setattr(runtime,'Engine',make_eng)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    orig_wait=threading.Event.wait
    owner=threading.get_ident()
    def release_at_first_wait(ev,timeout=None):
        if threading.get_ident()==owner and timeout==0.05 and not can_complete.is_set() and wait_in_probe.is_set():
            can_complete.set()
        elif threading.get_ident()==owner and timeout==0.05 and not can_complete.is_set():
            if orig_wait(wait_in_probe,1):
                can_complete.set()
        return orig_wait(ev,timeout)
    monkeypatch.setattr(threading.Event,'wait',release_at_first_wait)
    out=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["rice","mail"]}'))
    assert out['state']=='failed'
    assert out['results'][0]['id']=='rice' and out['results'][0]['state']=='failed'
    assert launches==['rice']
    assert out['results'][1]['id']=='mail' and out['results'][1].get('unstarted') is True


def test_execute_skips_fixed_waits_after_post_stop_start_failure_marks_undrained(monkeypatch):
    import types
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    orig_start=threading.Thread.start
    def fail_post_stop_start(self):
        if self.name=='maa-post-stop':
            raise RuntimeError("can't start new thread")
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',fail_post_stop_start)
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=api._stop)
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: HungJob(),
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    main_tid=threading.get_ident()
    waits=[]
    orig_wait=threading.Event.wait
    def spy_wait(ev,timeout=None):
        if threading.get_ident()==main_tid and timeout is not None and timeout>0:
            waits.append(timeout)
        return orig_wait(ev,timeout)
    orig_start_daemon=runtime._start_daemon
    def trigger_stop_right_after_exec_probe(target,name,on_start_error=None):
        h=orig_start_daemon(target,name,on_start_error=on_start_error)
        if name=='maa-exec-probe':
            api.stop()
            # Wait for _on_stop_start_err to mark _native_job_undrained=True!
            assert orig_wait(e._stop_finished,2)
            assert e._native_job_undrained is True
            monkeypatch.setattr(threading.Event,'wait',spy_wait)
        return h
    monkeypatch.setattr(runtime,'_start_daemon',trigger_stop_right_after_exec_probe)
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    res=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    assert res['state']=='failed' and quarantined==[e]
    assert waits==[]


@pytest.mark.parametrize('kind',['rice_task_deadline','invitation_overall_deadline'])
def test_post_native_job_worker_rechecks_deadline_before_calling_post_task(monkeypatch,tmp_path,kind):
    import sys, types
    from ninja_daily.invite_settings import InvitationLease
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    posted=[]
    orig_start=threading.Thread.start
    def delay_post_worker_past_deadline(self):
        if self.name=='maa-post-job':
            now[0]=281.0 if kind=='rice_task_deadline' else 103.0
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',delay_post_worker_past_deadline)
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.deadline=102.0 if kind=='invitation_overall_deadline' else 1300.0
    e.session=BridgeSession(b,stop_event=api._stop)
    e.resource=types.SimpleNamespace(register_custom_action=lambda *a: True)
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: (posted.append(a),types.SimpleNamespace(done=True,succeeded=True,get=lambda:None))[1],
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    if kind=='invitation_overall_deadline':
        maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
        monkeypatch.setitem(sys.modules,'maa',maa_pkg)
        monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=object))
        with pytest.raises(RuntimeError,match='引擎未及时停止'):
            e.invitation_settings(InvitationLease(tmp_path),'begin')
        assert posted==[]
        return
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    out=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice","mail"]}'))
    assert posted==[] and out['state']=='failed'
    assert out['results'][0]['id']=='rice' and out['results'][0]['state']=='failed'
    assert out['results'][1]['id']=='mail' and out['results'][1].get('unstarted') is True


@pytest.mark.parametrize('scenario',['receipt_valid_error','diagnose_init_load_native_error','precheck_true_past_deadline'])
def test_stop_probe_exception_past_20s_deadline_quarantines_receipts_and_diagnose_init(monkeypatch,tmp_path,scenario):
    import sys, types, time as real_time
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    if scenario=='precheck_true_past_deadline':
        class LateTrueBridge(Bridge):
            def isStopped(self):
                now[0]=121.0
                return True
        e=RealEngine.__new__(RealEngine)
        e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
        e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
        e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
        e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
        e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
        e.session=BridgeSession(LateTrueBridge(),stop_event=threading.Event())
        with pytest.raises(RuntimeError,match='引擎未及时停止'):
            e._call_native_bounded(lambda: 'ok',allow_after_stop=False,default=None,timeout=20,raise_on_timeout=True)
        assert e._native_job_undrained is True
        return
    if scenario=='diagnose_init_load_native_error':
        load_entered=threading.Event()
        release_load=threading.Event()
        class RaisingPollBridge(Bridge):
            def isStopped(self):
                if load_entered.is_set():
                    now[0]=121.0
                    raise OSError('binder error at 121')
                return False
        maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
        monkeypatch.setitem(sys.modules,'maa',maa_pkg)
        monkeypatch.setitem(sys.modules,'maa.resource',types.SimpleNamespace(Resource=lambda: None))
        monkeypatch.setitem(sys.modules,'maa.tasker',types.SimpleNamespace(Tasker=lambda: None))
        monkeypatch.setitem(sys.modules,'maa.controller',types.SimpleNamespace(CustomController=object))
        monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=object))
        monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=object))
        monkeypatch.setitem(sys.modules,'maa.custom_recognition',types.SimpleNamespace(CustomRecognition=object))
        monkeypatch.setitem(sys.modules,'maa.define',types.SimpleNamespace(OCRResult=object))
        def hung_load(*a,**kw):
            load_entered.set()
            release_load.wait(10)
            return '5.12.2'
        monkeypatch.setattr(runtime,'load_native',hung_load)
        quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
        started=real_time.perf_counter()
        first=json.loads(api.diagnose(ROOT,'unused',RaisingPollBridge()))
        elapsed=real_time.perf_counter()-started
        assert elapsed<1.5 and first['state']=='failed' and len(quarantined)==1
        # Must NOT still be waiting until 127 — immediately quarantined at 121!
        second=json.loads(api.diagnose(ROOT,'unused',Bridge()))
        assert second['state']=='failed' and '先前引擎未停止' in second['message']
        release_load.set()
        return
    # scenario == 'receipt_valid_error'
    blocked_third=threading.Event()
    release_third=threading.Event()
    ready_calls=[0]
    in_observer=[False]
    posted=[]
    class ReceiptThirdHangBridge(Bridge):
        def isStopped(self):
            if in_observer[0] and threading.current_thread().name=='maa-native-read':
                ready_calls[0]+=1
                if ready_calls[0]==3:
                    blocked_third.set()
                    release_third.wait(10)
                return False
            if blocked_third.is_set():
                now[0]=121.0
                raise OSError('concurrent stop probe failed at 121')
            return False
    b=ReceiptThirdHangBridge()
    e=RealEngine.__new__(RealEngine)
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]
    def make_eng(*a,**kw):
        e.journal=kw['journal']
        e.session=BridgeSession(b,stop_event=api._stop,day=kw['day'],day_provider=kw['day_provider'])
        e.session.capture=lambda diagnostic=False: None
        orig_ready=e.session.ready
        def tracked_ready(*ra,**rkw):
            in_observer[0]=True
            try: return orig_ready(*ra,**rkw)
            finally: in_observer[0]=False
        e.session.ready=tracked_ready
        e.tasker=types.SimpleNamespace(
            add_context_sink=lambda s: 1,
            remove_context_sink=lambda sid: None,
            post_task=lambda *pa,**pk: (posted.append(pa),types.SimpleNamespace(done=True,succeeded=True,get=lambda:None))[1],
            post_stop=lambda: types.SimpleNamespace(done=True),
        )
        return e
    monkeypatch.setattr(runtime,'Engine',make_eng)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    first=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}',str(tmp_path)))
    assert first['state']=='failed' and quarantined==[e] and posted==[]
    release_third.set()


@pytest.mark.parametrize('scenario',['overall_deadline_caps_bounded','step_deadline_blocks_late_restore_click'])
def test_invitation_settings_shares_90s_and_overall_deadline_across_bounded_and_callback(monkeypatch,tmp_path,scenario):
    import sys, types, time as real_time
    import numpy as np
    from ninja_daily.invite_settings import InvitationLease
    RealEngine=runtime.Engine
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=object))
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    api._clear_stop_state()
    lease=InvitationLease(tmp_path)
    lease.write(dict(version=1,original=False,pending=True))
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=api._stop,clock=lambda: now[0])
    e.session.viewport=Viewport.resolve(1280,720)
    if scenario=='overall_deadline_caps_bounded':
        e.deadline=160.0
        posted_ev=threading.Event()
        stops=[]
        e.resource=types.SimpleNamespace(register_custom_action=lambda *a: True)
        def post_at_159(*a,**kw):
            now[0]=159.0
            posted_ev.set()
            return HungJob()
        e.tasker=types.SimpleNamespace(
            post_task=post_at_159,
            post_stop=lambda: (stops.append(now[0]),types.SimpleNamespace(done=True))[1],
        )
        def advance():
            assert posted_ev.wait(2)
            real_time.sleep(0.03)
            now[0]=161.0
            # Wait for post_stop() to be triggered right at 161, then advance past 5s drain window!
            dl=real_time.perf_counter()+2.0
            while not stops and real_time.perf_counter()<dl:
                real_time.sleep(0.005)
            now[0]=167.0
        st=threading.Thread(target=advance,daemon=True); st.start()
        with pytest.raises(TimeoutError):
            e.invitation_settings(lease,'restore')
        st.join(2)
        assert len(stops)==1
        return
    # step_deadline_blocks_late_restore_click: inv_deadline = 190, attempt click at 195 -> rejected!
    e.deadline=500.0
    registered={}
    e.resource=types.SimpleNamespace(register_custom_action=lambda name,cb: (registered.__setitem__(name,cb),True)[1])
    e.session.capture=lambda diagnostic=False: (e.session.ready() or np.ones((720,1280,3),dtype=np.uint8))
    job_done_flag=[False]
    class LateCallbackJob:
        succeeded=True
        @property
        def done(self):
            if not job_done_flag[0]:
                job_done_flag[0]=True
                now[0]=195.0
                e.session.frame_at=195.0
                ctx=types.SimpleNamespace(run_recognition=lambda *ra: types.SimpleNamespace(hit=True,box=[650,200,100,30],filtered_results=[]))
                registered['InvitationSettings'].run(ctx,None)
            return True
        def get(self): return None
    e.tasker=types.SimpleNamespace(post_task=lambda *a,**kw: LateCallbackJob(),post_stop=lambda: types.SimpleNamespace(done=True))
    res=e.invitation_settings(lease,'restore')
    assert res['state']=='failed' and b.actions==[]


def test_receipt_valid_exits_immediately_when_watchdog_start_failure_marks_undrained(monkeypatch,tmp_path):
    import types, time as real_time
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    orig_start=threading.Thread.start
    def fail_watchdog_start(self):
        if self.name=='maa-stop-watchdog':
            raise RuntimeError("can't start new thread")
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',fail_watchdog_start)
    blocked_third=threading.Event()
    release_third=threading.Event()
    ready_calls=[0]
    in_observer=[False]
    class ThirdBlockBridge(Bridge):
        def isStopped(self):
            if in_observer[0] and threading.current_thread().name=='maa-native-read':
                ready_calls[0]+=1
                if ready_calls[0]==3:
                    blocked_third.set()
                    release_third.wait(10)
            return False
    b=ThirdBlockBridge()
    e=RealEngine.__new__(RealEngine)
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]
    def make_eng(*a,**kw):
        e.journal=kw['journal']
        e.session=BridgeSession(b,stop_event=api._stop,day=kw['day'],day_provider=kw['day_provider'])
        e.session.capture=lambda diagnostic=False: None
        orig_ready=e.session.ready
        def tracked_ready(*ra,**rkw):
            in_observer[0]=True
            try: return orig_ready(*ra,**rkw)
            finally: in_observer[0]=False
        e.session.ready=tracked_ready
        e.tasker=types.SimpleNamespace(
            add_context_sink=lambda s: 1,
            remove_context_sink=lambda sid: None,
            post_task=lambda *pa,**pk: types.SimpleNamespace(done=True,succeeded=True,get=lambda:None),
            post_stop=lambda: types.SimpleNamespace(done=True),
        )
        return e
    monkeypatch.setattr(runtime,'Engine',make_eng)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    def trigger():
        assert blocked_third.wait(2)
        # Note: clock stays at 100.0 (NEVER pushed to 106.0) — must exit immediately once undrained!
        api.stop()
    st=threading.Thread(target=trigger,daemon=True); st.start()
    started=real_time.perf_counter()
    first=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}',str(tmp_path)))
    elapsed=real_time.perf_counter()-started
    st.join(2)
    assert elapsed<0.5 and first['state']=='failed' and quarantined==[e]
    second=json.loads(api.diagnose(ROOT,'unused',Bridge()))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    release_third.set()


@pytest.mark.parametrize('mode',['finally_probe_exited','mocked_sleep_branch'])
def test_execute_finally_and_mocked_sleep_skip_fixed_wait_when_undrained_arrives(monkeypatch,mode):
    import types
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    orig_start=threading.Thread.start
    def fail_post_stop_start(self):
        if self.name=='maa-post-stop':
            raise RuntimeError("can't start new thread")
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',fail_post_stop_start)
    release_done=threading.Event()
    class SlowDoneJob:
        succeeded=True
        @property
        def done(self):
            if mode=='finally_probe_exited':
                # Raise so _execute exits try-loop into finally with _native_job_undrained still False!
                raise ValueError('exit to finally')
            return False
        def get(self): return None
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=api._stop)
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: SlowDoneJob(),
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    main_tid=threading.get_ident()
    waits=[]; sleeps=[]
    orig_wait=threading.Event.wait
    def spy_wait(ev,timeout=None):
        if threading.get_ident()==main_tid and timeout is not None and timeout>=0.05:
            waits.append(timeout)
        return orig_wait(ev,timeout)
    def custom_sleep(dt):
        if threading.get_ident()==main_tid and dt>0:
            sleeps.append(dt)
    if mode=='mocked_sleep_branch':
        monkeypatch.setattr(runtime.time,'sleep',custom_sleep)
    fired=[False]
    orig_budget=e._remaining_drain_budget
    def hook_budget(seconds=5):
        val=orig_budget(seconds)
        import sys
        caller=sys._getframe(1).f_code.co_name
        if threading.get_ident()==main_tid and seconds==0.05 and caller=='_execute' and not fired[0]:
            hook_budget.count=getattr(hook_budget,'count',0)+1
            target_n=3 if mode=='mocked_sleep_branch' else 2
            if hook_budget.count==target_n:
                fired[0]=True
                api.stop()
                assert orig_wait(e._stop_finished,2)
                assert e._native_job_undrained is True
                now[0]=106.0
                if mode=='finally_probe_exited':
                    monkeypatch.setattr(threading.Event,'wait',spy_wait)
        return val
    e._remaining_drain_budget=hook_budget
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    res=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    release_done.set()
    assert fired[0] is True and res['state']=='failed' and quarantined==[e]
    assert waits==[] and sleeps==[]


def test_normal_run_with_storage_root_reports_invitation_settings_restore_pending_false(monkeypatch,tmp_path):
    import types
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: types.SimpleNamespace(
        session=types.SimpleNamespace(capture_metrics={}),
        execute=lambda item: dict(id=item['id'],name=item['name'],state='checked_unverified',reason='ok',evidence=[]),
        try_close=lambda w=5: True, release_sink=lambda: True,
    ))
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    res=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["rice"]}',str(tmp_path)))
    assert res['state']=='finished'
    assert 'invitation_settings' in res and res['invitation_settings']['restore_pending'] is False


@pytest.mark.parametrize('kind',['rice_280','invitation_102'])
def test_post_native_job_uses_absolute_deadline_across_caller_pause(monkeypatch,tmp_path,kind):
    import sys, types
    from ninja_daily.invite_settings import InvitationLease
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    posted=[]
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.deadline=102.0 if kind=='invitation_102' else 1300.0
    e.session=BridgeSession(b,stop_event=api._stop)
    e.resource=types.SimpleNamespace(register_custom_action=lambda *a: True)
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: (posted.append(a),types.SimpleNamespace(done=True,succeeded=True,get=lambda:None))[1],
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    orig_post=e._post_native_job
    def pause_before_post_native_job(post_fn,timeout=20,*,deadline=None):
        # Simulate scheduler pause between caller check and _post_native_job entry!
        now[0]=281.0 if kind=='rice_280' else 103.0
        return orig_post(post_fn,timeout=timeout,deadline=deadline)
    e._post_native_job=pause_before_post_native_job
    if kind=='invitation_102':
        maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
        monkeypatch.setitem(sys.modules,'maa',maa_pkg)
        monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=object))
        with pytest.raises(RuntimeError,match='引擎未及时停止'):
            e.invitation_settings(InvitationLease(tmp_path),'begin')
        assert posted==[]
        return
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    out=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    assert posted==[] and out['state']=='failed'


def test_call_native_bounded_rejects_expired_deadline_after_acquiring_stop_lock(monkeypatch):
    import time as real_time
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    e=RealEngine.__new__(RealEngine)
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.session=BridgeSession(Bridge(),stop_event=threading.Event())
    fn_calls=[]
    entered_call_native=threading.Event()
    lock_acquired_by_holder=threading.Event()
    release_holder=threading.Event()
    def lock_holder():
        assert entered_call_native.wait(2)
        with e._stop_lock:
            lock_acquired_by_holder.set()
            release_holder.wait(5)
    t_hold=threading.Thread(target=lock_holder,daemon=True); t_hold.start()
    orig_call=e._call_native
    def pause_before_lock(fn,*,allow_after_stop=True,default=None,deadline=None):
        entered_call_native.set()
        assert lock_acquired_by_holder.wait(2)
        return orig_call(fn,allow_after_stop=allow_after_stop,default=default,deadline=deadline)
    e._call_native=pause_before_lock
    def advance_and_release():
        assert lock_acquired_by_holder.wait(2)
        real_time.sleep(0.03)
        now[0]=121.0  # past deadline 120!
        release_holder.set()
    t_adv=threading.Thread(target=advance_and_release,daemon=True); t_adv.start()
    with pytest.raises(RuntimeError,match='引擎未及时停止'):
        e._call_native_bounded(lambda: (fn_calls.append(1),'ok')[1],allow_after_stop=False,default=None,timeout=20,raise_on_timeout=True)
    t_hold.join(2); t_adv.join(2)
    assert fn_calls==[] and e._native_job_undrained is True


@pytest.mark.parametrize('op',['post_and_exec','call_native_bounded','wait_drain','release_sink'])
def test_simultaneous_done_ev_and_undrained_rejects_post_read_drain_and_release_sink(monkeypatch,op):
    import types
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=object(); e.sink_id=10; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=api._stop)
    if op=='post_and_exec':
        orig_start=threading.Thread.start
        def fail_stop_start(self):
            if self.name=='maa-post-stop': raise RuntimeError("can't start new thread")
            orig_start(self)
        monkeypatch.setattr(threading.Thread,'start',fail_stop_start)
        post_entered=threading.Event()
        release_post=threading.Event()
        done_reads=[]
        class TrackedJob:
            succeeded=True
            @property
            def done(self):
                done_reads.append(1)
                return True
            def get(self): return None
        def blocked_post(*a,**kw):
            post_entered.set()
            release_post.wait(5)
            return TrackedJob()
        e.tasker=types.SimpleNamespace(post_task=blocked_post,post_stop=lambda: types.SimpleNamespace(done=True))
        monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
        quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
        def trigger():
            assert post_entered.wait(2)
            api.stop()
            release_post.set()
        st=threading.Thread(target=trigger,daemon=True); st.start()
        res=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
        st.join(2)
        assert res['state']=='failed' and quarantined==[e] and done_reads==[]
    elif op=='call_native_bounded':
        joins=[]
        monkeypatch.setattr(runtime,'_join_bounded',lambda *a,**kw: joins.append(a))
        def mark_undrained_and_return():
            e._native_job_undrained=True
            return 'late'
        with pytest.raises(RuntimeError,match='引擎未及时停止'):
            e._call_native_bounded(mark_undrained_and_return,allow_after_stop=True,default=None,timeout=5,raise_on_timeout=True)
        assert joins==[]
    elif op=='wait_drain':
        orig_snap=e._drain_snapshot_ready
        def mark_undrained_then_snap(job):
            res=orig_snap(job)
            e._native_job_undrained=True
            return res
        e._drain_snapshot_ready=mark_undrained_then_snap
        assert e._wait_drain_with_snapshot(None,5)==(False,None)
    else:
        def remove_then_undrained(sid):
            e._native_job_undrained=True
        e.tasker=types.SimpleNamespace(remove_context_sink=remove_then_undrained)
        assert e.release_sink(5) is False


def test_quarantined_journal_fsync_barrier_never_blocks_subsequent_diagnose_with_busy(monkeypatch,tmp_path):
    import os, types, time as real_time
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    orig_start=threading.Thread.start
    def fail_watchdog_start(self):
        if self.name=='maa-stop-watchdog': raise RuntimeError("can't start new thread")
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',fail_watchdog_start)
    fsync_entered=threading.Event()
    release_fsync=threading.Event()
    orig_fsync=os.fsync
    def barrier_fsync(fd):
        if api._quarantined and not fsync_entered.is_set():
            fsync_entered.set()
            release_fsync.wait(10)
        return orig_fsync(fd)
    monkeypatch.setattr(os,'fsync',barrier_fsync)
    blocked_third=threading.Event()
    release_third=threading.Event()
    ready_calls=[0]; in_obs=[False]
    class ThirdBlockBridge(Bridge):
        def isStopped(self):
            if in_obs[0] and threading.current_thread().name=='maa-native-read':
                ready_calls[0]+=1
                if ready_calls[0]==3:
                    blocked_third.set()
                    release_third.wait(10)
            return False
    b=ThirdBlockBridge()
    e=RealEngine.__new__(RealEngine)
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]
    def make_eng(*a,**kw):
        e.journal=kw['journal']
        e.session=BridgeSession(b,stop_event=api._stop,day=kw['day'],day_provider=kw['day_provider'])
        e.session.capture=lambda diagnostic=False: None
        orig_ready=e.session.ready
        def tracked_ready(*ra,**rkw):
            in_obs[0]=True
            try: return orig_ready(*ra,**rkw)
            finally: in_obs[0]=False
        e.session.ready=tracked_ready
        e.tasker=types.SimpleNamespace(
            add_context_sink=lambda s: 1,
            remove_context_sink=lambda sid: None,
            post_task=lambda *pa,**pk: types.SimpleNamespace(done=True,succeeded=True,get=lambda:None),
            post_stop=lambda: types.SimpleNamespace(done=True),
        )
        return e
    monkeypatch.setattr(runtime,'Engine',make_eng)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    diags=[]
    def driver():
        assert blocked_third.wait(2)
        api.stop()
        assert fsync_entered.wait(2)
        # While fsync is paused at barrier (clock still 100!), BOTH diagnose calls must NOT be busy!
        diags.append(json.loads(api.diagnose(ROOT,'unused',Bridge())))
        diags.append(json.loads(api.diagnose(ROOT,'unused',Bridge())))
        release_fsync.set()
    st=threading.Thread(target=driver,daemon=True); st.start()
    first=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}',str(tmp_path)))
    st.join(2)
    release_third.set()
    assert first['state']=='failed' and quarantined==[e]
    assert len(diags)==2
    assert all(d['state']=='failed' and '先前引擎未停止' in d['message'] for d in diags)


@pytest.mark.parametrize('mode',['bounded_pause_159_to_161','normal_drain_159_to_161'])
def test_invitation_settings_bounded_and_normal_drain_honor_absolute_overall_deadline(monkeypatch,tmp_path,mode):
    import sys, types
    from ninja_daily.invite_settings import InvitationLease
    RealEngine=runtime.Engine
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=object))
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    api._clear_stop_state()
    lease=InvitationLease(tmp_path)
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.deadline=160.0
    e.session=BridgeSession(b,stop_event=api._stop)
    registered={}
    e.resource=types.SimpleNamespace(register_custom_action=lambda name,cb: (registered.__setitem__(name,cb),True)[1])
    stops=[]
    if mode=='bounded_pause_159_to_161':
        def post_at_159(*a,**kw):
            now[0]=159.0
            return types.SimpleNamespace(done=True,succeeded=True,get=lambda:None)
        e.tasker=types.SimpleNamespace(
            post_task=post_at_159,
            post_stop=lambda: (stops.append(now[0]),types.SimpleNamespace(done=True))[1],
        )
        orig_attach=e._attach_session_guards
        def advance_before_bounded():
            orig_attach()
            now[0]=161.0  # past overall_deadline=160 right before bounded() runs!
        e._attach_session_guards=advance_before_bounded
        res=e.invitation_settings(lease,'restore')
        assert res['state']=='failed' and len(stops)==1
    else:
        def post_at_159(*a,**kw):
            now[0]=159.0
            registered['InvitationSettings']._outcome['value']={'state':'unchanged','restore_pending':False}
            return types.SimpleNamespace(done=True,succeeded=True,get=lambda:None)
        e.tasker=types.SimpleNamespace(post_task=post_at_159,post_stop=lambda: types.SimpleNamespace(done=True))
        orig_snap=e._drain_snapshot_ready
        def drain_finishes_at_161(job):
            now[0]=161.0  # drain confirms AFTER overall_deadline=160!
            return orig_snap(job)
        e._drain_snapshot_ready=drain_finishes_at_161
        with pytest.raises(RuntimeError,match='引擎未及时停止'):
            e.invitation_settings(lease,'restore')
        assert e._native_job_undrained is True


@pytest.mark.parametrize('sleep_mode',['real_sleep','mocked_sleep'])
def test_bounded_skips_wait_and_mocked_sleep_when_undrained_arrives_after_budget_calc(monkeypatch,sleep_mode):
    import types
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    api._clear_stop_state()
    orig_start=threading.Thread.start
    def fail_post_stop(self):
        if self.name=='maa-post-stop': raise RuntimeError("can't start new thread")
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',fail_post_stop)
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.session=BridgeSession(b,stop_event=api._stop)
    e.tasker=types.SimpleNamespace(post_stop=lambda: types.SimpleNamespace(done=True))
    e._attach_session_guards()
    main_tid=threading.get_ident()
    waits=[]; sleeps=[]
    orig_wait=threading.Event.wait
    def spy_wait(ev,timeout=None):
        if threading.get_ident()==main_tid and timeout is not None and timeout>=0.05:
            waits.append(timeout)
        return orig_wait(ev,timeout)
    def spy_sleep(dt):
        if threading.get_ident()==main_tid and dt>0:
            sleeps.append(dt)
    if sleep_mode=='mocked_sleep':
        monkeypatch.setattr(runtime.time,'sleep',spy_sleep)
    orig_budget=e.session._drain_join_budget
    fired=[False]
    calls=[0]
    def hook_budget(cap):
        val=orig_budget(cap)
        if threading.get_ident()==main_tid and not fired[0]:
            calls[0]+=1
            target=2 if sleep_mode=='mocked_sleep' else 1
            if calls[0]==target:
                fired[0]=True
                api._engine=e
                try: api.stop()
                finally: api._engine=None
                assert orig_wait(e._stop_finished,2)
                assert e._native_job_undrained is True
                now[0]=106.0
                monkeypatch.setattr(threading.Event,'wait',spy_wait)
        return val
    e.session._drain_join_budget=hook_budget
    with pytest.raises(InterruptedError):
        runtime.bounded(HungJob(),20,e.session)
    assert fired[0] is True and waits==[] and sleeps==[]


def test_persistent_rice_receipt_valid_blocked_in_third_is_stopped_releases_operation(monkeypatch,tmp_path):
    import types, time as real_time
    from ninja_daily.journal import Journal
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    blocked_third=threading.Event()
    release_third=threading.Event()
    ready_calls=[0]
    in_observer=[False]
    class ThirdStopBlockingBridge(Bridge):
        def isStopped(self):
            if in_observer[0]:
                ready_calls[0]+=1
                # Block on the 3rd isStopped() inside BridgeSession.ready() (post-day_provider check)!
                if ready_calls[0]==3:
                    blocked_third.set()
                    release_third.wait(10)
            return False
    b=ThirdStopBlockingBridge()
    e=RealEngine.__new__(RealEngine)
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]
    def make_eng(*a,**kw):
        e.journal=kw['journal']
        e.session=BridgeSession(b,stop_event=api._stop,day=kw['day'],day_provider=kw['day_provider'])
        e.session.capture=lambda diagnostic=False: None
        orig_ready=e.session.ready
        def tracked_ready(*ra,**rkw):
            in_observer[0]=True
            try: return orig_ready(*ra,**rkw)
            finally: in_observer[0]=False
        e.session.ready=tracked_ready
        e.tasker=types.SimpleNamespace(
            add_context_sink=lambda s: 1,
            remove_context_sink=lambda sid: None,
            post_task=lambda *pa,**pk: types.SimpleNamespace(done=True,succeeded=True,get=lambda:None),
            post_stop=lambda: types.SimpleNamespace(done=True),
        )
        return e
    monkeypatch.setattr(runtime,'Engine',make_eng)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    def trigger():
        assert blocked_third.wait(2)
        api.stop()
        now[0]=106.0
    st=threading.Thread(target=trigger,daemon=True); st.start()
    started=real_time.perf_counter()
    first=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}',str(tmp_path)))
    elapsed=real_time.perf_counter()-started
    st.join(2)
    assert elapsed<1.5 and first['state']=='failed' and quarantined==[e]
    second=json.loads(api.diagnose(ROOT,'unused',Bridge()))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    release_third.set()


def test_diagnose_init_20s_timeout_covers_precheck_bridge_is_stopped(monkeypatch):
    import sys, types, time as real_time
    import ninja_daily
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    stop_entered=threading.Event()
    release_stop=threading.Event()
    class HangFirstStopBridge(Bridge):
        def isStopped(self):
            stop_entered.set()
            release_stop.wait(10)
            return False
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.resource',types.SimpleNamespace(Resource=lambda: None))
    monkeypatch.setitem(sys.modules,'maa.tasker',types.SimpleNamespace(Tasker=lambda: None))
    monkeypatch.setitem(sys.modules,'maa.controller',types.SimpleNamespace(CustomController=object))
    monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=object))
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=object))
    monkeypatch.setitem(sys.modules,'maa.custom_recognition',types.SimpleNamespace(CustomRecognition=object))
    monkeypatch.setitem(sys.modules,'maa.define',types.SimpleNamespace(OCRResult=object))
    monkeypatch.setattr(runtime,'load_native',lambda *a,**kw: '5.12.2')
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    def advance_past_20s():
        assert stop_entered.wait(2)
        now[0]=121.0
    st=threading.Thread(target=advance_past_20s,daemon=True); st.start()
    started=real_time.perf_counter()
    first=json.loads(api.diagnose(ROOT,'unused',HangFirstStopBridge()))
    elapsed=real_time.perf_counter()-started
    st.join(2)
    assert elapsed<1.5 and first['state']=='failed' and len(quarantined)==1
    second=json.loads(api.diagnose(ROOT,'unused',Bridge()))
    assert second['state']=='failed' and '先前引擎未停止' in second['message']
    release_stop.set()


def test_expired_task_deadline_during_begin_post_task_never_posts_native_task(monkeypatch):
    import types
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    posted=[]
    in_exec=[False]
    class SlowPrePostBridge(Bridge):
        def isStopped(self):
            if in_exec[0] and now[0]<281.0:
                now[0]=281.0  # past rice's 180s task deadline (280), while < overall 1300!
            return False
    b=SlowPrePostBridge()
    def make_eng(*a,**kw):
        e=RealEngine.__new__(RealEngine)
        e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
        e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
        e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
        e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
        e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
        e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
        e.deadline=kw.get('deadline')
        e.session=BridgeSession(b,stop_event=api._stop)
        e.tasker=types.SimpleNamespace(
            post_task=lambda *pa,**pk: (posted.append(pa),types.SimpleNamespace(done=True,succeeded=True,get=lambda:None))[1],
            post_stop=lambda: types.SimpleNamespace(done=True),
        )
        orig_exec=e.execute
        def wrap_exec(item):
            in_exec[0]=True
            try: return orig_exec(item)
            finally: in_exec[0]=False
        e.execute=wrap_exec
        return e
    monkeypatch.setattr(runtime,'Engine',make_eng)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    out=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice","mail"]}'))
    assert posted==[]
    assert out['state']=='failed'
    assert out['results'][0]['id']=='rice' and out['results'][0]['state']=='failed'
    assert out['results'][1]['id']=='mail' and out['results'][1].get('unstarted') is True


def test_stop_probe_pool_handles_64_hung_calls_and_evicts_cancelled_entries(monkeypatch):
    import types
    from ninja_daily import bridge_controller as bc
    release_all=threading.Event()
    entered_count=[0]
    entered_lock=threading.Lock()
    try:
        for _ in range(64):
            entered=threading.Event()
            class HungStopBridge(Bridge):
                def isStopped(self,ev=entered):
                    with entered_lock: entered_count[0]+=1
                    ev.set()
                    release_all.wait(10)
                    return False
            def trigger(ev=entered):
                assert ev.wait(2)
                api.stop()
            st=threading.Thread(target=trigger,daemon=True); st.start()
            res=json.loads(api.run(ROOT,'unused',HungStopBridge(),'{bad'))
            st.join(2)
            assert res['state'] in ('stopped','failed')
        assert entered_count[0]==64
        # 65th call with a healthy bridge MUST still execute its isStopped() cleanly!
        healthy_calls=[0]
        class HealthyBridge(Bridge):
            def isStopped(self):
                healthy_calls[0]+=1
                return False
        monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: types.SimpleNamespace(
            session=types.SimpleNamespace(capture_metrics={}),
            execute=lambda item: dict(id=item['id'],name=item['name'],state='checked_unverified',reason='ok',evidence=[]),
            try_close=lambda w=5: True, release_sink=lambda: True,
        ))
        ok=json.loads(api.run(ROOT,'unused',HealthyBridge(),'{"tasks":["rice"]}'))
        assert ok['state']=='finished' and healthy_calls[0]>=1
        with bc._STOP_PROBE_COND:
            assert len(bc._STOP_PROBE_DEQUE)==0
    finally:
        release_all.set()


def test_quarantined_invitation_begin_after_persisting_pending_reports_restore_pending(monkeypatch,tmp_path):
    import types
    from ninja_daily.invite_settings import InvitationLease
    RealEngine=runtime.Engine
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None; e.tasker=None
    e.session=BridgeSession(b,stop_event=api._stop)
    def begin_then_quarantine(lease,cmd):
        class UI:
            def read(self): return False
            def set(self,v): pass
            def close(self):
                e._native_job_undrained=True
                raise RuntimeError('引擎未及时停止，请重启应用后再运行')
        return lease.begin(UI())
    e.invitation_settings=begin_then_quarantine
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    req=json.dumps({'tasks':['rice'],'block_invitations':True})
    report=json.loads(api.run(ROOT,'unused',b,req,str(tmp_path)))
    assert report['state']=='failed' and quarantined==[e]
    assert InvitationLease(tmp_path).pending() is not None
    assert 'invitation_settings' in report and report['invitation_settings']['restore_pending'] is True


@pytest.mark.parametrize('mode',['locked_first_poll','locked_loop_step','lockless_sleep'])
def test_execute_skips_fixed_wait_when_undrained_arrives_after_computing_wait_budget(monkeypatch,mode):
    import types
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    orig_start=threading.Thread.start
    def fail_post_stop_start(self):
        if self.name=='maa-post-stop':
            raise RuntimeError("can't start new thread")
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',fail_post_stop_start)
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None
    if mode!='lockless_sleep':
        e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=api._stop)
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: HungJob(),
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    main_tid=threading.get_ident()
    waits=[]
    sleeps=[]
    orig_wait=threading.Event.wait
    orig_sleep=runtime.time.sleep
    budget_calls=[0]
    fired=[False]
    orig_budget=e._remaining_drain_budget
    def hook_budget(seconds=5):
        val=orig_budget(seconds)
        if threading.get_ident()==main_tid and seconds==0.05 and not fired[0]:
            budget_calls[0]+=1
            target_call=2 if mode=='locked_loop_step' else 1
            if budget_calls[0]==target_call:
                fired[0]=True
                # Fire real api.stop() RIGHT AFTER 0.05 has been computed!
                api.stop()
                assert orig_wait(e._stop_finished,2)
                assert e._native_job_undrained is True
                now[0]=106.0
                monkeypatch.setattr(threading.Event,'wait',spy_wait)
                monkeypatch.setattr(runtime.time,'sleep',spy_sleep)
        return val
    def spy_wait(ev,timeout=None):
        if threading.get_ident()==main_tid and timeout is not None and timeout>0:
            waits.append(timeout)
        return orig_wait(ev,timeout)
    def spy_sleep(dt):
        if threading.get_ident()==main_tid and dt>0:
            sleeps.append(dt)
    e._remaining_drain_budget=hook_budget
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    res=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    assert fired[0] is True and res['state']=='failed' and quarantined==[e]
    assert waits==[] and sleeps==[]


def test_invalid_task_name_containing_quarantine_phrase_never_releases_op_or_stops_diagnose(monkeypatch,tmp_path):
    import os, types
    fsync_entered=threading.Event()
    fsync_release=threading.Event()
    orig_fsync=os.fsync
    def barrier_fsync(fd):
        orig_fsync(fd)
        if not fsync_entered.is_set():
            fsync_entered.set()
            fsync_release.wait(10)
    diag_stops=[]
    diag_built=[]
    def fake_engine(*a,**kw):
        eng=types.SimpleNamespace(
            session=types.SimpleNamespace(capture_metrics={},block_gestures=lambda *_: None),
            diagnose=lambda: dict(version='5.12.2',resource_loaded=True,screenshot=True,home_recognized=False),
            stop_and_try_close=lambda *a,**kw: (diag_stops.append(a),True)[1],
            stop=lambda *a,**kw: diag_stops.append(a),
            try_close=lambda *a,**kw: True,
            release_sink=lambda *a,**kw: True,
        )
        diag_built.append(eng)
        return eng
    monkeypatch.setattr(runtime,'Engine',fake_engine)
    monkeypatch.setattr(os,'fsync',barrier_fsync)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    run_out=[None]
    def _run():
        run_out[0]=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["先前引擎未停止"]}',storage_root=str(tmp_path)))
    t=threading.Thread(target=_run,daemon=True); t.start()
    try:
        assert fsync_entered.wait(5)
        # Because _quarantined is empty, _operation MUST remain held during validation failure!
        diag=json.loads(api.diagnose(ROOT,'unused',Bridge()))
        assert diag['state']=='busy'
        assert diag_built==[] and diag_stops==[] and quarantined==[]
    finally:
        fsync_release.set()
    t.join(5)
    assert run_out[0] is not None and run_out[0]['state']=='failed'
    assert diag_stops==[] and quarantined==[]


def test_stop_event_set_before_stop_posted_blocks_rice_post_task(monkeypatch):
    import types
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    posted=[]
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.deadline=1300.0
    e.session=BridgeSession(b,stop_event=api._stop)
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: (posted.append(a),types.SimpleNamespace(done=True,succeeded=True,get=lambda:None))[1],
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    stop_paused=threading.Event()
    resume_stop=threading.Event()
    orig_stop_async=e.stop_async
    def paused_stop_async(*a,**kw):
        stop_paused.set()
        resume_stop.wait(5)
        return orig_stop_async(*a,**kw)
    e.stop_async=paused_stop_async
    stop_thread=[None]
    orig_start=threading.Thread.start
    def trigger_stop_before_post_worker(self):
        if self.name=='maa-post-job':
            st=threading.Thread(target=api.stop,daemon=True)
            stop_thread[0]=st
            st.start()
            assert stop_paused.wait(2)
            assert api._stop.is_set() and e._stop_posted is False
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',trigger_stop_before_post_worker)
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    try:
        out=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    finally:
        resume_stop.set()
        if stop_thread[0] is not None:
            stop_thread[0].join(2)
    assert posted==[]
    assert out['state']=='stopped' and quarantined==[]


def test_diagnose_first_stop_lock_hold_past_20s_timeout_blocks_capture_and_quarantines(monkeypatch):
    import time as real_time
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    captures=[]
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.version='5.12.2'
    e.session=BridgeSession(b,stop_event=api._stop)
    e.session.capture=lambda **kw: (captures.append(kw),None)[1]
    lock_acquired=threading.Event()
    release_lock=threading.Event()
    def hold_rlock():
        with e._stop_lock:
            lock_acquired.set()
            release_lock.wait(5)
            now[0]=121.0
    holder=threading.Thread(target=hold_rlock,daemon=True); holder.start()
    assert lock_acquired.wait(2)
    def release_after_enter():
        # Wait briefly until diagnose blocks on e._stop_lock after sampling now0=100.
        real_time.sleep(0.05)
        release_lock.set()
    releaser=threading.Thread(target=release_after_enter,daemon=True)
    orig_make=lambda *a,**kw: (releaser.start(),e)[1]
    monkeypatch.setattr(runtime,'Engine',orig_make)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    res=json.loads(api.diagnose(ROOT,'unused',b))
    holder.join(2); releaser.join(2)
    assert captures==[]
    assert res['state']=='failed' and quarantined==[e] and e._native_job_undrained is True


@pytest.mark.parametrize('mode',['invitation_probe','rice_exec_probe','invitation_normal_drain'])
def test_rlock_hold_past_deadline_blocks_native_job_done_across_invitation_exec_and_normal_drain(monkeypatch,tmp_path,mode):
    import sys, types, time as real_time
    from ninja_daily.invite_settings import InvitationLease
    RealEngine=runtime.Engine
    now=[159.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    target_thread_name={
        'invitation_probe':'maa-job-probe',
        'rice_exec_probe':'maa-exec-probe',
        'invitation_normal_drain':'maa-drain-check',
    }[mode]
    done_reads_after_160=[]
    done_reads_total=[0]
    class CountingJob:
        def __init__(self,done_val=False):
            self._done_val=done_val
        @property
        def done(self):
            done_reads_total[0]+=1
            if now[0]>=160.0 and threading.current_thread().name==target_thread_name:
                done_reads_after_160.append(now[0])
            return self._done_val
        @property
        def succeeded(self): return True
        def get(self): return None
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.deadline=160.0
    e.session=BridgeSession(b,stop_event=api._stop)
    lock_acquired=threading.Event()
    release_lock=threading.Event()
    def hold_rlock_to_161():
        with e._stop_lock:
            lock_acquired.set()
            release_lock.wait(5)
            now[0]=161.0
    holder=threading.Thread(target=hold_rlock_to_161,daemon=True)
    held_once=[False]
    orig_start=threading.Thread.start
    def intercept_target(self):
        if self.name==target_thread_name and not held_once[0]:
            held_once[0]=True
            holder.start()
            assert lock_acquired.wait(2)
            def _release():
                real_time.sleep(0.05)
                release_lock.set()
            threading.Thread(target=_release,daemon=True).start()
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',intercept_target)
    if mode=='rice_exec_probe':
        job=CountingJob(done_val=False)
        def stop_job_and_mark_done():
            job._done_val=True
            return types.SimpleNamespace(done=True)
        e.tasker=types.SimpleNamespace(
            post_task=lambda *a,**kw: job,
            post_stop=stop_job_and_mark_done,
        )
        res=e._execute(dict(id='rice',name='收取饭团',entry='entry',overrides={}))
        holder.join(2)
        assert held_once[0] is True and done_reads_after_160==[]
        assert res['state']=='failed'
        return
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=object))
    e.resource=types.SimpleNamespace(register_custom_action=lambda *a: True)
    job=CountingJob(done_val=(mode=='invitation_normal_drain'))
    def stop_inv_and_mark_done():
        job._done_val=True
        return types.SimpleNamespace(done=True)
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: job,
        post_stop=stop_inv_and_mark_done,
    )
    if mode=='invitation_probe':
        res=e.invitation_settings(InvitationLease(tmp_path),'begin')
        holder.join(2)
        assert held_once[0] is True and done_reads_after_160==[]
        assert res['state']=='failed' and '超时' in res['reason']
    else:
        with pytest.raises(RuntimeError,match='引擎未及时停止'):
            e.invitation_settings(InvitationLease(tmp_path),'begin')
        holder.join(2)
        assert held_once[0] is True and done_reads_after_160==[] and e._native_job_undrained is True


@pytest.mark.parametrize('op',['call_native_bounded','post_native_job','wait_drain','invitation_restore'])
def test_isolation_during_post_completion_join_rejects_read_post_drain_and_invitation_restore(monkeypatch,tmp_path,op):
    import sys, types, time as real_time
    from ninja_daily.invite_settings import InvitationLease
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.deadline=1300.0
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop)
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: types.SimpleNamespace(done=True,succeeded=True,get=lambda:None),
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    orig_start=threading.Thread.start
    def fail_post_stop_start(self):
        if self.name=='maa-post-stop':
            raise RuntimeError('cannot start post-stop thread')
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',fail_post_stop_start)
    target_join={
        'call_native_bounded':'maa-native-read',
        'post_native_job':'maa-post-job',
        'wait_drain':'maa-drain-check',
        'invitation_restore':'maa-drain-check',
    }[op]
    fired=[False]
    orig_join=threading.Thread.join
    def isolate_during_join(self,timeout=None):
        if self.name==target_join and timeout is not None and not fired[0]:
            fired[0]=True
            prev_eng=api._engine
            api._engine=e
            try:
                api.stop()
                assert e._stop_finished.wait(2)
                assert e._native_job_undrained is True
            finally:
                api._engine=prev_eng
        return orig_join(self,timeout)
    monkeypatch.setattr(threading.Thread,'join',isolate_during_join)
    if op=='call_native_bounded':
        with pytest.raises(RuntimeError,match='引擎未及时停止'):
            e._call_native_bounded(lambda: (real_time.sleep(0.01),'ok')[1],allow_after_stop=True,timeout=5,raise_on_timeout=True)
        assert fired[0] is True
    elif op=='post_native_job':
        assert e._begin_post_task() is None
        with pytest.raises(RuntimeError,match='引擎未及时停止'):
            e._post_native_job(lambda: (real_time.sleep(0.01),types.SimpleNamespace(done=True))[1],timeout=20)
        assert fired[0] is True
    elif op=='wait_drain':
        class SlightlyDelayedDoneJob:
            @property
            def done(self):
                real_time.sleep(0.01)
                return True
        ok,snap=e._wait_drain_with_snapshot(SlightlyDelayedDoneJob(),5)
        assert fired[0] is True and ok is False and snap is None
    else:
        maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
        monkeypatch.setitem(sys.modules,'maa',maa_pkg)
        monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=object))
        cb_holder=[]
        e.resource=types.SimpleNamespace(register_custom_action=lambda name,cb: (cb_holder.append(cb),True)[1])
        class RestoreDoneJob:
            @property
            def done(self):
                if threading.current_thread().name=='maa-drain-check':
                    real_time.sleep(0.01)
                return True
            @property
            def succeeded(self): return True
            def get(self): return None
        def post_and_run_restore(*a,**kw):
            cb_holder[-1]._outcome['value']=dict(state='unchanged',restore_pending=False)
            return RestoreDoneJob()
        e.tasker=types.SimpleNamespace(
            post_task=post_and_run_restore,
            post_stop=lambda: types.SimpleNamespace(done=True),
        )
        with pytest.raises(RuntimeError,match='引擎未及时停止'):
            e.invitation_settings(InvitationLease(tmp_path),'restore')
        assert fired[0] is True and e._native_job_undrained is True


def test_bounded_finally_stale_rem2_after_isolation_skips_join_and_raises(monkeypatch):
    import types
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop)
    e.tasker=types.SimpleNamespace(post_stop=lambda: types.SimpleNamespace(done=True))
    e._attach_session_guards()
    orig_start=threading.Thread.start
    def fail_post_stop_start(self):
        if self.name=='maa-post-stop':
            raise RuntimeError('cannot start post-stop thread')
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',fail_post_stop_start)
    done_read=threading.Event()
    class DoneOnceJob:
        @property
        def done(self):
            done_read.set()
            return True
        @property
        def succeeded(self): return True
    job=DoneOnceJob()
    orig_is_set=threading.Event.is_set
    orig_wait=threading.Event.wait
    orig_set=threading.Event.set
    in_finally=[False]
    forced_wait_branch=[False]
    probe_exited_wait_succeeded=[False]
    orig_budget=e.session._drain_join_budget
    joins_after_iso=[]
    fired=[False]
    orig_join=threading.Thread.join
    def spy_join(self,timeout=None):
        if fired[0]:
            joins_after_iso.append((self.name,timeout))
        return orig_join(self,timeout)
    monkeypatch.setattr(threading.Thread,'join',spy_join)
    main_tid=threading.get_ident()
    in_finally_after_rem1=[False]
    def hook_set(self):
        if threading.get_ident()==main_tid and done_read.is_set() and not in_finally[0]:
            in_finally[0]=True
        return orig_set(self)
    def hook_budget(cap):
        val=orig_budget(cap)
        if threading.get_ident()==main_tid and cap==0.05 and in_finally[0]:
            if not probe_exited_wait_succeeded[0]:
                in_finally_after_rem1[0]=True
            elif not fired[0]:
                # Exact point right after rem2=budget_fn(0.05) returned 0.05 in finally!
                fired[0]=True
                prev_eng=api._engine
                api._engine=e
                try:
                    api.stop()
                    assert e._stop_finished.wait(2)
                    assert e._native_job_undrained is True
                finally:
                    api._engine=prev_eng
                now[0]=106.0
        return val
    e.session._drain_join_budget=hook_budget
    def hook_is_set(self):
        if (threading.get_ident()==main_tid and in_finally_after_rem1[0]
                and not forced_wait_branch[0]
                and self is not e.session.stop_event
                and self is not getattr(e.session,'_gesture_blocked',None)):
            forced_wait_branch[0]=True
            return False
        return orig_is_set(self)
    def hook_wait(self,timeout=None):
        res=orig_wait(self,timeout)
        if threading.get_ident()==main_tid and forced_wait_branch[0] and not probe_exited_wait_succeeded[0] and timeout==0.05 and res:
            probe_exited_wait_succeeded[0]=True
        return res
    monkeypatch.setattr(threading.Event,'set',hook_set)
    monkeypatch.setattr(threading.Event,'is_set',hook_is_set)
    monkeypatch.setattr(threading.Event,'wait',hook_wait)
    with pytest.raises(RuntimeError,match='引擎未及时停止'):
        runtime.bounded(job,20,e.session,deadline=120.0)
    assert fired[0] is True and joins_after_iso==[]


@pytest.mark.parametrize('case',['already_undrained_no_sinks','isolated_during_join_with_sinks'])
def test_release_sink_preserves_session_guards_and_sink_refs_when_isolated(monkeypatch,case):
    import types, time as real_time
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=(case=='already_undrained_no_sinks')
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop)
    e._attach_session_guards()
    if case=='already_undrained_no_sinks':
        e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.tasker=None
        assert e.release_sink() is False
        assert hasattr(e.session,'_is_undrained') and e.session._is_undrained() is True
        return
    retained_obj=object()
    e.sink=object(); e.sink_id=10; e._retained_sinks=[(55,retained_obj)]
    e.tasker=types.SimpleNamespace(
        remove_context_sink=lambda sid: real_time.sleep(0.01),
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    orig_start=threading.Thread.start
    def fail_post_stop_start(self):
        if self.name=='maa-post-stop':
            raise RuntimeError('cannot start post-stop thread')
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',fail_post_stop_start)
    fired=[False]
    orig_join=threading.Thread.join
    def isolate_during_release_join(self,timeout=None):
        if self.name=='maa-release-sink' and timeout is not None and not fired[0]:
            fired[0]=True
            prev_eng=api._engine
            api._engine=e
            try:
                api.stop()
                assert e._stop_finished.wait(2)
                assert e._native_job_undrained is True
            finally:
                api._engine=prev_eng
        return orig_join(self,timeout)
    monkeypatch.setattr(threading.Thread,'join',isolate_during_release_join)
    assert e.release_sink() is False
    assert fired[0] is True
    assert e.sink_id==10 and e._retained_sinks==[(55,retained_obj)]
    assert hasattr(e.session,'_is_undrained') and e.session._is_undrained() is True


def test_concurrent_rejected_second_run_during_quarantined_fsync_preserves_first_run_report(monkeypatch,tmp_path):
    import os, types
    RealEngine=runtime.Engine
    fsync_entered=threading.Event()
    fsync_release=threading.Event()
    orig_fsync=os.fsync
    def barrier_fsync(fd):
        orig_fsync(fd)
        if api._quarantined and not fsync_entered.is_set():
            fsync_entered.set()
            fsync_release.wait(10)
    monkeypatch.setattr(os,'fsync',barrier_fsync)
    def make_eng(*a,**kw):
        e=RealEngine.__new__(RealEngine)
        e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
        e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
        e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
        e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
        e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
        e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=kw.get('journal')
        e.session=BridgeSession(Bridge(),stop_event=api._stop)
        e.execute=lambda item: (setattr(e,'_native_job_undrained',True),dict(id=item['id'],name=item['name'],state='completed',reason='ok',evidence=[]))[1]
        e.try_close=lambda w=5: False
        return e
    monkeypatch.setattr(runtime,'Engine',make_eng)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    first_out=[None]
    def _run1():
        first_out[0]=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["rice"]}',storage_root=str(tmp_path)))
    t1=threading.Thread(target=_run1,daemon=True); t1.start()
    try:
        assert fsync_entered.wait(5)
        second_out=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["mail"]}',storage_root=str(tmp_path)))
        assert second_out['state']=='failed' and '先前引擎未停止' in second_out['message']
    finally:
        fsync_release.set()
    t1.join(5)
    assert first_out[0] is not None
    assert first_out[0]['state']=='failed'
    assert first_out[0]['total']==1
    assert [r['id'] for r in first_out[0]['results']]==['rice']
    st=json.loads(api.status())
    assert st['total']==1 and [r['id'] for r in st['results']]==['rice']


def test_api_run_past_overall_deadline_launches_zero_bridge_is_stopped_queries(monkeypatch):
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    from ninja_daily import bridge_controller as bc
    monkeypatch.setattr(bc.time,'monotonic',lambda: now[0])
    stop_calls=[]
    stop_barrier=threading.Event()
    class SlowStopBridge(Bridge):
        def isStopped(self):
            stop_calls.append(now[0])
            stop_barrier.wait(5)
            return False
    orig_prepare=api.prepare_task
    def slow_prepare(*a,**kw):
        res=orig_prepare(*a,**kw)
        now[0]=161.0  # past overall deadline 160.0 (100 + 60)
        return res
    monkeypatch.setattr(api,'prepare_task',slow_prepare)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    try:
        out=json.loads(api.run(ROOT,'unused',SlowStopBridge(),'{"tasks":["rice"],"time_limit_seconds":60}'))
        assert out['state']=='stopped'
        assert stop_calls==[]
    finally:
        stop_barrier.set()


def test_post_task_paused_after_stop_lock_check_still_blocked_when_stop_event_sets(monkeypatch):
    import types
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    posted=[]
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.deadline=1300.0
    e.session=BridgeSession(b,stop_event=api._stop)
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: (posted.append((api._stop.is_set(),e._stop_posted)),types.SimpleNamespace(done=True,succeeded=True,get=lambda:None))[1],
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    stop_paused=threading.Event()
    resume_stop=threading.Event()
    orig_stop_async=e.stop_async
    def paused_stop_async(*a,**kw):
        stop_paused.set()
        resume_stop.wait(5)
        return orig_stop_async(*a,**kw)
    e.stop_async=paused_stop_async
    stop_thread=[None]
    # Simulate pause right AFTER _do_post's lock check (inside post_fn wrapper before calling _guarded_post_call).
    orig_post_native=e._post_native_job
    def wrap_post_native(post_fn,timeout=20,*,deadline=None):
        def paused_post_fn():
            st=threading.Thread(target=api.stop,daemon=True)
            stop_thread[0]=st
            st.start()
            assert stop_paused.wait(2)
            assert api._stop.is_set() and e._stop_posted is False
            return post_fn()
        return orig_post_native(paused_post_fn,timeout=timeout,deadline=deadline)
    e._post_native_job=wrap_post_native
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    try:
        out=json.loads(api.run(ROOT,'unused',b,'{"tasks":["rice"]}'))
    finally:
        resume_stop.set()
        if stop_thread[0] is not None:
            stop_thread[0].join(2)
    assert posted==[] and out['state']=='stopped' and quarantined==[]


@pytest.mark.parametrize('case',['try_close_expired_callback','release_sink_second_sink'])
def test_try_close_expired_controller_callback_and_release_sink_second_sink_past_deadline(monkeypatch,case):
    import types
    RealEngine=runtime.Engine
    now=[100.0 if case=='try_close_expired_callback' else 155.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop)
    if case=='try_close_expired_callback':
        calls=[0]
        def callback_exits_at_121():
            calls[0]+=1
            if calls[0]==1:
                now[0]=121.0
                return False
            return True
        e._controller_drained=callback_exits_at_121
        assert e.try_close(5) is False
        assert e._closed is False and e._native_job_undrained is True
        return
    # release_sink starts at 155 with timeout=5 -> deadline=160; primary removes at 159->161.
    removed=[]
    e.sink=object(); e.sink_id=10; e._retained_sinks=[(55,object())]
    def remove_sink(sid):
        removed.append((sid,now[0]))
        if sid==10:
            now[0]=161.0
    e.tasker=types.SimpleNamespace(remove_context_sink=remove_sink)
    now[0]=155.0
    assert e.release_sink(5) is False
    assert [sid for sid,_ in removed]==[10]
    assert e._native_job_undrained is True


@pytest.mark.parametrize('case',['drain_stop_job_then_active_job','exec_get_then_succeeded'])
def test_multi_native_read_stops_before_second_read_past_deadline(monkeypatch,case):
    import types
    RealEngine=runtime.Engine
    now=[159.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.deadline=160.0
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop)
    if case=='drain_stop_job_then_active_job':
        active_done_reads=[]
        class SlowStopJob:
            @property
            def done(self):
                now[0]=161.0
                return True
        class TrackedActiveJob:
            @property
            def done(self):
                active_done_reads.append(now[0])
                return True
        e._stop_job=SlowStopJob()
        ok,snap=e._wait_drain_with_snapshot(TrackedActiveJob(),5,deadline=160.0)
        assert ok is False and snap is None and active_done_reads==[] and e._native_job_undrained is True
        return
    succeeded_reads=[]
    class SlowGetJob:
        done=True
        def get(self):
            now[0]=161.0
            return types.SimpleNamespace(nodes=[])
        @property
        def succeeded(self):
            succeeded_reads.append(now[0])
            return True
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: SlowGetJob(),
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    with pytest.raises(RuntimeError,match='引擎未及时停止'):
        e._execute(dict(id='rice',name='收取饭团',entry='entry',overrides={}))
    assert succeeded_reads==[] and e._native_job_undrained is True


def test_release_sink_serializes_clear_refs_with_lock_and_ignores_obsolete_watchdog_failure(monkeypatch):
    import types
    RealEngine=runtime.Engine
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=True; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=True; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=threading.Event())
    e._attach_session_guards()
    # 1) Obsolete maa-stop-watchdog failing after _stop_deferred is already False must NOT corrupt _native_job_undrained!
    orig_start=threading.Thread.start
    def fail_watchdog(self):
        if self.name=='maa-stop-watchdog':
            raise RuntimeError('delayed watchdog failed')
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',fail_watchdog)
    done_ev=threading.Event()
    e._watch_deferred_read_stop(types.SimpleNamespace(post_stop=lambda: types.SimpleNamespace(done=True)),e._stop_lock,done_ev)
    # Wait briefly for launcher worker to invoke _on_watchdog_start_err.
    import time as real_time
    real_time.sleep(0.05)
    assert e._native_job_undrained is False
    assert e.release_sink() is True
    # 2) Genuine active _stop_deferred=True watchdog failure marks undrained and prevents release_sink from clearing guards!
    e2=RealEngine.__new__(RealEngine)
    e2._active_job=None; e2._stop_job=None; e2._stop_lock=threading.RLock()
    e2._stop_posted=True; e2._stop_in_progress=True; e2._stop_finished=threading.Event()
    e2._stop_deadline=None; e2._native_ops=1; e2._posting_ops=0
    e2._native_ops_zero=threading.Event()
    e2._stop_deferred=True; e2._closed=False; e2._native_job_undrained=False
    e2.sink=object(); e2.sink_id=10; e2._retained_sinks=[(55,object())]; e2.journal=None
    e2.session=BridgeSession(b,stop_event=threading.Event())
    e2._attach_session_guards()
    e2.tasker=types.SimpleNamespace(remove_context_sink=lambda sid: None,post_stop=lambda: types.SimpleNamespace(done=True))
    done_ev2=threading.Event()
    e2._watch_deferred_read_stop(e2.tasker,e2._stop_lock,done_ev2)
    assert done_ev2.wait(2)
    assert e2._native_job_undrained is True
    assert e2.release_sink() is False
    assert e2.sink_id==10 and len(e2._retained_sinks)==1 and hasattr(e2.session,'_is_undrained')


@pytest.mark.parametrize('path',[
    'run_final_current_day',
    'run_except_getattr_bridge',
    'query_stopped_cond_lock_hold',
    'engine_init_load_native',
    'session_ready_foreground',
])
def test_post_deadline_zero_bridge_is_stopped_across_four_r22_paths(monkeypatch,tmp_path,path):
    import sys, types, time as real_time
    from ninja_daily import bridge_controller as bc
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(bc.time,'monotonic',lambda: now[0])
    api._clear_stop_state()
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    if path=='run_final_current_day':
        from ninja_daily.journal import Journal
        is_stopped_times=[]
        class TrackBridge(Bridge):
            def isStopped(self):
                is_stopped_times.append(now[0])
                return False
        exec_done=[False]
        def make_eng(*a,**kw):
            return types.SimpleNamespace(
                session=types.SimpleNamespace(capture_metrics={}),
                execute=lambda item: (exec_done.__setitem__(0,True),dict(id=item['id'],name=item['name'],state='checked_unverified',reason='ok',evidence=[]))[1],
                try_close=lambda w=5: True, release_sink=lambda: True,
            )
        orig_current_day=Journal.current_day
        def crossing_current_day(self):
            day=orig_current_day(self)
            if exec_done[0] and now[0]<161.0:
                now[0]=161.0
            return day
        monkeypatch.setattr(Journal,'current_day',crossing_current_day)
        monkeypatch.setattr(runtime,'Engine',make_eng)
        now[0]=100.0
        out=json.loads(api.run(ROOT,'unused',TrackBridge(),'{"tasks":["rice"],"time_limit_seconds":60}',str(tmp_path)))
        assert out['state']=='stopped'
        assert all(t<160.0 for t in is_stopped_times)
        return
    if path=='run_except_getattr_bridge':
        is_stopped_times=[]
        in_except=[False]
        class CrossingGetattrBridge(Bridge):
            @property
            def isStopped(self):
                if in_except[0]:
                    now[0]=161.0
                return lambda: (is_stopped_times.append(now[0]),False)[1]
        def fail_eng(*a,**kw):
            in_except[0]=True
            raise RuntimeError('boom at 159')
        monkeypatch.setattr(runtime,'Engine',fail_eng)
        now[0]=100.0
        out=json.loads(api.run(ROOT,'unused',CrossingGetattrBridge(),'{"tasks":["rice"],"time_limit_seconds":60}'))
        assert out['state']=='stopped'
        assert all(t<160.0 for t in is_stopped_times)
        return
    if path=='query_stopped_cond_lock_hold':
        now[0]=159.0
        called=[]
        acquired=threading.Event()
        release=threading.Event()
        def hold_cond():
            with bc._STOP_PROBE_COND:
                acquired.set()
                release.wait(5)
                now[0]=161.0
        h=threading.Thread(target=hold_cond,daemon=True); h.start()
        assert acquired.wait(2)
        def _rel():
            real_time.sleep(0.05)
            release.set()
        r=threading.Thread(target=_rel,daemon=True); r.start()
        res=bc.query_stopped_bounded(lambda: (called.append(now[0]),False)[1],deadline=160.0)
        h.join(2); r.join(2)
        assert res is False and called==[]
        return
    if path=='engine_init_load_native':
        now[0]=159.0
        res_constructions=[]
        stop_times=[]
        class TrackBridge(Bridge):
            def isStopped(self):
                stop_times.append(now[0])
                return False
        maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
        monkeypatch.setitem(sys.modules,'maa',maa_pkg)
        monkeypatch.setitem(sys.modules,'maa.resource',types.SimpleNamespace(Resource=lambda: res_constructions.append(now[0])))
        monkeypatch.setitem(sys.modules,'maa.tasker',types.SimpleNamespace(Tasker=lambda: None))
        def slow_load_native(ld,lg):
            now[0]=161.0
            return '5.12.2'
        monkeypatch.setattr(runtime,'load_native',slow_load_native)
        with pytest.raises(RuntimeError,match='引擎未及时停止'):
            runtime.Engine(ROOT,'unused',TrackBridge(),threading.Event(),deadline=160.0)
        assert res_constructions==[]
        assert all(t<160.0 for t in stop_times)
        return
    # session_ready_foreground
    now[0]=159.0
    stop_times=[]
    class FgCrossingBridge(Bridge):
        def isStopped(self):
            stop_times.append(now[0])
            return False
        def isGameForeground(self):
            now[0]=161.0
            return True
    sess=BridgeSession(FgCrossingBridge(),stop_event=threading.Event(),deadline=160.0,clock=lambda: now[0])
    with pytest.raises(RuntimeError,match='运行时间预算已到'):
        sess.ready()
    assert stop_times==[159.0]


def test_invitation_restore_propagates_isolation_runtime_error_from_bounded_probe_join(monkeypatch,tmp_path):
    import sys, types, time as real_time
    from ninja_daily.invite_settings import InvitationLease
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.deadline=1300.0
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop)
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=object))
    cb_holder=[]
    e.resource=types.SimpleNamespace(register_custom_action=lambda name,cb: (cb_holder.append(cb),True)[1])
    class SlightlyDelayedProbeJob:
        @property
        def done(self):
            if threading.current_thread().name=='maa-job-probe':
                real_time.sleep(0.01)
            return True
        @property
        def succeeded(self): return True
        def get(self): return None
    def post_and_run_restore(*a,**kw):
        cb_holder[-1]._outcome['value']=dict(state='unchanged',restore_pending=False)
        return SlightlyDelayedProbeJob()
    e.tasker=types.SimpleNamespace(
        post_task=post_and_run_restore,
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    orig_start=threading.Thread.start
    def fail_post_stop(self):
        if self.name=='maa-post-stop':
            raise RuntimeError('cannot start post-stop thread')
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',fail_post_stop)
    fired=[False]
    orig_join=threading.Thread.join
    def isolate_during_probe_join(self,timeout=None):
        if self.name=='maa-job-probe' and timeout is not None and not fired[0]:
            fired[0]=True
            prev_eng=api._engine
            api._engine=e
            try:
                api.stop()
                assert e._stop_finished.wait(2)
                assert e._native_job_undrained is True
            finally:
                api._engine=prev_eng
        return orig_join(self,timeout)
    monkeypatch.setattr(threading.Thread,'join',isolate_during_probe_join)
    with pytest.raises(RuntimeError,match='引擎未及时停止'):
        e.invitation_settings(InvitationLease(tmp_path),'restore')
    assert fired[0] is True and e._native_job_undrained is True


@pytest.mark.parametrize('case',['bounded_shorter_remaining_0_01','execute_past_overall_deadline_161'])
def test_bounded_and_execute_finally_wait_never_use_stale_rem_join_budget(monkeypatch,case):
    import types
    RealEngine=runtime.Engine
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop)
    e._attach_session_guards()
    main_tid=threading.get_ident()
    orig_wait=threading.Event.wait
    orig_is_set=threading.Event.is_set
    if case=='bounded_shorter_remaining_0_01':
        now=[100.0]
        monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
        done_read=threading.Event()
        class DoneJob:
            @property
            def done(self):
                done_read.set()
                return True
            @property
            def succeeded(self): return True
        orig_budget=e.session._drain_join_budget
        pushed=[False]
        forced=[False]
        waits_after_push=[]
        def hook_budget(cap):
            val=orig_budget(cap)
            if threading.get_ident()==main_tid and cap==0.05 and done_read.is_set() and not pushed[0]:
                pushed[0]=True
                now[0]=119.99  # only 0.01s left before deadline=120.0!
            return val
        e.session._drain_join_budget=hook_budget
        def hook_is_set(self):
            if threading.get_ident()==main_tid and pushed[0] and not forced[0] and orig_is_set(self):
                forced[0]=True
                return False
            return orig_is_set(self)
        def spy_wait(self,timeout=None):
            if threading.get_ident()==main_tid and pushed[0] and timeout is not None and timeout>0:
                waits_after_push.append(timeout)
            return orig_wait(self,timeout)
        monkeypatch.setattr(threading.Event,'is_set',hook_is_set)
        monkeypatch.setattr(threading.Event,'wait',spy_wait)
        runtime.bounded(DoneJob(),20,e.session,deadline=120.0)
        assert pushed[0] is True
        assert all(w<=0.011 for w in waits_after_push)
        return
    # execute_past_overall_deadline_161
    now=[159.0]
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    e.deadline=160.0
    class AdvanceAtProbeJob:
        def __init__(self):
            self._stopped=False
        @property
        def done(self):
            if threading.current_thread().name=='maa-exec-probe' and now[0]<161.0:
                now[0]=161.0
            return self._stopped
        @property
        def succeeded(self): return False
        def get(self): return None
    job=AdvanceAtProbeJob()
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: job,
        post_stop=lambda: (setattr(job,'_stopped',True),types.SimpleNamespace(done=True))[1],
    )
    in_finally=[False]
    orig_stop_drain=e._stop_and_drain
    def mark_after_stop_drain(*a,**kw):
        ok=orig_stop_drain(*a,**kw)
        in_finally[0]=True
        return ok
    e._stop_and_drain=mark_after_stop_drain
    finally_waits=[]
    def spy_wait_exec(self,timeout=None):
        if threading.get_ident()==main_tid and in_finally[0] and timeout is not None and timeout>=0.04:
            finally_waits.append(timeout)
        return orig_wait(self,timeout)
    monkeypatch.setattr(threading.Event,'wait',spy_wait_exec)
    res=e._execute(dict(id='rice',name='收取饭团',entry='entry',overrides={}))
    assert res['state']=='failed' and in_finally[0] is True
    assert finally_waits==[]


def test_diagnose_diagnostic_capture_blocked_after_isolation_and_stop(monkeypatch):
    import types
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    cap_calls=[]
    class TrackCaptureBridge(Bridge):
        def capture(self):
            cap_calls.append(now[0])
            return b'fake'
        def releaseCapture(self): pass
    e=RealEngine.__new__(RealEngine); b=TrackCaptureBridge()
    e.version='5.12.2'
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.tasker=types.SimpleNamespace(post_stop=lambda: types.SimpleNamespace(done=True))
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop)
    e._attach_session_guards()
    orig_start=threading.Thread.start
    def fail_watchdog(self):
        if self.name=='maa-stop-watchdog':
            raise RuntimeError('cannot start watchdog')
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',fail_watchdog)
    orig_call_native=e._call_native
    def isolate_before_fn(fn,*,allow_after_stop=True,default=None,deadline=None):
        def wrapped():
            prev=api._engine; api._engine=e
            try:
                api.stop()
                assert e._stop_finished.wait(2)
                assert e._native_job_undrained is True
            finally:
                api._engine=prev
            return fn()
        return orig_call_native(wrapped,allow_after_stop=allow_after_stop,default=default,deadline=deadline)
    e._call_native=isolate_before_fn
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    res=json.loads(api.diagnose(ROOT,'unused',b))
    assert cap_calls==[]
    assert res['state']=='failed' and quarantined==[e]


@pytest.mark.parametrize('case',['click_last_stopped_crosses_160','first_stopped_crosses_160_before_is_ready'])
def test_session_ready_and_click_recheck_deadline_after_every_stopped_call(case):
    now=[159.9 if case=='click_last_stopped_crosses_160' else 159.0]
    taps=[]
    stop_times=[]
    class CrossingBridge(Bridge):
        def isStopped(self):
            stop_times.append(now[0])
            if case=='first_stopped_crosses_160_before_is_ready' and len(stop_times)==1:
                now[0]=161.0
            elif case=='click_last_stopped_crosses_160' and len(stop_times)==3:
                now[0]=161.0
            return False
        def isReady(self):
            # Mirror ControlBridge.java:22 checking !isStopped() inside isReady().
            return not self.isStopped()
        def tap(self,x,y):
            taps.append((x,y,now[0]))
            return True
    sess=BridgeSession(CrossingBridge(),stop_event=threading.Event(),deadline=160.0,
                       day='2026-10-01',day_provider=lambda: '2026-10-01',clock=lambda: now[0])
    sess.viewport=Viewport.resolve(1280,720)
    sess.frame_at=now[0]
    if case=='click_last_stopped_crosses_160':
        assert sess.click(640,360) is False
        assert taps==[] and '时间' in sess.failure
    else:
        with pytest.raises(RuntimeError,match='运行时间预算已到'):
            sess.ready()
        assert stop_times==[159.0]


@pytest.mark.parametrize('case',['try_close_fast_callback_exits_at_121','release_sink_commit_gate_held_to_161'])
def test_try_close_uncontended_fast_check_and_release_sink_commit_gate_reject_past_deadline(monkeypatch,case):
    import types, time as real_time
    RealEngine=runtime.Engine
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop)
    e._attach_session_guards()
    if case=='try_close_fast_callback_exits_at_121':
        now=[100.0]
        monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
        def slow_ctrl_drained():
            now[0]=121.0
            return True
        e._controller_drained=slow_ctrl_drained
        assert e.try_close(5) is False
        assert e._closed is False and e._native_job_undrained is True
        return
    # release_sink_commit_gate_held_to_161: both sinks removed at 159 (deadline 160), gate held to 161.
    now=[155.0]
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    e.sink=object(); e.sink_id=10; e._retained_sinks=[(55,object())]
    removed=[]
    lock_acquired=threading.Event()
    release_lock=threading.Event()
    def hold_gate_to_161():
        with e._stop_lock:
            lock_acquired.set()
            release_lock.wait(5)
            now[0]=161.0
    holder=threading.Thread(target=hold_gate_to_161,daemon=True)
    def remove_then_hold(sid):
        removed.append(sid)
        if sid==55:
            now[0]=159.0
    e.tasker=types.SimpleNamespace(remove_context_sink=remove_then_hold)
    orig_join=threading.Thread.join
    held=[False]
    def grab_gate_during_join(self,timeout=None):
        res=orig_join(self,timeout)
        if self.name=='maa-release-sink' and timeout is not None and not held[0]:
            held[0]=True
            holder.start()
            assert lock_acquired.wait(2)
            def _rel():
                real_time.sleep(0.05)
                release_lock.set()
            threading.Thread(target=_rel,daemon=True).start()
        return res
    monkeypatch.setattr(threading.Thread,'join',grab_gate_during_join)
    assert e.release_sink(5) is False
    holder.join(2)
    assert held[0] is True and e._native_job_undrained is True
    assert e.sink_id==10 and len(e._retained_sinks)==1 and hasattr(e.session,'_is_undrained')


@pytest.mark.parametrize('case',['maa_task_detail_second_node_past_160','post_overall_deadline_skips_get_nodes_succeeded'])
def test_result_node_loop_and_post_overall_deadline_skip_native_reads(monkeypatch,case):
    import enum, importlib.util, sys, types
    from pathlib import Path
    if 'strenum' not in sys.modules:
        monkeypatch.setitem(sys.modules,'strenum',types.SimpleNamespace(StrEnum=getattr(enum,'StrEnum',enum.Enum)))
    define_path=Path(__file__).resolve().parents[1]/'vendor'/'maafw'/'maa'/'define.py'
    spec=importlib.util.spec_from_file_location('_test_maa_define',define_path)
    maa_define=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(maa_define)
    TaskDetail=maa_define.TaskDetail
    RealEngine=runtime.Engine
    now=[159.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.deadline=160.0
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop)
    if case=='maa_task_detail_second_node_past_160':
        queried_nids=[]
        succeeded_reads=[]
        def fetch_node(nid):
            queried_nids.append((nid,now[0]))
            if nid==1:
                now[0]=161.0
            return types.SimpleNamespace(name=f'n{nid}',completed=True,action=None)
        detail=TaskDetail(task_id=1,entry='entry',node_id_list=[1,2],status=None,node_detail_func=fetch_node)
        class TwoNodeJob:
            done=True
            def get(self): return detail
            @property
            def succeeded(self):
                succeeded_reads.append(now[0])
                return True
        e.tasker=types.SimpleNamespace(
            post_task=lambda *a,**kw: TwoNodeJob(),
            post_stop=lambda: types.SimpleNamespace(done=True),
        )
        with pytest.raises(RuntimeError,match='引擎未及时停止'):
            e._execute(dict(id='rice',name='收取饭团',entry='entry',overrides={}))
        assert queried_nids==[(1,159.0)] and succeeded_reads==[] and e._native_job_undrained is True
        return
    # post_overall_deadline_skips_get_nodes_succeeded
    reads=[]
    class LateStopJob:
        def __init__(self): self._done=False
        @property
        def done(self):
            if threading.current_thread().name=='maa-exec-probe' and now[0]<161.0:
                now[0]=161.0
            return self._done
        def get(self):
            reads.append(('get',now[0]))
            return types.SimpleNamespace(nodes=[])
        @property
        def succeeded(self):
            reads.append(('succeeded',now[0]))
            return True
    job=LateStopJob()
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: job,
        post_stop=lambda: (setattr(job,'_done',True),types.SimpleNamespace(done=True))[1],
    )
    res=e._execute(dict(id='rice',name='收取饭团',entry='entry',overrides={}))
    assert res['state']=='failed' and reads==[]


def test_free_reward_receipts_current_day_crossing_overall_deadline_blocks_is_stopped_and_add_sink(monkeypatch,tmp_path):
    import sys, types
    from ninja_daily.journal import Journal
    RealEngine=runtime.Engine
    now=[159.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    from ninja_daily import free_reward_receipts as frr
    monkeypatch.setattr(frr.time,'monotonic',lambda: now[0])
    journal=Journal(tmp_path)
    journal.start_run({'tasks':['rice']})
    orig_day=journal.current_day
    day_calls=[0]
    def crossing_day():
        d=orig_day()
        day_calls[0]+=1
        if day_calls[0]==1:
            now[0]=161.0
        return d
    journal.current_day=crossing_day
    stop_times=[]
    sink_adds=[]
    class TrackBridge(Bridge):
        def isStopped(self):
            stop_times.append(now[0])
            return False
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=object))
    e=RealEngine.__new__(RealEngine); b=TrackBridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=journal
    e.deadline=160.0
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop,deadline=160.0,clock=lambda: now[0])
    e.tasker=types.SimpleNamespace(
        add_context_sink=lambda s: (sink_adds.append(now[0]),1)[1],
        post_task=lambda *a,**kw: types.SimpleNamespace(done=True,succeeded=True,get=lambda:None),
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    with pytest.raises(RuntimeError,match='引擎未及时停止'):
        e.execute(dict(id='rice',name='收取饭团',entry='entry',overrides={}))
    assert all(t<160.0 for t in stop_times)
    assert sink_adds==[]


def test_stop_probe_worker_rechecks_stop_event_after_stop_deadline_fn(monkeypatch):
    from ninja_daily import bridge_controller as bc
    now=[159.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(bc.time,'monotonic',lambda: now[0])
    api._clear_stop_state()
    fn_calls=[]
    sd_calls=[0]
    def trigger_stop_inside_sd_fn():
        sd_calls[0]+=1
        # 1st call is inside caller's with _STOP_PROBE_COND:; 2nd call is inside _stop_probe_worker()!
        if sd_calls[0]==2:
            api.stop()
            return 164.0
        return None
    res=bc.query_stopped_bounded(
        lambda: (fn_calls.append(api._stop.is_set()),False)[1],
        stop_event=api._stop,
        deadline=160.0,
        stop_deadline_fn=trigger_stop_inside_sd_fn,
    )
    assert res is True and fn_calls==[]


def test_invitation_restore_stop_async_launch_failure_propagates_isolation_runtime_error(monkeypatch,tmp_path):
    import sys, types
    from ninja_daily.invite_settings import InvitationLease
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.deadline=1300.0
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop)
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=object))
    e.resource=types.SimpleNamespace(register_custom_action=lambda name,cb: True)
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: types.SimpleNamespace(done=True,succeeded=False,get=lambda:None),
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    orig_start=threading.Thread.start
    def fail_post_stop(self):
        if self.name=='maa-post-stop':
            raise RuntimeError('cannot start post-stop thread')
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',fail_post_stop)
    with pytest.raises(RuntimeError,match='引擎未及时停止'):
        e.invitation_settings(InvitationLease(tmp_path),'restore')
    assert e._native_job_undrained is True


@pytest.mark.parametrize('case',['bounded_probe_loop','execute_probe_loop'])
def test_probe_loops_never_call_fixed_wait_0_05_after_deadline(monkeypatch,case):
    import types
    RealEngine=runtime.Engine
    now=[159.0]
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.deadline=160.0
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop)
    e._attach_session_guards()
    target_name='maa-job-probe' if case=='bounded_probe_loop' else 'maa-exec-probe'
    probe_waits_after_160=[]
    orig_wait=threading.Event.wait
    def spy_probe_wait(self,timeout=None):
        if threading.current_thread().name==target_name and now[0]>=160.0 and timeout is not None and timeout>0:
            probe_waits_after_160.append(timeout)
        return orig_wait(self,timeout)
    monkeypatch.setattr(threading.Event,'wait',spy_probe_wait)
    class CrossingDoneJob:
        def __init__(self): self._done=False
        @property
        def done(self):
            if threading.current_thread().name==target_name and now[0]<161.0:
                now[0]=161.0
            return self._done
        @property
        def succeeded(self): return False
        def get(self): return None
    job=CrossingDoneJob()
    if case=='bounded_probe_loop':
        with pytest.raises(TimeoutError):
            runtime.bounded(job,0,e.session,deadline=160.0)
        assert probe_waits_after_160==[]
        return
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: job,
        post_stop=lambda: (setattr(job,'_done',True),types.SimpleNamespace(done=True))[1],
    )
    res=e._execute(dict(id='rice',name='收取饭团',entry='entry',overrides={}))
    assert res['state']=='failed' and probe_waits_after_160==[]


def test_undrained_engine_blocks_controller_click_immediately(monkeypatch):
    import types
    RealEngine=runtime.Engine
    now=[279.9]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    taps=[]
    class TapBridge(Bridge):
        def tap(self,x,y):
            taps.append((x,y,now[0]))
            return True
    e=RealEngine.__new__(RealEngine); b=TapBridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.deadline=1000.0
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop,deadline=1000.0,clock=lambda: now[0])
    e.session.viewport=Viewport.resolve(1280,720)
    e.session.frame_at=279.9
    e._attach_session_guards()
    assert e._begin_post_task(deadline=280.0) is None
    now[0]=280.5
    with pytest.raises(RuntimeError,match='引擎未及时停止'):
        e._post_native_job(lambda: types.SimpleNamespace(done=True),timeout=180,deadline=280.0)
    assert e._native_job_undrained is True
    assert e.session.click(640,360) is False
    assert taps==[]


@pytest.mark.parametrize('case',['stop_during_clock_before_capture','cv2_import_past_20s_deadline','get_node_data_isolated_at_clock'])
def test_diagnose_capture_blocks_after_clock_stop_or_20s_deadline_before_bridge_capture(monkeypatch,case):
    import builtins, types
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    cap_calls=[]
    node_calls=[]
    class TrackBridge(Bridge):
        def capture(self):
            cap_calls.append(now[0])
            return b'fake'
        def releaseCapture(self): pass
    e=RealEngine.__new__(RealEngine); b=TrackBridge()
    e.version='5.12.2'
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.tasker=types.SimpleNamespace(post_stop=lambda: types.SimpleNamespace(done=True))
    e.resource=types.SimpleNamespace(get_node_data=lambda name: (node_calls.append(name),{'recognition':{'param':{}}})[1])
    api._clear_stop_state()
    orig_start=threading.Thread.start
    def fail_watchdog(self):
        if self.name=='maa-stop-watchdog':
            raise RuntimeError('cannot start watchdog')
        orig_start(self)
    if case=='stop_during_clock_before_capture':
        monkeypatch.setattr(threading.Thread,'start',fail_watchdog)
        fired=[False]
        def trigger_stop_clock():
            if threading.current_thread().name=='maa-native-read' and not fired[0]:
                fired[0]=True
                prev=api._engine; api._engine=e
                try:
                    api.stop()
                    assert e._stop_finished.wait(2)
                finally:
                    api._engine=prev
            return now[0]
        e.session=BridgeSession(b,stop_event=api._stop,clock=trigger_stop_clock)
        e._attach_session_guards()
        monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
        quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
        res=json.loads(api.diagnose(ROOT,'unused',b))
        assert cap_calls==[] and res['state']=='failed' and quarantined==[e]
        return
    if case=='cv2_import_past_20s_deadline':
        e.session=BridgeSession(b,stop_event=api._stop,clock=lambda: now[0])
        e._attach_session_guards()
        orig_import=builtins.__import__
        def slow_cv2_import(name,*a,**kw):
            if name=='cv2' and threading.current_thread().name=='maa-native-read':
                now[0]=121.0
            return orig_import(name,*a,**kw)
        monkeypatch.setattr(builtins,'__import__',slow_cv2_import)
        monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: e)
        quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
        res=json.loads(api.diagnose(ROOT,'unused',b))
        assert cap_calls==[] and res['state']=='failed' and quarantined==[e]
        return
    # get_node_data_isolated_at_clock: isolation during _call_native()'s monotonic() check blocks fn()
    e.session=BridgeSession(b,stop_event=api._stop,clock=lambda: now[0])
    e._attach_session_guards()
    orig_mono=runtime.time.monotonic
    fired=[False]
    def isolate_on_worker_mono():
        if threading.current_thread().name=='maa-native-read' and not fired[0] and e._native_ops>0:
            fired[0]=True
            e._native_job_undrained=True
        return orig_mono()
    monkeypatch.setattr(runtime.time,'monotonic',isolate_on_worker_mono)
    with pytest.raises(RuntimeError,match='引擎未及时停止'):
        e._call_native_bounded(lambda: e.resource.get_node_data('主页面检测_back'),allow_after_stop=False,default=None,timeout=20,raise_on_timeout=True)
    assert node_calls==[]


@pytest.mark.parametrize('case',['past_task_deadline_after_mark_drained','day_check_past_deadline_after_done'])
def test_already_drained_task_past_task_deadline_or_day_check_never_false_quarantines(monkeypatch,case):
    import types
    RealEngine=runtime.Engine
    now=[100.0 if case=='past_task_deadline_after_mark_drained' else 159.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.deadline=1000.0 if case=='past_task_deadline_after_mark_drained' else 160.0
    api._clear_stop_state()
    if case=='past_task_deadline_after_mark_drained':
        e.session=BridgeSession(b,stop_event=api._stop,deadline=1000.0,clock=lambda: now[0])
        e.tasker=types.SimpleNamespace(
            post_task=lambda *a,**kw: (now.__setitem__(0,279.0),types.SimpleNamespace(done=True,succeeded=True,get=lambda:None))[1],
            post_stop=lambda: types.SimpleNamespace(done=True),
        )
        orig_mark=e._mark_drained
        def advance_past_task_dl():
            orig_mark()
            now[0]=281.0
        e._mark_drained=advance_past_task_dl
        res=e._execute(dict(id='rice',name='收取饭团',entry='entry',overrides={}))
        assert res['state']=='failed' and e._native_job_undrained is False
        assert e.try_close(5) is True
        return
    # day_check_past_deadline_after_done
    day_calls=[0]
    def crossing_day():
        day_calls[0]+=1
        if day_calls[0]>=2:
            now[0]=161.0
        return '2026-10-01'
    e.session=BridgeSession(b,stop_event=api._stop,deadline=160.0,day='2026-10-01',day_provider=crossing_day,clock=lambda: now[0])
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: types.SimpleNamespace(done=True,succeeded=True,get=lambda:None),
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    res=e._execute(dict(id='rice',name='收取饭团',entry='entry',overrides={}))
    assert res['state']=='failed' and e._native_job_undrained is False
    assert e.try_close(5) is True


@pytest.mark.parametrize('case',['stop_event_set_during_first_stopped','total_deadline_crossed_during_first_stopped'])
def test_session_ready_stops_immediately_on_stop_event_or_total_deadline_after_first_stopped(case):
    now=[159.0]
    stop_ev=threading.Event()
    calls=[]
    class TrackBridge(Bridge):
        def isStopped(self):
            calls.append(('isStopped',now[0]))
            if case=='stop_event_set_during_first_stopped':
                stop_ev.set()
            else:
                now[0]=161.0
            return False
        def isReady(self):
            calls.append(('isReady',now[0]))
            return True
        def isGameForeground(self):
            calls.append(('isGameForeground',now[0]))
            return True
    sess=BridgeSession(TrackBridge(),stop_event=stop_ev,deadline=160.0,clock=lambda: now[0])
    expected='已停止' if case=='stop_event_set_during_first_stopped' else '运行时间预算已到'
    with pytest.raises(RuntimeError,match=expected):
        sess.ready()
    assert calls==[('isStopped',159.0)]


def test_enter_native_op_rejects_deadline_expired_during_zero_event_clear(monkeypatch):
    RealEngine=runtime.Engine
    now=[159.0]
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    class AdvancingClearEvent(threading.Event):
        def clear(self):
            now[0]=161.0
            super().clear()
    e._native_ops_zero=AdvancingClearEvent(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.session=BridgeSession(b,stop_event=threading.Event())
    done_reads=[]
    class CountJob:
        @property
        def done(self):
            done_reads.append(now[0])
            return True
    with pytest.raises(InterruptedError):
        e._read_job_done(CountJob(),deadline=160.0)
    assert done_reads==[] and e._native_ops==0 and e._native_ops_zero.is_set()
    assert e._drain_snapshot_ready(CountJob(),deadline=160.0) is None
    assert done_reads==[]


def test_register_callbacks_aborts_immediately_when_stop_set_mid_batch(monkeypatch):
    import sys, types
    import ninja_daily
    from ninja_daily.callbacks import register_callbacks
    stop_ev=threading.Event()
    registered=[]
    class StopOnResetResource:
        def register_custom_recognition(self,name,cb):
            registered.append(('rec',name))
            return True
        def register_custom_action(self,name,cb):
            registered.append(('act',name))
            if name=='ResetCount':
                stop_ev.set()
            return True
    class DummyAction: pass
    class DummyCount:
        @staticmethod
        def reset_count(): pass
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=DummyAction))
    monkeypatch.setitem(sys.modules,'maa.custom_recognition',types.SimpleNamespace(CustomRecognition=object))
    monkeypatch.setitem(sys.modules,'maa.define',types.SimpleNamespace(OCRResult=object))
    registry=types.SimpleNamespace(recognitions={'Count':DummyCount},actions={'ResetCount':DummyAction})
    monkeypatch.setitem(sys.modules,'mr3a_registry',types.SimpleNamespace(Registry=registry))
    upstream=types.SimpleNamespace(Count=DummyCount)
    monkeypatch.setitem(sys.modules,'ninja_daily.upstream_callbacks',upstream)
    monkeypatch.setattr(ninja_daily,'upstream_callbacks',upstream,raising=False)
    sess=BridgeSession(Bridge(),stop_event=stop_ev)
    with pytest.raises(InterruptedError,match='用户停止'):
        register_callbacks(StopOnResetResource(),sess,ROOT)
    actions=[name for kind,name in registered if kind=='act']
    assert actions==['ResetCount']


def test_receipt_observer_valid_enforces_20s_step_deadline_not_just_overall_deadline(monkeypatch,tmp_path):
    import sys, types
    from ninja_daily.journal import Journal
    from ninja_daily import free_reward_receipts as frr
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(frr.time,'monotonic',lambda: now[0])
    journal=Journal(tmp_path)
    journal.start_run({'tasks':['rice']})
    orig_day=journal.current_day
    day_calls=[0]
    def crossing_20s_step():
        d=orig_day()
        day_calls[0]+=1
        if day_calls[0]==1:
            now[0]=121.0  # past valid_dl=120.0 while still < overall_deadline=160.0!
        return d
    journal.current_day=crossing_20s_step
    bridge_calls=[]
    class TrackBridge(Bridge):
        def isStopped(self): bridge_calls.append(('isStopped',now[0])); return False
        def isReady(self): bridge_calls.append(('isReady',now[0])); return True
        def isGameForeground(self): bridge_calls.append(('isGameForeground',now[0])); return True
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=object))
    e=RealEngine.__new__(RealEngine); b=TrackBridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=journal
    e.deadline=160.0
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop,deadline=160.0,clock=lambda: now[0])
    e.tasker=types.SimpleNamespace(
        add_context_sink=lambda s: 1,
        post_task=lambda *a,**kw: types.SimpleNamespace(done=True,succeeded=True,get=lambda:None),
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    with pytest.raises(RuntimeError,match='引擎未及时停止'):
        e.execute(dict(id='rice',name='收取饭团',entry='entry',overrides={}))
    assert all(t<120.0 for _,t in bridge_calls)


def test_try_close_fast_check_enforces_min_of_close_deadline_and_stop_deadline(monkeypatch):
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=threading.Event())
    def stop_at_103_then_106():
        now[0]=103.0
        e._stop_deadline=108.0  # later than close fast_deadline=105.0!
        now[0]=106.0
        return True
    e._controller_drained=stop_at_103_then_106
    assert e.try_close(5) is False
    assert e._closed is False and e._native_job_undrained is True


def test_stop_probe_overdue_false_return_is_reported_expired_and_keeps_task_unstarted(monkeypatch):
    from ninja_daily import bridge_controller as bc
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(bc.time,'monotonic',lambda: now[0])
    api._clear_stop_state()
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    engine_built=[]
    class OverdueBridge(Bridge):
        def isStopped(self):
            now[0]=161.0
            return False
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: (engine_built.append(1),None)[1])
    out=json.loads(api.run(ROOT,'unused',OverdueBridge(),'{"tasks":["rice"],"time_limit_seconds":60}'))
    assert out['state']=='stopped'
    assert engine_built==[]
    assert out['results'][0]['id']=='rice' and out['results'][0].get('unstarted') is True


@pytest.mark.parametrize('case',['stop_probe_fast_wait','drain_first_wait','watchdog_wait'])
def test_no_positive_waits_after_deadline_in_stop_probe_drain_and_watchdog(monkeypatch,case):
    import types
    from ninja_daily import bridge_controller as bc
    RealEngine=runtime.Engine
    if case=='stop_probe_fast_wait':
        now=[159.999]
        monkeypatch.setattr(bc.time,'monotonic',lambda: now[0])
        rel=threading.Event()
        # Advance clock to 161 inside _STOP_PROBE_COND.notify() right after enqueueing at 159.999.
        orig_notify=bc._STOP_PROBE_COND.notify
        advanced=[False]
        def adv_notify(*a,**kw):
            res=orig_notify(*a,**kw)
            if not advanced[0]:
                advanced[0]=True
                now[0]=161.0
            return res
        monkeypatch.setattr(bc._STOP_PROBE_COND,'notify',adv_notify)
        try:
            stopped,expired=bc.query_stopped_bounded(lambda: (rel.wait(2),False)[1],deadline=160.0,report_expired=True)
            assert stopped is False and expired is True and advanced[0] is True
        finally:
            rel.set()
        return
    if case=='drain_first_wait':
        now=[159.0]
        monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
        e=RealEngine.__new__(RealEngine); b=Bridge()
        e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
        e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
        e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
        e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
        e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
        e.session=BridgeSession(b,stop_event=threading.Event())
        orig_start_daemon=runtime._start_daemon
        def adv_on_launch(*a,**kw):
            h=orig_start_daemon(*a,**kw)
            now[0]=161.0
            return h
        monkeypatch.setattr(runtime,'_start_daemon',adv_on_launch)
        main_tid=threading.get_ident()
        waits=[]
        orig_wait=threading.Event.wait
        def spy_wait(self,timeout=None):
            if threading.get_ident()==main_tid and now[0]>=160.0 and timeout is not None and timeout>0:
                waits.append(timeout)
            return orig_wait(self,timeout)
        monkeypatch.setattr(threading.Event,'wait',spy_wait)
        ok,snap=e._wait_drain_with_snapshot(HungJob(),5,deadline=160.0)
        assert ok is False and snap is None and waits==[]
        return
    # watchdog_wait
    now=[106.0]
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=True; e._stop_in_progress=True; e._stop_finished=threading.Event()
    e._stop_deadline=105.0; e._native_ops=1; e._posting_ops=0
    e._native_ops_zero=threading.Event()
    e._stop_deferred=True; e._closed=False; e._native_job_undrained=False
    e.session=BridgeSession(b,stop_event=threading.Event())
    wd_waits=[]
    orig_wait=threading.Event.wait
    def spy_wd_wait(self,timeout=None):
        if threading.current_thread().name=='maa-stop-watchdog' and timeout is not None and timeout>0:
            wd_waits.append(timeout)
        return orig_wait(self,timeout)
    monkeypatch.setattr(threading.Event,'wait',spy_wd_wait)
    done_ev=threading.Event()
    e._watch_deferred_read_stop(types.SimpleNamespace(post_stop=lambda: types.SimpleNamespace(done=True)),e._stop_lock,done_ev)
    assert done_ev.wait(2)
    assert wd_waits==[]


def test_invitation_restore_drain_worker_start_failure_propagates_isolation_runtime_error(monkeypatch,tmp_path):
    import sys, types
    from ninja_daily.invite_settings import InvitationLease
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.deadline=1300.0
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop)
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=object))
    e.resource=types.SimpleNamespace(register_custom_action=lambda name,cb: True)
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: types.SimpleNamespace(done=True,succeeded=False,get=lambda:None),
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    orig_start=threading.Thread.start
    def fail_drain_check(self):
        if self.name=='maa-drain-check':
            raise RuntimeError('cannot start drain-check thread')
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',fail_drain_check)
    with pytest.raises(RuntimeError,match='引擎未及时停止'):
        e.invitation_settings(InvitationLease(tmp_path),'restore')
    assert e._native_job_undrained is True


def test_post_native_job_budget_expired_blocks_gestures_and_guarded_post_call_rechecks_after_clock(monkeypatch):
    import types
    RealEngine=runtime.Engine
    now=[279.9]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    stop_calls=[]; tap_calls=[]
    class TrackBridge(Bridge):
        def isStopped(self): stop_calls.append(now[0]); return False
        def tap(self,x,y): tap_calls.append((x,y)); return True
    e=RealEngine.__new__(RealEngine); b=TrackBridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.deadline=1000.0
    api._clear_stop_state()
    # Intentionally omit _attach_session_guards() to verify _mark_undrained() itself closes _gesture_blocked!
    e.session=BridgeSession(b,stop_event=api._stop,deadline=1000.0,clock=lambda: now[0])
    e.session.viewport=Viewport.resolve(1280,720)
    e.session.frame_at=279.9
    assert e._begin_post_task(deadline=280.0) is None
    now[0]=280.5
    with pytest.raises(RuntimeError,match='引擎未及时停止'):
        e._post_native_job(lambda: types.SimpleNamespace(done=True),timeout=180,deadline=280.0)
    assert e._native_job_undrained is True
    assert e.session._gesture_blocked.is_set() is True
    stop_calls.clear()
    assert e.session.click(640,360) is False
    assert stop_calls==[] and tap_calls==[]

    # 2) _guarded_post_call(): isolation becoming true DURING time.monotonic() blocks post_task()!
    e2=RealEngine.__new__(RealEngine)
    e2._active_job=None; e2._stop_job=None; e2._stop_lock=threading.RLock()
    e2._stop_posted=False; e2._stop_in_progress=False; e2._stop_finished=threading.Event()
    e2._stop_deadline=None; e2._native_ops=0; e2._posting_ops=0
    e2._native_ops_zero=threading.Event(); e2._native_ops_zero.set()
    e2._stop_deferred=False; e2._closed=False; e2._native_job_undrained=False
    e2.session=BridgeSession(Bridge(),stop_event=threading.Event())
    post_calls=[]
    def isolate_during_clock():
        e2._mark_undrained()
        return 279.5
    monkeypatch.setattr(runtime.time,'monotonic',isolate_during_clock)
    res=e2._guarded_post_call(lambda *a: (post_calls.append(a),object())[1],280.0,'entry',{})
    assert res is None and post_calls==[]


@pytest.mark.parametrize('case',['exec_jump_during_probe_cleanup','exec_jump_in_read_res_dl','diagnose_jump_after_mark_drained'])
def test_completed_task_or_diagnose_never_false_quarantines_when_deadline_crosses_before_get(monkeypatch,case):
    import numpy as np, types
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    get_calls=[]
    class DoneJob:
        done=True; succeeded=True
        def get(self):
            get_calls.append(now[0])
            return None
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e.version='5.12.2'
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.deadline=1000.0
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop,deadline=1000.0,clock=lambda: now[0])
    e.session.viewport=Viewport.resolve(1280,720)
    e.session.capture=lambda diagnostic=False: np.ones((720,1280,3),dtype='uint8')
    e.resource=types.SimpleNamespace(get_node_data=lambda name: {'recognition':{'param':{}}})
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: (now.__setitem__(0,279.99),DoneJob())[1],
        post_recognition=lambda *a,**kw: (now.__setitem__(0,119.99),DoneJob())[1],
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    if case=='exec_jump_during_probe_cleanup':
        orig_wait=e._wait_drain
        def jump_before_drain(*a,**kw):
            now[0]=281.0
            return orig_wait(*a,**kw)
        # Advance to 281 inside _exec_wake clear or right after probe finishes before _wait_drain!
        orig_join=runtime._join_bounded
        def jump_on_join(*a,**kw):
            now[0]=281.0
            return orig_join(*a,**kw)
        monkeypatch.setattr(runtime,'_join_bounded',jump_on_join)
        res=e._execute(dict(id='rice',name='收取饭团',entry='entry',overrides={}))
        assert res['state']=='failed' and get_calls==[]
        assert e._native_job_undrained is False and e.try_close(5) is True
        return
    if case=='exec_jump_in_read_res_dl':
        # Jump to 281 inside _call_native_bounded right before acquiring _stop_lock (after _mark_drained at 279.99)!
        orig_cnb=e._call_native_bounded
        def jump_entering_cnb(*a,**kw):
            now[0]=281.0
            return orig_cnb(*a,**kw)
        e._call_native_bounded=jump_entering_cnb
        # Also verify direct unpatched Engine._call_native_bounded pre_timeout_sentinel!
        orig_eff=e._effective_stop_deadline
        marked=[False]
        orig_mark=e._mark_drained
        def track_mark():
            orig_mark()
            marked[0]=True
        e._mark_drained=track_mark
        del e._call_native_bounded
        def jump_when_calculating_read_dl():
            if marked[0]:
                now[0]=281.0
            return orig_eff()
        e._effective_stop_deadline=jump_when_calculating_read_dl
        res=e._execute(dict(id='rice',name='收取饭团',entry='entry',overrides={}))
        assert res['state']=='failed' and get_calls==[]
        assert e._native_job_undrained is False and e.try_close(5) is True
        return
    # diagnose_jump_after_mark_drained: 119.99 drained, jumps to 121 before job.get()!
    import sys
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.pipeline',types.SimpleNamespace(JTemplateMatch=lambda **kw: kw))
    orig_mark=e._mark_drained
    def jump_after_diag_drain():
        orig_mark()
        now[0]=121.0
    e._mark_drained=jump_after_diag_drain
    with pytest.raises(TimeoutError,match='诊断超时'):
        e.diagnose()
    assert get_calls==[] and e._native_job_undrained is False and e.try_close(5) is True


def test_receipt_observer_accepts_valid_confirmation_after_initial_20s_startup_window(monkeypatch,tmp_path):
    import numpy as np, sys, types
    from ninja_daily.journal import Journal
    from ninja_daily import free_reward_receipts as frr
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(frr.time,'monotonic',lambda: now[0])
    journal=Journal(tmp_path)
    journal.start_run({'tasks':['rice']})
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=object))
    sinks=[]
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=journal
    e.deadline=160.0
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop,deadline=160.0,clock=lambda: now[0])
    e.session.viewport=Viewport.resolve(1280,720)
    frame=np.full((720,1280,3),42,dtype=np.uint8)
    def fake_capture(diagnostic=False):
        e.session.frame_at=now[0]
        return frame
    e.session.capture=fake_capture
    e.tasker=types.SimpleNamespace(
        add_context_sink=lambda s: (sinks.append(s),len(sinks))[1],
        remove_context_sink=lambda sid: True,
    )
    def run_rice_past_120(item):
        sink=sinks[0]
        now[0]=120.5
        e.session.capture()
        sink.on_raw_notification(None,'Node.Action.Starting',dict(name='全部收取',task_id=1,action_id=10))
        sink.on_raw_notification(None,'Node.Action.Succeeded',dict(name='全部收取',task_id=1,action_id=10,action_details=dict(success=True)))
        now[0]=120.75
        e.session.capture()
        now[0]=121.0  # past startup valid_dl=120.0, frame age=0.25s, still < overall_deadline=160.0!
        sink.on_raw_notification(None,'Node.Recognition.Succeeded',dict(name='确定',task_id=1))
        sink.on_raw_notification(None,'Node.Action.Starting',dict(name='确定',task_id=1,action_id=11))
        sink.on_raw_notification(None,'Node.Action.Succeeded',dict(name='确定',task_id=1,action_id=11,action_details=dict(success=True)))
        return dict(id='rice',name='收取饭团',state='completed',reason='ok',evidence=[])
    res=frr.execute_with_receipts(e,dict(id='rice',name='收取饭团',entry='e',overrides={}),run_rice_past_120)
    assert res['state']=='completed'
    assert len([ev for ev in res['evidence'] if ev.get('kind')=='reward_receipt'])==1


def test_receipt_observer_valid_stops_bridge_probes_immediately_when_step_deadline_crossed(monkeypatch,tmp_path):
    from ninja_daily.journal import Journal
    from ninja_daily import bridge_controller as bc, free_reward_receipts as frr
    now=[119.0]
    monkeypatch.setattr(bc.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(frr.time,'monotonic',lambda: now[0])
    journal=Journal(tmp_path)
    journal.start_run({'tasks':['rice']})
    calls=[]
    class SlowStoppedBridge(Bridge):
        def isStopped(self):
            calls.append(('isStopped',now[0]))
            now[0]=121.0  # past step_deadline=120, still < overall_deadline=160!
            return False
        def isReady(self):
            calls.append(('isReady',now[0]))
            return True
        def isGameForeground(self):
            calls.append(('isGameForeground',now[0]))
            return True
    sess=BridgeSession(SlowStoppedBridge(),stop_event=threading.Event(),deadline=160.0,clock=lambda: now[0])
    obs=frr.ReceiptObserver(sess,journal,'rice',(('领取饭团','领饭团后确定'),),deadline=160.0)
    assert obs.valid(step_deadline=120.0) is False
    assert calls==[('isStopped',119.0)]
    assert sess._gesture_blocked.is_set() is False


@pytest.mark.parametrize('case',['stop_during_post_first_stopped_clock','stop_during_final_clock_beats_local_timeout'])
def test_session_ready_rechecks_stop_event_after_clock_sample(case):
    import types
    from ninja_daily.visual_flow import local_deadline
    stop_ev=threading.Event()
    calls=[]
    clock_ticks=[0]
    def custom_clock():
        clock_ticks[0]+=1
        if case=='stop_during_post_first_stopped_clock':
            # Call 1 is pre-isStopped; call 2 is right after 1st isStopped()!
            if clock_ticks[0]==2:
                stop_ev.set()
            return 10.0
        # stop_during_final_clock_beats_local_timeout: 5th sample is after 2nd isStopped()!
        if clock_ticks[0]>=5:
            stop_ev.set()
            return 161.0  # crosses local_deadline=160.0 too!
        return 159.0
    class TrackBridge(Bridge):
        def isStopped(self): calls.append('isStopped'); return False
        def isReady(self): calls.append('isReady'); return True
        def isGameForeground(self): calls.append('isGameForeground'); return True
    sess=BridgeSession(TrackBridge(),stop_event=stop_ev,deadline=200.0,clock=custom_clock)
    if case=='stop_during_post_first_stopped_clock':
        with pytest.raises(RuntimeError,match='已停止'):
            sess.ready()
        assert calls==['isStopped']
        return
    flow=types.SimpleNamespace(session=sess,now=sess.clock)
    with pytest.raises(RuntimeError,match='已停止'):
        with local_deadline(flow,160.0,'局部超时'):
            sess.ready()


def test_register_callbacks_rechecks_stop_event_after_deadline_clock_sample(monkeypatch):
    import sys, types
    import ninja_daily
    from ninja_daily import callbacks as cb_mod
    stop_ev=threading.Event()
    registered=[]
    after_reset=[False]
    class TrackResource:
        def register_custom_recognition(self,name,cb):
            registered.append(('rec',name))
            return True
        def register_custom_action(self,name,cb):
            registered.append(('act',name))
            if name=='ResetCount':
                after_reset[0]=True
            return True
    def set_stop_in_clock():
        if after_reset[0]:
            stop_ev.set()
        return 100.0  # still < deadline 120.0!
    monkeypatch.setattr(cb_mod.time,'monotonic',set_stop_in_clock)
    class DummyAction: pass
    class DummyCount:
        @staticmethod
        def reset_count(): pass
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=DummyAction))
    monkeypatch.setitem(sys.modules,'maa.custom_recognition',types.SimpleNamespace(CustomRecognition=object))
    monkeypatch.setitem(sys.modules,'maa.define',types.SimpleNamespace(OCRResult=object))
    registry=types.SimpleNamespace(recognitions={'Count':DummyCount},actions={'ResetCount':DummyAction})
    monkeypatch.setitem(sys.modules,'mr3a_registry',types.SimpleNamespace(Registry=registry))
    upstream=types.SimpleNamespace(Count=DummyCount)
    monkeypatch.setitem(sys.modules,'ninja_daily.upstream_callbacks',upstream)
    monkeypatch.setattr(ninja_daily,'upstream_callbacks',upstream,raising=False)
    sess=BridgeSession(Bridge(),stop_event=stop_ev)
    with pytest.raises(InterruptedError,match='用户停止'):
        cb_mod.register_callbacks(TrackResource(),sess,ROOT,deadline=120.0)
    actions=[name for kind,name in registered if kind=='act']
    assert actions==['ResetCount']


def test_stop_probe_caller_expiry_after_worker_false_returns_expired_and_skips_engine(monkeypatch):
    from ninja_daily import bridge_controller as bc
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(bc.time,'monotonic',lambda: now[0])
    api._clear_stop_state()
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    engine_built=[]
    # Worker sees False at 159.0 (<160.0), then caller clock jumps to 161.0 right before retrieving out[0]!
    worker_done=threading.Event()
    class FastWorkerBridge(Bridge):
        def isStopped(self):
            now[0]=159.0
            worker_done.set()
            return False
    orig_mono=bc.time.monotonic
    calls=[0]
    def jump_on_caller_return():
        if worker_done.is_set() and threading.current_thread().name!='Dummy-StopProbe' and threading.current_thread() is threading.main_thread():
            now[0]=161.0
        return now[0]
    monkeypatch.setattr(bc.time,'monotonic',jump_on_caller_return)
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: (engine_built.append(1),None)[1])
    out=json.loads(api.run(ROOT,'unused',FastWorkerBridge(),'{"tasks":["rice"],"time_limit_seconds":60}'))
    assert out['state']=='stopped' and engine_built==[]
    assert out['results'][0]['id']=='rice' and out['results'][0].get('unstarted') is True


def test_legacy_no_lock_try_close_fast_check_enforces_fast_deadline_against_later_stop(monkeypatch):
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    api._clear_stop_state()
    e=RealEngine.__new__(RealEngine); b=Bridge()
    # Explicitly NO _stop_lock (legacy compatibility branch)!
    e._active_job=None; e._stop_job=None; e._native_job_undrained=False
    e._closed=False; e.sink=None; e.sink_id=None; e._retained_sinks=[]
    e.session=BridgeSession(b,stop_event=api._stop)
    def stop_at_103_finish_at_106():
        now[0]=103.0
        api.stop()  # stamps stop deadline = 108.0 (> fast_deadline 105.0)!
        now[0]=106.0
        return True
    e._controller_drained=stop_at_103_finish_at_106
    assert e.try_close(5) is False
    assert e._closed is False and e._native_job_undrained is True


def test_start_daemon_publishes_holder_before_thread_starts(monkeypatch):
    import collections
    # Verify holder[0] is published BEFORE t.start() even if caller hasn't stored return value
    # and even if _launcher_worker stalls right after t.start()!
    started_ev=threading.Event()
    worker_done=threading.Event()
    release_launcher=threading.Event()
    captured_holder=[]
    class SpyDeque(collections.deque):
        def append(self,item):
            if item[1]=='maa-holder-order-test':
                captured_holder.append(item[2])
            return super().append(item)
    with runtime._LAUNCHER_COND:
        spy_q=SpyDeque(runtime._LAUNCHER_DEQUE)
        monkeypatch.setattr(runtime,'_LAUNCHER_DEQUE',spy_q)
    seen_before_start=[]
    seen_in_worker=[]
    orig_start=threading.Thread.start
    def hook_start(self):
        if self.name=='maa-holder-order-test':
            seen_before_start.append(captured_holder[0][0] is self)
            orig_start(self)
            started_ev.set()
            release_launcher.wait(5)
            return
        orig_start(self)
    monkeypatch.setattr(threading.Thread,'start',hook_start)
    def worker():
        seen_in_worker.append(captured_holder[0][0])
        worker_done.set()
    try:
        holder=runtime._start_daemon(worker,'maa-holder-order-test')
        assert worker_done.wait(2)
        assert seen_before_start==[True]
        assert seen_in_worker[0] is holder[0] and holder[0].name=='maa-holder-order-test'
    finally:
        release_launcher.set()


@pytest.mark.parametrize('kind',['execute','diagnose'])
def test_queued_post_drain_read_worker_timeout_never_false_quarantines(monkeypatch,kind):
    import numpy as np, sys, types
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    get_calls=[]
    class DoneJob:
        done=True; succeeded=True
        def get(self):
            get_calls.append(now[0])
            return None
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e.version='5.12.2'
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.deadline=1000.0
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop,deadline=1000.0,clock=lambda: now[0])
    e.session.viewport=Viewport.resolve(1280,720)
    e.session.capture=lambda diagnostic=False: np.ones((720,1280,3),dtype='uint8')
    e.resource=types.SimpleNamespace(get_node_data=lambda name: {'recognition':{'param':{}}})
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: (now.__setitem__(0,279.99),DoneJob())[1],
        post_recognition=lambda *a,**kw: (now.__setitem__(0,119.99),DoneJob())[1],
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.pipeline',types.SimpleNamespace(JTemplateMatch=lambda **kw: kw))
    # Keep the post-drain maa-native-read worker queued while clock jumps past deadline!
    release_read=threading.Event()
    marked=[False]
    orig_mark=e._mark_drained
    def track_mark():
        orig_mark()
        marked[0]=True
    e._mark_drained=track_mark
    orig_start_daemon=runtime._start_daemon
    def stall_post_drain_read(target,name,on_start_error=None):
        if name=='maa-native-read' and marked[0]:
            def delayed_target():
                release_read.wait(5)
                target()
            h=orig_start_daemon(delayed_target,name,on_start_error=on_start_error)
            now[0]=281.0 if kind=='execute' else 121.0
            return h
        return orig_start_daemon(target,name,on_start_error=on_start_error)
    monkeypatch.setattr(runtime,'_start_daemon',stall_post_drain_read)
    try:
        if kind=='execute':
            res=e._execute(dict(id='rice',name='收取饭团',entry='entry',overrides={}))
            assert res['state']=='failed'
        else:
            with pytest.raises(TimeoutError,match='诊断超时'):
                e.diagnose()
        assert get_calls==[] and e._native_ops==0
        assert e._native_job_undrained is False and e.try_close(5) is True
    finally:
        release_read.set()
    # Even after the delayed worker resumes, abandoned[0] stops it from calling job.get()!
    import time as real_time
    real_time.sleep(0.03)
    assert get_calls==[]


@pytest.mark.parametrize('case',['exec_node','exec_succeeded','diag_node','drain_stop_done','drain_job_status','drain_snapshot_active_done'])
def test_isolation_during_clock_sample_blocks_next_native_read(monkeypatch,case):
    import numpy as np, sys, types
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e.version='5.12.2'
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.deadline=1000.0
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop,deadline=1000.0,clock=lambda: now[0])
    e.session.viewport=Viewport.resolve(1280,720)
    e.session.capture=lambda diagnostic=False: np.ones((720,1280,3),dtype='uint8')
    e.resource=types.SimpleNamespace(get_node_data=lambda name: {'recognition':{'param':{}}})
    seen=[]
    if case in ('exec_node','diag_node'):
        detail=types.SimpleNamespace(
            _nodes=None,
            node_id_list=[7],
            _node_detail_func=lambda nid: (seen.append(('node',nid)),types.SimpleNamespace(name='n',completed=True,action=None,recognition=types.SimpleNamespace(hit=True)))[1],
        )
        class DetailJob:
            done=True; succeeded=True
            def get(self): return detail
        e.tasker=types.SimpleNamespace(
            post_task=lambda *a,**kw: DetailJob(),
            post_recognition=lambda *a,**kw: DetailJob(),
            post_stop=lambda: types.SimpleNamespace(done=True),
        )
        maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
        monkeypatch.setitem(sys.modules,'maa',maa_pkg)
        monkeypatch.setitem(sys.modules,'maa.pipeline',types.SimpleNamespace(JTemplateMatch=lambda **kw: kw))
        def clock_isolate_on_node():
            f=sys._getframe(1)
            if f.f_code.co_name in ('_read_expired','_diag_exp'):
                b1=f.f_back
                b2=b1.f_back if b1 is not None else None
                if (b1 is not None and b1.f_code.co_name=='_iter_detail_nodes') or (b2 is not None and b2.f_code.co_name=='_iter_detail_nodes'):
                    e._mark_undrained()
            return now[0]
        monkeypatch.setattr(runtime.time,'monotonic',clock_isolate_on_node)
        with pytest.raises(RuntimeError,match='引擎未及时停止'):
            if case=='exec_node':
                e._execute(dict(id='rice',name='收取饭团',entry='entry',overrides={}))
            else:
                e.diagnose()
        assert e._native_job_undrained is True and seen==[]
        return
    if case=='exec_succeeded':
        class DoneJob:
            done=True
            def get(self): return types.SimpleNamespace(_nodes=[])
            @property
            def succeeded(self):
                seen.append('succeeded')
                return True
        e.tasker=types.SimpleNamespace(post_task=lambda *a,**kw: DoneJob(),post_stop=lambda: types.SimpleNamespace(done=True))
        fired=[0]
        def clock_isolate_before_succeeded():
            f=sys._getframe(1)
            if f.f_code.co_name=='_read_expired' and f.f_back.f_code.co_name=='_read_result':
                fired[0]+=1
                if fired[0]==2:
                    e._mark_undrained()
            return now[0]
        monkeypatch.setattr(runtime.time,'monotonic',clock_isolate_before_succeeded)
        with pytest.raises(RuntimeError,match='引擎未及时停止'):
            e._execute(dict(id='rice',name='收取饭团',entry='entry',overrides={}))
        assert seen==[]
        return
    # drain_stop_done / drain_job_status / drain_snapshot_active_done
    class ActiveJob:
        @property
        def done(self):
            seen.append('active.done')
            return False
        @property
        def status(self):
            seen.append('active.status')
            return types.SimpleNamespace(pending=False,running=False)
    class StopJob:
        @property
        def done(self):
            seen.append('stop.done')
            return True
    active=ActiveJob()
    e._stop_job=StopJob()
    e._active_job=active
    calls_in_dsr=[0]
    calls_in_jd=[0]
    def clock_isolate_drain():
        f=sys._getframe(1)
        if case=='drain_snapshot_active_done' and f.f_code is RealEngine._drain_snapshot_ready.__code__:
            calls_in_dsr[0]+=1
            # 1st call is pre-stop_job.done; 2nd call is post-stop_job.done / pre-active.done!
            if calls_in_dsr[0]==2:
                e._mark_undrained()
        elif f.f_code is RealEngine._job_drained.__code__:
            calls_in_jd[0]+=1
            # 1st call is pre-active.done; 2nd is pre-stop.done; 3rd is pre-active.status!
            if (case=='drain_stop_done' and calls_in_jd[0]==2) or (case=='drain_job_status' and calls_in_jd[0]==3):
                e._mark_undrained()
        return 100.0
    monkeypatch.setattr(runtime.time,'monotonic',clock_isolate_drain)
    if case=='drain_snapshot_active_done':
        assert e._drain_snapshot_ready(active,deadline=160.0) is None
        assert seen==['stop.done']
    elif case=='drain_stop_done':
        assert e._job_drained(active,deadline=160.0) is False
        assert seen==['active.done']
    else:
        assert e._job_drained(active,deadline=160.0) is False
        assert seen==['active.done','stop.done']


def test_release_sink_worker_skips_remove_when_abandoned_during_clock_sample(monkeypatch):
    import types, time as real_time
    RealEngine=runtime.Engine
    now=[159.99]
    worker_in_clock=threading.Event()
    release_worker_clock=threading.Event()
    def gated_clock():
        if threading.current_thread().name=='maa-release-sink' and not worker_in_clock.is_set():
            worker_in_clock.set()
            release_worker_clock.wait(5)
            return 159.99
        return now[0]
    monkeypatch.setattr(runtime.time,'monotonic',gated_clock)
    removed=[]
    e=RealEngine.__new__(RealEngine)
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=object(); e.sink_id=77; e._retained_sinks=[]
    e.session=BridgeSession(Bridge(),stop_event=threading.Event())
    e.tasker=types.SimpleNamespace(remove_context_sink=lambda sid: removed.append(sid))
    def expire_caller():
        assert worker_in_clock.wait(2)
        now[0]=165.0  # past release_sink(5) deadline ~164.99!
    t_exp=threading.Thread(target=expire_caller,daemon=True); t_exp.start()
    try:
        assert e.release_sink(5) is False
        assert e._native_job_undrained is True and e.sink_id==77
        release_worker_clock.set()
        t_exp.join(2)
        real_time.sleep(0.05)
        assert removed==[]
    finally:
        release_worker_clock.set()


@pytest.mark.parametrize('case',['finally_cleanup_crosses_deadline','stop_during_final_sample','on_status_crosses_deadline'])
def test_api_run_halts_on_post_cleanup_expiry_stop_or_status_publish_deadline(monkeypatch,case):
    from ninja_daily import bridge_controller as bc
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(bc.time,'monotonic',lambda: now[0])
    api._clear_stop_state()
    quarantined=[]; monkeypatch.setattr(api,'_quarantined',quarantined)
    engine_built=[]
    if case=='finally_cleanup_crosses_deadline':
        import collections
        # Worker returns False at 159, then finally cleanup of _STOP_PROBE_COND crosses to 161 (>160)!
        class FastBridge(Bridge):
            def isStopped(self):
                now[0]=159.0
                return False
        bumped=[False]
        class SpyStopDeque(collections.deque):
            def remove(self,x):
                try:
                    return super().remove(x)
                finally:
                    if not bumped[0]:
                        bumped[0]=True
                        now[0]=161.0
        with bc._STOP_PROBE_COND:
            monkeypatch.setattr(bc,'_STOP_PROBE_DEQUE',SpyStopDeque(bc._STOP_PROBE_DEQUE))
        monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: (engine_built.append(1),None)[1])
        out=json.loads(api.run(ROOT,'unused',FastBridge(),'{"tasks":["rice"],"time_limit_seconds":60}'))
        assert bumped[0] is True and out['state']=='stopped' and engine_built==[]
        assert out['results'][0]['id']=='rice' and out['results'][0].get('unstarted') is True
        return
    if case=='stop_during_final_sample':
        # Empty/skipped task list finishes loop -> final _bridge_stopped_status sample fires api.stop() while returning 159!
        fired=[False]
        def stop_on_final_clock():
            import sys
            f=sys._getframe(1)
            if f.f_code is bc.query_stopped_bounded.__code__ and now[0]>=159.0 and not fired[0]:
                fired[0]=True
                api.stop()
            return now[0]
        class Set159Bridge(Bridge):
            def isStopped(self):
                now[0]=159.0
                return False
        monkeypatch.setattr(bc.time,'monotonic',stop_on_final_clock)
        out=json.loads(api.run(ROOT,'unused',Set159Bridge(),'{"tasks":["rice"],"budgets":{"rice":0},"time_limit_seconds":60}'))
        assert out['state']=='stopped' and api._stop.is_set() is True
        return
    # on_status_crosses_deadline: bridge.onStatus() for rice task crosses deadline 160 -> 161!
    class SlowStatusBridge(Bridge):
        def onStatus(self,payload):
            data=json.loads(payload)
            if data.get('task')=='rice':
                now[0]=161.0
    monkeypatch.setattr(runtime,'Engine',lambda *a,**kw: (engine_built.append(1),None)[1])
    out=json.loads(api.run(ROOT,'unused',SlowStatusBridge(),'{"tasks":["rice"],"time_limit_seconds":60}'))
    assert out['state']=='stopped' and engine_built==[]
    assert out['results'][0]['id']=='rice' and out['results'][0].get('unstarted') is True


@pytest.mark.parametrize('kind',['execute','diagnose'])
def test_paused_read_worker_before_call_native_never_false_quarantines(monkeypatch,kind):
    import numpy as np, sys, types, time as real_time
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    get_calls=[]
    class DoneJob:
        done=True; succeeded=True
        def get(self):
            get_calls.append(now[0])
            return None
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e.version='5.12.2'
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.deadline=1000.0
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop,deadline=1000.0,clock=lambda: now[0])
    e.session.viewport=Viewport.resolve(1280,720)
    e.session.capture=lambda diagnostic=False: np.ones((720,1280,3),dtype='uint8')
    e.resource=types.SimpleNamespace(get_node_data=lambda name: {'recognition':{'param':{}}})
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: (now.__setitem__(0,279.99),DoneJob())[1],
        post_recognition=lambda *a,**kw: (now.__setitem__(0,119.99),DoneJob())[1],
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.pipeline',types.SimpleNamespace(JTemplateMatch=lambda **kw: kw))
    marked=[False]
    orig_mark=e._mark_drained
    def track_mark():
        orig_mark()
        marked[0]=True
    e._mark_drained=track_mark
    # Pause worker right BEFORE _call_native() (after worker already started and passed its pre-checks)!
    paused_at_call_native=threading.Event()
    release_call_native=threading.Event()
    orig_cn=e._call_native
    def pause_entering_cn(*a,**kw):
        if marked[0] and not paused_at_call_native.is_set():
            paused_at_call_native.set()
            now[0]=281.0 if kind=='execute' else 121.0
            release_call_native.wait(5)
        return orig_cn(*a,**kw)
    e._call_native=pause_entering_cn
    try:
        if kind=='execute':
            res=e._execute(dict(id='rice',name='收取饭团',entry='entry',overrides={}))
            assert res['state']=='failed'
        else:
            with pytest.raises(TimeoutError,match='诊断超时'):
                e.diagnose()
        assert paused_at_call_native.is_set() is True
        assert get_calls==[] and e._native_ops==0
        assert e._native_job_undrained is False and e.try_close(5) is True
    finally:
        release_call_native.set()
    real_time.sleep(0.03)
    assert get_calls==[]


@pytest.mark.parametrize('op',['done','succeeded','get'])
def test_read_job_methods_recheck_undrained_after_enter_native_op_returns(op):
    RealEngine=runtime.Engine
    e=RealEngine.__new__(RealEngine)
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.session=BridgeSession(Bridge(),stop_event=threading.Event())
    orig_enter=e._enter_native_op
    def isolate_right_after_enter(*a,**kw):
        ok=orig_enter(*a,**kw)
        assert ok is True
        e._mark_undrained()
        return ok
    e._enter_native_op=isolate_right_after_enter
    reads=[]
    class SpyJob:
        @property
        def done(self): reads.append('done'); return True
        @property
        def succeeded(self): reads.append('succeeded'); return True
        def get(self): reads.append('get'); return object()
    job=SpyJob()
    if op=='done':
        with pytest.raises(InterruptedError):
            e._read_job_done(job)
    elif op=='succeeded':
        assert e._read_job_succeeded(job) is False
    else:
        assert e._read_job_get(job) is None
    assert reads==[] and e._native_ops==0


def test_abandoned_stop_probe_worker_skips_bridge_is_stopped_after_clock_sample(monkeypatch):
    import time as real_time
    from ninja_daily import bridge_controller as bc
    now=[159.99]
    worker_in_clock=threading.Event()
    release_worker=threading.Event()
    def gated_mono():
        if threading.current_thread() is not threading.main_thread() and not worker_in_clock.is_set():
            worker_in_clock.set()
            release_worker.wait(5)
            return 159.99
        return now[0]
    monkeypatch.setattr(bc.time,'monotonic',gated_mono)
    bridge_calls=[]
    def spy_stopped():
        bridge_calls.append(now[0])
        return False
    def advance_caller():
        assert worker_in_clock.wait(2)
        now[0]=160.0
    t_adv=threading.Thread(target=advance_caller,daemon=True); t_adv.start()
    try:
        res=bc.query_stopped_bounded(spy_stopped,deadline=160.0,report_expired=True)
        assert res==(False,True) and bridge_calls==[]
        release_worker.set()
        t_adv.join(2)
        real_time.sleep(0.05)
        assert bridge_calls==[]
    finally:
        release_worker.set()


def test_summon_reprove_blocks_recognition_when_isolated_during_final_valid_clock(monkeypatch,tmp_path):
    import sys, types
    from ninja_daily.journal import Journal
    from ninja_daily import free_reward_receipts as frr
    RealEngine=runtime.Engine
    now=100.0
    journal=Journal(tmp_path)
    journal.start_run({'tasks':['summon']})
    e=RealEngine.__new__(RealEngine)
    e._stop_lock=threading.RLock(); e._native_job_undrained=False
    e.session=BridgeSession(Bridge(),stop_event=threading.Event(),clock=lambda: now)
    e.session.frame_at=now
    e._attach_session_guards()
    claim_name='免费炼化'; confirm='炼化确定'; tid=34
    obs=frr.ReceiptObserver(e.session,journal,'summon',[(claim_name,confirm)],deadline=now+60)
    obs.frame=object(); obs.frame_at=now; obs.epoch=2
    obs.claim=(tid,claim_name,0)
    obs.summon_freeze=((tid,confirm,3,obs.claim),1,True)
    valid_mono_calls=[0]
    def isolate_on_final_valid_clock():
        f=sys._getframe(1)
        if f.f_code is frr.ReceiptObserver.valid.__code__:
            valid_mono_calls[0]+=1
            # 4th time.monotonic() call in valid() is the final check right before returning True!
            if valid_mono_calls[0]==4:
                e._mark_undrained()
        return now
    monkeypatch.setattr(frr.time,'monotonic',isolate_on_final_valid_clock)
    rec_calls=[]
    def fake_rec(name,frame):
        rec_calls.append((name,e._native_job_undrained,e.session._gesture_blocked.is_set()))
        return types.SimpleNamespace(hit=True)
    obs._reprove_summon(types.SimpleNamespace(run_recognition=fake_rec),tid,confirm)
    assert valid_mono_calls[0]==4 and e._native_job_undrained is True
    assert rec_calls==[]


@pytest.mark.parametrize('kind',['execute_worker_first','diagnose_worker_first','execute_caller_first','diagnose_caller_first'])
def test_post_drain_invoke_enforces_deadline_inside_state_lock_without_false_quarantine(monkeypatch,kind):
    import numpy as np, sys, types, time as real_time
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    get_calls=[]
    class DoneJob:
        done=True; succeeded=True
        def get(self):
            get_calls.append(now[0])
            return None
    is_exec=kind.startswith('execute')
    worker_first=kind.endswith('worker_first')
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e.version='5.12.2'
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.deadline=1000.0
    api._clear_stop_state()
    e.session=BridgeSession(b,stop_event=api._stop,deadline=1000.0,clock=lambda: now[0])
    e.session.viewport=Viewport.resolve(1280,720)
    e.session.capture=lambda diagnostic=False: np.ones((720,1280,3),dtype='uint8')
    e.resource=types.SimpleNamespace(get_node_data=lambda name: {'recognition':{'param':{}}})
    e.tasker=types.SimpleNamespace(
        post_task=lambda *a,**kw: (now.__setitem__(0,279.99),DoneJob())[1],
        post_recognition=lambda *a,**kw: (now.__setitem__(0,119.99),DoneJob())[1],
        post_stop=lambda: types.SimpleNamespace(done=True),
    )
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.pipeline',types.SimpleNamespace(JTemplateMatch=lambda **kw: kw))
    marked=[False]
    orig_mark=e._mark_drained
    def track_mark():
        orig_mark()
        marked[0]=True
    e._mark_drained=track_mark
    # Hook _call_native so we jump the clock AFTER _call_native's deadline check, right before _invoke()!
    orig_cn=e._call_native
    hooked=[False]
    release_invoke=threading.Event()
    def hook_cn(fn,*,allow_after_stop=True,default=None,deadline=None):
        if marked[0] and not hooked[0]:
            hooked[0]=True
            def wrapped_invoke():
                now[0]=281.0 if is_exec else 121.0
                if not worker_first:
                    release_invoke.wait(5)
                return fn()
            return orig_cn(wrapped_invoke,allow_after_stop=allow_after_stop,default=default,deadline=deadline)
        return orig_cn(fn,allow_after_stop=allow_after_stop,default=default,deadline=deadline)
    e._call_native=hook_cn
    try:
        if is_exec:
            res=e._execute(dict(id='rice',name='收取饭团',entry='entry',overrides={}))
            assert res['state']=='failed'
        else:
            with pytest.raises(TimeoutError,match='诊断超时'):
                e.diagnose()
        assert hooked[0] is True and get_calls==[]
        assert e._native_job_undrained is False
        release_invoke.set()
        assert e.try_close(5) is True
    finally:
        release_invoke.set()
    real_time.sleep(0.03)
    assert get_calls==[]


@pytest.mark.parametrize('op',['done','succeeded','get'])
def test_read_job_methods_reject_expired_deadline_after_enter_native_op(monkeypatch,op):
    RealEngine=runtime.Engine
    now=[159.99]
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    e=RealEngine.__new__(RealEngine)
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.session=BridgeSession(Bridge(),stop_event=threading.Event())
    orig_enter=e._enter_native_op
    def advance_after_enter(*a,**kw):
        ok=orig_enter(*a,**kw)
        assert ok is True
        now[0]=161.0  # past deadline 160.0 right after _enter_native_op returns!
        return ok
    e._enter_native_op=advance_after_enter
    reads=[]
    class SpyJob:
        @property
        def done(self): reads.append(('done',now[0])); return True
        @property
        def succeeded(self): reads.append(('succeeded',now[0])); return True
        def get(self): reads.append(('get',now[0])); return object()
    job=SpyJob()
    if op=='done':
        with pytest.raises(InterruptedError):
            e._read_job_done(job,deadline=160.0)
    elif op=='succeeded':
        assert e._read_job_succeeded(job,deadline=160.0) is False
    else:
        assert e._read_job_get(job,deadline=160.0) is None
    assert reads==[] and e._native_ops==0


def test_abandoned_stop_probe_paused_in_stop_event_is_set_never_calls_bridge(monkeypatch):
    import sys, time as real_time
    from ninja_daily import bridge_controller as bc
    now=[159.99]
    monkeypatch.setattr(bc.time,'monotonic',lambda: now[0])
    paused_in_is_set=threading.Event()
    release_is_set=threading.Event()
    class PausingStopEvent(threading.Event):
        def is_set(self):
            f=sys._getframe(1)
            if f.f_code is bc._stop_probe_worker.__code__ and f.f_lineno>=102 and not paused_in_is_set.is_set():
                paused_in_is_set.set()
                release_is_set.wait(5)
            return super().is_set()
    stop_ev=PausingStopEvent()
    bridge_calls=[]
    def spy_stopped():
        bridge_calls.append(now[0])
        return False
    def advance_caller():
        assert paused_in_is_set.wait(2)
        now[0]=160.0
    t_adv=threading.Thread(target=advance_caller,daemon=True); t_adv.start()
    try:
        res=bc.query_stopped_bounded(spy_stopped,stop_event=stop_ev,deadline=160.0,report_expired=True)
        assert res==(False,True) and bridge_calls==[]
        release_is_set.set()
        t_adv.join(2)
        real_time.sleep(0.05)
        assert bridge_calls==[]
    finally:
        release_is_set.set()


def test_arena_wait_local_timeout_after_foreground_never_starts_second_is_stopped():
    import numpy as np, types
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.visual_flow import LocalStepTimeout
    now=[100.0]
    stopped_times=[]
    class TrackBridge(Bridge):
        def isStopped(self):
            stopped_times.append(now[0])
            return False
        def isReady(self): return True
        def isGameForeground(self):
            now[0]=110.01  # crosses 10s local wait (110.0), while < total deadline 1000.0!
            return True
    sess=BridgeSession(TrackBridge(),stop_event=threading.Event(),deadline=1000.0,clock=lambda: now[0])
    sess.viewport=Viewport.resolve(1280,720)
    sess.frame_at=100.0
    frame=np.ones((720,1280,3),dtype='uint8')
    sess.capture=lambda diagnostic=False: (sess.ready() if not diagnostic else None) or frame
    flow=GameplayFlow(sess,lambda name,img: types.SimpleNamespace(hit=False,box=None),pause=lambda: None,now=sess.clock)
    with pytest.raises(LocalStepTimeout):
        flow._arena_wait(('home',),10)
    assert stopped_times==[100.0]
    assert sess._gesture_blocked.is_set() is False


def test_local_deadline_gesture_blocks_midnight_crossing_during_second_is_stopped():
    import types
    from ninja_daily.visual_flow import local_deadline
    now=[100.0]
    stopped_calls=[0]
    taps=[]
    class MidnightSecondStoppedBridge(Bridge):
        def isStopped(self):
            stopped_calls[0]+=1
            # During the 2nd isStopped() of ready(True) (final gesture check), clock crosses midnight 100.5 -> 100.6!
            if stopped_calls[0]==2:
                now[0]=100.6
            return False
        def isReady(self): return True
        def isGameForeground(self): return True
        def tap(self,x,y): taps.append((x,y,now[0])); return True
    day_provider=lambda: '2026-12-03' if now[0]<100.5 else '2026-12-04'
    sess=BridgeSession(MidnightSecondStoppedBridge(),stop_event=threading.Event(),deadline=1000.0,
                       day='2026-12-03',day_provider=day_provider,clock=lambda: now[0])
    sess.viewport=Viewport.resolve(1280,720)
    sess.frame_at=100.0
    flow=types.SimpleNamespace(session=sess,now=sess.clock)
    with local_deadline(flow,106.0,'局部超时'):
        ok=sess.click(640,360)
    assert ok is False and taps==[]
    assert sess._gesture_blocked.is_set() is True
    assert '每日边界' in sess.failure


@pytest.mark.parametrize('resume_at',[101.0,106.0])
def test_init_native_invoke_blocks_after_api_stop_or_expired_stop_deadline(monkeypatch,resume_at):
    import time as real_time
    RealEngine=runtime.Engine
    now=[100.0]
    monkeypatch.setattr(api.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    api._clear_stop_state()
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.deadline=1000.0
    e.session=BridgeSession(b,stop_event=api._stop,deadline=1000.0,clock=lambda: now[0])
    native_calls=[]
    paused_before_invoke=threading.Event()
    release_invoke=threading.Event()
    orig_cn=e._call_native
    def hook_cn(fn,*,allow_after_stop=True,default=None,deadline=None):
        def wrapped_invoke():
            paused_before_invoke.set()
            release_invoke.wait(5)
            return fn()
        return orig_cn(wrapped_invoke,allow_after_stop=allow_after_stop,default=default,deadline=deadline)
    e._call_native=hook_cn
    def trigger_stop_then_resume():
        assert paused_before_invoke.wait(2)
        prev=api._engine; api._engine=e
        try:
            api.stop()  # sets _stop at 100.0 -> stop deadline 105.0!
        finally:
            api._engine=prev
        now[0]=resume_at
        release_invoke.set()
    t=threading.Thread(target=trigger_stop_then_resume,daemon=True); t.start()
    try:
        try:
            res=e._call_native_bounded(
                lambda: (native_calls.append(api._stop.is_set()),'ok')[1],
                allow_after_stop=False,default='STOPPED',timeout=20,raise_on_timeout=True,
            )
            assert res=='STOPPED'
        except RuntimeError:
            pass
    finally:
        release_invoke.set()
        t.join(2)
    real_time.sleep(0.03)
    assert native_calls==[]


@pytest.mark.parametrize('kind',['stop_job_only','active_job_only'])
def test_try_close_drain_skips_job_done_when_clock_crosses_deadline_after_enter_native_op(monkeypatch,kind):
    RealEngine=runtime.Engine
    now=[155.0]
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    done_reads=[]
    class SpyJob:
        @property
        def done(self):
            done_reads.append(now[0])
            return True
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=SpyJob() if kind=='active_job_only' else None
    e._stop_job=SpyJob() if kind=='stop_job_only' else None
    e._stop_lock=threading.RLock()
    e._stop_posted=(kind=='stop_job_only'); e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.sink=None; e.sink_id=None; e._retained_sinks=[]; e.journal=None
    e.session=BridgeSession(b,stop_event=threading.Event())
    orig_enter=e._enter_native_op
    def advance_after_enter(*a,**kw):
        now[0]=159.99
        ok=orig_enter(*a,**kw)
        assert ok is True
        now[0]=161.0  # past try_close(5) deadline 160.0 right after _enter_native_op returns!
        return ok
    e._enter_native_op=advance_after_enter
    assert e.try_close(5) is False
    assert e._native_job_undrained is True and done_reads==[]


def test_stop_probe_worker_resuming_before_caller_abandons_after_deadline_skips_bridge(monkeypatch):
    import sys, time as real_time
    from ninja_daily import bridge_controller as bc
    now=[159.99]
    monkeypatch.setattr(bc.time,'monotonic',lambda: now[0])
    paused_in_is_set=threading.Event()
    release_worker=threading.Event()
    class PausingStopEvent(threading.Event):
        def is_set(self):
            f=sys._getframe(1)
            if f.f_code is bc._stop_probe_worker.__code__ and f.f_lineno>=102 and not paused_in_is_set.is_set():
                paused_in_is_set.set()
                release_worker.wait(5)
            return super().is_set()
    stop_ev=PausingStopEvent()
    bridge_calls=[]
    def spy_stopped():
        bridge_calls.append(now[0])
        return False
    # Resume worker FIRST at 161.0 while caller is still waiting (abandoned[0] is STILL False)!
    def advance_and_resume_worker():
        assert paused_in_is_set.wait(2)
        now[0]=161.0
        release_worker.set()
    t_adv=threading.Thread(target=advance_and_resume_worker,daemon=True); t_adv.start()
    try:
        res=bc.query_stopped_bounded(spy_stopped,stop_event=stop_ev,deadline=160.0,report_expired=True)
        assert res==(False,True) and bridge_calls==[]
    finally:
        release_worker.set()
        t_adv.join(2)
    real_time.sleep(0.03)
    assert bridge_calls==[]


def test_arena_wait_heterogeneous_clocks_local_timeout_never_starts_second_is_stopped():
    import numpy as np, types
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.visual_flow import LocalStepTimeout
    # Two distinct clocks advancing in lockstep with different origins (session=0.0, flow=100.0)!
    offset=[0.0]
    session_clock=lambda: offset[0]
    flow_clock=lambda: 100.0+offset[0]
    stopped_flow_times=[]
    class TrackBridge(Bridge):
        def isStopped(self):
            stopped_flow_times.append(flow_clock())
            return False
        def isReady(self): return True
        def isGameForeground(self):
            offset[0]=10.01  # flow_clock becomes 110.01 (>110.0 local deadline), session_clock=10.01 (<1000.0)!
            return True
    sess=BridgeSession(TrackBridge(),stop_event=threading.Event(),deadline=1000.0,clock=session_clock)
    sess.viewport=Viewport.resolve(1280,720)
    sess.frame_at=0.0
    frame=np.ones((720,1280,3),dtype='uint8')
    sess.capture=lambda diagnostic=False: (sess.ready() if not diagnostic else None) or frame
    flow=GameplayFlow(sess,lambda name,img: types.SimpleNamespace(hit=False,box=None),pause=lambda: None,now=flow_clock)
    with pytest.raises(LocalStepTimeout):
        flow._arena_wait(('home',),10)
    assert stopped_flow_times==[100.0]
    assert sess._gesture_blocked.is_set() is False


@pytest.mark.parametrize('gesture_kind',['click','swipe'])
def test_final_gesture_check_blocks_midnight_crossing_during_sixth_is_stopped(gesture_kind):
    import types
    from ninja_daily.visual_flow import local_deadline
    now=[100.0]
    stopped_calls=[0]
    gestures=[]
    class SixthMidnightBridge(Bridge):
        def isStopped(self):
            stopped_calls[0]+=1
            # click/swipe runs two _pre_gesture_ready() calls (3 isStopped() each -> 6th is the final probe)!
            if stopped_calls[0]==6:
                now[0]=100.6
            return False
        def isReady(self): return True
        def isGameForeground(self): return True
        def tap(self,x,y): gestures.append(('tap',x,y,now[0])); return True
        def swipe(self,*a): gestures.append(('swipe',a,now[0])); return True
    day_provider=lambda: '2026-12-03' if now[0]<100.5 else '2026-12-04'
    sess=BridgeSession(SixthMidnightBridge(),stop_event=threading.Event(),deadline=1000.0,
                       day='2026-12-03',day_provider=day_provider,clock=lambda: now[0])
    sess.viewport=Viewport.resolve(1280,720)
    sess.frame_at=100.0
    flow=types.SimpleNamespace(session=sess,now=sess.clock)
    with local_deadline(flow,106.0,'局部超时'):
        ok=sess.click(640,360) if gesture_kind=='click' else sess.swipe(100,100,500,100,300)
    assert ok is False and stopped_calls[0]==6 and gestures==[]
    assert sess._gesture_blocked.is_set() is True and '每日边界' in sess.failure


@pytest.mark.parametrize('entry',['stopped_bounded','interrupted'])
def test_runtime_stop_probes_pass_bridge_is_stopped_directly_avoiding_post_deadline_jni(monkeypatch,entry):
    import sys, types
    from ninja_daily import bridge_controller as bc
    now=[159.99]
    monkeypatch.setattr(bc.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    paused=threading.Event()
    release=threading.Event()
    stopped_wrapper_reads=[]
    class LateEvent(threading.Event):
        def is_set(self):
            f=sys._getframe(1)
            if f.f_code is bc._DEFAULT_SESSION_STOPPED.__code__:
                stopped_wrapper_reads.append(now[0])
            if f.f_code is bc._stop_probe_worker.__code__ and f.f_lineno>=104 and not paused.is_set():
                paused.set()
                release.wait(5)
            return super().is_set()
    bridge_calls=[]
    sess=BridgeSession(
        types.SimpleNamespace(isStopped=lambda: (bridge_calls.append(now[0]),False)[1]),
        stop_event=LateEvent(),
    )
    def advance_and_resume():
        assert paused.wait(2)
        now[0]=161.0
        release.set()
    t=threading.Thread(target=advance_and_resume,daemon=True); t.start()
    try:
        if entry=='stopped_bounded':
            res=runtime._session_stopped_bounded(sess,deadline=160.0)
            assert res is False
        else:
            res=runtime._session_interrupted(sess,deadline=160.0)
            assert res is None
    finally:
        release.set()
        t.join(2)
    assert stopped_wrapper_reads==[] and bridge_calls==[]


@pytest.mark.parametrize('entry',['stopped_bounded','interrupted'])
def test_runtime_stop_probes_bypass_session_stopped_wrapper_catching_revert(monkeypatch,entry):
    import sys, types
    from ninja_daily import bridge_controller as bc
    now=[159.99]
    monkeypatch.setattr(bc.time,'monotonic',lambda: now[0])
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    stopped_wrapper_reads=[]
    class WrapperOnlyAdvanceEvent(threading.Event):
        def is_set(self):
            f=sys._getframe(1)
            # Advance clock ONLY if BridgeSession.stopped() is mistakenly entered!
            if f.f_code is bc._DEFAULT_SESSION_STOPPED.__code__:
                stopped_wrapper_reads.append(now[0])
                now[0]=161.0
            return super().is_set()
    bridge_calls=[]
    sess=BridgeSession(
        types.SimpleNamespace(isStopped=lambda: (bridge_calls.append(now[0]),False)[1]),
        stop_event=WrapperOnlyAdvanceEvent(),
    )
    if entry=='stopped_bounded':
        assert runtime._session_stopped_bounded(sess,deadline=160.0) is False
    else:
        assert runtime._session_interrupted(sess,deadline=160.0) is None
    assert stopped_wrapper_reads==[]
    assert bridge_calls==[159.99] and all(ts<160.0 for ts in bridge_calls)


def test_day_checked_local_timeout_during_second_is_stopped_never_starts_third_jni():
    import types
    from ninja_daily.visual_flow import LocalStepTimeout, local_deadline
    now=[100.0]
    stopped_times=[]
    class SecondSlowBridge(Bridge):
        def isStopped(self):
            stopped_times.append(now[0])
            if len(stopped_times)==2:
                now[0]=110.01  # crosses local deadline 110.0 during 2nd isStopped()!
            return False
        def isReady(self): return True
        def isGameForeground(self): return True
    sess=BridgeSession(SecondSlowBridge(),stop_event=threading.Event(),deadline=1000.0,
                       day='2026-12-03',day_provider=lambda: '2026-12-03',clock=lambda: now[0])
    flow=types.SimpleNamespace(session=sess,now=sess.clock)
    with pytest.raises(LocalStepTimeout):
        with local_deadline(flow,110.0,'局部超时'):
            sess.ready()
    assert stopped_times==[100.0,100.0]
    assert sess._gesture_blocked.is_set() is False


@pytest.mark.parametrize('gesture_kind',['click','swipe'])
def test_gesture_and_local_timeout_expiring_together_never_starts_third_jni(gesture_kind):
    import types
    from ninja_daily.visual_flow import LocalStepTimeout, local_deadline
    now=[100.0]
    stopped_times=[]
    gestures=[]
    class SlowSecondBridge(Bridge):
        def isStopped(self):
            stopped_times.append(now[0])
            if len(stopped_times)==2:
                now[0]=110.01  # Both frame_at(100.0)+2 and local_deadline(110.0) expire!
            return False
        def isReady(self): return True
        def isGameForeground(self): return True
        def tap(self,x,y): gestures.append(('tap',x,y)); return True
        def swipe(self,*a): gestures.append(('swipe',a)); return True
    sess=BridgeSession(SlowSecondBridge(),stop_event=threading.Event(),deadline=1000.0,
                       day='2026-12-03',day_provider=lambda: '2026-12-03',clock=lambda: now[0])
    sess.viewport=Viewport.resolve(1280,720)
    sess.frame_at=100.0
    flow=types.SimpleNamespace(session=sess,now=sess.clock)
    with pytest.raises(LocalStepTimeout):
        with local_deadline(flow,110.0,'局部超时'):
            if gesture_kind=='click':
                sess.click(640,360)
            else:
                sess.swipe(100,100,500,100,300)
    assert stopped_times==[100.0,100.0]
    assert gestures==[]
    assert sess._gesture_blocked.is_set() is False


def test_ready_third_probe_skips_redundant_stopped_event_read_preventing_post_deadline_jni():
    import sys, types
    from ninja_daily import bridge_controller as bc
    from ninja_daily.visual_flow import local_deadline
    now=[100.0]
    stopped_times=[]
    wrapper_reads=[]
    class WatchEvent(threading.Event):
        def is_set(self):
            f=sys._getframe(1)
            if f.f_code is bc._DEFAULT_SESSION_STOPPED.__code__:
                wrapper_reads.append(now[0])
                now[0]=110.01  # Would push 3rd bridge.isStopped() past local_deadline=110.0!
            return super().is_set()
    class RecordingBridge(Bridge):
        def isStopped(self):
            stopped_times.append(now[0])
            return False
        def isReady(self): return True
        def isGameForeground(self): return True
    sess=BridgeSession(RecordingBridge(),stop_event=WatchEvent(),deadline=1000.0,
                       day='2026-12-03',day_provider=lambda: '2026-12-03',clock=lambda: now[0])
    flow=types.SimpleNamespace(session=sess,now=sess.clock)
    with local_deadline(flow,110.0,'局部超时'):
        sess.ready()
    assert wrapper_reads==[]
    assert stopped_times==[100.0,100.0,100.0]


def test_class_level_monkeypatch_of_bridge_session_stopped_is_honored(monkeypatch):
    bridge_calls=[]
    monkeypatch.setattr(BridgeSession,'stopped',lambda self: True)
    class FalseBridge(Bridge):
        def isStopped(self):
            bridge_calls.append(1)
            return False
        def isReady(self): return True
        def isGameForeground(self): return True
    sess=BridgeSession(FalseBridge(),stop_event=threading.Event())
    assert runtime._session_stopped_bounded(sess) is True
    assert runtime._session_interrupted(sess)==(InterruptedError,'用户停止')
    with pytest.raises(RuntimeError,match='已停止'):
        sess.ready()
    assert bridge_calls==[]


def test_invalid_maa_stop_job_id_zero_does_not_falsely_quarantine_or_bypass_active_job():
    import types
    RealEngine=runtime.Engine
    class InvalidStopJob:
        job_id=0
        done=False
    class DoneActiveJob:
        job_id=200000001
        done=True
        succeeded=False
    class RunningActiveJob:
        job_id=200000002
        done=False
        succeeded=False

    # 1) Active job already finished + post_stop returns MaaInvalidId(0) -> drains immediately!
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=DoneActiveJob(); e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.session=BridgeSession(b,stop_event=threading.Event())
    e.tasker=types.SimpleNamespace(post_stop=lambda: InvalidStopJob())
    assert e._stop_and_drain(e._active_job,'无障碍权限不可用',seconds=1.0) is True
    assert e._stop_job is None and e._native_job_undrained is False
    e._mark_drained()
    assert e.try_close(1.0) is True

    # 2) Active job still running + post_stop returns MaaInvalidId(0) -> STILL quarantines!
    e2=RealEngine.__new__(RealEngine); b2=Bridge()
    e2._active_job=RunningActiveJob(); e2._stop_job=None; e2._stop_lock=threading.RLock()
    e2._stop_posted=False; e2._stop_in_progress=False; e2._stop_finished=threading.Event()
    e2._stop_deadline=None; e2._native_ops=0; e2._posting_ops=0
    e2._native_ops_zero=threading.Event(); e2._native_ops_zero.set()
    e2._stop_deferred=False; e2._closed=False; e2._native_job_undrained=False
    e2.session=BridgeSession(b2,stop_event=threading.Event())
    e2.tasker=types.SimpleNamespace(post_stop=lambda: InvalidStopJob())
    assert e2._stop_and_drain(e2._active_job,'无障碍权限不可用',seconds=0.1) is False
    assert e2._stop_job is None and e2._native_job_undrained is True
    assert e2.try_close(0.1) is False


@pytest.mark.parametrize('trigger',['deadline','isolate'])
def test_read_job_done_checks_job_id_before_final_deadline_and_isolation_gate(monkeypatch,trigger):
    now=[100.0]
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    RealEngine=runtime.Engine
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e.session=BridgeSession(b,stop_event=threading.Event())
    done_calls=[]
    class TrickyJob:
        @property
        def job_id(self):
            if trigger=='deadline':
                now[0]=110.01
            else:
                e._mark_undrained()
            return 200000001
        @property
        def done(self):
            done_calls.append(now[0])
            return True
    with pytest.raises(InterruptedError):
        e._read_job_done(TrickyJob(),deadline=110.0)
    assert done_calls==[]


@pytest.mark.parametrize('entry',['click','swipe','ready'])
def test_ready_gate_event_pause_before_third_probe_never_starts_post_deadline_jni(entry):
    import sys, types
    from ninja_daily.visual_flow import LocalStepTimeout, local_deadline
    now=[100.0]
    stopped_times=[]
    class GatePauseEvent(threading.Event):
        def is_set(self):
            f=sys._getframe(1)
            # Pause strictly AFTER _ready_gate() sampled now_val (so _ready_gate returns stale 100.0)!
            if (len(stopped_times)==2 and f.f_code is BridgeSession._ready_gate.__code__
                    and f.f_locals.get('now_val') is not None and now[0]<110.0):
                now[0]=110.01
            return super().is_set()
    class TrackBridge(Bridge):
        def isStopped(self):
            stopped_times.append(now[0])
            return False
        def isReady(self): return True
        def isGameForeground(self): return True
        def tap(self,x,y): raise AssertionError('tap must not fire')
        def swipe(self,*a): raise AssertionError('swipe must not fire')
    sess=BridgeSession(TrackBridge(),stop_event=GatePauseEvent(),deadline=1000.0,
                       day='2026-12-03',day_provider=lambda: '2026-12-03',clock=lambda: now[0])
    sess.viewport=Viewport.resolve(1280,720); sess.frame_at=100.0
    flow=types.SimpleNamespace(session=sess,now=sess.clock)
    with pytest.raises(LocalStepTimeout):
        with local_deadline(flow,110.0,'局部超时'):
            if entry=='click':
                sess.click(640,360)
            elif entry=='swipe':
                sess.swipe(100,100,500,100,300)
            else:
                sess.ready()
    assert stopped_times==[100.0,100.0]
    assert sess._gesture_blocked.is_set() is False


def test_check_before_probe_honors_stop_in_clock_and_heterogeneous_total_deadline():
    import types
    from ninja_daily.visual_flow import local_deadline
    # 1) clock() sets stop_event returning 100.0 or 103.0 -> '已停止' beats isStopped and '截图已过期'.
    for ret_ts in (100.0,103.0):
        stop_ev=threading.Event()
        stopped_times=[]
        def stop_clock(ts=ret_ts,ev=stop_ev,st=stopped_times):
            if len(st)==2 and not ev.is_set():
                ev.set()
                return ts
            return 100.0
        class BoomOnThirdBridge(Bridge):
            def isStopped(self):
                stopped_times.append(len(stopped_times)+1)
                if len(stopped_times)==3:
                    raise RuntimeError('bridge boom')
                return False
            def isReady(self): return True
            def isGameForeground(self): return True
        sess=BridgeSession(BoomOnThirdBridge(),stop_event=stop_ev,deadline=1000.0,
                           day='2026-12-03',day_provider=lambda: '2026-12-03',clock=stop_clock)
        sess.viewport=Viewport.resolve(1280,720); sess.frame_at=100.0
        flow=types.SimpleNamespace(session=sess,now=lambda: 100.0)
        with local_deadline(flow,110.0,'局部超时'):
            if ret_ts==100.0:
                with pytest.raises(RuntimeError,match='已停止'):
                    sess.ready()
            else:
                assert sess.click(640,360) is False and sess.failure=='已停止'
        assert len(stopped_times)==2

    # 2) Heterogeneous clocks: flow.now() during _local_check advances session.clock past 110.0.
    sess_now=[100.0]
    stopped_times2=[]
    def adv_flow_now():
        if len(stopped_times2)==2:
            sess_now[0]=110.01
        return 100.0
    class TrackBridge2(Bridge):
        def isStopped(self): stopped_times2.append(sess_now[0]); return False
        def isReady(self): return True
        def isGameForeground(self): return True
    sess2=BridgeSession(TrackBridge2(),stop_event=threading.Event(),deadline=110.0,
                        day='2026-12-03',day_provider=lambda: '2026-12-03',clock=lambda: sess_now[0])
    flow2=types.SimpleNamespace(session=sess2,now=adv_flow_now)
    with pytest.raises(RuntimeError,match='运行时间预算已到'):
        with local_deadline(flow2,200.0,'局部超时'):
            sess2.ready()
    assert stopped_times2==[100.0,100.0]


@pytest.mark.parametrize('check_index',[1,2])
def test_fresh_ready_stale_branch_uses_memory_priority_without_extra_jni(check_index):
    import sys
    from ninja_daily.visual_flow import GuardedVisualFlow, LocalStepTimeout
    now=[109.99]
    jni_calls=[]
    fresh_reads=[0]
    stale_calls=[]
    class CountBridge(Bridge):
        def isStopped(self): jni_calls.append(('isStopped',now[0])); return False
        def isReady(self): jni_calls.append(('isReady',now[0])); return True
        def isGameForeground(self): jni_calls.append(('isGameForeground',now[0])); return True
    def advancing_flow_now():
        f=sys._getframe(1)
        if f.f_code is GuardedVisualFlow.fresh_ready.__code__:
            fresh_reads[0]+=1
            if fresh_reads[0]==check_index:
                now[0]=110.01
        return now[0]
    sess=BridgeSession(CountBridge(),stop_event=threading.Event(),deadline=1000.0,
                       day='2026-12-03',day_provider=lambda: '2026-12-03',clock=lambda: now[0])
    sess.viewport=Viewport.resolve(1280,720); sess.frame_at=109.5
    flow=GuardedVisualFlow(sess,lambda *a: None,pause=lambda: None,now=advancing_flow_now)
    flow.captured_at=108.5 if check_index==2 else 100.0
    # For check_index==2, keep age<=1.7 at 109.99 (1.49s) and >1.7 at 110.01 (1.71s via captured_at=108.3)!
    if check_index==2:
        flow.captured_at=108.3
    orig_priority=flow._check_stale_priority
    def spy_priority(cur):
        stale_calls.append(cur)
        return orig_priority(cur)
    flow._check_stale_priority=spy_priority
    with pytest.raises(LocalStepTimeout):
        with flow.local_deadline(110.0,'局部超时'):
            flow.fresh_ready(pre_action=True)
    assert stale_calls==[110.01]
    assert all(ts<110.0 for _,ts in jni_calls)
    assert sess._gesture_blocked.is_set() is False


def test_stale_priority_rechecks_deadlines_after_day_provider_and_stop_after_heterogeneous_clock():
    from ninja_daily.visual_flow import GuardedVisualFlow, LocalStepTimeout
    # 1) day_provider() advances same-clock from 109.99 to 110.01 -> local and total deadlines both caught.
    for mode in ('local','total'):
        now=[109.99]
        def adv_day(n=now):
            n[0]=110.01
            return '2026-12-03'
        sess=BridgeSession(Bridge(),stop_event=threading.Event(),
                           deadline=110.0 if mode=='total' else 1000.0,
                           day='2026-12-03',day_provider=adv_day,clock=lambda n=now: n[0])
        flow=GuardedVisualFlow(sess,lambda *a: None,pause=lambda: None,now=sess.clock)
        with flow.local_deadline(110.0 if mode=='local' else 200.0,'局部超时'):
            if mode=='local':
                with pytest.raises(LocalStepTimeout):
                    flow._check_stale_priority(109.99)
                assert not sess._gesture_blocked.is_set()
            else:
                with pytest.raises(RuntimeError,match='运行时间预算已到'):
                    flow._check_stale_priority(109.99)
                assert sess._gesture_blocked.is_set()

    # 2) Heterogeneous sess.clock() sets stop_event and returns 110.01 >= total deadline -> '已停止' wins!
    stop_ev=threading.Event()
    def stop_sess_clock():
        stop_ev.set()
        return 110.01
    sess2=BridgeSession(Bridge(),stop_event=stop_ev,deadline=110.0,clock=stop_sess_clock)
    flow2=GuardedVisualFlow(sess2,lambda *a: None,pause=lambda: None,now=lambda: 109.99)
    with pytest.raises(RuntimeError,match='已停止'):
        flow2._check_stale_priority(109.99)
    assert not sess2._gesture_blocked.is_set()


@pytest.mark.parametrize('order',['worker_first','caller_first'])
def test_unregister_sink_overall_deadline_during_controller_check_never_false_quarantines(monkeypatch,order):
    import types
    now=[159.99]
    monkeypatch.setattr(runtime.time,'monotonic',lambda: now[0])
    RealEngine=runtime.Engine
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e._retained_sinks=[]; e.sink=None; e.sink_id=None
    e.deadline=160.0
    e.session=BridgeSession(b,stop_event=threading.Event())
    rm_calls=[]
    e.tasker=types.SimpleNamespace(remove_context_sink=lambda sid: rm_calls.append(sid))
    ctrl_calls=[0]
    in_ctrl=threading.Event()
    release_ctrl=threading.Event()
    def slow_ctrl_drained():
        ctrl_calls[0]+=1
        if ctrl_calls[0]==2:
            now[0]=160.01
            if order=='caller_first':
                in_ctrl.set()
                release_ctrl.wait(5)
        return True
    e._controller_drained=slow_ctrl_drained
    sink=object()
    if order=='caller_first':
        try:
            err=e.unregister_sink(91,sink)
            assert in_ctrl.is_set()
            # Even WHILE the 2nd _controller_drained() call is STILL paused, ops are 0 and try_close() succeeds!
            assert err is None and rm_calls==[]
            assert e._native_ops==0 and e._posting_ops==0
            assert e._native_job_undrained is False
            assert len(e._retained_sinks)==1 and e._retained_sinks[0][0]==91
            assert e.try_close(1.0) is True
        finally:
            release_ctrl.set()
    else:
        err=e.unregister_sink(91,sink)
        assert err is None and rm_calls==[]
        assert e._native_job_undrained is False
        assert e._native_ops==0 and e._posting_ops==0
        assert len(e._retained_sinks)==1 and e._retained_sinks[0][0]==91


def test_execute_with_receipts_surfaces_isolation_when_task_raises_and_sink_remove_hangs(monkeypatch,tmp_path):
    import sys, time, types
    from ninja_daily.free_reward_receipts import execute_with_receipts
    from ninja_daily.journal import Journal
    RealEngine=runtime.Engine
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.context',types.SimpleNamespace(ContextEventSink=object))
    hang_release=threading.Event()
    e=RealEngine.__new__(RealEngine); b=Bridge()
    e._active_job=None; e._stop_job=None; e._stop_lock=threading.RLock()
    e._stop_posted=False; e._stop_in_progress=False; e._stop_finished=threading.Event()
    e._stop_deadline=None; e._native_ops=0; e._posting_ops=0
    e._native_ops_zero=threading.Event(); e._native_ops_zero.set()
    e._stop_deferred=False; e._closed=False; e._native_job_undrained=False
    e._retained_sinks=[]; e.sink=None; e.sink_id=None
    e.deadline=time.monotonic()+0.12
    e.session=BridgeSession(b,stop_event=threading.Event())
    e.session.capture=lambda diagnostic=False: None
    journal=Journal(tmp_path); journal.start_run({'tasks':['mail']})
    e.journal=journal
    e.tasker=types.SimpleNamespace(
        add_context_sink=lambda s: 95,
        remove_context_sink=lambda sid: hang_release.wait(5),
    )
    try:
        with pytest.raises(RuntimeError,match='引擎未及时停止'):
            execute_with_receipts(e,{'id':'mail'},lambda item: (_ for _ in ()).throw(ValueError('task boom')))
        assert e._native_job_undrained is True
        assert len(e._retained_sinks)==1 and e._retained_sinks[0][0]==95
    finally:
        hang_release.set()
