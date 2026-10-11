"""Actual stopped revival and ration chest are mandatory, read-only fixtures."""
import hashlib
from pathlib import Path
import pytest
from test_arena_classic_ration_recovery import FILES
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

ROOT=Path(__file__).resolve().parents[1]
REVIVE,CHEST=tuple(FILES)

def actual(name):
    path=ROOT/'.local/expanded-gameplay-20260907'/name
    assert path.exists(),'mandatory r208 actual frame missing: '+name
    if name in FILES:assert hashlib.sha256(path.read_bytes()).hexdigest()==FILES[name]
    return frame(name)

def test_actual_wait_and_ration_are_exclusive_and_old_pair_is_rejected(native):
    def check(reco):
        for name in (REVIVE,CHEST,'r195_arena_stopped_actual_0322_00.png',
                     'expanded_arena_fix9_paused.png','expanded_fix10_arena_exit_dialog.png'):
            image=actual(name)
            assert reco('玩法_arena_revive_wait',image).hit is (name==REVIVE)
            assert reco('玩法_arena_result_classic_ration1_chest',image).hit is (name==CHEST)
    in_native_context(native,actual(REVIVE),check)

def test_saved_actual_source_proof_is_readonly_and_does_not_replace_live_pixels(native,tmp_path):
    from test_arena_classic_ration_recovery import fixture
    from ninja_daily import arena_result_recovery as recovery
    s,f,r,source=fixture(tmp_path)
    raw=(ROOT/'.local/expanded-gameplay-20260907'/REVIVE).read_bytes()
    d=next(v for v in source['results'][0]['evidence'] if v.get('kind')=='diagnostic')
    (tmp_path/d['path']).write_bytes(raw);d['sha256']=hashlib.sha256(raw).hexdigest()
    f.capture();live=f.image;epoch=f.frame_epoch
    def check(reco):
        f.recognize=reco
        recovery._source(f,classic_ration=True)
        assert f.image is live and f.frame_epoch==epoch and not s.calls and not r
    in_native_context(native,actual(REVIVE),check)

@pytest.mark.parametrize('field',['green','title','button','skip'])
def test_every_original_revive_field_remains_required(native,graph,field):
    image=actual(REVIVE).copy();x,y,w,h=graph['玩法_arena_revive_'+field]['recognition']['param']['roi']
    image[y:y+h,x:x+w]=0
    in_native_context(native,image,lambda reco:assert_miss(reco,'arena_revive_wait',image))

def assert_miss(reco,name,image):assert reco('玩法_'+name,image).hit is False

def test_ration_requires_every_original_chest_field_and_exact_quantity(native,graph):
    image=actual(CHEST)
    fields=graph['玩法_arena_result_classic_chest']['recognition']['param']['all_of']
    def check(reco):
        for node in fields+['玩法_arena_result_classic_ration1_item']:
            masked=image.copy();x,y,w,h=graph[node]['recognition']['param']['roi'];masked[y:y+h,x:x+w]=0
            assert reco('玩法_arena_result_classic_ration1_chest',masked).hit is False,node
    in_native_context(native,image,check)

def test_complete_actual_ration_fake_confirmation_uses_original_freshness_and_guards(native,monkeypatch):
    import test_arena_neutral_pair_native as pair
    monkeypatch.setattr(pair,'CHEST',CHEST)
    # Only the test's authorization predicate changes; original action/guards stay.
    original=pair.GuardedVisualFlow
    def flow(*a,**kw):
        f=original(*a,**kw);act=f.act
        def ration(target,**options):
            options['authorizers']=('arena_result_classic_ration1_chest',)
            return act(target,**options)
        f.act=ration;return f
    monkeypatch.setattr(pair,'GuardedVisualFlow',flow)
    pair.test_native_complete_pair_fake_confirm_keeps_original_result_guards_and_age(native)
