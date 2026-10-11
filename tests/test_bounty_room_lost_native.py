"""Mandatory real failed prepare frame must authorize only its complete lobby."""
import hashlib,json
from pathlib import Path
import pytest
from test_gameplay_visuals import native,frame,in_native_context

ROOT=Path(__file__).resolve().parents[1]
FILE='da412e86e13542c7a909d0abb9292bbc-84b619ab7bb148f68491b6db9ec359a9.png'
SHA='2a0aa0f5de7e5f8f28fc99d1a50f948dd458e8f6082cf6e4f9bed16845790f23'

def actual():
    path=ROOT/'.local/expanded-gameplay-20260907'/FILE
    assert path.exists(),'mandatory actual dissolved-room frame missing'
    assert hashlib.sha256(path.read_bytes()).hexdigest()==SHA
    return frame(FILE)

def test_actual_failed_prepare_has_complete_lobby_and_no_room_or_prepare(native):
    image=actual()
    def check(reco):
        assert reco('玩法_bounty_lobby',image).hit
        assert not reco('玩法_pve_navigation_guard',image).hit
        for name in ('bounty_room','bounty_room_bounty_A_鬼头陀','bounty_prepare'):
            assert not reco('玩法_'+name,image).hit
    in_native_context(native,image,check)

def test_actual_lobby_requires_every_original_component(native):
    image=actual();graph={}
    for path in (ROOT/'vendor/mr3a/resource/pipeline').glob('*.json'):
        graph.update(json.loads(path.read_text('utf8')))
    def leaves(name):
        recognition=graph[name]['recognition']
        if recognition['type']=='And':
            return [leaf for child in recognition['param']['all_of'] for leaf in leaves(child)]
        return [name]
    def check(reco):
        for node in leaves('玩法_bounty_lobby'):
            masked=image.copy();x,y,w,h=graph[node]['recognition']['param']['roi']
            masked[y:y+h,x:x+w]=0
            assert not reco('玩法_bounty_lobby',masked).hit,node
    in_native_context(native,image,check)

@pytest.mark.parametrize('file',['summon_stable_live.png','expanded_arena_fix9_paused.png','expanded_fix10_arena_exit_dialog.png'])
def test_other_pages_never_authorize_bounty_lobby(native,file):
    image=frame(file)
    in_native_context(native,image,lambda reco:assert_other(reco,image))

def assert_other(reco,image):assert not reco('玩法_bounty_lobby',image).hit
