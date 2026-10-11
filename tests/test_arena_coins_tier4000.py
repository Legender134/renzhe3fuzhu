"""Only the observed x42/4000 identity can supply the missing active arrow."""
import pytest
from ninja_daily import arena_daily as daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_objectives import make


def setup(tmp_path):
    s,f,j=make(tmp_path);s.scene='after';p=s.scenes['after']
    p.update(arena_daily_coins_goal='拾取4000个忍币',arena_daily_coins_value='2793/4000',
             arena_daily_coins_tier4000_active=True)
    p.pop('arena_daily_coins_active',None);p.pop('arena_daily_coins_terminal',None)
    return s,f,j,p


def test_observed_enabled_second_tier_is_only_an_in_progress_read(tmp_path):
    s,f,j,p=setup(tmp_path);r=daily.read(f)
    assert r['objectives'][0]==dict(id='coins',title='金币收集',goal='拾取4000个忍币',
                                  current=2793,target=4000,state='in_progress')
    assert not s.calls and not j.data['receipts']


@pytest.mark.parametrize('fault',['identity','terminal_conflict','different_target','denominator','overflow',
                                 'title','goal','value','wrong_row'])
def test_incomplete_or_conflicting_4000_tier_never_supplies_state(tmp_path,fault):
    s,f,j,p=setup(tmp_path)
    if fault=='identity':p.pop('arena_daily_coins_tier4000_active')
    elif fault=='terminal_conflict':p.update(arena_daily_coins_terminal=True,arena_daily_coins_value='4000/4000')
    elif fault=='different_target':p.update(arena_daily_coins_goal='拾取4500个忍币',arena_daily_coins_value='2793/4500')
    elif fault=='denominator':p['arena_daily_coins_value']='2793/4500'
    elif fault=='overflow':p['arena_daily_coins_value']='4001/4000'
    elif fault=='wrong_row':p.update(arena_daily_ninjutsu_title='忍术达人')
    else:p.pop('arena_daily_coins_'+fault)
    with pytest.raises(FlowStopped):daily.read(f)
    assert not s.calls and not j.data['receipts']


def test_4000_identity_keeps_original_recognition_contract():
    from arena_daily_graphs import arena_daily_graphs
    g=arena_daily_graphs()['竞技场挑战目标'];prefix='玩法_arena_daily_'
    node=g[prefix+'coins_tier4000_amount']
    assert node['recognition']=={'type':'OCR','param':{'roi':[1170,244,72,23],
        'expected':[r'^[xX×]\s*42$'],'threshold':.8}}
    assert node['action']=={'type':'DoNothing'}
    assert g[prefix+'coins_tier4000_active']['recognition']=={'type':'And','param':{
        'all_of':[prefix+'coins_tier4000_amount',prefix+'coins_tier2500_bright'],'box_index':0}}
    assert g[prefix+'coins_tier4000_claimable']['recognition']['param']['all_of']==[
        prefix+'coins_tier4000_amount',prefix+'coins_tier2500_full_bar']


def boss4(tmp_path):
    s,f,j,p=setup(tmp_path)
    p.update(arena_daily_boss_goal='消灭4个BOSS',arena_daily_boss_value='3/4',
             arena_daily_boss_tier4_active=True)
    p.pop('arena_daily_boss_active',None);p.pop('arena_daily_boss_terminal',None)
    return s,f,j,p


def test_observed_boss4_identity_is_independent_and_readonly(tmp_path):
    s,f,j,p=boss4(tmp_path)
    row=daily.read(f)['objectives'][2]
    assert row==dict(id='boss',title='击杀BOSS',goal='消灭4个BOSS',current=3,target=4,state='in_progress')
    assert not s.calls and not j.data['receipts']


@pytest.mark.parametrize('fault',['identity','different_target','denominator','overflow','terminal_conflict','title'])
def test_incomplete_or_conflicting_boss4_stops_without_input(tmp_path,fault):
    s,f,j,p=boss4(tmp_path)
    if fault=='identity':p.pop('arena_daily_boss_tier4_active')
    elif fault=='different_target':p.update(arena_daily_boss_goal='消灭6个BOSS',arena_daily_boss_value='3/6')
    elif fault=='denominator':p['arena_daily_boss_value']='3/6'
    elif fault=='overflow':p['arena_daily_boss_value']='5/4'
    elif fault=='terminal_conflict':p.update(arena_daily_boss_terminal=True,arena_daily_boss_value='4/4')
    else:p.pop('arena_daily_boss_title')
    with pytest.raises(FlowStopped):daily.read(f)
    assert not s.calls and not j.data['receipts']


def test_boss4_contract_reuses_original_icon_strip_and_observed_full_bar():
    from arena_daily_graphs import arena_daily_graphs
    g=arena_daily_graphs()['竞技场挑战目标'];p='玩法_arena_daily_'
    assert g[p+'boss_tier4_amount']['recognition']==dict(type='OCR',param=dict(
        roi=[1166,429,80,22],expected=[r'^[xX×]\s*10000$'],threshold=.8))
    assert g[p+'boss_tier4_active']['recognition']['param']['all_of']==[
        p+'monsters_tier1500_icon',p+'boss_tier4_amount',p+'monsters_tier1500_bright']
    assert g[p+'boss_tier4_claimable']['recognition']['param']['all_of']==[
        p+'monsters_tier1500_icon',p+'boss_tier4_amount',p+'monsters_tier1500_full_bar']
