"""The known rule grants only the original bounded initial wait."""
from types import SimpleNamespace
import pytest
from test_3v3_decision_wait import setup
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped


def rule_scene():
    s,f,j=setup()
    s.scenes['decision'].update({'revive','3v3_decision_no_relay_effect'})
    original=f.recognize
    values=[SimpleNamespace(text='接力禁止，BOSSf',box=[831,202,148,26])]
    def recognize(name,image):
        result=original(name,image)
        if name=='玩法_narrow_fast_revive' and image=='decision':
            result.filtered_results=values
        return result
    f.recognize=recognize
    return s,f,j,values


def test_single_known_rule_waits_then_fresh_controls_and_receipt():
    s,f,j,_=rule_scene()
    BattleFlow(f).run('3v3',seconds=100,map_name='暗之狱')
    assert s.clock>=35 and s.calls==[('run','jump')] and len(j.receipts)==1


@pytest.mark.parametrize('hazard',['pause_dialog','unknown_dialog','friend_overlay',
                                  'card_shop','relay_selector'])
def test_other_hazards_still_stop_without_input(hazard):
    s,f,j,_=rule_scene();s.scenes['decision'].add(hazard)
    with pytest.raises(FlowStopped):BattleFlow(f).run('3v3',seconds=100,map_name='暗之狱')
    assert not s.calls and not j.receipts


@pytest.mark.parametrize('problem',['missing_rule','missing_page','wrong_map','extra_hit',
                                   'outside_box','other_word','no_box','float_box','no_results'])
def test_metadata_exception_requires_unambiguous_full_current_proof(problem):
    s,f,j,values=rule_scene()
    if problem=='missing_rule':s.scenes['decision'].remove('3v3_decision_no_relay_effect')
    elif problem=='missing_page':s.scenes['decision'].remove('3v3_decision_wait')
    elif problem=='wrong_map':s.scenes['decision'].remove('map_暗之狱')
    elif problem=='extra_hit':values.append(SimpleNamespace(text='复活',box=[400,400,60,30]))
    elif problem=='outside_box':values[0].box=[500,400,148,26]
    elif problem=='other_word':values[0].text='是否复活'
    elif problem=='no_box':values[0].box=None
    elif problem=='float_box':values[0].box=[831.0,202,148,26]
    else:values.clear()
    with pytest.raises(FlowStopped):BattleFlow(f).run('3v3',seconds=100,map_name='暗之狱')
    assert not s.calls and not j.receipts


def test_rule_never_renews_original_entry_deadline():
    s,f,j,_=rule_scene();f.pause=s.pause
    with pytest.raises(FlowStopped):BattleFlow(f).run('3v3',seconds=100,map_name='暗之狱')
    assert 75<=s.clock<76 and not s.calls and not j.receipts


def test_after_battle_rule_cannot_restore_initial_wait():
    s,f,j,_=rule_scene();s.scene='run';s.transitions[('run','jump')]='decision'
    with pytest.raises(FlowStopped):BattleFlow(f).run('3v3',seconds=100,map_name='暗之狱')
    assert s.calls==[('run','jump')] and not j.receipts
