"""Current invitation over triple reward; all original fold proofs remain."""
import pytest
from copy import deepcopy
from ninja_daily.policy import FIXED
from test_narrow_result_visuals import graph,native,base_native
from test_gameplay_visuals import frame,in_native_context
from ninja_daily.duel_modes import GameplayFlow

def test_menu_clones_preserve_exact_original_except_ocr_model(graph):
    for i,part in enumerate(('标题','来自好友','白色收起标签','黑色上箭头')):
        expected=deepcopy(FIXED['悬赏邀请'+part]['recognition'])
        assert graph['玩法_arena_invite_part_'+str(i)]['recognition']==expected
    assert graph['玩法_arena_invite_collapse']['recognition']['param']==dict(
        all_of=['玩法_arena_invite_part_'+str(i) for i in range(4)],box_index=2)

@pytest.mark.parametrize('masked',[None,0,1,2,3])
def test_actual_current_invitation_requires_four_proofs(native,graph,masked):
    image=frame('sep26_r82c_last.png').copy()
    if masked is not None:
        x,y,w,h=graph['玩法_arena_invite_part_'+str(masked)]['recognition']['param']['roi']
        image[y:y+h,x:x+w]=100
    def check(reco):
        assert reco('玩法_arena_invite_collapse',image).hit is (masked is None)
    in_native_context(native,image,check)

def test_actual_current_invitation_folds_then_returns_fresh_reward(native):
    invite=frame('sep26_r82c_last.png');reward=frame('sep26_r80d_last-3.png')
    def check(reco):
        class Session:
            def __init__(self):self.calls=[];self.folded=False
            def ready(self,*a):pass
            def capture(self):return reward if self.folded else invite
            def click(self,x,y):
                assert 1125<=x<1240 and 145<=y<180
                self.calls.append((x,y));self.folded=True;return True
        s=Session();f=GameplayFlow(s,reco,pause=lambda:None)
        f._arena_menu_call(lambda:f.capture())
        assert len(s.calls)==1 and not f.frame_consumed and not f.starts
        assert (f.image==reward).all()
    in_native_context(native,invite,check)
