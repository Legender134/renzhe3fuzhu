"""Exact observed full tier only; no claim or new battle is simulated."""
import pytest
from ninja_daily import arena_daily as daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_coins_tier2000 import setup

def full(tmp_path):
    s,f,j,p=setup(tmp_path)
    p.pop('arena_daily_coins_tier2000_active')
    p.update(arena_daily_coins_tier2000_claimable=True,
             arena_daily_coins_value='2000/2000')
    return s,f,j,p

def test_full_2000_exact_identity_is_claimable_read_only(tmp_path):
    s,f,j,p=full(tmp_path); r=daily.read(f)
    assert r['objectives'][0]['state']=='tier_claimable'
    assert r['claimable_ids']==['coins']
    assert not s.calls and not j.data['receipts']

@pytest.mark.parametrize('fault',['identity','partial','terminal_conflict','target','denominator',
                                 'overflow','title','goal','value','wrong_row'])
def test_incomplete_or_conflicting_full_proof_is_rejected(tmp_path,fault):
    s,f,j,p=full(tmp_path)
    if fault=='identity':p.pop('arena_daily_coins_tier2000_claimable')
    elif fault=='partial':p['arena_daily_coins_value']='1999/2000'
    elif fault=='terminal_conflict':p['arena_daily_coins_terminal']=True
    elif fault=='target':p.update(arena_daily_coins_goal='拾取2500个忍币',arena_daily_coins_value='2500/2500')
    elif fault=='denominator':p['arena_daily_coins_value']='2000/2500'
    elif fault=='overflow':p['arena_daily_coins_value']='2001/2000'
    elif fault=='wrong_row':p['arena_daily_ninjutsu_title']='忍术达人'
    else:p.pop('arena_daily_coins_'+fault)
    with pytest.raises(FlowStopped):daily.read(f)
    assert not s.calls and not j.data['receipts']
