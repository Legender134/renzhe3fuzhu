"""Arena return must use deployed recognition nodes, with fresh page proof."""
from types import SimpleNamespace
import pytest
from test_arena_entry_layout import SOURCE
from gameplay_graphs import gameplay_graphs
from pve_graphs import pve_graphs
from ninja_daily.visual_flow import FlowStopped, MissingProof, StalePreAction
from test_duel_modes import make


def strict_arena():
    s,f,p,j,ledger=make('arena')
    graph=gameplay_graphs(SOURCE)['扩展玩法']|pve_graphs(SOURCE)['公共周常']
    original=f.recognize
    def recognize(name,image):
        # Real missing pipeline entries have no boolean recognition result.
        return original(name,image) if name in graph else None
    f.recognize=recognize
    return s,f,p,j,ledger


def test_complete_arena_route_uses_deployed_nodes_through_home():
    s,f,p,j,ledger=strict_arena()
    result=f.run(p)
    assert result['state']=='completed' and s.scene=='home'
    assert j.receipts==[dict(task='arena',image='score',label='settlement')]
    assert s.calls[-3:]==[('score','settlement_dismiss'),('arena','back'),('duel','back')]
    assert f.starts==f.completed==1 and len(ledger.snapshot()['actions'])==1


@pytest.mark.parametrize('scene,actions',[
    ('arena',[('arena','back'),('duel','back')]),
    ('prep',[('prep','back'),('arena','back'),('duel','back')]),
    ('duel',[('duel','back')]),
])
def test_arena_home_only_return_never_starts_or_reserves(scene,actions):
    s,f,p,j,ledger=strict_arena();s.scene=scene;s.transitions[('prep','back')]='arena'
    f.home('arena')
    assert s.scene=='home' and s.calls==actions
    assert f.starts==f.completed==0 and not j.receipts and not ledger.snapshot()['actions']


@pytest.mark.parametrize('problem',['unknown','invalid_result','changed_action_frame','stale_action_frame'])
def test_arena_home_missing_or_stale_page_proof_never_dispatches(problem):
    s,f,p,j,ledger=strict_arena();s.scene='arena';original=f.recognize
    captures=0;capture=s.capture
    def capture_frame():
        nonlocal captures
        captures+=1
        if problem=='changed_action_frame' and captures>=2:s.scene='unknown'
        return capture()
    def recognize(name,image):
        if name=='玩法_arena' and problem=='invalid_result':return SimpleNamespace(hit=1,box=[0,0,20,20])
        result=original(name,image)
        if name=='玩法_arena' and problem=='stale_action_frame' and captures>=2:s.clock+=1.71
        return result
    s.scenes['unknown']=set();s.capture=capture_frame;f.recognize=recognize
    if problem=='unknown':s.scene='unknown'
    with pytest.raises((FlowStopped,MissingProof,StalePreAction)):f.home('arena')
    assert not s.calls and not j.receipts and not ledger.snapshot()['actions']
