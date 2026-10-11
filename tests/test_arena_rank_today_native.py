"""Replay the actual Oct 2 rank-36, today, 1325-coin modal."""
from types import SimpleNamespace

import pytest

from test_arena_rank_native import native, base_native, graph
from test_gameplay_visuals import frame, in_native_context
from ninja_daily.arena_rank import _modal
from ninja_daily.visual_flow import GuardedVisualFlow, FlowStopped

FILE='7226916d91b843b79d9419ee3368ac21-983bfa98e6e94f61b5cfc339bae42052.png'


def test_actual_today_modal_has_exact_identity_amount_and_fresh_action(native):
    image=frame(FILE)
    def run(reco):
        calls=[]
        session=SimpleNamespace(ready=lambda *a:None,capture=lambda:image,
            click=lambda x,y:calls.append((x,y)) or True)
        f=GuardedVisualFlow(session,reco)
        f.capture()
        expected={'rank':36,'weekday':'今天','amount':1325}
        assert _modal(f,readonly=True)==expected
        def guard():
            return 'safe' if _modal(f)==expected else 'changed'
        assert f.act('arena_rank_modal_total_amount',
            authorizers=('arena_rank_modal_source','arena_rank_modal_title',
                         'arena_rank_modal_rank','arena_rank_modal_weekday',
                         'arena_rank_modal_row_amount','arena_rank_modal_total_text'),
            priority_guard=(guard,'safe'))
        assert len(calls)==1 and f.now()-f.captured_at<=1.7
        assert 683<=calls[0][0]<806 and 550<=calls[0][1]<616
    in_native_context(native,image,run)


@pytest.mark.parametrize('field',['arena_quiz','arena_shop','modal_title','modal_rank',
    'modal_weekday','modal_row_amount','modal_total_text','modal_total_amount'])
def test_actual_today_missing_field_never_authorizes(native,graph,field):
    image=frame(FILE)
    x,y,w,h=graph['玩法_arena_rank_'+field]['recognition']['param']['roi']
    image[y:y+h,x:x+w]=0
    def run(reco):
        f=GuardedVisualFlow(SimpleNamespace(ready=lambda *a:None,capture=lambda:image),reco)
        f.capture()
        with pytest.raises(FlowStopped):_modal(f)
    in_native_context(native,image,run)
