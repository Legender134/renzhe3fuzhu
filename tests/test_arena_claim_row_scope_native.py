"""Mandatory recorded full rows; clocks/gestures are fake, never device success."""
from pathlib import Path
from types import SimpleNamespace
import hashlib
import cv2,numpy as np,pytest
from ninja_daily import arena_daily as daily
from ninja_daily.duel_modes import GameplayFlow
from ninja_daily.visual_flow import FlowStopped
from test_arena_coins4000_full_native import image as old_image,POSITIVE,native,base_native,graph
from test_gameplay_visuals import in_native_context

ROOT=Path(__file__).resolve().parents[1]
NEW={
 '92eac7ae6b0b4b6c9da0d81a44006bfc-9b9a8b00d77749648fe483c20d62468c.png':'edf8f6d9e2048f5ce7d49fe59714a704a7bce922b2701a9aaf0b38aa37f06581',
 '92eac7ae6b0b4b6c9da0d81a44006bfc-12bd36462c2640e8a883a4e899bdfb80.png':'d69839883e8b441cc6e264bd27e07bae70ffc5b6f6c2d6dee2f2c4cfbbe53d96'}


def image(name):
    if name not in NEW:return old_image(name)
    raw=(ROOT/'.local/expanded-gameplay-20260907'/name).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==NEW[name]
    im=cv2.imdecode(np.frombuffer(raw,np.uint8),1)
    assert im.shape==(720,1280,3)
    return im


def flow(reco,im):
    calls=[];gestures=[]
    journal=SimpleNamespace(current_day=lambda:'2026-10-08',record_diagnostic=lambda *a:None,
        record_receipt=lambda *a:None,data={'active_run':dict(run_id='a'*32,day='2026-10-08',state='running',request={'tasks':['arena']})})
    session=SimpleNamespace(ready=lambda *a:None,capture=lambda:im,
        click=lambda *a:gestures.append(a) or True)
    def measured(n,p):calls.append(n);return reco(n,p)
    return GameplayFlow(session,measured,journal=journal,now=lambda:0.,pause=lambda:None),calls,gestures


@pytest.mark.parametrize('name',list(NEW)+POSITIVE)
def test_actual_original_observation_then_closed_fresh_claim_has_identical_rows(native,name):
    im=image(name)
    def run(reco):
        f,calls,gestures=flow(reco,im);original=f.recognize;commits=[]
        def operation():
            f.capture();before=daily._rows(f)
            def guard():
                assert daily._rows(f)==before
                return 'safe'
            assert daily._claim_row_call(f,lambda:daily._claim_action(f,guard,lambda:commits.append(f.frame_epoch)))
            assert f.recognize is not original  # Outer menu mapping still owns its scope.
            assert all('arena_daily_'+field not in f.cache for field in daily.CLAIM_FAST_FIELDS)
        f._arena_menu_call(operation)
        assert f.recognize is original and len(commits)==len(gestures)==1
        assert sum(n.startswith('玩法_arena_daily_claim_fast_') for n in calls)>=6
        assert all('玩法_'+n in calls for n in ('arena_previous_badge','arena_trophy_title','arena_downgrade_title','arena_previous_coins_title'))
    in_native_context(native,im,run)


@pytest.mark.parametrize('leaf',['coins_title','coins_goal','coins_value','score_title','score_goal','score_value','boss_title','boss_goal','boss_value'])
def test_masked_complete_identity_cannot_authorize_claim(native,graph,leaf):
    im=image(next(iter(NEW))).copy()
    x,y,w,h=graph['玩法_arena_daily_'+leaf]['recognition']['param']['roi'];im[y:y+h,x:x+w]=0
    def run(reco):
        f,calls,gestures=flow(reco,im);original=f.recognize
        def operation():
            f.capture()
            with pytest.raises(FlowStopped):daily._claim_row_call(f,lambda:daily._rows(f))
        f._arena_menu_call(operation)
        assert f.recognize is original and not gestures
    in_native_context(native,im,run)
