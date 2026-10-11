"""Actual second r76 chest; complete fields and fake-input result replay."""
import test_arena_classic_chest_native as original
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

def test_chest_source_precedes_common_ocr_without_changing_button(graph):
    for mode,source in [('best','best_title'),('classic','mode')]:
        parts=graph['玩法_arena_result_'+mode+'_chest']['recognition']['param']
        expected='玩法_arena_result_chest_best_title' if mode=='best' else '玩法_arena_result_classic_chest_mode'
        assert parts['all_of'][1]==expected
        assert parts['all_of'][parts['box_index']]=='玩法_arena_result_chest_button'

def test_actual_wallet_requires_every_original_field(native,graph):
    image=frame('sep26_r76_combat_last.png')
    def check(reco):
        for name in graph['玩法_arena_result_classic_chest']['recognition']['param']['all_of']:
            assert reco(name,image).hit,name
            x,y,w,h=graph[name]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=0
            assert not reco('玩法_arena_result_chest',masked).hit,name
        assert reco('玩法_arena_result_chest',image).hit
    in_native_context(native,image,check)

def test_wallet_confirmation_keeps_fresh_proof_and_complete_result(native,tmp_path,monkeypatch):
    monkeypatch.setattr(original,'CURRENT','sep26_r76_combat_last.png')
    original.test_native_classic_chest_fresh_confirm_then_two_final_reads_and_lobby(native,tmp_path)
