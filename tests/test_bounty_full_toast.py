"""A full-team rejection settles only a pending bounty join, never a battle."""
from types import SimpleNamespace
import json,re
from pathlib import Path
import pytest
from test_pve_modes import make
from test_weekly_summon_current import graph
from ninja_daily.visual_flow import FlowStopped

FULL='加入失败，队伍人数已满'
STARTED='加入失败，队伍已经开始战斗'

def test_bounty_full_toast_keeps_exact_original_crop_and_threshold(graph):
    node=graph['玩法_bounty_full_toast']
    assert node['recognition']==dict(type='OCR',param=dict(
        roi=[450,225,380,65],expected=['^'+FULL+'$'],threshold=.8,only_rec=False))
    assert node['action']==dict(type='DoNothing') and node['next']==node['on_error']==[]
    assert graph['玩法_bounty_join_failed_toast']['recognition']==dict(type='Or',param=dict(
        any_of=['日常试炼_join_expired_toast','玩法_bounty_full_toast']))
    assert graph['玩法_bounty_expired']['recognition']==dict(type='Or',param=dict(
        any_of=['日常试炼_join_expired','玩法_bounty_full_toast']))

def scene(graph,message,score=.99,repeat=False,slot=''):
    session,flow,_,journal,_,identity,_=make()
    target='bounty_join_'+slot+identity
    row='bounty_row_'+slot+identity
    session.scene='lobby'
    session.scenes['lobby'].discard('bounty_row_'+identity)
    session.scenes['lobby'].discard('bounty_join_'+identity)
    session.scenes['lobby'].update({row,target})
    for name in ('rejected','clear','retry'):
        session.scenes[name]=set(session.scenes['lobby'])
        session.texts[(name,'bounty_count')]='1'
        session.transitions[(name,'back')]='parent'
    session.scenes['rejected'].difference_update({row,target})
    session.scenes['clear']=set(session.scenes['rejected'])|{'bounty_refresh'}
    session.transitions[('lobby',target)]='rejected'
    session.transitions[('clear','bounty_refresh')]='retry'
    session.transitions[('retry',target)]='rejected' if repeat else 'room'
    original=session.recognize;observed=[False]
    def recognize(name,image):
        if name in ('玩法_bounty_expired','玩法_bounty_slot_1_expired','玩法_bounty_join_failed_toast'):
            hit=image=='rejected' and score>=.8 and message in (FULL,STARTED)
            if hit:observed[0]=True
            return SimpleNamespace(hit=hit,box=[450,225,380,65] if hit else None)
        return original(name,image)
    flow.recognize=recognize;pause=session.pause
    def advance():
        pause()
        if session.scene=='rejected' and observed[0]:session.scene='clear';observed[0]=False
    flow.pause=advance
    return session,flow,journal,identity,target

@pytest.mark.parametrize('message',[FULL,STARTED])
@pytest.mark.parametrize('slot',['','slot_1_'])
def test_confirmed_failure_waits_for_clear_then_proves_a_separate_room(graph,message,slot):
    s,f,j,identity,target=scene(graph,message,slot=slot)
    assert f.join('bounty',(identity,),8,'bounty_count',4)==identity
    assert s.calls==[('lobby',target),('clear','bounty_refresh'),('retry',target)]
    assert s.scene=='room' and f.starts==f.completed==0 and not j.receipts

@pytest.mark.parametrize('message,score',[('',.99),('队伍人数已满',.99),(FULL,.799)])
def test_unconfirmed_failure_never_refreshes_or_joins_again(graph,message,score):
    s,f,j,identity,target=scene(graph,message,score)
    with pytest.raises(FlowStopped,match='限定等待'):f.join('bounty',(identity,),8,'bounty_count',4)
    assert [n for _,n in s.calls if n==target]==[target]
    assert not any(n=='bounty_refresh' for _,n in s.calls)
    assert s.scene=='home' and not j.receipts and f.starts==f.completed==0

def test_repeated_full_failures_preserve_four_join_cap(graph):
    s,f,j,identity,target=scene(graph,FULL,repeat=True)
    with pytest.raises(FlowStopped,match='限定等待'):f.join('bounty',(identity,),60,'bounty_count',4)
    assert sum(n==target for _,n in s.calls)==4
    assert s.scene=='home' and s.clock<=63 and not j.receipts

@pytest.mark.parametrize('hazard',['friend_overlay','pause_dialog','unknown_dialog','pve_revive','relay_selector'])
def test_full_toast_never_bypasses_action_danger_guard(graph,hazard):
    s,f,j,identity,target=scene(graph,FULL)
    s.scenes['clear'].add(hazard)
    with pytest.raises(FlowStopped):f.join('bounty',(identity,),8,'bounty_count',4)
    assert s.calls==[('lobby',target)] and not j.receipts

@pytest.mark.parametrize('text,score,expected',[(FULL,.99,True),(FULL,.799,False),('队伍人数已满',.99,False),('加入成功，队伍人数已满',.99,False),('加入失败，队伍人数未满',.99,False),(FULL+'？',.99,False)])
def test_graph_ocr_accepts_only_exact_failure(graph,text,score,expected):
    p=graph['玩法_bounty_full_toast']['recognition']['param']
    assert (score>=p['threshold'] and any(re.fullmatch(pattern,text) for pattern in p['expected'])) is expected
