"""Actual 44/8500/425 aggregate, native read-only replay."""
import json
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped
from test_arena_daily_native import native,base_native,graph
from test_arena_daily_triple_reward import ITEMS,FIELDS
from test_gameplay_visuals import frame,in_native_context

@pytest.mark.parametrize('masked',[None,'arena_shop','reward_title','confirm']+
                         ['reward_'+i+'_'+p for i in FIELDS for p in ('name','quantity')])
def test_actual_triple_requires_each_field(native,graph,masked):
    image=frame('sep26_r80d_last-3.png').copy()
    if masked:
        x,y,w,h=graph['玩法_arena_daily_'+masked]['recognition']['param']['roi']
        image[y:y+h,x:x+w]=0
    def check(reco):
        class Session:
            def ready(self,*a):pass
            def capture(self):return image
        f=GuardedVisualFlow(Session(),reco,now=lambda:0.);f.capture()
        if masked:
            with pytest.raises((FlowStopped,RuntimeError)):arena_daily._reward(f)
        else:
            for ident in FIELDS:
                for part in ('name','quantity'):
                    name='玩法_arena_daily_reward_'+ident+'_'+part;r=reco(name,image)
                    print(name,r.hit,json.dumps(r.raw_detail,ensure_ascii=False),flush=True)
            assert arena_daily._reward(f)==ITEMS
    in_native_context(native,image,check)
