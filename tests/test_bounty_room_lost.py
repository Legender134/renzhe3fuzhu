"""Room dissolves between join proof and the fresh prepare frame."""
import pytest
from test_pve_modes import make

def disappearing(task='bounty',hazard=None):
    s,f,p,j,mode,ident,counter=make(task)
    capture=s.capture
    rooms=0
    def fresh():
        nonlocal rooms
        if s.scene=='room':
            rooms+=1
            if rooms>=2:
                s.scene='lobby'
                if hazard:s.scenes['lobby'].add(hazard)
        return capture()
    s.capture=fresh
    return s,f,p,j,mode

def test_dissolved_room_returns_home_without_prepare_battle_or_receipt():
    s,f,p,j,mode=disappearing();r=f.run(p)
    assert s.scene=='home' and r['state']=='checked_unverified' and r['continuation_blocked']
    assert f.starts==f.completed==0 and not j.receipts
    assert sum('join_' in n for _,n in s.calls)==1
    assert [n for _,n in s.calls if n=='back']==['back']*3
    assert not any(n=='bounty_prepare' for _,n in s.calls)
    row=next(e for e in r['evidence'] if e.get('kind')=='pre_action_stop')
    assert row['dispatched'] is False and row['returned_home'] is True

@pytest.mark.parametrize('hazard',['pause_dialog','unknown_dialog','friend_overlay','pve_revive','relay_selector'])
def test_dissolved_room_with_priority_dialog_never_returns(hazard):
    s,f,p,j,_=disappearing(hazard=hazard);r=f.run(p)
    assert r['state']=='checked_unverified' and r['continuation_blocked']
    assert not any(n in ('back','bounty_prepare') for _,n in s.calls)
    assert not j.receipts and f.starts==f.completed==0

def test_partial_lobby_does_not_authorize_return():
    s,f,p,j,_=disappearing();capture=s.capture
    def partial():
        value=capture()
        if value=='lobby' and any('join_' in n for _,n in s.calls):
            s.scenes['lobby']={n for n in s.scenes['lobby'] if n!='bounty_lobby' and not n.startswith('bounty_row_')}
        return value
    s.capture=partial;r=f.run(p)
    assert r['continuation_blocked'] and not any(n=='back' for _,n in s.calls)
    assert not j.receipts and f.starts==0

@pytest.mark.parametrize('task',['weekly_summon','weekly_summon_ssplus','treasure'])
def test_other_public_modes_keep_original_failure(task):
    s,f,p,j,_=disappearing(task);r=f.run(p)
    assert r['continuation_blocked'] and not any(n=='back' for _,n in s.calls)
    assert not j.receipts and f.starts==0

def test_return_ack_failure_blocks_further_navigation():
    s,f,p,j,_=disappearing();click=s.click
    def uncertain(x,y):
        if s.scene=='lobby':return False
        return click(x,y)
    s.click=uncertain
    with pytest.raises(RuntimeError,match='动作结果不确定'):f.run(p)
    assert s.scene=='lobby' and s.failure and f.starts==0 and not j.receipts

def test_return_recaptures_and_rejects_new_dialog():
    s,f,p,j,_=disappearing();home=f.home
    def interrupted():
        s.scenes['lobby'].add('unknown_dialog');home()
    f.home=interrupted;r=f.run(p)
    assert r['continuation_blocked'] and not any(n=='back' for _,n in s.calls)
    assert not j.receipts and f.starts==0

@pytest.mark.parametrize('defect',['cancel','permission','stale'])
def test_failed_prepare_never_bypasses_session_or_freshness_gate(defect):
    s,f,p,j,_=disappearing();recognize=f.recognize;seen=0
    def delayed(name,image):
        nonlocal seen
        result=recognize(name,image)
        if name=='玩法_bounty_lobby' and image=='lobby' and any('join_' in n for _,n in s.calls):
            seen+=1
            if defect=='cancel':s.cancel=True
            elif defect=='permission':s.failure='权限已撤销'
            else:s.clock+=1.8
        return result
    f.recognize=delayed
    with pytest.raises(RuntimeError):f.run(p)
    assert seen and not any(n=='back' for _,n in s.calls)
    assert not j.receipts and f.starts==f.completed==0
