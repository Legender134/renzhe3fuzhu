"""Family free blessing uses its own execution result and preserves failures."""
from pathlib import Path
from types import SimpleNamespace
import json

import pytest
from test_flow_diagnostics import callback_resource

ROOT=Path(__file__).resolve().parents[1]


def test_family_blessing_is_an_explicit_free_experimental_daily():
    from ninja_daily.catalog import load_catalog
    rows={item['id']:item for item in load_catalog(ROOT/'vendor/mr3a')}
    item=rows['family_blessing']
    assert item['supported'] and item['daily'] and item['experimental']
    assert not item['requires_budget'] and not item['phone_verified']
    assert item['entry']=='家族免费祈福entry' and item['options']=={}


def execute(*,produce=None,succeeded=True,stopped=False,failure=''):
    from ninja_daily.runtime import Engine
    s=SimpleNamespace(failure=failure,stopped=lambda:stopped,
        family_blessing_result=dict(state='completed',reason='old blessing',evidence=[]),
        quiz_weekly_result=dict(state='completed',reason='old quiz',evidence=[]),
        resource_result=dict(state='completed',reason='old purchase',evidence=[]))
    def post_task(*args):
        assert s.family_blessing_result is None
        if produce is not None:s.family_blessing_result=produce
        s.gameplay_failure=dict(task='family_blessing',evidence=[dict(name='current attempt',kind='attempt')])
        nodes=[SimpleNamespace(name='家族免费祈福结束',completed=True,action=None)]
        return SimpleNamespace(done=True,succeeded=succeeded,get=lambda:SimpleNamespace(nodes=nodes))
    e=Engine.__new__(Engine);e.session=s;e.tasker=SimpleNamespace(post_task=post_task)
    result=e.execute(dict(id='family_blessing',name='free blessing',entry='unused',overrides={}))
    return s,result


def test_family_success_without_this_execution_producer_stays_unverified():
    _,result=execute()
    assert result['state']=='checked_unverified'
    assert not any(x in result['reason'] for x in ('old blessing','old quiz','old purchase'))


@pytest.mark.parametrize('state',['completed','skipped','checked_unverified'])
def test_family_current_result_keeps_its_evidence_and_state(state):
    expected=dict(state=state,reason='current free result',evidence=[dict(name='current count')])
    s,result=execute(produce=expected)
    assert all(result[key]==value for key,value in expected.items())
    assert s.quiz_weekly_result['reason']=='old quiz'
    assert s.resource_result['reason']=='old purchase'


@pytest.mark.parametrize('stopped',[False,True])
def test_family_native_failure_is_not_replaced_by_a_successful_producer(stopped):
    _,result=execute(produce=dict(state='completed',reason='must not win',evidence=[]),
        succeeded=False,stopped=stopped,failure='actual interrupted attempt')
    assert result['state']==('stopped' if stopped else 'failed')
    assert result['reason']=='actual interrupted attempt'
    assert any(e.get('name')=='current attempt' for e in result['evidence'])


@pytest.mark.parametrize('case',['free_unknown','used','bad_param','no_journal'])
def test_registered_family_flow_preserves_real_wrapper_and_once_only_boundary(monkeypatch,callback_resource,case):
    from ninja_daily import family_blessing
    from ninja_daily.callbacks import register_callbacks
    from test_family_blessing import make
    s,_,j=make('今日已祈福次数:1/5' if case=='used' else '今日已祈福次数:0/5')
    s.day=None;s.day_provider=None;s.stopped=lambda:False
    if case=='used':s.proofs['panel'].remove('family_blessing_free')
    original=family_blessing.FamilyBlessingFlow
    monkeypatch.setattr(family_blessing,'FamilyBlessingFlow',
        lambda *args,**kwargs:original(*args,**kwargs,pause=s.pause,now=lambda:s.clock))
    register_callbacks(callback_resource,s,ROOT/'vendor/mr3a',journal=None if case=='no_journal' else j)
    params={'task':'family_blessing'}
    if case=='bad_param':params['extra']=True
    action=callback_resource.actions['FamilyBlessingFlow']
    context=SimpleNamespace(run_recognition=s.recognize)
    result=action.run(context,SimpleNamespace(custom_action_param=json.dumps(params)))
    assert result.success==(case=='used')
    if case=='used':
        assert s.scene=='home' and s.family_blessing_result['state']=='skipped'
        assert not any(node=='family_blessing_button' for _,node in s.calls)
    elif case=='free_unknown':
        assert s.calls==[('panel','family_blessing_button')]
        assert s.gameplay_failure['task']=='family_blessing'
        assert any(e.get('attempted') for e in s.gameplay_failure['evidence'])
        assert any(e.get('kind')=='diagnostic' for e in s.gameplay_failure['evidence'])
    else:assert not s.calls
    previous=list(s.calls)
    repeated=action.run(context,SimpleNamespace(custom_action_param=json.dumps({'task':'family_blessing'})))
    assert not repeated.success and s.calls==previous
