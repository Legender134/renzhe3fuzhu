"""Insufficient budget can reach only the closed sweep-reward recovery mode."""
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from ninja_daily import api, runtime
from ninja_daily.policy import prepare_task, validate_request
from test_flow_diagnostics import callback_resource

ROOT = Path(__file__).resolve().parents[1] / 'vendor/mr3a'


def parameters(item):
    return item['overrides'][item['entry']]['action']['param']['custom_action_param']


@pytest.mark.parametrize('rice', [0, 4])
def test_village_insufficient_budget_can_only_dispatch_reward_recovery(rice):
    item = prepare_task(ROOT, 'village', {}, {'rice':rice})
    assert item['state'] == 'ready'
    assert item['recovery_only'] is True and '预算' in item['reason']
    assert parameters(item) == {'task':'village','recovery_only':True}


def test_other_resource_tasks_keep_zero_budget_skip_and_village_normal_keeps_budget():
    for task in ('patrol','house_training','arena','shop'):
        assert prepare_task(ROOT,task,{}, {})['state'] == 'skipped'
    normal = prepare_task(ROOT,'village',{}, {'rice':5})
    assert normal['state'] == 'ready' and not normal.get('recovery_only')


@pytest.mark.parametrize('kind', ['run_zero','shared_spent','daily_spent'])
def test_api_delivers_recovery_only_without_refilling_run_or_daily_ledger(monkeypatch,tmp_path,kind):
    from ninja_daily.journal import Journal
    tasks = ['house_training','village'] if kind=='shared_spent' else ['village']
    request = {'tasks':tasks, 'budgets':{'rice':0 if kind=='run_zero' else 5},
               'daily_budgets':{'rice':5}}
    if kind=='daily_spent':
        journal=Journal(tmp_path); old=journal.start_run({'tasks':['village']})
        journal.reserve(old['run_id'],'village','rice',5,{'rice':5})
        journal.finish_run(old['run_id'],[], 'failed',1)
    seen=[]
    class Engine:
        def __init__(self,*args,ledger=None,**kwargs): self.ledger=ledger
        def execute(self,item):
            seen.append(item)
            if item['id']=='house_training':
                self.ledger.reserve('house_training','rice',5)
                state='completed'
            else:
                assert item['recovery_only'] is True
                assert parameters(item)=={'task':'village','recovery_only':True}
                state='skipped'
            return dict(id=item['id'],name=item['name'],state=state,reason='预算不足，未识别到已有奖励。',evidence=[])
    monkeypatch.setattr(runtime,'Engine',Engine)
    bridge=SimpleNamespace(isStopped=lambda:False,onStatus=lambda value:None)
    result=json.loads(api.run(str(ROOT),'unused',bridge,json.dumps(request),str(tmp_path)))
    assert result['state']=='finished' and seen[-1]['id']=='village'
    assert result['budget']['reserved']['rice']==(5 if kind=='shared_spent' else 0)
    expected_daily=0 if kind=='run_zero' else 5
    assert result['daily_budget']['reserved']['rice']==expected_daily
    assert not Journal(tmp_path).data['receipts']


@pytest.mark.parametrize('params,allowed', [
    ({'task':'village','recovery_only':True},True),
    ({'task':'village'},True),
    ({'task':'patrol','recovery_only':True},False),
    ({'task':'village','recovery_only':False},False),
    ({'task':'village','recovery_only':1},False),
    ({'task':'village','recovery_only':'true'},False),
    ({'task':'village','recovery_only':True,'amount':0},False),
])
def test_registered_callback_has_exact_recovery_parameter_contract(monkeypatch,callback_resource,params,allowed):
    from ninja_daily import resource_actions
    from ninja_daily.callbacks import register_callbacks
    calls=[]; blocked=[]
    class Flow:
        def __init__(self,*args,**kwargs): self.evidence=[]; self.image=None
        def run(self,task,claim=None,**kwargs):
            calls.append((task,kwargs))
            return dict(state='checked_unverified',reason='recovery only',evidence=[])
    monkeypatch.setattr(resource_actions,'ResourceFlow',Flow)
    session=SimpleNamespace(ready=lambda *args:None,block_gestures=blocked.append)
    register_callbacks(callback_resource,session,ROOT)
    result=callback_resource.actions['BudgetedResourceFlow'].run(
        SimpleNamespace(run_recognition=lambda *args:None),
        SimpleNamespace(custom_action_param=json.dumps(params)))
    assert result.success is allowed
    if allowed:
        assert calls==[('village',{'recovery_only':True} if 'recovery_only' in params else {})]
        assert not blocked
    else:
        assert not calls and blocked
