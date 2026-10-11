"""Actual next tiers cannot borrow another target's enabled reward state."""
import pytest
from ninja_daily import arena_daily as daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_coins_tier4000 import setup


def next_tiers(tmp_path):
    s,f,j,p=setup(tmp_path)
    for key in list(p):
        if key.startswith(('arena_daily_weapon_', 'arena_daily_boss_')):
            p.pop(key)
    p.update(arena_daily_coins_value='3489/4000',
        arena_daily_score_title='勤学苦练',arena_daily_score_goal='累计得分达到2000万',
        arena_daily_score_value='12103130/20000000',arena_daily_score_tier2000_active=True,
        arena_daily_boss_title='击杀BOSS',arena_daily_boss_goal='消灭6个BOSS',
        arena_daily_boss_value='4/6',arena_daily_boss_tier6_active=True)
    return s,f,j,p


def test_next_tiers_are_two_readonly_in_progress_observations(tmp_path):
    s,f,j,p=next_tiers(tmp_path);r=daily.read(f)
    assert [(x['id'],x['current'],x['target'],x['state']) for x in r['objectives']]==[
        ('coins',3489,4000,'in_progress'),('score',12103130,20000000,'in_progress'),
        ('boss',4,6,'in_progress')]
    assert r['claimable_ids']==[] and not r['all_terminal']
    assert not s.calls and not j.data['receipts'] and len(j.diagnostics)==2


@pytest.mark.parametrize('ident,target,current',[('score',20000000,12103130),('boss',6,4)])
@pytest.mark.parametrize('fault',['state','title','goal','value','other_target','denominator','overflow','terminal_conflict'])
def test_next_tier_identity_is_not_an_authorization_shortcut(tmp_path,ident,target,current,fault):
    s,f,j,p=next_tiers(tmp_path);prefix='arena_daily_'+ident+'_'
    if fault in ('state','title','goal','value'):
        p.pop(prefix+({'state':'tier2000_active' if ident=='score' else 'tier6_active'}.get(fault,fault)))
    elif fault=='other_target':
        changed=target+1 if ident=='boss' else 35000000
        p[prefix+'goal']='消灭7个BOSS' if ident=='boss' else '累计得分达到3500万'
        p[prefix+'value']=f'{current}/{changed}'
    elif fault=='denominator':p[prefix+'value']=f'{current}/{target+1}'
    elif fault=='overflow':p[prefix+'value']=f'{target+1}/{target}'
    else:p.update({prefix+'terminal':True,prefix+'value':f'{target}/{target}'})
    with pytest.raises(FlowStopped):daily.read(f)
    assert not s.calls and not j.data['receipts']


def test_next_tiers_reuse_original_leaf_geometry_and_thresholds():
    from arena_daily_graphs import arena_daily_graphs
    g=arena_daily_graphs()['竞技场挑战目标'];p='玩法_arena_daily_'
    for ident,roi,amount,icon,strip in [
        ('score_tier2000',[1170,336,72,23],500,'weapon_tier16_icon','weapon_tier16_bright'),
        ('boss_tier6',[1166,429,80,22],12500,'monsters_tier1500_icon','monsters_tier1500_bright')]:
        assert g[p+ident+'_amount']['recognition']==dict(type='OCR',param=dict(
            roi=roi,expected=[rf'^[xX×]\s*{amount}$'],threshold=.8))
        assert g[p+ident+'_active']['recognition']['param']['all_of']==[
            p+icon,p+ident+'_amount',p+strip]
        assert g[p+ident+'_active']['action']=={'type':'DoNothing'}
