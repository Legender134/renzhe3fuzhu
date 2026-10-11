"""No-arrow eight-use tier, independently gated by complete row identity."""
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_objectives import make


def setup(tmp_path, current=5):
    s,f,j=make(tmp_path);s.scene='before';p=s.scenes['before']
    for name in list(p):
        if any(name.startswith('arena_daily_'+ident+'_') for ident in ('coins','weapon','boss')):
            del p[name]
    p.update(arena_daily_ninjutsu_title='忍术达人',arena_daily_ninjutsu_goal='释放8次忍术',
             arena_daily_ninjutsu_value=f'{current}/8',arena_daily_ninjutsu_tier8_active=True,
             arena_daily_score_title='勤学苦练',arena_daily_score_goal='累计得分达到2000万',
             arena_daily_score_value='16159076/20000000',arena_daily_score_active=True,
             arena_daily_monsters_title='击杀怪物',arena_daily_monsters_goal='消灭1500只怪物',
             arena_daily_monsters_value='1384/1500',arena_daily_monsters_tier1500_active=True)
    return s,f,j,p


@pytest.mark.parametrize('current,state',[(5,'in_progress'),(8,'tier_claimable')])
@pytest.mark.parametrize('proof',['active','claimable'])
def test_eight_use_tier_keeps_claimability_separate_from_enabled_art(tmp_path,current,state,proof):
    s,f,j,p=setup(tmp_path,current)
    if proof=='claimable':
        p.pop('arena_daily_ninjutsu_tier8_active');p['arena_daily_ninjutsu_tier8_claimable']=True
    if proof=='claimable' and current<8:
        with pytest.raises(FlowStopped):arena_daily.read(f)
    else:
        value=arena_daily.read(f)
        assert value['objectives'][0]['state']==state and not value['all_terminal']
        assert value['claimable_ids']==(['ninjutsu'] if current==8 else [])
    assert not s.calls and not j.data['receipts']


@pytest.mark.parametrize('fault',['missing','terminal_conflict','other_tier','denominator','overflow','guard'])
def test_no_arrow_ninjutsu_tier_rejects_conflicting_or_incomplete_identity(tmp_path,fault):
    s,f,j,p=setup(tmp_path)
    if fault=='missing':p.pop('arena_daily_ninjutsu_tier8_active')
    if fault=='terminal_conflict':p.update(arena_daily_ninjutsu_terminal=True,arena_daily_ninjutsu_value='8/8')
    if fault=='other_tier':p.update(arena_daily_ninjutsu_goal='释放16次忍术',arena_daily_ninjutsu_value='5/16')
    if fault=='denominator':p['arena_daily_ninjutsu_value']='5/4'
    if fault=='overflow':p['arena_daily_ninjutsu_value']='9/8'
    if fault=='guard':p['arena_daily_dialog_guard']=True
    with pytest.raises(FlowStopped):arena_daily.read(f)
    assert not s.calls and not j.data['receipts']
