import json
from copy import deepcopy
from pathlib import Path

import pytest
from ninja_daily import api
from ninja_daily import budget
from ninja_daily.policy import prepare_task, validate_request
from ninja_daily.retry import retry_request

ROOT = Path(__file__).resolve().parents[1] / 'vendor/mr3a'


def ledger(limits=None):
    assert hasattr(budget, 'BudgetLedger'), 'shared reservation ledger is required'
    return budget.BudgetLedger(limits or {})


def test_two_rice_tasks_share_limit_and_failure_never_refunds():
    value = ledger({'rice': 10})
    value.reserve('house_training', 'rice', 5)
    value.reserve('village', 'rice', 5)
    with pytest.raises(ValueError, match='预算'):
        value.reserve('village', 'rice', 5)
    snap = value.snapshot()
    assert snap['limits'] == {'rice': 10, 'buns': 0, 'coins': 0, 'patrol_rations': 0}
    assert snap['reserved']['rice'] == 10 and snap['remaining']['rice'] == 0
    assert snap['actions'] == [dict(task='house_training', resource='rice', amount=5),
                               dict(task='village', resource='rice', amount=5)]
    snap['remaining']['rice'] = 100
    assert value.snapshot()['remaining']['rice'] == 0


def test_fixed_costs_and_task_caps_are_enforced_even_with_large_budget():
    value = ledger({'rice': 100, 'patrol_rations': 100, 'coins': 100})
    for task, resource, amount, cap in [('house_training','rice',5,1),('village','rice',5,2),('patrol','patrol_rations',2,1)]:
        for _ in range(cap): value.reserve(task,resource,amount)
        with pytest.raises(ValueError, match='次数'): value.reserve(task,resource,amount)
    for args in [('house','rice',5), ('shop','coins',1), ('village','rice',4), ('patrol','rice',2)]:
        with pytest.raises(ValueError): value.reserve(*args)


@pytest.mark.parametrize('limits', [{'rice':True},{'rice':-1},{'rice':1.5},{'rice':1000001},{'gold':1},[]])
def test_budget_types_and_bounds(limits):
    with pytest.raises(ValueError): budget.BudgetLedger(limits)


def test_inadequate_budget_skips_before_navigation_and_metadata_stays_unverified():
    for task, resource, minimum in [('house_training','rice',5),('village','rice',5),('patrol','patrol_rations',2)]:
        item = prepare_task(ROOT,task,{}, {resource:minimum-1})
        assert item['state'] == 'skipped' and '预算' in item['reason']
        item = prepare_task(ROOT,task,{}, {resource:minimum})
        assert item['state'] == 'ready' and item['requires_budget']
        assert not item['emulator_verified'] and not item['phone_verified']
    assert validate_request({'tasks':['patrol'], 'budgets':{'patrol_rations':2}})


def test_retry_chain_uses_only_remaining_never_replenishes_original_allowance():
    request = {'tasks':['village'], 'budgets':{'rice':15}}
    spent = 0
    for _ in range(3):
        value = ledger(request['budgets'])
        value.reserve('village','rice',5)
        spent += 5
        report = {'results':[{'id':'village','state':'failed'}], 'budget':value.snapshot()}
        request = retry_request(request, report)
        assert request['budgets']['rice'] == 15-spent
    assert prepare_task(ROOT,'village',{},request['budgets'])['state'] == 'skipped'


@pytest.mark.parametrize('corrupt', ['missing','remaining_up','negative','boolean','missing_key','extra_key','limits','reserved','actions'])
def test_resource_retry_refuses_missing_corrupt_or_inconsistent_budget(corrupt):
    request = {'tasks':['village'], 'budgets':{'rice':10}}
    value = ledger(request['budgets']); value.reserve('village','rice',5)
    report = {'results':[{'id':'village','state':'failed'}], 'budget':value.snapshot()}
    if corrupt == 'missing': del report['budget']
    elif corrupt == 'remaining_up': report['budget']['remaining']['rice'] = 11
    elif corrupt == 'negative': report['budget']['remaining']['rice'] = -1
    elif corrupt == 'boolean': report['budget']['remaining']['rice'] = True
    elif corrupt == 'missing_key': del report['budget']['remaining']['buns']
    elif corrupt == 'extra_key': report['budget']['remaining']['gold'] = 0
    elif corrupt == 'limits': report['budget']['limits']['rice'] = 20
    elif corrupt == 'reserved': report['budget']['reserved']['rice'] = 0
    elif corrupt == 'actions': report['budget']['actions'] = []
    with pytest.raises(ValueError): retry_request(request,report)


def test_api_uses_one_ledger_across_fresh_engines_and_reports_failure_reservation(monkeypatch):
    from ninja_daily import runtime
    seen = []
    class Bridge:
        def isStopped(self): return False
        def onStatus(self,value): pass
    class Engine:
        def __init__(self,*args,ledger=None,**kwargs): self.ledger=ledger; seen.append(ledger)
        def execute(self,item):
            self.ledger.reserve(item['id'],'rice',5)
            return dict(id=item['id'],name=item['name'],state='failed' if item['id']=='village' else 'completed',reason='',evidence=[])
    monkeypatch.setattr(runtime,'Engine',Engine)
    request = {'tasks':['house_training','village'], 'budgets':{'rice':10}}
    result = json.loads(api.run(str(ROOT),'unused',Bridge(),json.dumps(request)))
    assert result['state'] == 'failed'
    assert len(seen)==2 and seen[0] is seen[1]
    assert result['budget']['reserved']['rice']==10 and result['budget']['remaining']['rice']==0


def test_api_rechecks_shared_remaining_before_constructing_next_engine(monkeypatch):
    from ninja_daily import runtime
    constructed=[]
    class Bridge:
        def isStopped(self): return False
        def onStatus(self,value): pass
    class Engine:
        def __init__(self,*args,ledger=None,**kwargs): self.ledger=ledger; constructed.append(self)
        def execute(self,item):
            self.ledger.reserve(item['id'],'rice',5)
            return dict(id=item['id'],name=item['name'],state='completed',reason='',evidence=[])
    monkeypatch.setattr(runtime,'Engine',Engine)
    result=json.loads(api.run(str(ROOT),'unused',Bridge(),json.dumps({'tasks':['house_training','village'],'budgets':{'rice':5}})))
    assert len(constructed)==1
    assert result['results'][1]['state']=='skipped'
    assert '预算' in result['results'][1]['reason']
