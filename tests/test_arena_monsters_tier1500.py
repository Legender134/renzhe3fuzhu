"""Logic fixtures keep exact target, complete rows and terminal conflicts."""
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_objectives import make


def setup(tmp_path):
    s, f, j = make(tmp_path)
    s.scene = 'after'
    p = s.scenes['after']
    for key in list(p):
        if key.startswith('arena_daily_boss_'):
            del p[key]
    p.update(arena_daily_monsters_title='击杀怪物', arena_daily_monsters_goal='消灭1500只怪物',
             arena_daily_monsters_value='923/1500', arena_daily_monsters_tier1500_active=True)
    return s, f, j, p


@pytest.mark.parametrize('value,state', [('923/1500','in_progress'), ('1500/1500','tier_claimable')])
def test_exact_monsters1500_state(tmp_path,value,state):
    s,f,j,p = setup(tmp_path)
    p['arena_daily_monsters_value'] = value
    result = arena_daily.read(f)
    assert result['objectives'][2]['state'] == state
    assert not s.calls and not j.data['receipts']


@pytest.mark.parametrize('fault', ['missing','other_target','denominator','overflow','terminal_conflict','title'])
def test_missing_or_conflicting_tier_cannot_authorize_claim(tmp_path,fault):
    s,f,j,p = setup(tmp_path)
    if fault == 'missing': p.pop('arena_daily_monsters_tier1500_active')
    if fault == 'other_target': p.update(arena_daily_monsters_goal='消灭1600只怪物',arena_daily_monsters_value='923/1600')
    if fault == 'denominator': p['arena_daily_monsters_value']='923/1501'
    if fault == 'overflow': p['arena_daily_monsters_value']='1501/1500'
    if fault == 'terminal_conflict': p.update(arena_daily_monsters_terminal=True,arena_daily_monsters_value='1500/1500')
    if fault == 'title': p.pop('arena_daily_monsters_title')
    with pytest.raises(FlowStopped): arena_daily.read(f)
    assert not s.calls and not j.data['receipts']

@pytest.mark.parametrize('fraction,allowed',[('1500/1500',True),('1499/1500',False)])
def test_ray_claimable_proof_is_only_used_at_exact_target(tmp_path,fraction,allowed):
    s,f,j,p=setup(tmp_path)
    p.pop('arena_daily_monsters_tier1500_active')
    p.update(arena_daily_monsters_value=fraction,arena_daily_monsters_tier1500_claimable=True)
    if allowed:
        assert arena_daily.read(f)['objectives'][2]['state']=='tier_claimable'
    else:
        with pytest.raises(FlowStopped):arena_daily.read(f)
    assert not s.calls and not j.data['receipts']
