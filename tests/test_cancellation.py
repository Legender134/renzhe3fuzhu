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
