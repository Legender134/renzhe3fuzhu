"""Observed x42 full row cannot replace exact title, target or progress proofs."""
import pytest
from ninja_daily import arena_daily as daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_score2000_boss6 import next_tiers

def full(tmp_path):
    s,f,j,p=next_tiers(tmp_path)
    p.pop('arena_daily_coins_tier4000_active')
    p.update(arena_daily_coins_value='4000/4000',arena_daily_coins_tier4000_claimable=True)
    return s,f,j,p

def test_full_coins_reads_without_claim_or_input(tmp_path):
    s,f,j,p=full(tmp_path);r=daily.read(f)
    assert r['claimable_ids']==['coins'] and not s.calls and not j.data['receipts']
    assert r['objectives'][0]['state']=='tier_claimable'

@pytest.mark.parametrize('fault',['partial','wrong_target','wrong_denominator','overflow',
    'terminal_conflict','missing_title','missing_value','missing_goal','missing_state','wrong_row'])
def test_full_alias_does_not_replace_identity(tmp_path,fault):
    s,f,j,p=full(tmp_path)
    if fault=='partial':p['arena_daily_coins_value']='3999/4000'
    elif fault=='wrong_target':p.update(arena_daily_coins_goal='拾取4500个忍币',arena_daily_coins_value='4500/4500')
    elif fault=='wrong_denominator':p['arena_daily_coins_value']='4000/4500'
    elif fault=='overflow':p['arena_daily_coins_value']='4001/4000'
    elif fault=='terminal_conflict':p['arena_daily_coins_terminal']=True
    elif fault=='missing_state':p.pop('arena_daily_coins_tier4000_claimable')
    elif fault=='wrong_row':p['arena_daily_ninjutsu_title']='忍术达人'
    else:p.pop('arena_daily_coins_'+fault.removeprefix('missing_'))
    with pytest.raises(FlowStopped):daily.read(f)
    assert not s.calls and not j.data['receipts']
