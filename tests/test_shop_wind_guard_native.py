"""The shop keeps every stop leaf while using the existing fast relay OCR."""
import time,json
from pathlib import Path
import pytest
from test_shop_wind_native import native,base_native,actual
from test_gameplay_visuals import in_native_context,frame

def test_exact_guard_preserves_verified_dialog_union_friend_and_full_relay_identity():
    root=Path(__file__).resolve().parents[1]
    graph={}
    for file in (root/'vendor/mr3a/resource/pipeline').glob('*.json'):
        graph.update(json.loads(file.read_text('utf8')))
    new=graph['玩法_shop_wind_navigation_guard']['recognition']['param']['any_of']
    assert new==['玩法_pve_navigation_friend_overlay','玩法_shop_wind_navigation_dialog_guard','玩法_narrow_fast_relay_selector']
    union=graph['玩法_arena_rank_dialog_guard']['recognition']
    assert graph['玩法_shop_wind_navigation_dialog_guard']['recognition']==union
    purchase=graph['玩法_shop_wind_purchase_dialog_guard']['recognition']
    assert purchase=={'type':union['type'],'param':{**union['param'],
        'expected':[union['param']['expected'][0].replace('|购买|确认购买','')]}}
    for name in ('pause_dialog','unknown_dialog','pve_revive'):
        source=graph['玩法_pve_navigation_'+name]['recognition']['param']['roi']
        x,y,w,h=source;ux,uy,uw,uh=union['param']['roi']
        assert ux<=x and uy<=y and x+w<=ux+uw and y+h<=uy+uh
    for name in ('relay_title','relay_remaining'):
        original=graph['玩法_'+name]['recognition']
        fast=graph['玩法_narrow_fast_'+name]['recognition']
        assert fast=={'type':original['type'],'param':{**original['param'],'model':'pve_navigation'}}

def test_actual_home_guards_and_target_fit_one_frame_without_a_real_gesture(native):
    image=actual('oct04_shanhai_home.png')
    def check(r):
        for _ in range(3):
            start=time.monotonic()
            assert not r('玩法_shop_wind_navigation_guard',image).hit
            assert r('玩法_shop_enter',image).hit
            elapsed=time.monotonic()-start
            print('guard+target seconds',elapsed,flush=True)
            assert elapsed<1.7
    in_native_context(native,image,check)

@pytest.mark.parametrize('filename',['expanded_arena_fix9_paused.png','oct02_expired_stable.png','oct02_r107_invite_diagnostic.png'])
def test_actual_overlays_cannot_authorize_home_entry(native,filename):
    image=frame(filename)
    def check(r):
        blocked=r('玩法_shop_wind_navigation_guard',image).hit
        target=r('玩法_shop_enter',image).hit
        assert blocked or not target
        if filename!='oct02_r107_invite_diagnostic.png':assert blocked
    in_native_context(native,image,check)

def test_actual_typed_purchase_button_is_not_an_external_modal(native):
    image=actual('oct04_wind_dialog.png')
    def check(r):
        assert r('玩法_shop_wind_navigation_guard',image).hit
        assert not r('玩法_shop_wind_purchase_guard',image).hit
        assert r('玩法_shop_wind_purchase',image).hit
    in_native_context(native,image,check)
