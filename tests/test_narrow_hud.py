"""Narrow-only controls never add a branch to another mode's HUD."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped
from test_narrow_result_flow import make

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from gameplay_graphs import gameplay_graphs
SOURCE=ROOT/'.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46'
SCOPED=('hud','boss_hud','jump','drop','slide','flip','weapon_left','weapon_right','ultimate')


def narrow():
    s,f,receipts=make();s.scenes['combat']={'narrow_hud','narrow_jump'};original=f.recognize;seen=[]
    def recognize(name,image):
        seen.append(name)
        if image=='combat' and name in ('玩法_narrow_jump','玩法_narrow_jump_ready'):return SimpleNamespace(hit=True,box=[20,600,20,20])
        return original(name,image)
    f.recognize=recognize
    return s,f,receipts,seen,recognize


def test_narrow_current_hud_can_ack_one_control_and_complete_only_its_result_chain():
    s,f,receipts,seen,recognize=narrow();BattleFlow(f).run('narrow',seconds=60)
    assert s.calls[0]==('combat','jump') and len(receipts)==1
    assert '玩法_narrow_hud' in seen and '玩法_narrow_jump_ready' in seen
    assert f.recognize is recognize and f.cache==f.details=={} and f.frame_consumed


def test_narrow_scope_proves_complete_hud_before_a_ready_only_target():
    s,f,receipts,seen,recognize=narrow();BattleFlow(f).run('narrow',seconds=60)
    ready='玩法_narrow_jump_ready'
    assert ready in seen and seen.index('玩法_narrow_hud')<seen.index(ready)
    assert '玩法_narrow_jump' not in seen


def test_narrow_ready_lookup_without_a_live_unconsumed_frame_is_rejected():
    s,f,receipts,seen,recognize=narrow();battle=BattleFlow(f)
    battle._run=lambda *a:f.recognize('玩法_jump',f.image)
    with pytest.raises(FlowStopped):battle.run('narrow')
    assert not s.calls and not receipts and f.recognize is recognize


def test_narrow_complete_hud_cannot_survive_the_next_capture():
    s,f,receipts,seen,recognize=narrow();click=s.click
    def changed(*a):
        value=click(*a);s.scene='combat';s.scenes['combat']=set();return value
    s.click=changed
    with pytest.raises(FlowStopped):BattleFlow(f).run('narrow',seconds=20)
    assert len(s.calls)==1 and not receipts


@pytest.mark.parametrize('problem',['missing','cancel','uncertain'])
def test_narrow_scope_restores_recognizer_and_invalidates_frame_after_failure(problem):
    s,f,receipts,seen,recognize=narrow()
    if problem=='missing':s.scenes['combat']=set()
    elif problem=='cancel':s.cancel=True
    else:s.click=lambda *a:False
    with pytest.raises((FlowStopped,RuntimeError)):BattleFlow(f).run('narrow',seconds=20)
    assert f.recognize is recognize and f.cache==f.details=={} and f.frame_consumed
    assert not receipts


@pytest.mark.parametrize('task',['arena','3v3','weekly_prepare','bounty'])
def test_other_modes_never_accept_the_narrow_only_hud(task):
    s,f,receipts,seen,recognize=narrow()
    with pytest.raises(FlowStopped):BattleFlow(f).run(task,seconds=20)
    assert not s.calls and not receipts and f.recognize is recognize
    assert not any(name=='玩法_narrow_'+x for name in seen for x in SCOPED)


@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop','relay_selector'])
def test_narrow_hud_with_a_danger_cannot_acknowledge_control(danger):
    s,f,receipts,seen,recognize=narrow();s.scenes['combat'].add(danger)
    with pytest.raises(FlowStopped):BattleFlow(f).run('narrow',seconds=20)
    assert not s.calls and not receipts and f.recognize is recognize


def test_narrow_graph_is_a_separate_closed_composite_and_original_hud_is_unchanged():
    graph=gameplay_graphs(SOURCE)['扩展玩法']
    assert graph['玩法_hud']['recognition']['param']['any_of']==[
        '玩法_runner_hud','玩法_family_runner_hud','玩法_arena_runner_hud','玩法_boss_hud']
    assert graph['玩法_narrow_runner_hud']['recognition']['param']['all_of']==[
        '玩法_narrow_scoreboard','玩法_narrow_movement_icon','玩法_jump_white']
    assert graph['玩法_narrow_movement_icon']['recognition']['param']['any_of']==[
        '玩法_flip_icon','玩法_slide_icon']
    assert '玩法_flip_icon' in graph['玩法_narrow_boss_hud']['recognition']['param']['all_of']
    assert graph['玩法_narrow_left_score']['recognition']['param']['any_of']==[
        '玩法_narrow_left_score_full','玩法_narrow_left_score_crop']
    assert graph['玩法_narrow_scoreboard']['recognition']['param']['all_of']==[
        '玩法_narrow_left_identity','玩法_narrow_right_identity','玩法_narrow_left_score','玩法_narrow_right_score']
    assert graph['玩法_narrow_right_score']['recognition']==dict(type='OCR',param=dict(
        roi=[1090,25,115,40],expected=[r'^\d{1,9}$'],threshold=.8,only_rec=True,model='pve_navigation'))
    for name in SCOPED:
        node=graph['玩法_narrow_'+name]
        assert node['action']=={'type':'DoNothing'} and node['next']==node['on_error']==[]
        assert node['recognition']['type'] in ('And','Or')


def test_recorded_enemy_first_notice_is_exact_and_progress_does_not_exceed_100():
    import re
    graph=gameplay_graphs(SOURCE)['扩展玩法']
    reason=graph['玩法_narrow_defeat_team']['recognition']['param']
    assert reason['roi']==[510,380,260,65] and reason['threshold']==.8
    pattern=reason['expected'][0]
    for text in ('我方全员阵亡…','敌方率先通关…'):
        assert re.fullmatch(pattern,text)
    for text in ('我方率先通关…','敌方全员阵亡…','敌方率先通关奖励','失败'):
        assert not re.fullmatch(pattern,text)
    percent=graph['玩法_narrow_progress_red']['recognition']['param']['expected'][0]
    assert re.fullmatch(percent,'100.0%') and re.fullmatch(percent,'3.39%')
    assert not re.fullmatch(percent,'100.1%')
