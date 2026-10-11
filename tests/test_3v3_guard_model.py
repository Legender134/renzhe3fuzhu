"""The four 3v3 navigation guards retain complete original recognition rules."""
from copy import deepcopy
from types import SimpleNamespace
import pytest
from test_3v3_solo_team import solo
from test_narrow_hud import SOURCE
from gameplay_graphs import gameplay_graphs
from pve_graphs import pve_graphs
from ninja_daily.visual_flow import FlowStopped,StalePreAction

MAPPING={**{name:'pve_navigation_'+name for name in
    ('friend_overlay','pause_dialog','unknown_dialog')},
    'navigation_revive':'pve_navigation_pve_revive'}


def test_four_guard_recognition_dictionaries_only_change_model():
    graph=gameplay_graphs(SOURCE)['扩展玩法']|pve_graphs(SOURCE)['公共周常']
    for name,target in MAPPING.items():
        old=deepcopy(graph['玩法_'+name]['recognition'])
        new=deepcopy(graph['玩法_'+target]['recognition'])
        # Maa's omitted only_rec is false; the PVE builder spells it explicitly.
        old['param'].setdefault('only_rec',False)
        old['param']['model']='pve_navigation'
        new['param'].setdefault('only_rec',False)
        assert new==old,(name,old,new)
    assert graph['玩法_navigation_revive']['recognition']['param']['roi']==[280,180,900,515]


@pytest.mark.parametrize('name,target',MAPPING.items())
@pytest.mark.parametrize('value',[True,None,1])
def test_scoped_guard_raw_hit_or_execution_failure_stops_before_action(name,target,value):
    s,f,p,j,ledger=solo();seen=[]
    def reco(node,image):
        seen.append(node)
        return SimpleNamespace(hit=value if node=='玩法_'+target else False,box=None)
    f.recognize=reco;f.capture()
    with pytest.raises(FlowStopped):f._three_v_three_safe()
    assert '玩法_'+target in seen and not s.calls and not j.receipts


def test_scoped_guards_recompute_all_negatives_after_each_capture():
    s,f,p,j,ledger=solo();seen=[]
    def reco(node,image):
        seen.append(node);return SimpleNamespace(hit=False,box=None)
    f.recognize=reco
    for _ in range(2):
        f.capture();assert f._three_v_three_safe()=='safe';assert f._three_v_three_safe()=='safe'
    assert seen==['玩法_'+MAPPING[name] for name in (
        'friend_overlay','pause_dialog','navigation_revive','unknown_dialog')]*2
    assert all('玩法_'+name not in seen for name in MAPPING)


def test_fresh_action_still_rejects_slow_scoped_analysis():
    s,f,p,j,ledger=solo();s.scene='match';reco=f.recognize
    def slow(node,image):
        if node=='玩法_'+MAPPING['navigation_revive']:s.clock+=1.71
        return reco(node,image)
    f.recognize=slow
    with pytest.raises(StalePreAction):
        f.act('3v3_join',('3v3_selected_beginner',),priority_guard=(f._three_v_three_safe,'safe'))
    assert not s.calls and not f.starts and not ledger.snapshot()['actions']
