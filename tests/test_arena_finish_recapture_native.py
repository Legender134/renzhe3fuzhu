"""Exact r191 flickering title, full score and missing-leaf negatives."""
import hashlib
from pathlib import Path
from types import SimpleNamespace
import cv2,numpy as np
import pytest
from test_gameplay_visuals import native,in_native_context
from ninja_daily.combat import BattleFlow
from ninja_daily.duel_modes import GameplayFlow

ROOT=Path(__file__).resolve().parents[1]
FILES={
 'b8e7c9d403cd44a9a3517866c9a4a0d7-be85b2a125904bc195cbaf39305d96ca.png':('b7d5c83a1f69da99e33e8a39456e7fdfc5a4a1203e5eff0b35062f9b0a738d87',False),
 'arena-22677f70a56d411a9a803a74cb4ec19f.png':('c30597a266a974ff1f258f6a28bbfcac689f48cd7a2f94aed107b2c662da5c56',True),
 'r191_arena_failed_actual_0125_00.png':('172fcf981c374d1fd1470c0bca529b26e4e6018d13f4e78446d1f66342f6d388',True)}

def actual(name):
    p=ROOT/'.local/expanded-gameplay-20260907'/name;assert p.is_file(),p
    raw=p.read_bytes();assert hashlib.sha256(raw).hexdigest()==FILES[name][0]
    im=cv2.imdecode(np.frombuffer(raw,np.uint8),1);assert im is not None
    return cv2.resize(im,(1280,720),interpolation=cv2.INTER_AREA)

@pytest.mark.parametrize('name',FILES)
def test_original_title_threshold_retains_actual_miss_and_hits(native,name):
    im=actual(name)
    def check(r):assert r('玩法_arena_dismiss',im).hit is FILES[name][1]
    in_native_context(native,im,check)

@pytest.mark.parametrize('field',['arena_result_best_title','arena_result_total','arena_result_highest','arena_result_distance','arena_result_coins','arena_result_score_button'])
def test_each_required_original_field_still_rejects_masked_final(native,field):
    im=actual('arena-22677f70a56d411a9a803a74cb4ec19f.png')
    node=native.resource.get_node_data('玩法_'+field)
    x,y,w,h=node['recognition']['param']['roi'];im[y:y+h,x:x+w]=0
    def check(r):assert not r('玩法_arena_dismiss',im).hit
    in_native_context(native,im,check)

def test_actual_missed_frame_then_full_score_can_acknowledge_once_host_only(native):
    bad=actual(next(iter(FILES)));good=actual('arena-22677f70a56d411a9a803a74cb4ec19f.png')
    p=ROOT/'.local/expanded-gameplay-20260907/goal_arena_rank_sample_lobby.png'
    assert p.is_file()
    lobby=cv2.resize(cv2.imdecode(np.frombuffer(p.read_bytes(),np.uint8),1),(1280,720),interpolation=cv2.INTER_AREA)
    def check(r):
        assert r('玩法_arena',lobby).hit
        sequence=iter((bad,good,lobby));calls=[];clock=[0.]
        s=SimpleNamespace(ready=lambda *a:None,capture=lambda:next(sequence),
            click=lambda *a:(calls.append(a) or True),deadline=100.)
        f=GameplayFlow(s,r,pause=lambda:clock.__setitem__(0,clock[0]+.4),now=lambda:clock[0])
        BattleFlow(f).finish_arena_result()
        assert len(calls)==1 and f.evidence[-1]['success'] and not f.starts and not f.completed
    in_native_context(native,bad,check)
