"""Same fixed card proofs, without rescanning a grade for every boss."""
from types import SimpleNamespace

import pytest

from ninja_daily.pve_modes import PveFlow, BOUNTY_BOSSES
from ninja_daily.visual_flow import FlowStopped

IDENTITIES=tuple('bounty_'+g+'_'+b for g in ('B','A') for b in BOUNTY_BOSSES)


def scanner(slot='', grade='B', boss='血影'):
    calls=[]
    prefix='bounty_slot_1_' if slot else 'bounty_'
    grades=prefix+'grade_' if slot else 'bounty_row_grade_'
    name=prefix+'bounty_'+grade+'_'+boss+'_name' if slot else 'bounty_'+grade+'_'+boss+'_name'
    proofs={'bounty_lobby',grades+grade,name,
            prefix+'team' if slot else 'bounty_row_team',
            prefix+'plus'}
    def recognize(name,image):
        assert image=='same-frame'
        name=name.removeprefix('玩法_'); calls.append(name)
        return SimpleNamespace(hit=name in proofs,box=[50,50,20,20] if name in proofs else None)
    session=SimpleNamespace(ready=lambda *a:None)
    flow=PveFlow(session,recognize); flow.image='same-frame'
    return flow,calls,proofs,grades


@pytest.mark.parametrize('slot',['','slot_1_'])
@pytest.mark.parametrize('grade',['B','A'])
def test_scans_original_grade_once_and_preserves_the_identity(slot,grade):
    flow,calls,proofs,grades=scanner(slot,grade)
    assert flow.bounty_rows(slot,IDENTITIES)==['bounty_'+grade+'_血影']
    assert calls.count(grades+'B')==calls.count(grades+'A')==1
    assert sum(n.endswith('_name') for n in calls)==6
    assert len(calls)==11


@pytest.mark.parametrize('slot',['','slot_1_'])
def test_unrecognized_grade_does_not_scan_names_or_grant_a_join(slot):
    flow,calls,proofs,grades=scanner(slot)
    proofs.remove(grades+'B')
    assert flow.bounty_rows(slot,IDENTITIES)==[]
    assert calls==['bounty_lobby',grades+'B',grades+'A']


@pytest.mark.parametrize('slot',['','slot_1_'])
def test_two_grades_are_ambiguous_and_do_not_authorize_a_card(slot):
    flow,calls,proofs,grades=scanner(slot)
    proofs.add(grades+'A')
    with pytest.raises(FlowStopped,match='歧义'): flow.bounty_rows(slot,IDENTITIES)
    assert not any(n.endswith('_name') for n in calls)


@pytest.mark.parametrize('slot',['','slot_1_'])
def test_two_boss_labels_never_authorize_a_card(slot):
    flow,calls,proofs,_=scanner(slot)
    proofs.add(('bounty_slot_1_' if slot else '')+'bounty_B_刀疤蝠_name')
    with pytest.raises(FlowStopped,match='歧义'): flow.bounty_rows(slot,IDENTITIES)


@pytest.mark.parametrize('slot',['','slot_1_'])
@pytest.mark.parametrize('missing',['team','plus','name'])
def test_missing_original_card_proof_never_selects(slot,missing):
    flow,calls,proofs,_=scanner(slot)
    proofs.difference_update(n for n in tuple(proofs) if n.endswith('_'+missing))
    assert flow.bounty_rows(slot,IDENTITIES)==[]


def test_recognition_execution_failure_is_not_an_absent_card():
    flow,_,_,_=scanner()
    flow.recognize=lambda *a:SimpleNamespace(hit=None,box=None)
    with pytest.raises(FlowStopped,match='识别未能执行'):flow.bounty_rows('',IDENTITIES)


def test_slot_must_be_one_of_the_two_recorded_cards():
    flow,calls,_,_=scanner()
    with pytest.raises(FlowStopped,match='位置未知'):flow.bounty_rows('slot_2_',IDENTITIES)
    assert calls==[]


def test_card_from_another_slot_cannot_complete_first_card_proof():
    flow,calls,proofs,_=scanner()
    proofs.remove('bounty_B_血影_name')
    proofs.add('bounty_slot_1_bounty_B_血影_name')
    assert flow.bounty_rows('',IDENTITIES)==[]


def test_missing_lobby_cannot_be_replaced_by_card_contents():
    flow,calls,proofs,_=scanner()
    proofs.remove('bounty_lobby')
    with pytest.raises(FlowStopped,match='授权证明'):flow.bounty_rows('',IDENTITIES)


def test_recognizer_exception_is_not_an_absent_card():
    flow,_,_,_=scanner()
    def broken(*args):raise RuntimeError('native error')
    flow.recognize=broken
    with pytest.raises(RuntimeError,match='native error'):flow.bounty_rows('',IDENTITIES)


from test_gameplay_visuals import native,frame,in_native_context

@pytest.mark.parametrize('file',[
    '../daily-core-device/bounty_join.png',
    '../daily-bounty-20260907/lobby_ready.png',
    '../daily-core-device/bounty_reopen.png',
    '../daily-bounty-20260907/bounty_run3-frames/012.png',
])
@pytest.mark.parametrize('slot',['','slot_1_'])
def test_recorded_native_scan_keeps_original_card_truth(native,file,slot):
    image=frame(file)
    def check(recognize):
        old=[identity for identity in IDENTITIES if recognize('玩法_bounty_row_'+slot+identity,image).hit]
        flow=PveFlow(SimpleNamespace(ready=lambda *a:None),recognize)
        flow.image=image
        assert flow.bounty_rows(slot,IDENTITIES)==old
    in_native_context(native,image,check)
