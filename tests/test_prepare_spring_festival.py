"""Exactly two complete spellings for the same preparation level."""
import re
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from pve_graphs import pve_graphs
def test_spring_alias_keeps_all_original_source_boxes_and_thresholds():
    graph=pve_graphs(ROOT/'.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46')['公共周常']
    names={'玩法_prepare_title_守护春日':[235,108,260,54]}
    names.update({'玩法_prepare_slot_'+str(i)+'_守护春日':[x,536,192,100] for i,x in enumerate((236,604,976))})
    for name,roi in names.items():
        p=graph[name]['recognition']['param']
        assert p['roi']==roi and p['threshold']==.8 and p['only_rec'] is False
        assert p['expected']==[r'^(?:守护春日|守护春日祭)$']
        for title in ('守护春日','守护春日祭'):assert re.fullmatch(p['expected'][0],title)
        for title in ('守护','守护春','春日祭','守护春日祭奖励','新守护春日祭','守护春日祭祭','收集礼带','收集金币'):
            assert not re.fullmatch(p['expected'][0],title),title
    for level in ('拯救神木','逃离森林','消灭蝙蝠','收集金币','消灭河豚','切西瓜'):
        assert graph['玩法_prepare_title_'+level]['recognition']['param']['expected']==['^'+level+'$']
