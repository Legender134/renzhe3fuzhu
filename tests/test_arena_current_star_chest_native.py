"""Current x40 chest observation, with local-only fake input replay."""
import test_arena_classic_chest_native as original
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

def test_actual_star_chest_identity_and_all_masked_fields(native,graph,monkeypatch):
    image=frame('sep26_r74_combat_last.png')
    def check(reco):
        names=graph['玩法_arena_result_best_chest']['recognition']['param']['all_of']
        results=[(name,reco(name,image)) for name in names]
        print([(name,result.hit,result.raw_detail) for name,result in results],flush=True)
        for name,result in results:
            assert result.hit,name
            x,y,w,h=graph[name]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=0
            assert not reco('玩法_arena_result_chest',masked).hit,name
        assert reco('玩法_arena_result_chest',image).hit
    in_native_context(native,image,check)

def test_actual_star_chest_confirm_and_prior_recorded_result(native,tmp_path,monkeypatch):
    monkeypatch.setattr(original,'CURRENT','sep26_r74_combat_last.png')
    original.test_native_classic_chest_fresh_confirm_then_two_final_reads_and_lobby(native,tmp_path)
