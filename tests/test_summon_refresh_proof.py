"""Refresh keeps complete eligibility while avoiding duplicate lobby decoding."""
from collections import Counter
from itertools import product
from types import SimpleNamespace
import pytest
from test_weekly_summon_current import graph
from test_weekly_summon_join_proof import evaluate


def inputs(grade):
    other='SS+' if grade=='S' else 'S'
    auth=('summon_lobby','summon_unlocked','filter_'+grade+'_on','filter_'+other+'_off')
    leaves=('summon_title','summon_owned','summon_empty_text','summon_join_available',
            'filter_label_'+grade,'filter_dark_'+grade,'filter_label_'+other,
            'filter_light_'+other,'summon_refresh_text')
    return auth,leaves


def verify_equivalence(graph,grade):
    auth,leaves=inputs(grade)
    for bits in product((False,True),repeat=len(leaves)):
        state=dict(zip(leaves,bits))
        original=all(evaluate(graph,n,state) for n in (*auth,'summon_refresh'))
        assert evaluate(graph,'summon_refresh_'+grade,state)==original,state


@pytest.mark.parametrize('grade',['S','SS+'])
def test_complete_old_refresh_authorization_is_preserved(graph,grade):
    verify_equivalence(graph,grade)
    auth,leaves=inputs(grade);reads=Counter()
    assert evaluate(graph,'summon_refresh_'+grade,dict.fromkeys(leaves,True),reads)
    assert reads['summon_title']==reads['summon_owned']==reads['summon_refresh_text']==1
    node=graph['玩法_summon_refresh_'+grade]
    assert node['recognition']['param']['all_of'][-1]=='玩法_summon_refresh_text'
    assert node['recognition']['param']['box_index']==6


@pytest.mark.parametrize('failure',['none','danger','stale','cancel','missing_filter'])
def test_actual_action_has_fresh_proofs_and_no_gesture_on_failure(graph,failure):
    from ninja_daily.pve_modes import PveFlow
    from ninja_daily.visual_flow import FlowStopped
    auth,leaves=inputs('S');state=dict.fromkeys(leaves,True)
    clock=[0.];captures=[0];calls=[];trace=[]
    if failure=='missing_filter':state['filter_light_SS+']=False
    class Session:
        def ready(self,gesture=False):
            if failure=='cancel' and captures[0]:raise RuntimeError('cancelled')
        def capture(self):captures[0]+=1;clock[0]+=.08;return object()
        def click(self,x,y):calls.append((x,y));return True
        def block_gestures(self,reason):raise AssertionError(reason)
    def recognize(full,image):
        name=full.removeprefix('玩法_');trace.append(name)
        if name=='pve_navigation_guard':clock[0]+=.65;hit=failure=='danger'
        else:
            reads=Counter();hit=evaluate(graph,name,state,reads)
            clock[0]+=sum(.08*n for _,n in reads.items())
            if failure=='stale':clock[0]+=2
        return SimpleNamespace(hit=hit,box=[1065,140,160,60] if hit else None)
    f=PveFlow(Session(),recognize,pause=lambda:None,now=lambda:clock[0])
    if failure=='none':
        assert f.act('summon_refresh_S',auth)
        assert calls==[(1145,170)] and captures[0]==1 and clock[0]<1.7
        assert trace==['pve_navigation_guard','summon_refresh_S']
    else:
        with pytest.raises((FlowStopped,RuntimeError)):f.act('summon_refresh_S',auth)
        assert not calls