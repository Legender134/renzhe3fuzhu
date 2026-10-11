"""Mandatory actual empty SS+ identity; empty pages never authorize a card join."""
from pathlib import Path
from hashlib import sha256
import cv2,numpy as np
import pytest
from test_weekly_summon_current_native import current_native
from test_weekly_summon_current import graph
from test_gameplay_visuals import native,in_native_context

ROOT=Path(__file__).resolve().parents[1]
FILES={
 'summon_ssplus_empty_r181.png':'227bb471ed566951b4f90af2802e097d5e86e656d67f4b0d303ac79e29dcfeae',
 'summon_stable_live.png':'2e68def777d4f26e2a0d45f142e60ee472837065d7c4864698d94438dc2865fc',
 'summon_s_filter_live.png':'b8a99f3bf205dfb5506346a431a9a2fb1612832f6a8dad7de0183eb95deb90ec',
 'bounty_parent_current.png':'2dbc3af89f24e7a1237c40841ce328caf51edfe4a45cad9c6f32e5097bfe184e',
 'summon_negative_arena_r197.png':'ed78992dcbde79100f6fc31b8b4f932ffb28e072b7e81468c38fb6f17fc0619f'}

def picture(name):
    p=ROOT/'.local/expanded-gameplay-20260907'/name
    assert p.is_file(),name
    raw=p.read_bytes();assert sha256(raw).hexdigest()==FILES[name]
    return cv2.resize(cv2.imdecode(np.frombuffer(raw,np.uint8),1),(1280,720),interpolation=cv2.INTER_AREA)

@pytest.mark.parametrize('name',list(FILES)[:3])
def test_native_complete_empty_identity_keeps_filters_counters_and_no_card(current_native,name):
    image=picture(name)
    def check(reco):
        for node in ('summon_title','summon_owned','summon_lobby','summon_empty','summon_unlocked'):
            assert reco('玩法_'+node,image).hit,(name,node)
        s_on=name=='summon_stable_live.png'
        for node,expected in [('filter_S_on',s_on),('filter_S_off',not s_on),
                ('filter_SS+_on',True),('filter_SS+_off',False)]:
            assert reco('玩法_'+node,image).hit is expected,(name,node)
        for node in ('summon_S_count','summon_SS+_count'):
            assert reco('玩法_'+node,image).hit,(name,node)
        for grade in ('S','SS+'):
            assert not reco('玩法_summon_row_summon_'+grade,image).hit
    in_native_context(current_native,image,check)

@pytest.mark.parametrize('leaf',['summon_title','summon_owned'])
def test_native_each_identity_field_is_required_on_actual_ssplus_empty(current_native,graph,leaf):
    image=picture('summon_ssplus_empty_r181.png')
    x,y,w,h=graph['玩法_'+leaf]['recognition']['param']['roi'];image[y:y+h,x:x+w]=0
    def check(reco):
        assert not reco('玩法_'+leaf,image).hit
        for node in ('summon_lobby','summon_empty','summon_unlocked','filter_S_off','filter_SS+_on',
                'summon_row_summon_S','summon_row_summon_SS+'):
            assert not reco('玩法_'+node,image).hit,node
    in_native_context(current_native,image,check)

@pytest.mark.parametrize('name',list(FILES)[3:])
def test_native_wrong_actual_pages_never_authorize_summon(current_native,name):
    image=picture(name)
    def check(reco):
        for node in ('summon_lobby','summon_empty','filter_S_on','filter_S_off','filter_SS+_on',
                'filter_SS+_off','summon_row_summon_S','summon_row_summon_SS+'):
            assert not reco('玩法_'+node,image).hit,(name,node)
    in_native_context(current_native,image,check)
