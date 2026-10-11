import json
import pytest
from ninja_daily.invite_settings import InvitationLease
from ninja_daily.visual_flow import FlowStopped
from ninja_daily import api,runtime
from test_api import Bridge,ROOT

class UI:
    def __init__(self,state=False):self.state=state;self.toggles=[]
    def read(self):return self.state
    def set(self,value):
        if self.state!=value:self.toggles.append(value)
        self.state=value
    def close(self):pass

@pytest.mark.parametrize('original',[False,True])
def test_lease_restores_exact_original_and_is_idempotent(tmp_path,original):
    lease=InvitationLease(tmp_path);ui=UI(original)
    lease.begin(ui)
    assert lease.pending()['original'] is original and ui.state is True
    lease.restore(ui);lease.restore(ui)
    assert lease.pending() is None and ui.state is original
    assert ui.toggles==([] if original else [True,False])

@pytest.mark.parametrize('stage',['toggle','close'])
def test_crash_keeps_original_until_verified_restore(tmp_path,stage):
    lease=InvitationLease(tmp_path);ui=UI()
    def fail(*a):raise RuntimeError('interrupted')
    if stage=='toggle':ui.set=fail
    else:ui.close=fail
    with pytest.raises(RuntimeError):lease.begin(ui)
    reopened=InvitationLease(tmp_path)
    assert reopened.pending()==dict(version=1,original=False,pending=True)
    good=UI(True);reopened.restore(good)
    assert good.state is False and reopened.pending() is None

def test_begin_recovers_previous_lease_before_reading_original(tmp_path):
    lease=InvitationLease(tmp_path);ui=UI()
    lease.begin(ui);InvitationLease(tmp_path).begin(ui)
    assert ui.toggles==[True,False,True]
    assert lease.pending()['original'] is False

def test_refuse_corrupt_original(tmp_path):
    (tmp_path/'invitation-settings.json').write_text('{"version":1,"original":1,"pending":true}')
    with pytest.raises(FlowStopped):InvitationLease(tmp_path).pending()

def setup_engine(monkeypatch,events,ui,task_state='completed',stop=False):
    class Engine:
        def __init__(self,*a,**kw):pass
        def invitation_settings(self,lease,command):
            events.append(command);return getattr(lease,command)(ui)
        def execute(self,item):
            events.append(item['id'])
            if stop:api.stop()
            return dict(id=item['id'],name=item['name'],state=task_state,reason='test',evidence=[])
        def stop(self,*a):events.append('stop')
    monkeypatch.setattr(runtime,'Engine',Engine)
    monkeypatch.setattr(api,'_quarantined',[])

def run(tmp_path,**kw):
    return json.loads(api.run(ROOT,'unused',Bridge(),json.dumps(dict(tasks=['mail'],block_invitations=True,**kw)),str(tmp_path)))

def test_api_blocks_before_tasks_restores_after_all_tasks(tmp_path,monkeypatch):
    events=[];ui=UI();setup_engine(monkeypatch,events,ui)
    result=run(tmp_path)
    assert events==['begin','mail','restore']
    assert result['state']=='finished' and not ui.state
    assert result['invitation_settings']['restore_pending'] is False

def test_launch_reaches_home_before_settings(tmp_path,monkeypatch):
    events=[];setup_engine(monkeypatch,events,UI())
    result=json.loads(api.run(ROOT,'unused',Bridge(),json.dumps(dict(tasks=['launch','mail'],block_invitations=True)),str(tmp_path)))
    assert events==['launch','begin','mail','restore'] and result['state']=='finished'

@pytest.mark.parametrize('stopped',[False,True])
def test_failed_or_stopped_run_does_not_click_restore(tmp_path,monkeypatch,stopped):
    events=[];ui=UI();setup_engine(monkeypatch,events,ui,'stopped' if stopped else 'failed',stop=stopped)
    result=run(tmp_path)
    assert 'restore' not in events and ui.state is True
    assert result['invitation_settings']['restore_pending'] is True
    assert InvitationLease(tmp_path).pending()['original'] is False
    events.clear();setup_engine(monkeypatch,events,ui)
    request=dict(tasks=['mail'],block_invitations=False)
    retry=json.loads(api.run(ROOT,'unused',Bridge(),json.dumps(request),str(tmp_path)))
    assert events==['restore','mail'] and retry['state']=='finished' and not ui.state

def test_failed_restoration_retains_completed_results(tmp_path,monkeypatch):
    events=[];ui=UI();setup_engine(monkeypatch,events,ui)
    original=ui.set
    def fail_restore(value):
        if not value:raise RuntimeError('unknown page')
        original(value)
    ui.set=fail_restore
    result=run(tmp_path)
    assert result['state']=='failed' and len(result['results'])==1
    assert result['results'][0]['id']=='mail'
    assert result['invitation_settings']['restore_pending'] is True

def test_request_requires_boolean_and_persistent_storage():
    from ninja_daily.policy import validate_request
    with pytest.raises(ValueError):validate_request(dict(tasks=['mail'],block_invitations=1))
    result=json.loads(api.run(ROOT,'unused',Bridge(),json.dumps(dict(tasks=['mail'],block_invitations=True))))
    assert result['state']=='failed' and '持久化' in result['message']

@pytest.mark.parametrize('drains',[False,True])
def test_native_cancel_drains_before_engine_can_be_released(tmp_path,monkeypatch,drains):
    import sys,types
    monkeypatch.setitem(sys.modules,'maa.custom_action',types.SimpleNamespace(CustomAction=object))
    calls=[];engine=object.__new__(runtime.Engine)
    engine.session=object()
    engine.resource=types.SimpleNamespace(register_custom_action=lambda *a:True)
    job=object();engine.tasker=types.SimpleNamespace(post_task=lambda *a:job)
    engine.stop=lambda reason:calls.append('close_gate_and_stop')
    lease=InvitationLease(tmp_path);lease.write(dict(version=1,original=False,pending=True))
    def bounded(job_,seconds,session=None,require_success=True):
        assert job_ is job
        if seconds==90:
            assert session is engine.session
            raise InterruptedError('用户停止')
        assert seconds==5 and session is None and require_success is False
        calls.append('drain')
        if not drains:raise TimeoutError('引擎未停止')
    monkeypatch.setattr(runtime,'bounded',bounded)
    if drains:
        result=engine.invitation_settings(lease,'begin')
        assert result==dict(state='failed',reason='用户停止',restore_pending=True)
    else:
        with pytest.raises(TimeoutError):engine.invitation_settings(lease,'begin')
    assert calls==['close_gate_and_stop','drain']
