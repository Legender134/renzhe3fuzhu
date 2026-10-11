"""One recorded top-title OCR alias; card titles and other text stay exact."""
import re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from pve_graphs import pve_graphs

def test_ribbon_top_only_accepts_the_two_complete_recorded_spellings():
    g=pve_graphs(ROOT/'.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46')['公共周常']
    p=g['玩法_prepare_title_收集礼带']['recognition']['param']
    assert p==dict(roi=[235,108,260,54],expected=[r'^收集礼[带帶]$'],threshold=.8,only_rec=False)
    for text in ('收集礼带','收集礼帶'):assert re.fullmatch(p['expected'][0],text)
    for text in ('收集礼','礼帶','收集禮帶','收集礼帶奖励','新收集礼帶','收集礼带帶','收集金币'):
        assert not re.fullmatch(p['expected'][0],text),text
    for i,x in enumerate((236,604,976)):
        assert g['玩法_prepare_slot_'+str(i)+'_收集礼带']['recognition']['param']==dict(
            roi=[x,536,192,100],expected=[r'^收集礼带$'],threshold=.8,only_rec=False)
