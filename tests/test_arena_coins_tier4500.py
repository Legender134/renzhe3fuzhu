"""Observed tier identity with explicit synthetic progress/conflict variations."""
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_objectives import make

@pytest.mark.parametrize('state', ['in_progress','tier_claimable'])
def test_third_tier_still_requires_exact_goal_and_positive_state(tmp_path,state):
    s,f,j=make(tmp_path);s.scene='after';p=s.scenes['after']
    p.update(arena_daily_coins_goal='拾取4500个忍币',
             arena_daily_coins_value='4084/4500' if state=='in_progress' else '4500/4500')
    p['arena_daily_coins_tier4500_'+('active' if state=='in_progress' else 'claimable')]=True
    p.pop('arena_daily_coins_active',None);p.pop('arena_daily_coins_terminal',None)
    assert arena_daily.read(f)['objectives'][0]['state']==state
    assert not s.calls

@pytest.mark.parametrize('fault',['missing','terminal_conflict','other_tier','denominator','overflow','partial_claimable'])
def test_incomplete_third_tier_never_authorizes_claim(tmp_path,fault):
    s,f,j=make(tmp_path);s.scene='after';p=s.scenes['after']
    p.update(arena_daily_coins_goal='拾取4500个忍币',arena_daily_coins_value='4084/4500',
             arena_daily_coins_tier4500_active=True)
    p.pop('arena_daily_coins_active',None);p.pop('arena_daily_coins_terminal',None)
    if fault=='missing':p.pop('arena_daily_coins_tier4500_active')
    if fault=='terminal_conflict':p.update(arena_daily_coins_terminal=True,arena_daily_coins_value='4500/4500')
    if fault=='other_tier':p.update(arena_daily_coins_goal='拾取5000个忍币',arena_daily_coins_value='4084/5000')
    if fault=='denominator':p['arena_daily_coins_value']='4084/4400'
    if fault=='overflow':p['arena_daily_coins_value']='4501/4500'
    if fault=='partial_claimable':
        p.pop('arena_daily_coins_tier4500_active');p['arena_daily_coins_tier4500_claimable']=True
    with pytest.raises(FlowStopped):arena_daily.read(f)
    assert not s.calls and not j.data['receipts']
