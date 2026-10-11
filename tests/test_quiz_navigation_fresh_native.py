"""Current HOME and arena pixels are mandatory, with all identity leaves."""
from pathlib import Path
from types import SimpleNamespace
import pytest
from test_gameplay_visuals import native,frame,in_native_context
from ninja_daily.quiz_navigation import QuizNavigation
from ninja_daily.visual_flow import FlowStopped

ROOT=Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('file,target,mask',[
    ('oct04_quiz_home_stale.png','home_duel',None),
    ('oct04_quiz_home_stale.png','home_duel','日常试炼_home'),
    ('oct04_quiz_home_stale.png','home_duel','日常试炼_home_gathering_visual'),
    ('oct04_quiz_home_stale.png','home_duel','玩法_duel_icon'),
    ('oct04_quiz_arena_entry.png','quiz_entry',None),
    ('oct04_quiz_arena_entry.png','quiz_entry','离线问答竞技场页面'),
    ('oct04_quiz_arena_entry.png','quiz_entry','离线问答入口字样'),
])
def test_current_navigation_requires_every_full_page_leaf(native,file,target,mask):
    assert (ROOT/'.local/expanded-gameplay-20260907'/file).is_file()
    image=frame(file).copy();calls=[]
    if mask:
        x,y,w,h=native.resource.get_node_data(mask)['recognition']['param']['roi']
        image[y:y+h,x:x+w]=0
    s=SimpleNamespace(ready=lambda *a:None,capture=lambda:image,
                      click=lambda *p:(calls.append(p) or True),deadline=None)
    def check(reco):
        nav=QuizNavigation(s)
        if mask:
            with pytest.raises(FlowStopped):nav.run({'target':target},reco,pause=lambda:None)
            assert not nav.attempted
        else:
            nav.run({'target':target},reco,pause=lambda:None)
            assert nav.attempted=={target} and nav.evidence[-1]['success']
    in_native_context(native,image,check)
    assert calls==([] if mask else [(1125,625) if target=='home_duel' else (1078,35)])
