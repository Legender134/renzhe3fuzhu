"""Recorded weapon rings: exact RGB pixels plus unchanged action boundaries.

The small ColorMatch/And evaluator is a light diagnostic, not native Maa proof.
The corresponding native tests independently replay the same source graph.
"""
from types import SimpleNamespace
import numpy as np
import pytest
from test_arena_hud import SOURCE, gameplay_graphs
from test_gameplay_visuals import frame
from ninja_daily.callbacks import GuardedContext
from ninja_daily.visual_flow import GuardedVisualFlow, MissingPreActionProof, StalePreAction, FlowStopped

CD = 'goal_arena_low_result_fixed_observe_01.png'
READY = 'goal_arena_low_result_fixed_observe_02.png'
EARLY = 'goal_capped_arena_first_observe.png'
MIXED = 'goal_arena_first_passive_later.png'
ACTUAL = ((CD, (False, False)), (READY, (True, True)),
          (EARLY, (False, False)), (MIXED, (True, False)))
SIDES = ('left', 'right')
PARTS = ('top', 'bottom', 'left', 'right', 'inner_left', 'inner_right',
         'outside_left', 'outside_right')


@pytest.fixture(scope='module')
def graph():
    return gameplay_graphs(SOURCE)['扩展玩法']


def pixel_result(graph, image, name):
    """Only the three node types in the fixed readiness subtree are allowed."""
    node = graph[name]['recognition']; p = node['param']; kind = node['type']
    if kind == 'ColorMatch':
        x,y,w,h = p['roi']; rgb = image[y:y+h,x:x+w,::-1]
        selected = np.zeros((h,w),dtype=bool)
        for lower,upper in zip(p['lower'],p['upper']):
            selected |= ((rgb >= lower) & (rgb <= upper)).all(axis=2)
        hit = int(selected.sum()) >= p['count']; box = p['roi'] if hit else None
    elif kind == 'DirectHit':
        hit = True; box = p['roi']
    elif kind == 'And':
        parts = [pixel_result(graph,image,n) for n in p['all_of']]
        hit = all(r.hit for r in parts); box = parts[p.get('box_index',0)].box if hit else None
    else:
        raise AssertionError('Unexpected readiness node type: '+kind)
    return SimpleNamespace(hit=hit,box=box)


def ready(graph,image,side):
    return pixel_result(graph,image,'玩法_arena_weapon_'+side+'_ready').hit


def part_roi(graph,side,part):
    return graph['玩法_arena_weapon_'+side+'_ring_'+part]['recognition']['param']['roi']


@pytest.mark.parametrize('file,expected',ACTUAL)
def test_recorded_actual_ready_ring_is_distinct_from_countdown(graph,file,expected):
    image = frame(file)
    assert tuple(ready(graph,image,side) for side in SIDES) == expected


def test_arena_ring_does_not_change_global_readiness_or_click_boxes(graph):
    for side,x,box in [('left',339,[345,592,45,45]),('right',870,[878,592,45,45])]:
        assert graph['玩法_weapon_'+side+'_ready']['recognition'] == dict(type='ColorMatch',param=dict(
            roi=[x,580,65,65],lower=[[100,120,155]],upper=[[230,255,255]],count=1200,connected=False))
        key='玩法_arena_weapon_'+side+'_ready'
        assert graph[key+'_box']['recognition'] == dict(type='DirectHit',param=dict(roi=box))
        assert graph[key]['recognition']['param'] == dict(
            all_of=['玩法_arena_weapon_'+side+'_ring',key+'_box'],box_index=1)
        parts=graph['玩法_arena_weapon_'+side+'_ring']['recognition']['param']['all_of']
        assert parts == ['玩法_arena_weapon_'+side+'_ring_'+p for p in PARTS]
        for name in [key,*parts]:
            assert graph[name]['action']=={'type':'DoNothing'} and graph[name]['next']==[]


@pytest.mark.parametrize('side',SIDES)
@pytest.mark.parametrize('part',PARTS)
def test_each_same_slot_ring_or_dark_edge_is_required(graph,side,part):
    image=frame(READY);x,y,w,h=part_roi(graph,side,part)
    image[y:y+h,x:x+w] = 255 if part.startswith(('inner','outside')) else 0
    assert not ready(graph,image,side)
    assert ready(graph,image,'right' if side=='left' else 'left')


@pytest.mark.parametrize('value',[255,245,235])
def test_uniform_bright_background_cannot_replace_dark_inner_edges(graph,value):
    image=np.full((720,1280,3),value,dtype=np.uint8)
    assert not any(ready(graph,image,side) for side in SIDES)


def test_countdown_buttons_on_white_background_do_not_gain_a_ready_ring(graph):
    source=frame(CD);image=np.full_like(source,255)
    # Synthetic background perturbation, not a claimed actual ready sample.
    for dx in (0,520):
        image[584:672,336+dx:424+dx]=source[584:672,336+dx:424+dx]
    assert not any(ready(graph,image,side) for side in SIDES)


def attempt(graph,image,side,*,age=0,danger=False):
    s=SimpleNamespace(clock=0.,calls=[],deadline=20.)
    def ready_session(*a):pass
    def reco(name,picture):
        if name=='玩法_test_hud':return SimpleNamespace(hit=True,box=[1,1,1,1])
        result=pixel_result(graph,picture,name);s.clock+=age
        return result
    s.ready=ready_session;s.capture=lambda:image
    s.click=lambda *xy:s.calls.append(xy) or True
    s.block_gestures=lambda reason:None
    ctx=GuardedContext(SimpleNamespace(run_recognition=reco),s)
    f=GuardedVisualFlow(s,ctx.run_recognition,pause=lambda:None,now=lambda:s.clock)
    def guard():
        if danger:raise FlowStopped('known danger')
        return 'safe'
    try:
        f.act('arena_weapon_'+side+'_ready',('test_hud',),priority_guard=(guard,'safe'))
    except (MissingPreActionProof,StalePreAction,FlowStopped):pass
    return s.calls


@pytest.mark.parametrize('side',SIDES)
@pytest.mark.parametrize('part',PARTS)
def test_missing_same_slot_component_never_dispatches(graph,side,part):
    image=frame(READY);x,y,w,h=part_roi(graph,side,part)
    image[y:y+h,x:x+w]=255 if part.startswith(('inner','outside')) else 0
    assert attempt(graph,image,side)==[]


@pytest.mark.parametrize('file,side',[(CD,'left'),(CD,'right'),(EARLY,'left'),(EARLY,'right'),(MIXED,'right')])
def test_countdown_or_only_other_slot_ready_cannot_authorize_click(graph,file,side):
    assert attempt(graph,frame(file),side)==[]


@pytest.mark.parametrize('side',SIDES)
def test_complete_ring_never_bypasses_stale_or_danger_gate(graph,side):
    image=frame(READY)
    assert len(attempt(graph,image,side))==1
    assert attempt(graph,image,side,age=1.71)==[]
    assert attempt(graph,image,side,danger=True)==[]
