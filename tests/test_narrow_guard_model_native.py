"""Recorded cropped-model parity; synthesized broad revive labels are explicit."""
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context
from test_narrow_guard_model import MAPPING


@pytest.mark.parametrize('file',['goal_narrow_results_observe_02.png','goal_narrow_results_observe_03.png',
    'expanded_arena_fix9_paused.png','expanded_closed_duels_fix10_after.png',
    'expanded_fix10_arena_exit_dialog.png','expanded_arena_fix8_progress.png',
    'expanded_fix15_battle_now.png'])
def test_native_narrow_guard_models_agree_on_recorded_frames(native,file):
    image=frame(file)
    def check(reco):
        rows=[]
        for name,target in MAPPING.items():
            old=reco('玩法_'+name,image);new=reco('玩法_'+target,image)
            rows.append((name,old.hit,new.hit))
            assert old.hit==new.hit,(file,name,old.raw_detail,new.raw_detail)
        print('narrow-guard-parity',file,rows,flush=True)
    in_native_context(native,image,check)


@pytest.mark.parametrize('phrase',['最大接力次数','是否复活？','免费接力','复活道具','还有复活机会'])
def test_native_narrow_fast_revive_preserves_broad_phrase_positives(native,phrase):
    from PIL import Image,ImageDraw,ImageFont
    import numpy as np
    page=Image.new('RGB',(1280,720),(220,210,180));draw=ImageDraw.Draw(page)
    draw.text((320,350),phrase,font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',28),fill=(20,20,20))
    image=np.asarray(page)[:,:,::-1].copy()
    def check(reco):
        assert reco('玩法_revive',image).hit,phrase
        assert reco('玩法_narrow_fast_revive',image).hit,phrase
    in_native_context(native,image,check)
