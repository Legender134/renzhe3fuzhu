"""Only the observed x27/2000 identity can supply the missing active arrow."""
import pytest
from ninja_daily import arena_daily as daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_objectives import make


def setup(tmp_path):
    s,f,j=make(tmp_path);s.scene='after';p=s.scenes['after']
    p.update(arena_daily_coins_goal='拾取2000个忍币',arena_daily_coins_value='1312/2000',
             arena_daily_coins_tier2000_active=True)
    p.pop('arena_daily_coins_active',None);p.pop('arena_daily_coins_terminal',None)
    return s,f,j,p


def test_observed_enabled_second_tier_is_only_an_in_progress_read(tmp_path):
    s,f,j,p=setup(tmp_path);r=daily.read(f)
    assert r['objectives'][0]==dict(id='coins',title='金币收集',goal='拾取2000个忍币',
                                  current=1312,target=2000,state='in_progress')
    assert not s.calls and not j.data['receipts']


@pytest.mark.parametrize('fault',['identity','terminal_conflict','different_target','denominator','overflow',
                                 'title','goal','value','wrong_row'])
def test_incomplete_or_conflicting_2000_tier_never_supplies_state(tmp_path,fault):
    s,f,j,p=setup(tmp_path)
    if fault=='identity':p.pop('arena_daily_coins_tier2000_active')
    elif fault=='terminal_conflict':p.update(arena_daily_coins_terminal=True,arena_daily_coins_value='2000/2000')
    elif fault=='different_target':p.update(arena_daily_coins_goal='拾取2500个忍币',arena_daily_coins_value='1312/2500')
    elif fault=='denominator':p['arena_daily_coins_value']='1312/2500'
    elif fault=='overflow':p['arena_daily_coins_value']='2001/2000'
    elif fault=='wrong_row':p.update(arena_daily_ninjutsu_title='忍术达人')
    else:p.pop('arena_daily_coins_'+fault)
    with pytest.raises(FlowStopped):daily.read(f)
    assert not s.calls and not j.data['receipts']
