from copy import deepcopy

import pytest

from ninja_daily.evidence import daily_result


def completed(third='boss'):
    run_id = 'a' * 32
    check = dict(kind='objective_check',success=True,all_terminal=True,
                 run_id=run_id,
                 claimable_ids=[],objectives=[dict(id=n,state='terminal') for n in ('coins','weapon',third)],
                 diagnostics=[dict(run_id=run_id,path=f'diagnostics/{run_id}-{suffix * 32}.png',sha256='b'*64)
                              for suffix in ('c','d')])
    scope = dict(kind='arena_objective_scope',success=True,all_terminal=True,returned_home=True,rank_checked=True,
                 observations=[dict(completed_runs=1,check=check)])
    return dict(id='arena',state='completed',reason='周常三项目标已完成',evidence=[scope])


@pytest.mark.parametrize('third',['boss','monsters'])
def test_only_fully_observed_selected_arena_objectives_can_remain_completed(third):
    result=completed(third)
    assert daily_result(result) == result
    ordinary=deepcopy(result);ordinary['evidence']=[]
    assert daily_result(ordinary)['state']=='checked_unverified'


@pytest.mark.parametrize('missing',['home','scope_success','scope_terminal','checks','terminal','row','claimable',
                                    'diagnostic','duplicate_path','different_run','arbitrary_diagnostic','rank'])
@pytest.mark.parametrize('third',['boss','monsters'])
def test_incomplete_arena_scope_never_becomes_daily_completion(missing,third):
    result=completed(third);scope=result['evidence'][0];check=scope['observations'][0]['check']
    if missing=='home':scope['returned_home']=False
    elif missing=='scope_success':scope['success']=False
    elif missing=='scope_terminal':scope['all_terminal']=False
    elif missing=='checks':scope['observations']=[]
    elif missing=='terminal':check['objectives'][1]['state']='tier_claimable'
    elif missing=='row':check['objectives'].pop()
    elif missing=='claimable':check['claimable_ids']=['weapon']
    elif missing=='diagnostic':check['diagnostics'].pop()
    elif missing=='duplicate_path':check['diagnostics'][1]=deepcopy(check['diagnostics'][0])
    elif missing=='different_run':check['diagnostics'][1]['run_id']='e'*32
    elif missing=='arbitrary_diagnostic':check['diagnostics']=[{},{}]
    elif missing=='rank':scope['rank_checked']=False
    assert daily_result(result)['state']=='checked_unverified'


def test_other_game_modes_cannot_borrow_arena_goal_evidence():
    result=completed();result['id']='3v3'
    assert daily_result(result)['state']=='checked_unverified'

@pytest.mark.parametrize('third',['weapon','coins','unknown','bosses'])
def test_unknown_or_duplicate_target_identity_is_not_completion(third):
    assert daily_result(completed(third))['state']=='checked_unverified'
