"""Observed ninja/competitive coins retain the persisted single-confirm chain."""
import json
import pytest
from ninja_daily import arena_daily as daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_objectives import make,claim

ITEMS=[{'name':'忍币','quantity':10000},{'name':'竞技币','quantity':375}]

def setup(tmp_path):
    s,f,j=make(tmp_path)
    for part in ('name','quantity'):s.scenes['reward'].pop('arena_daily_reward_hammer_'+part)
    s.scenes['reward'].update(arena_daily_reward_coins_quantity='×10000',
        arena_daily_reward_hammer_star_name='竞技币',arena_daily_reward_hammer_star_quantity='×375')
    return s,f,j

def test_acknowledged_claim_recovers_without_second_claim(tmp_path,monkeypatch):
    s,f,j=setup(tmp_path);original=daily._await_reward
    def unavailable(*a,**k):raise FlowStopped('old layout unavailable')
    monkeypatch.setattr(daily,'_await_reward',unavailable)
    with pytest.raises(FlowStopped):claim(f)
    assert json.loads((tmp_path/daily.PENDING_FILE).read_text('utf8'))['status']=='acknowledged'
    monkeypatch.setattr(daily,'_await_reward',original)
    assert claim(f)['items']==ITEMS
    assert s.calls==['claim','confirm'] and len(j.data['receipts'])==1

def test_saved_pair_reloads_and_confirms_once(tmp_path,monkeypatch):
    s,f,j=setup(tmp_path);original=daily._write
    def interrupted(flow,pending,status):
        if status=='confirm_attempted':raise RuntimeError('interrupted')
        return original(flow,pending,status)
    monkeypatch.setattr(daily,'_write',interrupted)
    with pytest.raises(RuntimeError):claim(f)
    saved=json.loads((tmp_path/daily.PENDING_FILE).read_text('utf8'))
    assert saved['items']==ITEMS and saved['status']=='reward_saved'
    monkeypatch.setattr(daily,'_write',original)
    assert claim(f)['items']==ITEMS
    assert s.calls==['claim','confirm'] and len(j.data['receipts'])==1

def test_confirmation_intent_never_repeats_after_interruption(tmp_path,monkeypatch):
    s,f,j=setup(tmp_path);original=daily._write
    def interrupted(flow,pending,status):
        result=original(flow,pending,status)
        if status=='confirm_attempted':raise FlowStopped('interrupted after intent')
        return result
    monkeypatch.setattr(daily,'_write',interrupted)
    with pytest.raises(FlowStopped):claim(f)
    assert json.loads((tmp_path/daily.PENDING_FILE).read_text('utf8'))['status']=='confirm_attempted'
    monkeypatch.setattr(daily,'_write',original)
    with pytest.raises(FlowStopped):claim(f)
    assert s.calls==['claim'] and len(j.data['receipts'])==1

@pytest.mark.parametrize('field',['coins_name','coins_quantity','hammer_star_name','hammer_star_quantity',
                                  'source','title','confirm'])
def test_partial_pair_never_saves_or_confirms(tmp_path,field):
    s,f,j=setup(tmp_path)
    s.scenes['reward'].pop('arena_daily_reward_'+field if field!='confirm' else 'arena_daily_confirm')
    with pytest.raises(FlowStopped):claim(f)
    assert s.calls==['claim'] and not j.data['receipts']

@pytest.mark.parametrize('field,value',[('coins_quantity','0'),('coins_quantity','-10000'),
    ('hammer_star_quantity','0'),('hammer_star_quantity','375/1000'),
    ('coins_name','铁锤'),('hammer_star_name','忍币'),
    ('hammer_name','铁锤'),('reverse_hammer_name','铁锤'),('reverse_coins_name','忍币'),
    ('single_name','竞技币'),('triple_hammer_name','铁锤')])
def test_invalid_or_conflicting_pair_never_saves_or_confirms(tmp_path,field,value):
    s,f,j=setup(tmp_path);s.scenes['reward']['arena_daily_reward_'+field]=value
    with pytest.raises(FlowStopped):claim(f)
    assert s.calls==['claim'] and not j.data['receipts']

def test_original_regions_and_reward_union_are_retained():
    from arena_daily_graphs import arena_daily_graphs
    g=arena_daily_graphs()['竞技场挑战目标'];p='玩法_arena_daily_'
    assert g[p+'reward_coins_star']['recognition']['param']['all_of']==[
        p+n for n in ('reward_source','reward_title','reward_coins_name','reward_coins_quantity',
                       'reward_hammer_star_name','reward_hammer_star_quantity','confirm')]
    assert g[p+'reward_coins_name']['recognition']['param']['roi']==[485,423,66,38]
    assert g[p+'reward_hammer_star_name']['recognition']['param']['roi']==[705,423,120,38]
    assert g[p+'reward_coins_star']['action']=={'type':'DoNothing'}
