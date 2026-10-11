"""A partially expanded arena chest is read-only and bounded."""
import pytest

from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped
from test_arena_result_flow import make


def pending(start='pending'):
    session,flow,receipts=make(start)
    session.scenes['pending']={'arena_result_chest_pending'}
    return session,flow,receipts


def test_complete_chest_keeps_priority_over_its_pending_underlay():
    session,flow,_=pending()
    session.scenes['pending'].update({'arena_result_chest','arena_result_chest_confirm'})
    flow.capture()
    assert BattleFlow(flow).priority('arena')=='arena_chest'


def test_pending_chest_can_expand_then_complete_the_existing_result_chain():
    session,flow,receipts=pending()
    pause=flow.pause
    def expand():
        pause()
        if session.scene=='pending' and session.clock>=2:session.scene='chest'
    flow.pause=expand
    assert BattleFlow(flow)._arena_results(80,battle_seen=True)==2
    assert session.clock>=2
    assert session.calls==[('chest','arena_result_chest_confirm'),
                           ('rank','arena_result_rank_confirm')]
    assert [item['label'] for item in receipts]==['reward','settlement']


def test_pending_chest_has_one_eight_second_limit_and_no_side_effects():
    session,flow,receipts=pending()
    with pytest.raises(FlowStopped,match='宝箱展开'):
        BattleFlow(flow)._arena_results(80,battle_seen=True)
    assert 8<=session.clock<8.5
    assert not session.calls and not receipts


def test_full_chest_first_seen_after_pending_limit_cannot_bypass_it():
    session,flow,receipts=pending()
    pause=flow.pause
    def too_late():
        pause()
        if session.scene=='pending' and session.clock>=8:session.scene='chest'
    flow.pause=too_late
    with pytest.raises(FlowStopped,match='宝箱展开'):
        BattleFlow(flow)._arena_results(80,battle_seen=True)
    assert not session.calls and not receipts


def test_opened_chest_does_not_limit_later_rank_animation_to_eight_seconds():
    session,flow,receipts=pending()
    session.scenes['rank_animation']={'arena_result_rank_animation'}
    click=session.click
    def animate(*args):
        result=click(*args)
        if session.scene=='rank':session.scene='rank_animation'
        return result
    session.click=animate
    pause=flow.pause
    def advance():
        pause()
        if session.scene=='pending' and session.clock>=2:session.scene='chest'
        elif session.scene=='rank_animation' and session.clock>=12:session.scene='rank'
    flow.pause=advance
    assert BattleFlow(flow)._arena_results(80,battle_seen=True)==2
    assert session.clock>=12
    assert [item['label'] for item in receipts]==['reward','settlement']
    assert [target for _,target in session.calls]==[
        'arena_result_chest_confirm','arena_result_rank_confirm']


def test_second_full_chest_observation_must_finish_before_opening_deadline():
    session,flow,receipts=pending()
    capture=session.capture
    seen=[]
    def slow_second_chest():
        if session.scene=='chest':
            seen.append(True)
            if len(seen)==2:session.clock=8.1
        return capture()
    session.capture=slow_second_chest
    pause=flow.pause
    def expand():
        pause()
        if session.scene=='pending':session.scene='chest'
    flow.pause=expand
    with pytest.raises(FlowStopped,match='宝箱展开'):
        BattleFlow(flow)._arena_results(80,battle_seen=True)
    assert not session.calls and not receipts


def test_acknowledged_chest_fade_does_not_start_another_opening_window():
    session,flow,receipts=pending()
    click=session.click
    def fade(*args):
        result=click(*args);session.scene='pending';return result
    session.click=fade
    pause=flow.pause
    def advance():
        pause()
        if session.calls:
            if session.clock>=12:session.scene='final'
        elif session.clock>=2:session.scene='chest'
    flow.pause=advance
    assert BattleFlow(flow)._arena_results(80,battle_seen=True)==1
    assert len(session.calls)==1 and session.clock>=12
    assert [item['label'] for item in receipts]==['reward','settlement']


@pytest.mark.parametrize('danger',[
    'pause_dialog','unknown_dialog','friend_overlay','death','revive',
    'card_shop','relay_selector',
])
def test_pending_chest_never_waives_a_result_danger(danger):
    session,flow,receipts=pending()
    session.scenes['pending'].add(danger)
    with pytest.raises(FlowStopped):
        BattleFlow(flow)._arena_results(80,battle_seen=True)
    assert not session.calls and not receipts


def test_cancel_during_pending_chest_stops_without_input_or_receipt():
    session,flow,receipts=pending()
    pause=flow.pause
    def cancel():
        pause()
        if session.clock>=1.2:session.cancel=True
    flow.pause=cancel
    with pytest.raises(RuntimeError,match='cancelled'):
        BattleFlow(flow)._arena_results(80,battle_seen=True)
    assert not session.calls and not receipts


@pytest.mark.parametrize('prior',['rank_animation','rank'])
def test_rank_stage_cannot_regress_to_pending_chest(prior):
    session,flow,receipts=pending(prior)
    if prior=='rank_animation':
        session.scenes[prior]={'arena_result_rank_animation'}
        def regress():session.clock+=.4;session.scene='pending'
        flow.pause=regress
        expected_calls=[]
    else:
        click=session.click
        def regress(*args):
            value=click(*args);session.scene='pending';return value
        session.click=regress
        expected_calls=[('rank','arena_result_rank_confirm')]
    with pytest.raises(FlowStopped,match='退回'):
        BattleFlow(flow)._arena_results(80,battle_seen=True)
    assert session.calls==expected_calls and not receipts


def test_pending_after_chest_ack_does_not_repeat_click_or_reward_receipt():
    session,flow,receipts=pending('chest')
    click=session.click
    def fade(*args):
        value=click(*args);session.scene='pending';return value
    session.click=fade
    pause=flow.pause
    def finish_fade():
        pause()
        if session.scene=='pending' and session.clock>=2:session.scene='final'
    flow.pause=finish_fade
    assert BattleFlow(flow)._arena_results(80,battle_seen=True)==1
    assert session.calls==[('chest','arena_result_chest_confirm')]
    assert [item['label'] for item in receipts]==['reward','settlement']


def test_run_and_readonly_fallback_route_pending_into_the_result_state_machine():
    for readonly in (False,True):
        session,flow,receipts=pending()
        pause=flow.pause
        def expand():
            pause()
            if session.scene=='pending' and session.clock>=4:session.scene='final'
        flow.pause=expand
        battle=BattleFlow(flow)
        if readonly:
            battle._readonly_settlement('arena',80,lambda:battle.priority('arena'),
                {'jump':1},3,RuntimeError('stale'),battle_seen=True)
        else:
            # The ordinary runner has already seen this run's HUD when the
            # postbattle classification is reached.
            session.scene='combat';click=session.click
            def enter_results(*args):
                value=click(*args);session.scene='pending';return value
            session.click=enter_results
            battle.run('arena',seconds=80)
        assert [item['label'] for item in receipts]==['settlement']
