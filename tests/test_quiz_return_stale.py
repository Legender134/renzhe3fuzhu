"""Retry only a proved pre-dispatch stale navigation frame, never a claim."""
import pytest
from types import SimpleNamespace
from ninja_daily.quiz_weekly import QuizWeeklyFlow
from ninja_daily.visual_flow import StalePreAction,FlowStopped


def test_stale_navigation_recaptures_and_rechecks_same_source_before_one_dispatch():
    s=SimpleNamespace(clock=0.,captures=0,clicks=[],guards=0)
    def capture():s.captures+=1;return s.captures
    def reco(name,image):
        if name=='玩法_pve_navigation_guard':
            s.guards+=1;s.clock+=2 if image==1 else .01
            return SimpleNamespace(hit=False)
        return SimpleNamespace(hit=True,box=[20,20,10,10])
    def click(x,y):s.clicks.append((x,y));return True
    s.ready=lambda *a:None;s.capture=capture;s.click=click
    f=QuizWeeklyFlow(s,reco,now=lambda:s.clock,pause=lambda:None)
    assert f.return_step('arena','back')
    assert s.captures==s.guards==2 and s.clicks==[(25,25)]


def test_stale_retries_are_bounded_and_never_extend_frame_age():
    f=QuizWeeklyFlow(None,None);calls=[]
    def act(*a,**k):calls.append(a);raise StalePreAction('stale')
    f.act=act
    with pytest.raises(StalePreAction):f.return_step('arena','back')
    assert len(calls)==3


@pytest.mark.parametrize('error',[RuntimeError('gesture uncertain'),FlowStopped('unknown page')])
def test_other_failures_are_never_retried(error):
    f=QuizWeeklyFlow(None,None);calls=[]
    def act(*a,**k):calls.append(a);raise error
    f.act=act
    with pytest.raises(type(error)):f.return_step('arena','back')
    assert len(calls)==1


def test_quiz_back_uses_existing_complete_compound_without_duplicate_ocr():
    f=QuizWeeklyFlow(None,None);calls=[]
    f.act=lambda *a,**k:calls.append((a,k)) or True
    assert f.return_step('quiz_weekly_completed','quiz_weekly_back')
    assert calls[0][0]==('quiz_weekly_back',())
    assert calls[0][1]['priority_guard']==(f.safe,'safe')
