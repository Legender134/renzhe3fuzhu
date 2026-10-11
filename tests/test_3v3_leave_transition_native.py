"""Replay the actual button-free leave animation separately from its target."""
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

FADE='f4207070aeae44aea8f04180eb4317a4-80b1d11efad34b6e8e2b7f3b66515987.png'
STABLE='oct02_r134_recovery_10.png'

CURRENT='5d7a9701a1e44ca8b53701ffc841ab13-6222bb1cdd1942288f13da0215adedfc.png'

@pytest.mark.parametrize('file,complete',[(FADE,False),(STABLE,True),(CURRENT,True)])
def test_leave_transition_is_not_a_confirmation_without_both_buttons(native,file,complete):
    img=frame(file)
    def check(reco):
        assert reco('玩法_3v3_leave_team_transition',img).hit
        assert reco('玩法_3v3_leave_team_confirm',img).hit is complete
    in_native_context(native,img,check)

@pytest.mark.parametrize('roi',[(555,245,170,60),(350,300,580,75),(470,340,340,65)])
def test_transition_needs_exact_title_body_and_question(native,roi):
    img=frame(FADE);x,y,w,h=roi;img[y:y+h,x:x+w]=0
    assert not in_native_context(native,img,lambda r:r('玩法_3v3_leave_team_transition',img).hit)


def test_current_leave_action_rechecks_full_prompt_and_original_freshness(native):
    from ninja_daily.duel_modes import GameplayFlow
    img=frame(CURRENT);calls=[]
    class Session:
        def ready(self,*args):pass
        def capture(self):return img
        def click(self,x,y):calls.append((x,y));return True
    def check(reco):
        f=GameplayFlow(Session(),reco,pause=lambda:None)
        assert f.act('3v3_leave_team_confirm',priority_guard=(lambda:f._three_v_three_safe(allow_leave=True),'safe'))
        assert len(calls)==1 and 700<=calls[0][0]<=930 and 490<=calls[0][1]<=575
    in_native_context(native,img,check)
