"""S reward-counter loop at seven; all device acknowledgements here are simulated."""
import pytest
from ninja_daily.gameplay import resolve_gameplay,validate_callback_plan
from ninja_daily.evidence import daily_result
from test_pve_modes import make

@pytest.mark.parametrize('runs',[4,5,6,7])
def test_s_only_accepts_full_reward_count(runs):
    params={'task':'weekly_summon',**resolve_gameplay('weekly_summon',{'最多完成局数':str(runs)})}
    assert validate_callback_plan(params)['max_runs']==runs
    for task in ('weekly_summon_ssplus','3v3','narrow','treasure','weekly_abyss'):
        with pytest.raises(ValueError):resolve_gameplay(task,{'最多完成局数':str(runs)})
    assert resolve_gameplay('weekly_summon',{})['max_runs']==1

@pytest.mark.parametrize('initial,limit,completed',[(7,7,7),(7,3,3),(2,7,2),(0,7,0)])
def test_full_counter_loop_and_early_stop(initial,limit,completed):
    s,f,p,j,mode,ident,counter=make('weekly_summon')
    p['max_runs']=limit
    s.texts[('lobby',counter+'_count')]=str(initial)
    original=s.click
    def click(x,y):
        result=original(x,y)
        if s.calls[-1][1]=='summon_rank_dismiss':
            current=int(s.texts[('lobby',counter+'_count')])-1
            s.texts[('lobby',counter+'_count')]=str(current)
            s.scene='lobby'
        return result
    s.click=click
    result=f.run(p)
    assert f.completed==f.starts==completed
    assert s.scene=='home'
    assert len(j.receipts)==2*completed
    changes=[r for r in result['evidence'] if r.get('kind')=='counter']
    assert [(r['before'],r['after']) for r in changes]==[(i,i-1) for i in range(initial,initial-completed,-1)]
    projected=daily_result(dict(result,id='weekly_summon'))
    assert projected['state']==('skipped' if not initial else 'completed' if completed==initial else 'checked_unverified')
    assert sum(n=='summon_prepare' for _,n in s.calls)==completed
