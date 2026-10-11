from types import SimpleNamespace
import pytest
from test_arena_rank_native import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context
from ninja_daily.arena_rank import _modal
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped


def test_actual_three_day_modal_has_exact_total(native):
    image=frame('sep26_r55b_last-5.png')
    def run(reco):
        f=GuardedVisualFlow(SimpleNamespace(ready=lambda *args:None,capture=lambda:image),reco)
        f.capture();observed=_modal(f,readonly=True)
        f.capture();result=_modal(f)
        assert observed==result
        assert result=={'rank':49,'weekday':'周五','amount':4380,'rows':[
            {'rank':49,'weekday':day,'amount':1460} for day in ('周五','周四','周三')]}
    in_native_context(native,image,run)


@pytest.mark.parametrize('field',['modal_rank_1','modal_weekday_2','modal_row_amount_1'])
def test_actual_missing_accumulated_field_stops(native,graph,field):
    image=frame('sep26_r55b_last-5.png')
    x,y,w,h=graph['玩法_arena_rank_'+field]['recognition']['param']['roi']
    image[y:y+h,x:x+w]=0
    def run(reco):
        f=GuardedVisualFlow(SimpleNamespace(ready=lambda *args:None,capture=lambda:image),reco)
        f.capture()
        with pytest.raises(FlowStopped):_modal(f)
    in_native_context(native,image,run)


def test_actual_accumulated_reward_keeps_multiplier_and_exact_amount(native):
    from ninja_daily.arena_rank import _reward
    image=frame('sep26_r56_last.png')
    def run(reco):
        f=GuardedVisualFlow(SimpleNamespace(ready=lambda *args:None,capture=lambda:image),reco)
        f.capture()
        assert _reward(f)=={'name':'竞技币','quantity':4380}
    in_native_context(native,image,run)
