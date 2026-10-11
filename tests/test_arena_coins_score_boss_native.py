"""Mandatory original panel pixels; all masks and controllers are host-only."""
import hashlib
from pathlib import Path
from types import SimpleNamespace

import cv2
import pytest

from ninja_daily import arena_daily as daily
from ninja_daily.visual_flow import FlowStopped,GuardedVisualFlow
from test_arena_daily_native import native,base_native,graph
from test_gameplay_visuals import in_native_context

FILES={
    'r187_oct07_arena_inspect_rank_1330.png':'08dcfa7f45c5d147f42278b9e3e42ed3e29e06b7dfc8b530d7a1e0e43bb98264',
    'r187_oct07_arena_inspect_stable_1332_00.png':'3ec726e9a873110e7a7137c5b7d4f3ad97a0f44a3fb5b48a362abbf46a7335f4'}


def image(name):
    path=Path(__file__).resolve().parents[1]/'.local/expanded-gameplay-20260907'/name
    assert path.is_file(),'mandatory observed Arena panel missing: '+name
    assert hashlib.sha256(path.read_bytes()).hexdigest()==FILES[name]
    pixels=cv2.imread(str(path));assert pixels is not None
    return cv2.resize(pixels,(1280,720),interpolation=cv2.INTER_AREA)


def rows(reco,pixels):
    def no_input(*args):pytest.fail('read-only panel cannot authorize input')
    session=SimpleNamespace(ready=lambda *args:None,capture=lambda:pixels,click=no_input)
    f=GuardedVisualFlow(session,reco,pause=lambda:None);f.capture()
    result=daily._rows(f)
    assert not f.evidence
    return result


@pytest.mark.parametrize('name',FILES)
def test_native_actual_coins_score_boss_complete_panel_is_read_only(native,name):
    pixels=image(name)
    def operation(reco):
        assert [(r['id'],r['current'],r['target'],r['state']) for r in rows(reco,pixels)]==[
            ('coins',75,1000,'in_progress'),('score',314378,10000000,'in_progress'),('boss',0,2,'in_progress')]
    in_native_context(native,pixels,operation)


@pytest.mark.parametrize('name',FILES)
@pytest.mark.parametrize('leaf',['page']+[ident+'_'+part for ident in ('coins','score','boss')
                                       for part in ('title','goal','value','active')])
def test_native_each_required_field_absence_rejects_observed_panel(native,graph,name,leaf):
    pixels=image(name)
    node='玩法_arena_daily_'+('arena_quiz' if leaf=='page' else leaf)
    x,y,w,h=graph[node]['recognition']['param']['roi']
    pixels[y:y+h,x:x+w]=0
    def operation(reco):
        with pytest.raises(FlowStopped):rows(reco,pixels)
    in_native_context(native,pixels,operation)
