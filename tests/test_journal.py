import json
from copy import deepcopy
from datetime import datetime, timezone

import pytest

from ninja_daily import api
from ninja_daily import budget
from ninja_daily.budget import BudgetLedger
from ninja_daily.bridge_controller import BridgeSession
from ninja_daily.journal import Journal
from ninja_daily.retry import retry_request
from ninja_daily.viewport import Viewport
from ninja_daily import runtime


ROOT = "vendor/mr3a"
TZ8 = timezone.utc.__class__(timezone.utc).fromutc if False else timezone.utc


def at(value):
    return datetime.fromisoformat(value)


class Bridge:
    def __init__(self): self.calls = []
    def isStopped(self): return False
    def isReady(self): return True
    def isGameForeground(self): return True
    def onStatus(self, value): pass
    def tap(self, *point): self.calls.append(point); return True
    def swipe(self, *args): self.calls.append(args); return True


def test_manual_and_observed_task_states_reload_and_new_day_resets(tmp_path):
    journal = Journal(tmp_path, now=lambda: at("2026-09-06T12:00:00+08:00"))
    journal.set_task_state("mail", "completed")
    run = journal.start_run({"tasks": ["rank"]})
    journal.finish_run(run["run_id"], [{"id": "rank", "name": "忍阶奖励", "state": "checked_unverified", "reason": "看过", "evidence": []}])

    same_day = Journal(tmp_path, now=lambda: at("2026-09-07T04:59:59+08:00"))
    assert same_day.task_state("mail") == {"state": "completed", "source": "manual"}
    assert same_day.task_state("rank") == {"state": "checked_unverified", "source": "observed"}
    assert Journal(tmp_path, now=lambda: at("2026-09-07T05:00:00+08:00")).task_state("mail")["state"] == "unknown"


def test_malformed_journal_fails_closed(tmp_path):
    (tmp_path / "daily-journal.json").write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match="日志"):
        Journal(tmp_path)


def test_unknown_or_malformed_trial_metadata_still_fails_closed(tmp_path):
    journal=Journal(tmp_path); run=journal.start_run({'tasks':['treasure']})
    journal.finish_run(run['run_id'],[{'id':'treasure','name':'藏宝图','state':'checked_unverified','reason':'seen','evidence':[],'available':False}])
    value=json.loads((tmp_path/'daily-journal.json').read_text(encoding='utf-8'))
    value['recent_runs'][0]['results'][0]['available']='false'
    (tmp_path/'daily-journal.json').write_text(json.dumps(value),encoding='utf-8')
    with pytest.raises(ValueError,match='日志'): Journal(tmp_path,recover=False)
    value['recent_runs'][0]['results'][0]['available']=False
    value['recent_runs'][0]['results'][0]['unexpected']=True
    (tmp_path/'daily-journal.json').write_text(json.dumps(value),encoding='utf-8')
    with pytest.raises(ValueError,match='日志'): Journal(tmp_path,recover=False)


@pytest.mark.parametrize('field,value',[
    ('available',0),('remaining',True),('remaining',-1),('remaining',5),
    ('completed_runs',False),('completed_runs',-1),('completed_runs',5),
    ('skill_activation',{}),('skill_activation',[{'ultimate_attempted':1,'ultimate_activated':False}]),
    ('skill_activation',[{'ultimate_attempted':True}]),
])
def test_trial_metadata_types_and_bounds_fail_closed(tmp_path,field,value):
    task='treasure' if field=='available' else 'bounty'
    result={'id':task,'name':task,'state':'checked_unverified','reason':'seen','evidence':[]}
    result[field]=value
    journal=Journal(tmp_path); run=journal.start_run({'tasks':[task]}); journal.finish_run(run['run_id'],[result])
    with pytest.raises(ValueError,match='日志'): Journal(tmp_path,recover=False)


def test_journal_rejects_unsafe_receipt_metadata(tmp_path):
    value={"version":1,"active_run":None,"days":{},"recent_runs":[],
           "receipts":[{"run_id":"r","task_id":"mail","label":"reward","path":"../account.png","created_at":"now"}]}
    (tmp_path/"daily-journal.json").write_text(json.dumps(value),encoding="utf-8")
    with pytest.raises(ValueError,match="日志"):
        Journal(tmp_path)


def test_interrupted_run_keeps_persisted_outcomes_and_marks_only_remaining_unstarted(tmp_path):
    journal=Journal(tmp_path,now=lambda:at("2026-09-06T12:00:00+08:00"))
    run=journal.start_run({"tasks":["mail","rank"]})
    journal.record_outcome(run["run_id"],{"id":"mail","name":"邮件","state":"completed","reason":"done","evidence":[]})
    recovered=Journal(tmp_path,now=lambda:at("2026-09-06T12:01:00+08:00"))
    rows=recovered.data["recent_runs"][-1]["results"]
    assert rows[0]["state"] == "completed"
    assert rows[1]["id"] == "rank" and rows[1]["unstarted"] is True


def test_persisted_reservation_precedes_memory_and_is_shared_across_runs(tmp_path):
    journal = Journal(tmp_path, now=lambda: at("2026-09-06T12:00:00+08:00"))
    run1 = journal.start_run({"tasks": ["village"], "daily_budgets": {"rice": 5}})
    first = BudgetLedger({"rice": 10}, reserve_callback=lambda task, resource, amount: journal.reserve(run1["run_id"], task, resource, amount, {"rice": 5}))
    first.reserve("village", "rice", 5)
    journal.finish_run(run1["run_id"], [])
    run2 = journal.start_run({"tasks": ["village"], "daily_budgets": {"rice": 5}})
    second = BudgetLedger({"rice": 10}, reserve_callback=lambda task, resource, amount: journal.reserve(run2["run_id"], task, resource, amount, {"rice": 5}))
    with pytest.raises(ValueError, match="每日"):
        second.reserve("village", "rice", 5)
    assert second.snapshot()["reserved"]["rice"] == 0


def test_selected_four_and_eight_hour_patrol_reservations_reload_under_daily_cap(tmp_path):
    clock=lambda:at("2026-09-06T12:00:00+08:00")
    journal=Journal(tmp_path,now=clock)
    for route,cost in [('忍之谷（4小时）',4),('竹叶寨（8小时）',8)]:
        request={'tasks':['patrol'],'options':{'patrol':{'巡逻路线':route}},
                 'daily_budgets':{'patrol_rations':12}}
        run=journal.start_run(request)
        ledger=BudgetLedger({'patrol_rations':cost},
            reserve_callback=lambda task,resource,amount,run=run,request=request:
                journal.reserve(run['run_id'],task,resource,amount,request['daily_budgets']),
            plan=budget.resolve_resource_plan(request['options']))
        ledger.reserve('patrol','patrol_rations',cost)
        journal.finish_run(run['run_id'],[])
    reopened=Journal(tmp_path,now=clock,recover=False)
    assert reopened.daily_snapshot()['reserved']['patrol_rations']==12
    assert [row['amount'] for row in reopened.data['days']['2026-09-06']['actions']]==[4,8]


def test_old_two_hour_patrol_action_remains_readable_but_live_request_is_exact(tmp_path):
    journal=Journal(tmp_path,now=lambda:at("2026-09-06T12:00:00+08:00"))
    old_request={'tasks':['patrol'],'daily_budgets':{'patrol_rations':8}}
    old=journal.start_run(old_request)
    journal.reserve(old['run_id'],'patrol','patrol_rations',2,old_request['daily_budgets'])
    journal.finish_run(old['run_id'],[])
    assert Journal(tmp_path,recover=False,now=lambda:at("2026-09-06T12:01:00+08:00")).daily_snapshot()['reserved']['patrol_rations']==2
    selected={'tasks':['patrol'],'options':{'patrol':{'巡逻路线':'忍之谷（4小时）'}},
              'daily_budgets':{'patrol_rations':8}}
    run=journal.start_run(selected)
    with pytest.raises(ValueError,match='费用'):
        journal.reserve(run['run_id'],'patrol','patrol_rations',2,selected['daily_budgets'])


def test_journal_rejects_unselected_resource_task_without_changing_state(tmp_path):
    journal=Journal(tmp_path,now=lambda:at("2026-09-06T12:00:00+08:00"))
    run=journal.start_run({'tasks':['mail'],'daily_budgets':{'rice':10}})
    before=deepcopy(journal.data); persisted=(tmp_path/'daily-journal.json').read_bytes()
    with pytest.raises(ValueError,match='未选择'):
        journal.reserve(run['run_id'],'village','rice',5,{'rice':10})
    assert journal.data==before
    assert (tmp_path/'daily-journal.json').read_bytes()==persisted


def test_journal_single_sweep_cap_is_atomic_per_run_and_resets_for_new_run(tmp_path):
    clock=lambda:at("2026-09-06T12:00:00+08:00")
    journal=Journal(tmp_path,now=clock)
    request={'tasks':['village'],'options':{'village':{'最多扫荡次数':'1'}},
             'daily_budgets':{'rice':10}}
    first=journal.start_run(request)
    journal.reserve(first['run_id'],'village','rice',5,request['daily_budgets'])
    before=deepcopy(journal.data); persisted=(tmp_path/'daily-journal.json').read_bytes()
    with pytest.raises(ValueError,match='次数'):
        journal.reserve(first['run_id'],'village','rice',5,request['daily_budgets'])
    assert journal.data==before
    assert (tmp_path/'daily-journal.json').read_bytes()==persisted
    journal.finish_run(first['run_id'],[])
    second=journal.start_run(request)
    journal.reserve(second['run_id'],'village','rice',5,request['daily_budgets'])
    assert journal.daily_snapshot()['reserved']['rice']==10


def test_persist_failure_commits_no_in_memory_reservation():
    ledger = BudgetLedger({"rice": 5}, reserve_callback=lambda *args: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError, match="disk full"):
        ledger.reserve("house_training", "rice", 5)
    assert ledger.snapshot()["reserved"]["rice"] == 0


def test_retry_preserves_daily_deadline_and_skip_fields_without_restoring_run_identity():
    request = {"tasks": ["village"], "budgets": {"rice": 10}, "daily_budgets": {"rice": 15},
               "time_limit_seconds": 600, "skip_completed": True}
    ledger = BudgetLedger({"rice": 10}); ledger.reserve("village", "rice", 5)
    retried = retry_request(request, {"results": [{"id": "village", "state": "failed"}], "budget": ledger.snapshot()})
    assert retried == {"tasks": ["village"], "budgets": {"rice": 5, "buns": 0, "coins": 0, "patrol_rations": 0}, "daily_budgets": {"rice": 15},
                       "time_limit_seconds": 600, "skip_completed": True}


def test_deadline_and_day_boundary_block_gestures_and_latch_gate():
    bridge = Bridge(); ticks = iter([10.0, 11.0, 12.1, 13.0])
    session = BridgeSession(bridge, deadline=12.0, day="2026-09-06",
                            day_provider=lambda: "2026-09-06", clock=lambda: next(ticks))
    session.viewport = Viewport.resolve(1280, 720); session.frame_at = 11.0
    assert not session.click(10, 10)
    assert bridge.calls == []
    assert "时间" in session.failure
    session.failure = ""; session.frame_at = 13.0
    assert not session.click(10, 10)

    other = BridgeSession(bridge, deadline=99, day="2026-09-06", day_provider=lambda: "2026-09-07", clock=lambda: 20)
    other.viewport = Viewport.resolve(1280, 720); other.frame_at = 20
    assert not other.click(10, 10) and "跨越" in other.failure


def test_receipts_use_private_safe_relative_names_and_reject_final_page_label(tmp_path):
    journal = Journal(tmp_path, now=lambda: at("2026-09-06T12:00:00+08:00"))
    run = journal.start_run({"tasks": ["mail"]})
    receipt = journal.record_receipt("mail", b"exact-image", "reward")
    assert receipt["path"].startswith("receipts/") and ".." not in receipt["path"]
    assert (tmp_path / receipt["path"]).read_bytes() == b"exact-image"
    with pytest.raises(ValueError, match="最终页"):
        journal.record_receipt("mail", b"image", "final_page")


def test_four_argument_api_remains_storage_free_and_dashboard_manual_state(tmp_path):
    assert json.loads(api.run(ROOT, "missing", Bridge(), '{"tasks":["patrol"]}'))["state"] == "finished"
    assert not (tmp_path / "daily-journal.json").exists()
    assert json.loads(api.set_task_state(ROOT, str(tmp_path), "mail", "completed"))["state"] == "completed"
    dashboard = json.loads(api.dashboard(ROOT, str(tmp_path)))
    row = next(row for row in dashboard["tasks"] if row["id"] == "mail")
    assert row["state"] == "completed" and row["source"] == "manual"


def test_active_engine_deadline_cancels_native_job_and_blocks_callbacks(monkeypatch):
    bridge = Bridge()
    engine = runtime.Engine.__new__(runtime.Engine)
    engine.session = BridgeSession(bridge, deadline=5, clock=lambda: 6)
    engine.session.viewport = Viewport.resolve(1280, 720); engine.session.frame_at = 6
    class Job:
        done = False; succeeded = True
        def get(self): return None
    job = Job()
    class Tasker:
        def post_task(self, *args): return job
        def post_stop(self): job.done = True
    engine.tasker = Tasker(); engine.deadline = 5
    monkeypatch.setattr(runtime.time, "monotonic", lambda: 6)
    result = engine.execute({"id":"mail", "name":"邮件", "entry":"unused", "overrides":{}})
    assert result["state"] == "failed" and "时间" in result["reason"]
    assert not engine.session.click(1, 1) and bridge.calls == []


def test_skip_completed_only_skips_explicit_completion_not_checked_state(tmp_path, monkeypatch):
    journal = Journal(tmp_path, now=lambda: at("2026-09-06T12:00:00+08:00"))
    journal.set_task_state("mail", "completed")
    run = journal.start_run({"tasks":["rank"]})
    journal.finish_run(run["run_id"], [{"id":"rank", "name":"rank", "state":"checked_unverified", "reason":"seen", "evidence":[]}])
    executed=[]
    class Engine:
        def __init__(self, *args, **kwargs): pass
        def execute(self, item):
            executed.append(item["id"])
            return {"id":item["id"], "name":item["name"], "state":"checked_unverified", "reason":"seen", "evidence":[]}
    monkeypatch.setattr(runtime, "Engine", Engine)
    monkeypatch.setattr("ninja_daily.journal._default_now",lambda:at("2026-09-06T12:01:00+08:00"))
    result=json.loads(api.run(ROOT,"unused",Bridge(),json.dumps({"tasks":["mail","rank"],"skip_completed":True}),str(tmp_path)))
    assert executed == ["rank"]
    assert result["results"][0]["id"] == "mail" and result["results"][0]["state"] == "skipped"


def test_three_skip_completed_runs_preserve_completed_state(tmp_path, monkeypatch):
    Journal(tmp_path,now=lambda:at("2026-09-06T12:00:00+08:00")).set_task_state("mail","completed")
    monkeypatch.setattr("ninja_daily.journal._default_now",lambda:at("2026-09-06T12:01:00+08:00"))
    class Engine:
        def __init__(self,*args,**kwargs): pytest.fail("completed task must not execute")
    monkeypatch.setattr(runtime,"Engine",Engine)
    for _ in range(3):
        report=json.loads(api.run(ROOT,"unused",Bridge(),'{"tasks":["mail"],"skip_completed":true}',str(tmp_path)))
        assert report["results"][0]["state"] == "skipped"
        assert Journal(tmp_path,recover=False).task_state("mail")["state"] == "completed"


def test_corrupt_action_aggregate_and_action_schema_fail_before_run(tmp_path,monkeypatch):
    base={"version":1,"active_run":None,"recent_runs":[],"receipts":[],"days":{"2026-09-06":{
        "tasks":{},"daily_reserved":{"rice":0,"buns":0,"coins":0,"patrol_rations":0},
        "actions":[{"run_id":"a"*32,"task":"house_training","resource":"rice","amount":5,"reserved_at":"2026-09-06T12:00:00+08:00"}]}}}
    (tmp_path/"daily-journal.json").write_text(json.dumps(base),encoding="utf-8")
    monkeypatch.setattr(runtime,"Engine",lambda *a,**k:pytest.fail("corrupt journal must stop before execution"))
    report=json.loads(api.run(ROOT,"unused",Bridge(),'{"tasks":["mail"]}',str(tmp_path)))
    assert report["state"] == "failed" and "日志损坏" in report["message"]
    base["days"]["2026-09-06"]["daily_reserved"]["rice"]=5
    base["days"]["2026-09-06"]["actions"][0]["amount"]=4
    (tmp_path/"daily-journal.json").write_text(json.dumps(base),encoding="utf-8")
    assert json.loads(api.run(ROOT,"unused",Bridge(),'{"tasks":["mail"]}',str(tmp_path)))["state"] == "failed"


def test_recovery_updates_observation_on_original_day_after_boundary(tmp_path):
    journal=Journal(tmp_path,now=lambda:at("2026-09-07T04:59:00+08:00"))
    run=journal.start_run({"tasks":["mail"]})
    journal.record_outcome(run["run_id"],{"id":"mail","name":"邮件","state":"completed","reason":"done","evidence":[]})
    recovered=Journal(tmp_path,now=lambda:at("2026-09-07T05:01:00+08:00"))
    assert recovered.data["days"]["2026-09-06"]["tasks"]["mail"]["state"] == "completed"
    assert recovered.task_state("mail")["state"] == "unknown"


def test_callback_free_day_boundary_cancels_native_job():
    bridge=Bridge(); engine=runtime.Engine.__new__(runtime.Engine)
    day=["2026-09-06"]
    engine.session=BridgeSession(bridge,day="2026-09-06",day_provider=lambda:day[0],clock=lambda:1)
    class Job:
        done=False; succeeded=True
        def get(self): return None
    job=Job(); cancellations=[]
    class Tasker:
        def post_task(self,*args): day[0]="2026-09-07"; return job
        def post_stop(self): cancellations.append(True); job.done=True
    engine.tasker=Tasker(); engine.deadline=99
    result=engine.execute({"id":"mail","name":"邮件","entry":"unused","overrides":{}})
    assert cancellations == [True] and result["state"] == "failed" and "边界" in result["reason"]
    assert not engine.session.click(1,1)


def test_original_day_budget_snapshot_and_receipts_are_attached_to_run(tmp_path):
    clock=[at("2026-09-07T04:59:00+08:00")]
    journal=Journal(tmp_path,now=lambda:clock[0]); run=journal.start_run({"tasks":["village"]})
    journal.reserve(run["run_id"],"village","rice",5,{"rice":5})
    receipt=journal.record_receipt("village",b"frame","reward")
    clock[0]=at("2026-09-07T05:01:00+08:00")
    summary=journal.finish_run(run["run_id"],[],"stopped",60)
    assert journal.daily_snapshot(run["day"])["reserved"]["rice"] == 5
    assert journal.daily_snapshot()["reserved"]["rice"] == 0
    assert summary["receipts"] == [receipt]
    assert journal.data["recent_runs"][-1]["receipts"] == [receipt]
