"""Narrow-only reuse of unchanged cropped predicates; broad revive stays broad."""
import re
from types import SimpleNamespace
import pytest
from test_narrow_hud import narrow,SOURCE
from gameplay_graphs import gameplay_graphs
from pve_graphs import pve_graphs
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped

MAPPING={**{n:'pve_navigation_'+n for n in ('friend_overlay','pause_dialog','unknown_dialog')},
         **{n:'pve_fast_'+n for n in ('death','card_shop','opponent_wait','loading')},
         'revive':'narrow_fast_revive','relay_selector':'narrow_fast_relay_selector',
         'loading':'narrow_fast_loading'}


def test_narrow_model_aliases_preserve_original_entire_crops_and_regex():
    graph=gameplay_graphs(SOURCE)['扩展玩法']|pve_graphs(SOURCE)['公共周常']
    for name,target in MAPPING.items():
        original=graph['玩法_'+name]['recognition'];changed=graph['玩法_'+target]['recognition']
        if name=='loading':
            assert changed['param']['any_of']==['玩法_loading_black','玩法_narrow_fast_loading_bottom_text','玩法_narrow_fast_loading_text']
            for leaf in ('loading_text','loading_bottom_text'):
                assert graph['玩法_narrow_fast_'+leaf]['recognition']==dict(type='OCR',param=dict(
                    graph['玩法_'+leaf]['recognition']['param'],model='pve_navigation'))
        elif name=='relay_selector':
            assert changed['param']['all_of']==['玩法_narrow_fast_relay_title','玩法_narrow_fast_relay_remaining']
            for leaf in ('relay_title','relay_remaining'):
                assert graph['玩法_narrow_fast_'+leaf]['recognition']==dict(type='OCR',param=dict(
                    graph['玩法_'+leaf]['recognition']['param'],model='pve_navigation'))
        else:assert changed==dict(type='OCR',param=dict(original['param'],model='pve_navigation'))
    broad=graph['玩法_narrow_fast_revive']['recognition']['param']['expected'][0]
    for phrase in ('最大接力次数','是否复活？','免费接力','复活道具','还有复活机会'):
        assert re.search(broad,phrase)
    assert graph['玩法_narrow_fast_revive']['action']=={'type':'DoNothing'}


@pytest.mark.parametrize('name,target',MAPPING.items())
def test_current_narrow_hazard_or_transition_uses_its_exact_cropped_model_alias(name,target):
    s,f,receipts,seen,original=narrow();requested=[]
    def recognize(node,image):
        requested.append(node)
        if node=='玩法_arena_battle_text_guard' and name in ('pause_dialog','unknown_dialog','death','loading','revive'):
            return SimpleNamespace(hit=True,box=[400,300,100,60])
        if node=='玩法_'+target:return SimpleNamespace(hit=True,box=[400,300,100,60])
        return original(node,image)
    f.recognize=recognize
    with pytest.raises(FlowStopped):BattleFlow(f).run('narrow',seconds=20)
    assert '玩法_'+target in requested
    assert not s.calls and not receipts
    assert f.recognize is recognize and f.cache==f.details=={}


@pytest.mark.parametrize('task',['arena','3v3','weekly_prepare','bounty'])
def test_explicit_duel_scopes_use_the_cropped_model_alias_table(task):
    s,f,receipts,seen,original=narrow();battle=BattleFlow(f)
    def read(*a):
        f.capture()
        for name in MAPPING:f.hit(name)
    battle._run=read;battle.run(task)
    assert any('玩法_'+target in seen for target in MAPPING.values()) is (task in ('arena','3v3'))
    assert f.recognize is original
