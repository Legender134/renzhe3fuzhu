"""Complete target proof must fit freshness without a duplicate HOME read."""
from types import SimpleNamespace
import pytest
from test_duel_modes import make
from ninja_daily.visual_flow import FlowStopped


def setup(problem=None):
    s,f,p,j,l=make('narrow');s.deadline=100
    original=f.recognize;reads=[];captures=[]
    capture=s.capture
    def shot():
        captures.append(s.scene)
        return capture()
    s.capture=shot
    def recognize(name,image):
        reads.append((len(captures),name))
        # Complete HOME templates cost ~.4s; navigation analysis ~1s.
        if name=='玩法_arena_menu_dialog_guard':s.clock+=1
        if name=='玩法_home':s.clock+=.4
        if name=='玩法_home_duel':
            s.clock+=.4
            if problem=='missing_target':return SimpleNamespace(hit=False,box=None)
        if problem=='new_dialog' and len(captures)>1 and name=='玩法_arena_menu_dialog_guard':
            return SimpleNamespace(hit=True,box=None)
        return original(name,image)
    f.recognize=recognize
    return s,f,j,l,reads,captures


def test_narrow_entry_reproves_complete_target_once_on_fresh_frame():
    s,f,j,l,reads,captures=setup()
    f.enter('narrow')
    assert s.calls==[('home','home_duel'),('duel','narrow_entry')]
    home_action=[epoch for epoch,name in reads if name=='玩法_home_duel']
    assert len(home_action)==1
    names=[name for epoch,name in reads if epoch==home_action[0]]
    assert '玩法_home' not in names
    assert {'玩法_pve_navigation_friend_overlay','玩法_arena_menu_dialog_guard'}<=set(names)
    assert s.deadline==100 and not j.receipts and not l.snapshot()['actions']


@pytest.mark.parametrize('problem',['missing_target','new_dialog'])
def test_failed_complete_target_or_changed_dialog_never_enters_duel(problem):
    s,f,j,l,reads,captures=setup(problem)
    with pytest.raises(FlowStopped):f.enter('narrow')
    assert not s.calls and not j.receipts and not l.snapshot()['actions']
