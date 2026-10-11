"""The recorded endpoint percentage stays inside the blue progress row."""
from pathlib import Path
import cv2,numpy as np
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import in_native_context

ROOT=Path(__file__).resolve().parents[1]
def current():
    path=ROOT/'.local/expanded-gameplay-20260907/oct04_r174_3v3_progress.png'
    assert path.exists(),'mandatory current 3v3 progress frame missing'
    return cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),1)

def test_actual_progress_requires_complete_page_and_each_independent_identity(native,graph):
    image=current()
    def check(reco):
        assert not reco('玩法_3v3_progress_blue_fixed',image).hit
        assert reco('玩法_3v3_progress_blue_track',image).hit
        assert reco('玩法_3v3_result_progress',image).hit
        assert not reco('玩法_3v3_result_personal',image).hit
        assert not reco('玩法_3v3_settlement',image).hit
        for leaf in ('continue_text','continue_gold','result_title','progress_start',
                     'progress_blue_track','progress_red'):
            part='玩法_3v3_'+leaf
            leaves=graph[part]['recognition']['param'].get('any_of',[part])
            masked=image.copy()
            for name in leaves:
                x,y,w,h=graph[name]['recognition']['param']['roi']
                masked[y:y+h,x:x+w]=0
            assert not reco('玩法_3v3_result_progress',masked).hit,leaf
    in_native_context(native,image,check)

def test_current_percentage_can_move_only_inside_recorded_blue_row(native):
    image=current();glyph=image[240:300,933:1063].copy()
    def check(reco):
        for x in (450,720,1100):
            moved=image.copy();moved[240:300,933:1063]=0
            moved[240:300,x:x+130]=glyph
            assert reco('玩法_3v3_result_progress',moved).hit,x
    in_native_context(native,image,check)

def test_percentage_without_page_or_outside_blue_row_cannot_authorize(native):
    image=current();glyph=image[240:300,933:1063].copy()
    def check(reco):
        blank=np.zeros_like(image);blank[240:300,933:1063]=glyph
        assert not reco('玩法_3v3_result_progress',blank).hit
        outside=image.copy();outside[240:300,933:1063]=0
        outside[310:370,933:1063]=glyph
        assert not reco('玩法_3v3_result_progress',outside).hit
    in_native_context(native,image,check)
