"""Actual observed victory; notices are never owned settlement receipts."""
from pathlib import Path
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

PAGES=[('oct03_narrow_victory_notice.png','narrow_victory_notice'),
       ('oct03_narrow_victory_final.png','narrow_victory_settlement')]

@pytest.mark.parametrize('file,target',PAGES)
def test_actual_victory_requires_each_full_component(native,graph,file,target):
    assert (Path(__file__).resolve().parents[1]/'.local/expanded-gameplay-20260907'/file).is_file()
    im=frame(file)
    def check(reco):
        node='玩法_'+target
        assert reco(node,im).hit
        assert not reco('玩法_'+target.replace('victory','defeat'),im).hit
        assert reco('玩法_narrow_settlement',im).hit==(target.endswith('settlement'))
        for part in graph[node]['recognition']['param']['all_of']:
            x,y,w,h=graph[part]['recognition']['param']['roi']
            masked=im.copy();masked[y:y+h,x:x+w]=255 if part.endswith('_black') else 0
            assert not reco(node,masked).hit,part
    in_native_context(native,im,check)
