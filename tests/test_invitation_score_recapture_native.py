"""Mandatory actual score frames: partial titles permit reads, never clicks."""
import hashlib
from pathlib import Path
from types import SimpleNamespace
import cv2,numpy as np
import pytest
from test_gameplay_visuals import native,in_native_context
from ninja_daily.combat import BattleFlow
from ninja_daily.duel_modes import GameplayFlow
from ninja_daily.invite_settings import InvitationUI
from ninja_daily.visual_flow import FlowStopped

ROOT=Path(__file__).resolve().parents[1]
FILES={
 'b8e7c9d403cd44a9a3517866c9a4a0d7-be85b2a125904bc195cbaf39305d96ca.png':'b7d5c83a1f69da99e33e8a39456e7fdfc5a4a1203e5eff0b35062f9b0a738d87',
 'arena-22677f70a56d411a9a803a74cb4ec19f.png':'c30597a266a974ff1f258f6a28bbfcac689f48cd7a2f94aed107b2c662da5c56',
 '72a2f427cbda4158b527017678d23746-3751e595531a49a6a41587ea738467d4.png':'178867d27a28eb57bdea9023958222b30e7097c775701afe33264ed96ed8e697'}
FIELDS=('arena_result_score_yellow','arena_result_total','arena_result_highest',
        'arena_result_distance','arena_result_coins','arena_result_score_button')

def actual(name):
    p=ROOT/'.local/expanded-gameplay-20260907'/name;assert p.is_file(),p
    raw=p.read_bytes();assert hashlib.sha256(raw).hexdigest()==FILES[name]
    return cv2.resize(cv2.imdecode(np.frombuffer(raw,np.uint8),1),(1280,720),interpolation=cv2.INTER_AREA)

def observer(r,images):
    sequence=iter(images);calls=[];clock=[0.]
    s=SimpleNamespace(ready=lambda *a:None,capture=lambda:next(sequence),
        click=lambda *a:(calls.append(a) or True),deadline=100.)
    f=GameplayFlow(s,r,pause=lambda:clock.__setitem__(0,clock[0]+.4),now=lambda:clock[0])
    f.capture();return f,calls,clock

def test_actual_partial_title_requires_new_full_score_before_one_host_confirmation(native):
    bad=actual(next(iter(FILES)));good=actual('arena-22677f70a56d411a9a803a74cb4ec19f.png')
    p=ROOT/'.local/expanded-gameplay-20260907/goal_arena_rank_sample_lobby.png';assert p.is_file()
    lobby=cv2.resize(cv2.imdecode(np.frombuffer(p.read_bytes(),np.uint8),1),(1280,720),interpolation=cv2.INTER_AREA)
    def check(r):
        assert not r('玩法_arena_result_score',bad).hit
        assert all(r('玩法_'+name,bad).hit for name in FIELDS)
        f,calls,clock=observer(r,(bad,good,good,lobby))
        assert InvitationUI(f).observe_arena_score() and not calls
        BattleFlow(f).finish_arena_result()
        assert len(calls)==1 and f.evidence[-1]['success'] and not f.starts and not f.completed
    in_native_context(native,bad,check)

@pytest.mark.parametrize('missing',FIELDS)
def test_actual_partial_title_with_any_missing_field_never_recaptures(native,missing):
    bad=actual(next(iter(FILES)));node=native.resource.get_node_data('玩法_'+missing)
    x,y,w,h=node['recognition']['param']['roi'];bad[y:y+h,x:x+w]=0
    def check(r):
        f,calls,clock=observer(r,(bad,))
        assert InvitationUI(f).observe_arena_score() is False
        assert not calls and clock==[0.] and not f.evidence and not f.starts and not f.completed
    in_native_context(native,bad,check)

def test_three_actual_partial_titles_exhaust_without_any_input(native):
    bad=actual(next(iter(FILES)))
    def check(r):
        f,calls,clock=observer(r,(bad,bad,bad))
        with pytest.raises(FlowStopped,match='完整标题'):InvitationUI(f).observe_arena_score()
        assert not calls and clock==[.8] and not f.evidence and not f.starts and not f.completed
    in_native_context(native,bad,check)

def test_r192_saved_failure_diagnostic_is_full_but_not_a_new_battle(native):
    im=actual('72a2f427cbda4158b527017678d23746-3751e595531a49a6a41587ea738467d4.png')
    def check(r):
        f,calls,clock=observer(r,(im,))
        assert InvitationUI(f).observe_arena_score()
        assert not calls and clock==[0.] and not f.evidence and not f.starts and not f.completed
    in_native_context(native,im,check)
