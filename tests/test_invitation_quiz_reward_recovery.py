"""Invitation recovery delegates only a complete existing quiz reward."""
from types import SimpleNamespace
import pytest
from ninja_daily.invite_settings import InvitationUI
from ninja_daily.visual_flow import FlowStopped

@pytest.mark.parametrize('tasks,complete', [(['quiz'],True),(['narrow'],True),(['quiz'],False)])
def test_only_selected_quiz_with_complete_modal_recovers_before_settings(monkeypatch,tasks,complete):
    from ninja_daily import quiz_weekly
    scene=['reward'];calls=[]
    class Recovery:
        def __init__(self,*a,**k):self.evidence=[dict(kind='reward_recovery',confirmed=True)]
        def run(self):calls.append('recover_existing_only');scene[0]='home'
    monkeypatch.setattr(quiz_weekly,'QuizWeeklyFlow',Recovery)
    def hit(name):
        return name=='home' and scene[0]=='home' or name=='quiz_weekly_reward' and scene[0]=='reward' and complete
    def home(task):raise FlowStopped('unknown reward route')
    def act(*a,**k):calls.append('settings');scene[0]='settings'
    f=SimpleNamespace(capture=lambda:None,hit=hit,home=home,evidence=[],session=object(),
        recognize=lambda *a:None,pause=lambda:None,now=lambda:0,
        journal=SimpleNamespace(data={'active_run':{'request':{'tasks':tasks}}}),
        require=lambda name:None,act=act,_preproof=lambda fn:fn(),
        _arena_menu_call=lambda fn:fn(),wait=lambda *a,**k:None)
    if tasks==['quiz'] and complete:
        ui=InvitationUI(f);ui.enter()
        assert calls==['recover_existing_only','settings'] and ui.opened
        assert f.evidence==[dict(kind='reward_recovery',confirmed=True)]
    else:
        with pytest.raises(FlowStopped):InvitationUI(f).enter()
        assert not calls
