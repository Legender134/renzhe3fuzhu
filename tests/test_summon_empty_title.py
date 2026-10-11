"""One observed title alias still needs the independent owned button and card identity."""
import re
from test_weekly_summon_current import graph

def test_observed_empty_title_alias_keeps_original_recognition_limits(graph):
    node=graph['玩法_summon_title']
    assert node['recognition']==dict(type='OCR',param=dict(
        roi=[95,3,285,93],expected=[r'^召[令合冷]悬[赏賞]$'],threshold=.8,only_rec=False))
    assert node['action']=={'type':'DoNothing'} and node['next']==node['on_error']==[]
    pattern=node['recognition']['param']['expected'][0]
    assert all(re.fullmatch(pattern,s) for s in ('召令悬赏','召合悬賞','召冷悬赏'))
    assert all(re.fullmatch(pattern,s) is None for s in ('召冷','悬赏','我的召冷悬赏','召冷悬赏活动','S召冷悬赏'))

def test_title_alias_does_not_replace_independent_owned_or_exact_grade(graph):
    p='玩法_'
    assert graph[p+'summon_owned']['recognition']==dict(type='OCR',param=dict(
        roi=[1000,632,240,72],expected=[r'^我的召[令合]悬[赏賞]$'],threshold=.8,only_rec=False))
    assert graph[p+'summon_lobby']['recognition']['param']['all_of']==[p+'summon_title',p+'summon_owned']
    for grade,roi,pattern in [('S',[90,188,85,60],r'^S$'),('SS+',[90,195,85,78],r'^SS\+$')]:
        assert graph[p+'summon_grade_'+grade]['recognition']==dict(type='OCR',param=dict(
            roi=roi,expected=[pattern],threshold=.8,only_rec=False))
        assert graph[p+'summon_row_summon_'+grade]['recognition']['param']['all_of']==[
            p+n for n in ('summon_lobby','summon_grade_'+grade,'summon_public_size','summon_plus')]
