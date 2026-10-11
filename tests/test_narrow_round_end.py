"""Third-loss round summary is a single post-result step, not another receipt."""
from types import SimpleNamespace
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped,MissingPreActionProof
from test_narrow_result_flow import make
from test_narrow_hud import SOURCE
from gameplay_graphs import gameplay_graphs


def setup(after='round',sticky=False):
    s,f,receipts=make();s.scene='final';f.completed=1;receipts.append({'existing':'score'})
    s.scenes['round']={'narrow_round_end','narrow_round_next'}
    old_click=s.click;old_reco=f.recognize
    def recognize(name,image):
        if name=='玩法_narrow_round_next':
            return SimpleNamespace(hit=image=='round' and 'narrow_round_end' in s.scenes['round'],
                                   box=[550,550,120,60] if image=='round' else None)
        return old_reco(name,image)
    def click(x,y):
        if s.scene=='final':
            result=old_click(x,y);s.scene=after;return result
        s.calls.append((s.scene,'narrow_round_next'))
        if not sticky:s.scene='lobby'
        return True
    f.recognize=recognize;s.click=click
    return s,f,receipts


def test_full_third_loss_page_is_confirmed_once_without_new_score_or_receipt():
    s,f,receipts=setup();BattleFlow(f).finish_narrow_result()
    assert s.calls==[('final','narrow_dismiss'),('round','narrow_round_next')]
    assert s.scene=='lobby' and f.completed==1 and receipts==[{'existing':'score'}]


def test_old_result_direct_to_lobby_does_not_add_next_step():
    s,f,receipts=setup(after='lobby');BattleFlow(f).finish_narrow_result()
    assert s.calls==[('final','narrow_dismiss')]


def test_sticky_round_page_never_repeats_next_step():
    s,f,receipts=setup(sticky=True)
    with pytest.raises(FlowStopped):BattleFlow(f).finish_narrow_result()
    assert s.calls==[('final','narrow_dismiss'),('round','narrow_round_next')]
    assert s.clock<=16 and len(receipts)==1


@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop','relay_selector'])
def test_round_page_with_a_danger_cannot_authorize_next(danger):
    s,f,receipts=setup();s.scenes['round'].add(danger)
    with pytest.raises(FlowStopped):BattleFlow(f).finish_narrow_result()
    assert s.calls==[('final','narrow_dismiss')] and len(receipts)==1


@pytest.mark.parametrize('page',['unknown','loading'])
def test_no_round_proof_cannot_authorize_next_and_wait_is_bounded(page):
    s,f,receipts=setup(after=page)
    with pytest.raises(FlowStopped):BattleFlow(f).finish_narrow_result()
    assert s.calls==[('final','narrow_dismiss')]
    assert s.clock<=(4 if page=='unknown' else 16)


def test_round_identity_disappearing_on_action_capture_cannot_click():
    s,f,receipts=setup();capture=s.capture;round_captures=0
    def changed():
        nonlocal round_captures
        if s.scene=='round':
            round_captures+=1
            if round_captures==2:s.scenes['round']=set()
        return capture()
    s.capture=changed
    with pytest.raises(MissingPreActionProof):BattleFlow(f).finish_narrow_result()
    assert s.calls==[('final','narrow_dismiss')]


def test_uncertain_round_dispatch_is_not_retried():
    s,f,receipts=setup();click=s.click
    def uncertain(x,y):
        if s.scene=='round':s.calls.append(('round','uncertain'));return False
        return click(x,y)
    s.click=uncertain
    with pytest.raises(RuntimeError):BattleFlow(f).finish_narrow_result()
    assert s.calls==[('final','narrow_dismiss'),('round','uncertain')]


def test_local_round_deadline_still_applies_after_final_ready_check():
    s,f,receipts=setup();ready=s.ready
    def late(gesture=False):
        if gesture and s.scene=='round':s.clock=16
        ready(gesture)
    s.ready=late
    with pytest.raises((FlowStopped,RuntimeError)):BattleFlow(f).finish_narrow_result()
    assert s.calls==[('final','narrow_dismiss')] and s.deadline==100.


def test_starting_without_final_score_proof_does_not_skip_directly_to_round_next():
    s,f,receipts=setup();s.scene='round'
    with pytest.raises(MissingPreActionProof):BattleFlow(f).finish_narrow_result()
    assert not s.calls


def test_round_next_target_contains_all_exact_recorded_labels_and_counters():
    graph=gameplay_graphs(SOURCE)['扩展玩法']
    for field in ('narrow_round_wins','narrow_round_losses'):
        assert graph['玩法_'+field]['recognition']['param']['only_rec'] is True
    assert graph['玩法_narrow_round_end']['recognition']['param']['all_of']==[
        '玩法_narrow_round_title','玩法_narrow_round_wins','玩法_narrow_round_losses',
        '玩法_narrow_round_talents','玩法_narrow_round_next_text']
    assert graph['玩法_narrow_round_next']['recognition']['param']==dict(all_of=['玩法_narrow_round_end'],box_index=0)
    assert graph['玩法_narrow_round_end']['recognition']['param']['box_index']==4
    for name in ('narrow_round_end','narrow_round_next'):
        assert graph['玩法_'+name]['action']=={'type':'DoNothing'}
        assert graph['玩法_'+name]['next']==graph['玩法_'+name]['on_error']==[]
