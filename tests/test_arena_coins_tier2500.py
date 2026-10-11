"""Observed second coin tier; synthetic variants exercise state conflicts."""
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_objectives import make

@pytest.mark.parametrize('progress,state', [('1248/2500','in_progress'),('2500/2500','tier_claimable')])
def test_enabled_second_coin_tier(tmp_path,progress,state):
    s,f,j=make(tmp_path);s.scene='after';p=s.scenes['after']
    p.update(arena_daily_coins_goal='拾取2500个忍币',arena_daily_coins_value=progress,
             arena_daily_coins_tier2500_active=True)
    p.pop('arena_daily_coins_active',None);p.pop('arena_daily_coins_terminal',None)
    result=arena_daily.read(f)
    assert result['objectives'][0]['state']==state
    assert not result['all_terminal'] and not s.calls

@pytest.mark.parametrize('fault',['missing','terminal_conflict','other_tier','denominator','overflow'])
def test_second_coin_tier_requires_complete_consistent_identity(tmp_path,fault):
    s,f,j=make(tmp_path);s.scene='after';p=s.scenes['after']
    p.update(arena_daily_coins_goal='拾取2500个忍币',arena_daily_coins_value='1248/2500',
             arena_daily_coins_tier2500_active=True)
    p.pop('arena_daily_coins_active',None);p.pop('arena_daily_coins_terminal',None)
    if fault=='missing':p.pop('arena_daily_coins_tier2500_active')
    if fault=='terminal_conflict':p.update(arena_daily_coins_terminal=True,arena_daily_coins_value='2500/2500')
    if fault=='other_tier':p.update(arena_daily_coins_goal='拾取4000个忍币',arena_daily_coins_value='1248/4000')
    if fault=='denominator':p['arena_daily_coins_value']='1248/2400'
    if fault=='overflow':p['arena_daily_coins_value']='2501/2500'
    with pytest.raises(FlowStopped):arena_daily.read(f)
    assert not s.calls and not j.data['receipts']
