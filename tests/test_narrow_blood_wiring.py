"""Fixed read-only matcher registration and narrow-only lifetime."""
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from test_flow_diagnostics import callback_resource
from test_narrow_hud import narrow, gameplay_graphs, SOURCE
from ninja_daily.combat import BattleFlow


@pytest.fixture
def registered(callback_resource, monkeypatch):
    from ninja_daily import blood_cut_in
    from ninja_daily.callbacks import register_callbacks
    calls=[]
    class Matcher:
        def __init__(self, root): calls.append(('root',root))
        def match(self, image):
            calls.append(('image',image))
            if isinstance(image,Exception): raise image
            return image
    monkeypatch.setattr(blood_cut_in,'BloodCutIn',Matcher)
    callbacks={}
    callback_resource.register_custom_recognition=lambda name,value: callbacks.setdefault(name,value) is value
    session=SimpleNamespace(failure='',checks=0,cancel=False)
    def ready():
        session.checks+=1
        if session.cancel: raise RuntimeError('cancelled')
    session.ready=ready
    register_callbacks(callback_resource,session,Path('/fixed/mr3a'))
    return callbacks['NarrowBloodCutIn'],session,calls


def test_fixed_matcher_is_lazy_readonly_and_preserves_score_box(registered):
    callback,session,calls=registered
    assert not calls
    match=SimpleNamespace(box=(10,20,30,40),score=.91)
    result=callback.analyze(None,SimpleNamespace(image=match,custom_recognition_param='{}'))
    assert result.box==match.box and result.detail=={'score':.91}
    assert calls==[('root',Path('/fixed/mr3a/resource')),('image',match)]
    assert session.checks==2 and not session.failure
    assert callback.analyze(None,SimpleNamespace(image=None,custom_recognition_param='{}')) is None
    assert sum(name=='root' for name,_ in calls)==1


@pytest.mark.parametrize('params',['null','[]','0','false','{"roi":[0,0,1,1]}','{"template":"other.png"}','bad'])
def test_fixed_matcher_rejects_all_external_parameters(registered,params):
    callback,session,calls=registered
    assert callback.analyze(None,SimpleNamespace(image=object(),custom_recognition_param=params)) is None
    assert session.failure and not calls


@pytest.mark.parametrize('error',[ValueError('decode failed'),RuntimeError(),MemoryError()])
def test_matcher_exception_stops_session_instead_of_silent_negative(registered,error):
    callback,session,calls=registered
    assert callback.analyze(None,SimpleNamespace(image=error,custom_recognition_param='{}')) is None
    assert session.failure.startswith('狭路血影识别失败：'+type(error).__name__)


def test_cancel_prevents_matcher_work(registered):
    callback,session,calls=registered;session.cancel=True
    assert callback.analyze(None,SimpleNamespace(image=None,custom_recognition_param='{}')) is None
    assert session.failure=='cancelled' and not calls


@pytest.mark.parametrize('task',['narrow','arena','3v3','weekly_prepare'])
def test_duel_scopes_route_fixed_matcher_and_always_restore(task):
    s,f,receipts,seen,original=narrow();battle=BattleFlow(f)
    def run(*args):
        f.recognize('玩法_cut_in','combat')
        raise RuntimeError('exit scope')
    battle._run=run
    with pytest.raises(RuntimeError,match='exit scope'):battle.run(task)
    assert seen==['玩法_narrow_cut_in']
    assert f.recognize is original and not f.battle_active


def test_new_cut_in_keeps_red_candidate_and_original_global_graph():
    graph=gameplay_graphs(SOURCE)['扩展玩法']
    assert graph['玩法_cut_in']['recognition']['param']['any_of']==['玩法_cut_in_weili','玩法_cut_in_blood']
    assert graph['玩法_cut_in_blood']['recognition']['param']['all_of']==['玩法_blood_red_candidate','玩法_blood_active_icon']
    assert graph['玩法_narrow_cut_in']['recognition']['param']['any_of']==['玩法_cut_in_weili','玩法_narrow_cut_in_blood']
    assert graph['玩法_narrow_cut_in_blood']['recognition']['param']['all_of']==['玩法_blood_red_candidate','玩法_narrow_blood_active']
    leaf=graph['玩法_narrow_blood_active']
    assert leaf['recognition']=={'type':'Custom','param':{'custom_recognition':'NarrowBloodCutIn','custom_recognition_param':{}}}
    for name in ('narrow_cut_in','narrow_cut_in_blood','narrow_blood_active'):
        assert graph['玩法_'+name]['action']=={'type':'DoNothing'}
        assert graph['玩法_'+name]['next']==graph['玩法_'+name]['on_error']==[]
