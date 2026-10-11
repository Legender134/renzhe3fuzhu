"""An old pipeline decision never authorizes the quiz navigation click."""
from types import SimpleNamespace
import pytest
from ninja_daily.quiz_navigation import QuizNavigation
from ninja_daily.visual_flow import FlowStopped,StalePreAction
from test_duel_modes import make,BOX


def setup(problem=None):
    s,f,p,j,l=make();s.deadline=100;s.clock=3  # Pipeline search already stale.
    s.scenes['arena'].add('quiz_entry');s.scenes['quiz']={'quiz_page'}
    BOX['quiz_entry']=(1000,35,20,20)
    s.transitions[('arena','quiz_entry')]='quiz'
    original=s.recognize;captures=[];reads=[];capture=s.capture
    def shot():captures.append(s.scene);return capture()
    s.capture=shot
    def recognize(name,image):
        reads.append((len(captures),name))
        if name=='玩法_arena_menu_dialog_guard':
            s.clock+=1
            if problem=='overlay':return SimpleNamespace(hit=True,box=None)
        if name in ('玩法_home_duel','玩法_quiz_entry'):
            s.clock+=2 if problem=='slow' else .4
            if problem=='target':return SimpleNamespace(hit=False,box=None)
        return original(name,image)
    nav=QuizNavigation(s,j)
    return s,nav,j,l,recognize,captures,reads


def test_fresh_complete_route_without_any_spending_or_reused_pipeline_frame():
    s,n,j,l,reco,captures,reads=setup()
    for target in ('home_duel','arena_entry','quiz_entry'):
        n.run({'target':target},reco,pause=s.pause,now=lambda:s.clock)
    assert s.calls==[('home','home_duel'),('duel','arena_entry'),('arena','quiz_entry')]
    assert captures==['home','duel','arena'] and s.scene=='quiz'
    assert n.attempted=={'home_duel','arena_entry','quiz_entry'}
    assert all(e['success'] for e in n.evidence)
    assert s.deadline==100 and not j.receipts and not l.snapshot()['actions']
    assert '玩法_home' not in [name for epoch,name in reads if epoch==1]
    assert all('玩法_pve_navigation_friend_overlay' in [n for e,n in reads if e==epoch] for epoch in (1,2,3))


@pytest.mark.parametrize('problem',['overlay','target','slow'])
def test_changed_page_or_stale_new_proof_never_clicks(problem):
    s,n,j,l,reco,captures,reads=setup(problem)
    with pytest.raises((FlowStopped,StalePreAction,RuntimeError)):
        n.run({'target':'home_duel'},reco,pause=s.pause,now=lambda:s.clock)
    assert not s.calls and not n.attempted and not j.receipts
    assert s.deadline==100


def test_acknowledged_navigation_cannot_be_replayed():
    s,n,j,l,reco,captures,reads=setup()
    n.run({'target':'home_duel'},reco,pause=s.pause,now=lambda:s.clock)
    with pytest.raises(FlowStopped,match='已经尝试'):
        n.run({'target':'home_duel'},reco,pause=s.pause,now=lambda:s.clock)
    assert s.calls==[('home','home_duel')]


def test_uncertain_dispatch_retains_attempt_and_does_not_retry():
    s,n,j,l,reco,captures,reads=setup();calls=[]
    s.click=lambda *p:(calls.append(p) or False)
    with pytest.raises(RuntimeError,match='不确定'):
        n.run({'target':'home_duel'},reco,pause=s.pause,now=lambda:s.clock)
    assert len(calls)==1 and n.attempted=={'home_duel'}


@pytest.mark.parametrize('params',[{},None,{'target':'arena_start'},{'target':'quiz_entry','paid':True}])
def test_closed_navigation_parameters_reject_other_actions(params):
    s,n,j,l,reco,captures,reads=setup()
    with pytest.raises(ValueError):n.run(params,reco,pause=s.pause,now=lambda:s.clock)
    assert not captures and not s.calls
