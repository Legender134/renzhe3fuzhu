"""Observed full BOSS reward remains gated by complete row identity and denominator."""
import pytest
from ninja_daily import arena_daily as daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_coins_tier4000 import boss4


def test_full_boss4_animation_reads_without_claim_or_input(tmp_path):
    s,f,j,p=boss4(tmp_path)
    p.pop('arena_daily_boss_tier4_active')
    p.update(arena_daily_boss_value='4/4',arena_daily_boss_tier4_claimable=True)
    r=daily.read(f)
    assert r['claimable_ids']==['boss'] and not s.calls and not j.data['receipts']


@pytest.mark.parametrize('fault',['partial','wrong_target','wrong_denominator','overflow',
                                  'terminal_conflict','missing_title','missing_value','missing_goal','missing_state'])
def test_full_bar_does_not_replace_exact_identity(tmp_path,fault):
    s,f,j,p=boss4(tmp_path);p.pop('arena_daily_boss_tier4_active')
    p.update(arena_daily_boss_value='4/4',arena_daily_boss_tier4_claimable=True)
    if fault=='partial':p['arena_daily_boss_value']='3/4'
    elif fault=='wrong_target':p.update(arena_daily_boss_goal='消灭6个BOSS',arena_daily_boss_value='6/6')
    elif fault=='wrong_denominator':p['arena_daily_boss_value']='4/6'
    elif fault=='overflow':p['arena_daily_boss_value']='5/4'
    elif fault=='terminal_conflict':p['arena_daily_boss_terminal']=True
    elif fault=='missing_state':p.pop('arena_daily_boss_tier4_claimable')
    else:p.pop('arena_daily_boss_'+fault.removeprefix('missing_'))
    with pytest.raises(FlowStopped):daily.read(f)
    assert not s.calls and not j.data['receipts']
