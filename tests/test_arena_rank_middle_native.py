"""Mandatory Oct8 original frames and missing-field negatives, never owned rewards."""
import hashlib
from pathlib import Path
import cv2,numpy as np
import pytest
from test_arena_rank_native import native,base_native,graph
from test_gameplay_visuals import in_native_context

ROOT=Path(__file__).resolve().parents[1]
FILES={
 'e855768326b648628646db4845155d74-36b270b9db504c03948f91f3498fe215.png':'b32f277194d52591d5b0d8fc5a593ca1a01f2609d8877ddc177720ec2e1eee8c',
 'r190_arena_watch_0052_00.png':'3c29242e570a3fe178b042a95420365585bb1a6b6fc00011ec58010d838ce3ed'}

def actual(name):
    path=ROOT/'.local/expanded-gameplay-20260907'/name
    assert path.is_file(),path
    raw=path.read_bytes();assert hashlib.sha256(raw).hexdigest()==FILES[name]
    image=cv2.imdecode(np.frombuffer(raw,np.uint8),1);assert image is not None
    return cv2.resize(image,(1280,720),interpolation=cv2.INTER_AREA)

@pytest.mark.parametrize('name',FILES)
def test_middle_actual_claimable_is_unique(native,name):
    im=actual(name)
    def check(r):
        assert r('玩法_arena_rank_claimable_middle',im).hit
        assert not r('玩法_arena_rank_claimable',im).hit
        assert not r('玩法_arena_rank_claimable_scrolled',im).hit
        assert not r('玩法_arena_rank_cooldown_middle',im).hit
    in_native_context(native,im,check)

@pytest.mark.parametrize('name',FILES)
@pytest.mark.parametrize('field',['label_middle','claim_text_middle','arena_quiz','arena_shop','challenge_title'])
def test_middle_actual_each_required_leaf_masked_rejects(native,graph,name,field):
    im=actual(name);x,y,w,h=graph['玩法_arena_rank_'+field]['recognition']['param']['roi']
    im[y:y+h,x:x+w]=0
    def check(r):assert not r('玩法_arena_rank_claimable_middle',im).hit
    in_native_context(native,im,check)

@pytest.mark.parametrize('name',FILES)
def test_middle_actual_two_read_inspection_has_no_inputs(native,name,tmp_path):
    from ninja_daily.arena_rank import inspect
    from ninja_daily.journal import Journal
    from ninja_daily.visual_flow import GuardedVisualFlow
    im=actual(name)
    class Session:
        def ready(self,*args):pass
        def capture(self):return im.copy()
        def click(self,*args):raise AssertionError('read only')
    j=Journal(tmp_path);j.start_run({'tasks':['arena']})
    def check(r):
        f=GuardedVisualFlow(Session(),r,journal=j,pause=lambda:None)
        result=inspect(f)
        assert result['state']=='claimable' and len(result['diagnostics'])==2
        assert f.cache['_arena_rank_row_suffix']=='_middle'
        assert not j.data['receipts']
    in_native_context(native,im,check)

@pytest.mark.parametrize('name,sha',[
 ('goal_arena_rank_sample_lobby.png','6486c00d261f12efd37f50faef2b2f199911448f49e2a0c85220ffe8ef2d1a46'),
 ('sep26_r50_last-3.png','66caed3dc7735e386823974ee91c3ed723088fbed17cb2a0638c6203ffae6db2')])
def test_middle_old_layouts_are_not_merged(native,name,sha):
    path=ROOT/'.local/expanded-gameplay-20260907'/name
    assert path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==sha
    im=cv2.resize(cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),1),(1280,720),interpolation=cv2.INTER_AREA)
    def check(r):assert not r('玩法_arena_rank_claimable_middle',im).hit
    in_native_context(native,im,check)

@pytest.mark.parametrize('missing',[None,'label_middle','cooldown_amount_middle','cooldown_timer_middle'])
def test_middle_synthetic_translated_cooldown_requires_all_fields(native,graph,missing):
    # Translate one exact old row by the observed 73 pixels. This checks the
    # unseen cooldown layout contract and is explicitly not an actual receipt.
    path=ROOT/'.local/expanded-gameplay-20260907/goal_arena_rank_sample_after.png'
    assert path.is_file()
    im=cv2.resize(cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),1),(1280,720),interpolation=cv2.INTER_AREA)
    row=im[418:468,140:878].copy();im[418:468,140:878]=0;im[491:541,140:878]=row
    if missing:
        x,y,w,h=graph['玩法_arena_rank_'+missing]['recognition']['param']['roi'];im[y:y+h,x:x+w]=0
    def check(r):
        assert r('玩法_arena_rank_cooldown_middle',im).hit is (missing is None)
        assert not r('玩法_arena_rank_claimable_middle',im).hit
    in_native_context(native,im,check)
