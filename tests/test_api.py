import json
from pathlib import Path
from ninja_daily import api

ROOT=str(Path(__file__).resolve().parents[1]/'vendor/mr3a')

class Bridge:
    def isStopped(self): return False
    def onStatus(self,value): pass

def test_catalog_public_json_and_unknown_request_rejection():
    tasks=json.loads(api.catalog(ROOT))['tasks']
    assert len(tasks)==25
    assert next(item for item in tasks if item['id']=='family_blessing')['experimental']
    result=json.loads(api.run(ROOT,'not-a-library',Bridge(),'{"tasks":["unknown"]}'))
    assert result['state']=='failed'
    assert '未知任务' in result['message']


def test_new_run_early_journal_failure_does_not_inherit_prior_run_fields(tmp_path):
    api._publish(journal={'run_id':'old'},daily_budget={'limits':{'rice':99}},task_name='old',total=9)
    (tmp_path/'daily-journal.json').write_text('{',encoding='utf-8')
    result=json.loads(api.run(ROOT,'unused',Bridge(),'{'+'"tasks":["mail"]}',str(tmp_path)))
    assert result['state']=='failed' and '日志损坏' in result['message']
    assert 'journal' not in result and 'daily_budget' not in result
    assert result['task_name']=='' and result['total']==1

def test_invalid_request_does_not_inherit_prior_run_fields():
    api._publish(journal={'run_id':'old'},daily_budget={'limits':{'rice':99}},task_name='old',total=9)
    result=json.loads(api.run(ROOT,'unused',Bridge(),'{'+'"tasks":"unknown"}'))
    assert result['state']=='failed' and '任务列表' in result['message']
    assert 'journal' not in result and 'daily_budget' not in result
    assert result['task_name']=='' and result['total']==0

def test_zero_budget_only_request_needs_no_native_runtime():
    result=json.loads(api.run(ROOT,'not-a-library',Bridge(),'{"tasks":["patrol"],"budgets":{"rice":0}}'))
    assert result['state']=='finished'
    assert result['results'][0]['state']=='skipped'
    assert result['results'][0]['evidence']==[]

def test_progress_keeps_human_task_name_after_internal_node_notifications(monkeypatch):
    from ninja_daily import runtime
    messages=[]
    class ReportingBridge(Bridge):
        def onStatus(self,value): messages.append(json.loads(value))
    class Engine:
        def __init__(self,*args,**kwargs): self.notify=args[-1]
        def execute(self,item):
            self.notify('领取邮件_find_internal_node')
            return dict(id=item['id'],name=item['name'],state='checked_unverified',reason='test',evidence=[])
    monkeypatch.setattr(runtime,'Engine',Engine)
    api.run(ROOT,'unused',ReportingBridge(),'{"tasks":["mail","rank"]}')
    running=[m for m in messages if m.get('message')=='领取邮件_find_internal_node']
    assert [m['task_name'] for m in running]==['领取邮件','忍阶奖励']
    assert [len(m['results']) for m in running]==[0,1]
    assert all(m['total']==2 for m in running)

def test_diagnostic_capture_failure_does_not_erase_successful_resource_load(monkeypatch):
    from ninja_daily import runtime
    class Engine:
        def __init__(self,*args,**kwargs):
            from types import SimpleNamespace
            self.session=SimpleNamespace(capture_metrics={'conversion_ms':2100})
        def diagnose(self): raise RuntimeError('截图失败或超时')
        def stop(self,*args): pass
    monkeypatch.setattr(runtime,'Engine',Engine)
    monkeypatch.setattr(api,'_quarantined',[])
    result=json.loads(api.diagnose(ROOT,'unused',Bridge()))
    assert result['resource_loaded'] is True
    assert result['screenshot'] is False
    assert result['capture_metrics']['conversion_ms']==2100

def test_failed_first_task_marks_remaining_selected_tasks_as_unstarted(monkeypatch):
    from ninja_daily import runtime
    class Engine:
        def __init__(self,*args,**kwargs): pass
        def execute(self,item):
            return dict(id=item['id'],name=item['name'],state='failed',reason='blocked',evidence=[])
    monkeypatch.setattr(runtime,'Engine',Engine)
    result=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["mail","rank","rice"]}'))
    assert result['state']=='failed'
    assert [r['state'] for r in result['results']]==['failed','skipped','skipped']
    assert [r['id'] for r in result['results']]==['mail','rank','rice']
    assert all('未开始' in r['reason'] for r in result['results'][1:])

def test_outcome_write_failure_keeps_unique_results_and_reserved_capacity(tmp_path,monkeypatch):
    import pytest
    from ninja_daily import runtime
    from ninja_daily.journal import Journal
    executed=[]
    class Engine:
        def __init__(self,*args,**kwargs): self.ledger=kwargs['ledger']
        def execute(self,item):
            executed.append(item['id'])
            self.ledger.reserve('patrol','patrol_rations',2)
            return dict(id=item['id'],name=item['name'],state='completed',reason='done',evidence=[])
        def stop(self): pass
    original_write=Journal._write
    failed=False
    def fail_first_outcome_write(journal):
        nonlocal failed
        active=journal.data['active_run']
        if not failed and active and active['results']:
            failed=True
            raise OSError('transient outcome write failure')
        return original_write(journal)
    monkeypatch.setattr(runtime,'Engine',Engine)
    monkeypatch.setattr(Journal,'_write',fail_first_outcome_write)
    monkeypatch.setattr(api,'_quarantined',[])
    request={'tasks':['patrol','rank'],'budgets':{'patrol_rations':2},'daily_budgets':{'patrol_rations':2}}
    result=json.loads(api.run(ROOT,'unused',Bridge(),json.dumps(request),str(tmp_path)))

    assert result['state']=='failed' and 'transient outcome write failure' in result['message']
    assert [(row['id'],row['state']) for row in result['results']]==[('patrol','completed'),('rank','skipped')]
    assert result['results'][0]['reason']=='done'
    assert result['results'][1]['unstarted'] is True
    assert executed==['patrol']
    reserved={'rice':0,'buns':0,'coins':0,'patrol_rations':2}
    assert result['budget']['reserved']==reserved
    assert result['budget']['remaining']=={'rice':0,'buns':0,'coins':0,'patrol_rations':0}
    reopened=Journal(tmp_path)
    assert reopened.data['active_run'] is None
    history=reopened.data['recent_runs']
    assert len(history)==1 and history[0]['state']=='failed'
    assert history[0]['results']==result['results']
    assert reopened.daily_snapshot()['reserved']==reserved
    dashboard=json.loads(api.dashboard(ROOT,str(tmp_path)))
    assert dashboard['recent_runs']==history and dashboard['daily_reserved']==reserved
    states={row['id']:row['state'] for row in dashboard['tasks']}
    assert states['patrol']=='completed' and states['rank']=='unknown'
    next_run=reopened.start_run(request)
    with pytest.raises(ValueError,match='每日剩余额度不足'):
        reopened.reserve(next_run['run_id'],'patrol','patrol_rations',2,request['daily_budgets'])
    assert reopened.daily_snapshot()['reserved']==reserved


def test_user_stop_marks_every_unstarted_selection_without_executing_it(monkeypatch):
    from ninja_daily import runtime
    executed=[]
    class Engine:
        def __init__(self,*args,**kwargs): pass
        def stop(self): pass
        def execute(self,item):
            executed.append(item['id']); api.stop()
            return dict(id=item['id'],name=item['name'],state='stopped',reason='user',evidence=[])
    monkeypatch.setattr(runtime,'Engine',Engine)
    result=json.loads(api.run(ROOT,'unused',Bridge(),'{"tasks":["mail","rank","rice"]}'))
    assert result['state']=='stopped'
    assert executed==['mail']
    assert [r['state'] for r in result['results']]==['stopped','skipped','skipped']
    assert all('用户停止' in r['reason'] for r in result['results'][1:])

def test_user_stop_during_capture_reports_user_stop_not_capture_failure(monkeypatch):
    from ninja_daily import runtime
    class Engine:
        def __init__(self,*args,**kwargs): pass
        def stop(self,*args): pass
        def execute(self,item):
            api.stop()
            raise RuntimeError('日常试炼截图失败')
    monkeypatch.setattr(runtime,'Engine',Engine)
    monkeypatch.setattr(api,'_quarantined',[])
    result=json.loads(api.run(ROOT,'unused',Bridge(),'{'+'"tasks":["mail"]}'))
    assert result['state']=='stopped' and result['message']=='用户停止'
    assert result['results'][0]['state']=='stopped'
    assert result['results'][0]['reason']=='用户停止'

def test_quarantine_diagnostic_is_not_hidden_by_prior_stop(monkeypatch):
    monkeypatch.setattr(api,'_quarantined',[object()])
    api._stop.set()
    result=json.loads(api.run(ROOT,'unused',Bridge(),'{'+'"tasks":["mail"]}'))
    assert result['state']=='failed'
    assert result['message']=='先前引擎未停止，请重启应用'

def test_stop_from_initial_status_callback_is_not_erased(monkeypatch):
    from ninja_daily import runtime
    class StopOnStatus(Bridge):
        def __init__(self): self.notifications=0
        def onStatus(self,value):
            self.notifications+=1
            if self.notifications==1: api.stop()
    class Engine:
        def __init__(self,*args,**kwargs): pytest.fail('stopped run cannot construct engine')
    import pytest
    monkeypatch.setattr(runtime,'Engine',Engine)
    monkeypatch.setattr(api,'_quarantined',[])
    bridge=StopOnStatus()
    result=json.loads(api.run(ROOT,'unused',bridge,'{'+'"tasks":["mail"]}'))
    assert result['state']=='stopped'
    assert bridge.notifications>1
