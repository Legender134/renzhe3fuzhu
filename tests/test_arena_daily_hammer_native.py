"""Actual single hammer reward; native OCR replay only, no device actions."""
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import GuardedVisualFlow, FlowStopped
from test_arena_daily_native import native,base_native,graph as daily_graph
from test_gameplay_visuals import frame,in_native_context

@pytest.fixture(scope='module')
def graph(daily_graph):
    from test_narrow_result_visuals import gameplay_graphs,SOURCE
    nodes=dict(daily_graph)
    gameplay=gameplay_graphs(SOURCE)['扩展玩法']
    for name,node in gameplay.items():
        if name=='玩法_arena_menu_dialog_guard' or name.startswith('玩法_arena_invite_'):
            nodes[name]=node
    return nodes

@pytest.mark.parametrize('masked',[None,'reward_single_name','reward_single_quantity','reward_source','confirm'])
@pytest.mark.parametrize('file,amount',[('sep26_r65b_last-3.png',21),('sep26_r75_last-3.png',29)])
def test_actual_hammer_requires_name_quantity_source_and_confirmation(native,graph,masked,file,amount):
    image=frame(file).copy()
    if masked:
        name='arena_shop' if masked=='reward_source' else masked
        x,y,w,h=graph['玩法_arena_daily_'+name]['recognition']['param']['roi']
        image[y:y+h,x:x+w]=0
    def run(reco):
        class Session:
            def ready(self,*args):pass
            def capture(self):return image
        # Synthetic clock isolates OCR identity; Android timing is validated on device.
        flow=GuardedVisualFlow(Session(),reco,now=lambda:0.)
        flow.capture()
        if masked:
            with pytest.raises((FlowStopped,RuntimeError)):arena_daily._reward(flow)
        else:assert arena_daily._reward(flow)==[{'name':'铁锤','quantity':amount}]
    in_native_context(native,image,run)

def test_actual_invitation_over_hammer_is_folded_before_rechecking_reward(native):
    from ninja_daily.duel_modes import GameplayFlow
    import time
    invite=frame('sep26_r66_last.png');reward=frame('sep26_r65b_last-3.png')
    def run(reco):
        class Session:
            deadline=time.monotonic()+12
            def __init__(self):self.folded=False;self.calls=[]
            def ready(self,*args):
                if time.monotonic()>=self.deadline:raise RuntimeError('deadline')
            def capture(self):return reward if self.folded else invite
            def click(self,x,y):
                assert 1125<=x<1240 and 145<=y<180
                self.calls.append((x,y));self.folded=True;return True
            def block_gestures(self,reason):raise RuntimeError(reason)
        s=Session();f=GameplayFlow(s,reco,pause=lambda:None)
        def observe():
            f.capture()
            return arena_daily._reward(f)
        assert f._arena_menu_call(observe)==[{'name':'铁锤','quantity':21}]
        assert len(s.calls)==1 and not f.starts and not f.completed
    in_native_context(native,invite,run)
