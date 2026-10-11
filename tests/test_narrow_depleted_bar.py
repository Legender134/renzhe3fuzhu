"""Depleted health shape cannot relax another mode or an action's full HUD."""
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pytest
from ninja_daily.narrow_health_bar import depleted_right_bar
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped
from test_flow_diagnostics import callback_resource
from test_narrow_hud import narrow,gameplay_graphs,SOURCE


def shape(first=10):
    image=np.zeros((720,1280,3),np.uint8)
    image[first:54,1266:1276]=[53,53,159]
    return image


@pytest.mark.parametrize('first',[6,10,12,30,52])
def test_complete_empty_prefix_contiguous_suffix_at_fixed_bottom(first):
    assert depleted_right_bar(shape(first))


@pytest.mark.parametrize('problem',['full','empty','one_row','split','hole','width','foreign_prefix','two_alias_rows'])
def test_partial_or_foreign_geometry_is_rejected(problem):
    image=shape()
    if problem=='full':image=shape(5)
    elif problem=='empty':image[:]=0
    elif problem=='one_row':image=shape(53)
    elif problem=='split':image[30:35,1266:1276]=0
    elif problem=='hole':image[53,1270]=255
    elif problem=='width':image[10:54,1275]=0
    elif problem=='foreign_prefix':image[6,1270]=255
    else:image[8:10,1266:1276]=[37,37,110]
    assert not depleted_right_bar(image)


def test_single_complete_antialias_transition_is_allowed():
    image=shape();image[9,1266:1276]=[37,37,110]
    assert depleted_right_bar(image)
    image[9,1270]=[37,37,40]
    assert not depleted_right_bar(image)


@pytest.mark.parametrize('image',[None,np.zeros((1,1,3),np.uint8),np.zeros((720,1280,3),float)])
def test_invalid_image_is_error_not_negative(image):
    with pytest.raises(ValueError):depleted_right_bar(image)


def test_fixed_callback_checks_session_and_rejects_external_parameters(callback_resource):
    from ninja_daily.callbacks import register_callbacks
    callbacks={};session=SimpleNamespace(failure='',checks=0)
    session.ready=lambda:setattr(session,'checks',session.checks+1)
    callback_resource.register_custom_recognition=lambda name,value: callbacks.setdefault(name,value) is value
    register_callbacks(callback_resource,session,Path('/fixed'))
    callback=callbacks['NarrowDepletedRightBar']
    result=callback.analyze(None,SimpleNamespace(image=shape(),custom_recognition_param='{}'))
    assert result.box==(1266,5,10,49) and session.checks==2
    for params in ('null','[]','{"roi":[0,0,1,1]}'):
        assert callback.analyze(None,SimpleNamespace(image=shape(),custom_recognition_param=params)) is None
        assert session.failure


def test_original_right_bar_and_global_hud_are_preserved():
    graph=gameplay_graphs(SOURCE)['扩展玩法']
    old=graph['玩法_narrow_right_bar']['recognition']
    assert old['type']=='ColorMatch' and old['param']['count']==450
    assert old['param']['roi']==[1265,4,12,52]
    assert graph['玩法_narrow_right_identity']['recognition']['param']['any_of']==[
        '玩法_narrow_right_bar','玩法_narrow_right_depleted']
    parts=graph['玩法_narrow_boss_effect_wait']['recognition']['param']['all_of']
    assert parts==['玩法_'+n for n in ('narrow_scoreboard','narrow_boss_health','narrow_boss_level','boss_timer','blood_red_candidate')]


@pytest.mark.parametrize('task',['arena','3v3','weekly_prepare','bounty'])
def test_surface_is_not_a_transient_in_another_mode(task):
    s,f,_,_,_=narrow();s.scenes['combat']={'narrow_boss_effect_wait'}
    f.capture();assert BattleFlow(f).priority(task)=='unknown'


@pytest.mark.parametrize('danger,expected',[('pause_dialog','blocked'),('unknown_dialog','blocked'),
    ('friend_overlay','blocked'),('death','death'),('revive','blocked'),('card_shop','shop'),('relay_selector','relay')])
def test_surface_cannot_hide_a_hazard(danger,expected):
    s,f,_,_,_=narrow();s.scenes['combat']={'narrow_boss_effect_wait',danger}
    f.capture();assert BattleFlow(f).priority('narrow')==expected
    assert not s.calls


def test_complete_controls_win_over_readonly_surface():
    s,f,_,_,_=narrow();s.scenes['combat'].add('narrow_boss_effect_wait')
    f.capture();assert BattleFlow(f).priority('narrow')=='combat'


def test_known_surface_expires_under_original_transient_bound_without_a_gesture():
    s,f,receipts,_,_=narrow();s.scenes['combat']={'narrow_boss_effect_wait'}
    with pytest.raises(FlowStopped):BattleFlow(f).run('narrow',seconds=60)
    assert 45<=s.clock<46 and not s.calls and not receipts
