import pytest
from ninja_daily import arena_daily as daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_coins_tier2000_claimable import full

def focused(tmp_path):
    s,f,j,p=full(tmp_path)
    p.pop('arena_daily_coins_tier2000_claimable')
    p['arena_daily_coins_tier2000_claimable_focused']=True
    return s,f,j,p

def test_focused_complete_full_tier_is_readonly(tmp_path):
    s,f,j,p=focused(tmp_path)
    assert daily.read(f)['claimable_ids']==['coins']
    assert not s.calls and not j.data['receipts']

@pytest.mark.parametrize('fault',['partial','target','terminal','missing','title','goal','value'])
def test_focused_glyph_cannot_supply_other_row_fields(tmp_path,fault):
    s,f,j,p=focused(tmp_path)
    if fault=='partial':p['arena_daily_coins_value']='1999/2000'
    elif fault=='target':p.update(arena_daily_coins_goal='拾取2500个忍币',arena_daily_coins_value='2500/2500')
    elif fault=='terminal':p['arena_daily_coins_terminal']=True
    elif fault=='missing':p.pop('arena_daily_coins_tier2000_claimable_focused')
    else:p.pop('arena_daily_coins_'+fault)
    with pytest.raises(FlowStopped):daily.read(f)
    assert not s.calls and not j.data['receipts']
