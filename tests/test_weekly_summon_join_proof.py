"""S join preserves complete proofs while evaluating lobby once."""
from collections import Counter
from itertools import product
from types import SimpleNamespace

import pytest

from test_weekly_summon_current import graph

TARGET='summon_join_summon_S'
AUTH=('summon_lobby','summon_row_summon_S','summon_unlocked','filter_S_on','filter_SS+_off')
CHILDREN=('summon_row_summon_S','summon_available','filter_label_S','filter_dark_S',
          'filter_label_SS+','filter_light_SS+','summon_plus')
LEAVES=('summon_title','summon_owned','summon_grade_S','summon_public_size','summon_plus',
        'summon_empty_text','summon_join_available','filter_label_S','filter_dark_S',
        'filter_label_SS+','filter_light_SS+')
MANDATORY=tuple(n for n in LEAVES if n not in ('summon_empty_text','summon_join_available'))


def evaluate(graph,name,observed,reads=None):
    spec=graph['玩法_'+name]['recognition'];kind=spec['type'];param=spec.get('param',{})
    if kind in ('And','Or'):
        values=(evaluate(graph,n.removeprefix('玩法_'),observed,reads)
                for n in param['all_of' if kind=='And' else 'any_of'])
        return all(values) if kind=='And' else any(values)
    if reads is not None:reads[name]+=1
    return bool(observed.get(name,False))


def populated():return {n:n!='summon_empty_text' for n in LEAVES}


def test_s_target_is_complete_and_uses_the_original_plus_box(graph):
    node=graph['玩法_'+TARGET]
    assert node['recognition']==dict(type='And',param=dict(
        all_of=['玩法_'+n for n in CHILDREN],box_index=6))
    assert node['action']=={'type':'DoNothing'} and node['next']==node['on_error']==[]


def test_s_target_is_equivalent_to_every_original_authorizer_for_all_leaf_states(graph):
    for bits in product((False,True),repeat=len(LEAVES)):
        state=dict(zip(LEAVES,bits))
        original=all(evaluate(graph,n,state) for n in AUTH) and state['summon_plus']
        assert evaluate(graph,TARGET,state)==original,state


@pytest.mark.parametrize('leaf',MANDATORY)
def test_each_independent_original_leaf_remains_mandatory(graph,leaf):
    state=populated();state[leaf]=False
    assert not evaluate(graph,TARGET,state),leaf


@pytest.mark.parametrize('empty,decoration',[(False,False),(False,True),(True,False),(True,True)])
def test_original_availability_or_keeps_both_branches(graph,empty,decoration):
    state=populated();state.update(summon_empty_text=empty,summon_join_available=decoration)
    assert evaluate(graph,TARGET,state)==(empty or decoration)


def test_successful_target_reads_title_and_owned_once_without_removing_filter_or_row_leaves(graph):
    reads=Counter()
    assert evaluate(graph,TARGET,populated(),reads)
    assert reads['summon_title']==reads['summon_owned']==1
    assert all(reads[n]>=1 for n in LEAVES)
    assert reads['summon_plus']==2  # Original row proof plus the original target box.


def test_only_s_join_gets_exact_entailments_and_ssplus_target_is_unchanged(graph):
    from ninja_daily.pve_modes import NAVIGATION_ENTAILMENTS
    assert NAVIGATION_ENTAILMENTS[TARGET]==AUTH
    assert 'summon_join_summon_SS+' not in NAVIGATION_ENTAILMENTS
    assert graph['玩法_summon_join_summon_SS+']['recognition']==dict(type='And',param=dict(
        all_of=['玩法_summon_plus'],box_index=0))


@pytest.mark.parametrize('scenario',['success','target_missing','reward_changed','danger','stale','cancel','deadline'])
def test_actual_flow_keeps_guard_dynamic_count_and_freshness_with_factored_target(graph,scenario):
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.pve_modes import PveFlow
    from ninja_daily.visual_flow import FlowStopped,StalePreAction
    clock=[0.];captured=[0];calls=[];trace=[];leaf_reads=[]
    state=populated()
    if scenario=='target_missing':state['summon_public_size']=False
    class Session:
        def ready(self,gesture=False):
            if scenario=='cancel' and captured[0]:raise RuntimeError('cancelled')
            if scenario=='deadline' and clock[0]>=.04:raise RuntimeError('session deadline')
            if gesture and clock[0]-self.frame_at>2:raise RuntimeError('session stale')
        def capture(self):
            self.ready();captured[0]+=1;self.frame_at=clock[0];clock[0]+=.05
            return object()
        def click(self,x,y):self.ready(True);calls.append((x,y));return True
        def block_gestures(self,reason):raise AssertionError(reason)
    def recognize(full_name,image):
        name=full_name.removeprefix('玩法_');trace.append((captured[0],name))
        if name=='pve_navigation_guard':clock[0]+=.60;hit=scenario=='danger'
        elif name=='summon_S_count':
            clock[0]+=.03+(1.71 if scenario=='stale' else 0)
            return SimpleNamespace(hit=True,box=(352,154,20,35),
                filtered_results=[SimpleNamespace(text='6' if scenario=='reward_changed' else '7')])
        else:
            reads=Counter();hit=evaluate(graph,name,state,reads);leaf_reads.append((captured[0],reads))
            costs={'summon_title':.08,'summon_owned':.08,'summon_grade_S':.05,
                   'summon_public_size':.05,'summon_empty_text':.10,'summon_join_available':.05,
                   'filter_label_SS+':.05}
            clock[0]+=sum(costs.get(n,0)*count for n,count in reads.items())
        return SimpleNamespace(hit=hit,box=(367,270,62,65) if hit else None)
    session=Session();context=GuardedContext(SimpleNamespace(run_recognition=recognize),session)
    flow=PveFlow(session,context.run_recognition,pause=lambda:None,now=lambda:clock[0])
    if scenario=='success':
        assert flow.act(TARGET,AUTH,text_guard=('summon_S_count','7'))
        assert calls==[(398,302)] and captured[0]==1
        assert trace==[(1,n) for n in ('pve_navigation_guard',TARGET,'summon_S_count')]
        reads=sum((counter for _,counter in leaf_reads),Counter())
        assert reads['summon_title']==reads['summon_owned']==1
        assert clock[0]<=1.7
    else:
        expected=StalePreAction if scenario=='stale' else RuntimeError if scenario in ('cancel','deadline') else FlowStopped
        with pytest.raises(expected):flow.act(TARGET,AUTH,text_guard=('summon_S_count','7'))
        assert not calls
        if scenario in ('target_missing','stale'):
            assert captured[0]==3
            assert [n for _,n in trace].count(TARGET)==3
    assert flow.starts==flow.completed==0 and not flow.used and not flow.evidence
