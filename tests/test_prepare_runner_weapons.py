"""Ready attacks for the observed bat/watermelon objectives, one fresh frame each."""
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped
from test_pve_modes import family


def setup():
    s,f,p,j=family();s.scene='run0'
    s.scenes['run0'].update(('weapon_left','weapon_right'))
    for target in ('weapon_left','weapon_right'):
        s.transitions[('run0',target)]='run0'
    return s,f,j


@pytest.mark.parametrize('level',['消灭蝙蝠','切西瓜'])
def test_two_ready_attacks_then_movement_with_saved_actual_result(level):
    s,f,j=setup();BattleFlow(f).run('weekly_prepare',seconds=20,map_name=level)
    assert [n for _,n in s.calls]==['weapon_left','weapon_right','jump']
    assert len(j.receipts)==1 and j.receipts[0]['label']=='settlement'


@pytest.mark.parametrize('level',['逃离森林',None,'unknown'])
def test_other_objectives_keep_existing_movement(level):
    s,f,j=setup();BattleFlow(f).run('weekly_prepare',seconds=20,map_name=level)
    assert s.calls==[('run0','jump')]


@pytest.mark.parametrize('hazard',['pause_dialog','unknown_dialog','friend_overlay','pve_revive'])
def test_ready_weapon_cannot_override_danger(hazard):
    s,f,j=setup();s.scenes['run0'].add(hazard)
    with pytest.raises(FlowStopped):BattleFlow(f).run('weekly_prepare',seconds=20,map_name='消灭蝙蝠')
    assert not s.calls and not j.receipts


def test_unready_attack_falls_back_to_movement():
    s,f,j=setup();s.scenes['run0'].difference_update(('weapon_left','weapon_right'))
    BattleFlow(f).run('weekly_prepare',seconds=20,map_name='消灭蝙蝠')
    assert s.calls==[('run0','jump')]


def test_successful_attack_consumes_frame_and_cannot_starve_movement():
    s,f,j=setup();s.scenes['run0'].discard('slide')
    s.transitions[('run0','jump')]='run0'
    capture=s.capture;frames=[]
    def current():frames.append(s.clock);return capture()
    s.capture=current
    with pytest.raises(FlowStopped):BattleFlow(f).run('weekly_prepare',seconds=8,map_name='消灭蝙蝠')
    targets=[n for _,n in s.calls]
    assert targets[:3]==['weapon_left','weapon_right','jump'] and 'jump' in targets[3:]
    assert len(frames)>=len(s.calls)
    for n in ('weapon_left','weapon_right'):
        assert targets.count(n)<=3
    assert not j.receipts
