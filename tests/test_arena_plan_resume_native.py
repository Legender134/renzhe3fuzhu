"""Actual stopped default-plan prompt with a fake, guarded cancel only."""
import pytest,time
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context
from ninja_daily.duel_modes import GameplayFlow
from ninja_daily.visual_flow import FlowStopped

@pytest.mark.parametrize('masked',[None,'plan_title','plan_question','plan_cancel_text'])
def test_current_plan_cancel_requires_full_prompt_on_fresh_frame(native,graph,masked):
    image=frame('sep26_r71_progress1.png')
    if masked:
        x,y,w,h=graph['玩法_'+masked]['recognition']['param']['roi'];image[y:y+h,x:x+w]=0
    def run(reco):
        class Session:
            deadline=time.monotonic()+10
            def __init__(self):self.calls=[]
            def ready(self,*args):
                if time.monotonic()>=self.deadline:raise RuntimeError('deadline')
            def capture(self):return image
            def click(self,x,y):
                assert 385<=x<485 and 440<=y<492
                self.calls.append((x,y));return True
        s=Session();f=GameplayFlow(s,reco,pause=lambda:None)
        # Warm the model as preceding menu navigation does.
        reco('玩法_plan_dialog',image)
        if masked:
            with pytest.raises((FlowStopped,RuntimeError)):f._arena_menu_call(lambda:f._arena_action('plan_cancel'))
            assert not s.calls
        else:
            assert f._arena_menu_call(lambda:f._arena_action('plan_cancel'))
            assert len(s.calls)==1 and not f.starts
    in_native_context(native,image,run)
