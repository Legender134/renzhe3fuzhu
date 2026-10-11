"""New observed goal combinations keep the existing complete-scope contract."""
from copy import deepcopy
import pytest
from ninja_daily.evidence import daily_result
from test_arena_objective_result import completed

ORDERS=(('ninjutsu','score','monsters'),('coins','score','boss'))


def result_for(order):
    result=completed()
    check=result['evidence'][0]['observations'][0]['check']
    check['objectives']=[dict(id=name,state='terminal') for name in order]
    return result


@pytest.mark.parametrize('order',ORDERS)
def test_complete_supported_score_scope_preserves_completion(order):
    result=result_for(order)
    assert daily_result(result)==result


@pytest.mark.parametrize('order',ORDERS)
@pytest.mark.parametrize('missing',['home','scope_success','scope_terminal','check_success','check_terminal',
                                  'checks','terminal','row','duplicate','reordered','claimable',
                                  'diagnostic','duplicate_path','different_run','rank','mode'])
def test_score_scope_cannot_bypass_original_completion_requirements(order,missing):
    result=result_for(order);scope=result['evidence'][0];check=scope['observations'][0]['check']
    if missing=='home':scope['returned_home']=False
    elif missing=='scope_success':scope['success']=False
    elif missing=='scope_terminal':scope['all_terminal']=False
    elif missing=='check_success':check['success']=False
    elif missing=='check_terminal':check['all_terminal']=False
    elif missing=='checks':scope['observations']=[]
    elif missing=='terminal':check['objectives'][1]['state']='tier_claimable'
    elif missing=='row':check['objectives'].pop()
    elif missing=='duplicate':check['objectives'][1]['id']=check['objectives'][0]['id']
    elif missing=='reordered':check['objectives'].reverse()
    elif missing=='claimable':check['claimable_ids']=['score']
    elif missing=='diagnostic':check['diagnostics'].pop()
    elif missing=='duplicate_path':check['diagnostics'][1]=deepcopy(check['diagnostics'][0])
    elif missing=='different_run':check['diagnostics'][1]['run_id']='e'*32
    elif missing=='rank':scope['rank_checked']=False
    else:result['id']='3v3'
    assert daily_result(result)['state']=='checked_unverified'
