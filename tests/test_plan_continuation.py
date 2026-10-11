"""Unknown gameplay pages stop a plan; safe unfinished observations may continue."""
import json
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import pytest
from ninja_daily import api,runtime
from ninja_daily.visual_flow import FlowStopped
from ninja_daily.retry import retry_request
from ninja_daily.gameplay import resolve_gameplay

ROOT=str(Path(__file__).resolve().parents[1]/'vendor/mr3a')

@pytest.mark.parametrize('blocked',[False,True])
def test_real_engine_projects_interruption_and_api_preserves_evidence_and_retry(monkeypatch,tmp_path,blocked):
    evidence=[dict(kind='diagnostic',success=False,path='saved-frame')]
    observed=dict(state='checked_unverified',reason='unfinished',evidence=evidence)
    if blocked:observed['continuation_blocked']=True
    executed=[];original_engine=runtime.Engine
    def engine(*args,**kwargs):
        e=original_engine.__new__(original_engine)
        e.session=SimpleNamespace(failure=None,day=None,day_provider=None,stopped=lambda:False,
            resource_result=deepcopy(observed))
        def post(entry,overrides):
            executed.append(entry)
            return SimpleNamespace(done=True,succeeded=True,get=lambda:SimpleNamespace(nodes=[]))
        e.tasker=SimpleNamespace(post_task=post)
        return e
    monkeypatch.setattr(runtime,'Engine',engine)
    request=dict(tasks=['weekly_prepare','mail'])
    result=json.loads(api.run(ROOT,'unused',SimpleNamespace(isStopped=lambda:False,onStatus=lambda *a:None),json.dumps(request),str(tmp_path)))
    first=result['results'][0]
    assert first['evidence']==evidence
    assert first['state']==('failed' if blocked else 'checked_unverified')
    assert result['state']==('failed' if blocked else 'finished')
    assert len(executed)==(1 if blocked else 2)
    assert result['results'][1].get('unstarted',False) is blocked
    retry=retry_request(request,result)
    assert (retry['tasks'] if retry else None)==(request['tasks'] if blocked else None)
    from ninja_daily.journal import Journal
    report=Journal(tmp_path,recover=False).data['recent_runs'][-1]
    assert report['results'][0]['evidence']==evidence

@pytest.mark.parametrize('task',['arena','narrow','3v3'])
def test_duel_unknown_entry_blocks_continuation_and_preserves_observation(task):
    from test_duel_modes import make
    s,f,p,j,l=make(task)
    f.enter=lambda *a:(_ for _ in ()).throw(FlowStopped('unknown entry'))
    result=f.run(p)
    assert result['state']=='checked_unverified' and result['continuation_blocked'] is True
    assert result['reason']=='unknown entry' and not s.calls

@pytest.mark.parametrize('home_fails',[False,True])
def test_3v3_cleanup_must_finish_before_continuation(home_fails):
    from test_duel_modes import make
    s,f,p,j,l=make('3v3');f.three_v_three_return_safe=True;home=[]
    f.enter=lambda *a:(_ for _ in ()).throw(FlowStopped('local wait ended'))
    def returned(*args):
        home.append(True)
        if home_fails:raise FlowStopped('unknown return')
    f.home=returned;result=f.run(p)
    assert home==[True]
    assert result.get('continuation_blocked',False) is home_fails

def test_public_queue_safe_home_stop_remains_unfinished_and_continuable():
    from test_pve_modes import make
    s,f,p,j,mode,ident,counter=make()
    s.scenes['lobby']={'bounty_lobby','bounty_count','bounty_empty','bounty_refresh','back'}
    s.transitions[('lobby','bounty_refresh')]='lobby'
    result=f.run(p)
    assert s.scene=='home' and result['state']=='checked_unverified'
    assert not result.get('continuation_blocked') and not j.receipts

def test_pve_unknown_room_blocks_continuation():
    from test_pve_modes import make
    s,f,p,j,mode,ident,counter=make()
    s.scenes['room'].remove(mode+'_room_'+ident)
    result=f.run(p)
    assert result['continuation_blocked'] is True and not j.receipts

def test_home_visible_under_overlay_is_not_safe_return():
    from test_pve_modes import make
    s,f,p,j,mode,ident,counter=make()
    f.navigation_blocked=lambda:True
    with pytest.raises(FlowStopped,match='弹窗'):f.home()
    assert not s.calls

@pytest.mark.parametrize('home_fails',[False,True])
def test_3v3_actual_cancel_path_ends_safe_only_after_home(monkeypatch,home_fails):
    from test_three_v_three_cancel_current import cancel_wait
    from ninja_daily import duel_modes
    s,f,j,homes,target=cancel_wait()
    f.enter=lambda *a:f.capture()
    monkeypatch.setattr(duel_modes,'read_3v3_daily',lambda *a,**kw:None)
    f.team_prepare=lambda *a:f.queue('3v3',2)
    def home(task):
        assert s.scene=='solo' and f.three_v_three_return_safe
        f._three_v_three_home_started=True
        if home_fails:
            f.three_v_three_return_safe=False
            raise FlowStopped('unknown return')
        s.scene='home';f.three_v_three_return_safe=False
    f.home=home
    result=f.run(dict(task='3v3',**resolve_gameplay('3v3',{})))
    assert result.get('continuation_blocked',False) is home_fails
    assert result['state']=='checked_unverified'
    assert s.calls==[('queued',target)] and not j.receipts
