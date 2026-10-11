"""Only a currently proved first free blessing may be dispatched once."""
from types import SimpleNamespace
import importlib.util
from pathlib import Path
import pytest
from ninja_daily.visual_flow import FlowStopped


def finish(flow):
    try:return flow.run()
    except FlowStopped as error:return flow.result('checked_unverified',str(error))


def make(count='今日已祈福次数:0/5', start='panel'):
    from ninja_daily.family_blessing import FamilyBlessingFlow
    s=SimpleNamespace(scene=start,clock=0.,calls=[],captures=0,cancel=False,failure='')
    proofs={'panel':{'family_blessing_panel','family_blessing_title','family_blessing_count','family_blessing_free','family_blessing_button','family_blessing_back'},
            'unknown':set(),'family':{'family_home','family_blessing_wheel','family_return'},
            'home':{'home','home_family'},'player':{'family_home','family_blessing_player_overlay'}}
    boxes={};s.wheel=[300,430,50,56];s.matches=1
    def ready(*a):
        if s.cancel:raise RuntimeError('cancelled')
    def capture():s.captures+=1;ready();return s.scene
    def recognize(name,image):
        n=name.removeprefix('玩法_');hit=n in proofs[image]
        if n=='pve_navigation_guard':return SimpleNamespace(hit=False)
        box=s.wheel if n=='family_blessing_wheel' else [20+len(boxes)*10,10,8,8]
        box=boxes.setdefault(n,box) if n!='family_blessing_wheel' else box
        value=SimpleNamespace(box=box,score=.99,text=count if n=='family_blessing_count' else n)
        return SimpleNamespace(hit=hit,box=box if hit else None,filtered_results=[value]*s.matches if n=='family_blessing_wheel' else [value])
    def click(x,y):
        node='family_blessing_wheel' if [x,y]==[s.wheel[0]+25,s.wheel[1]+28] else next(n for n,b in boxes.items() if [x,y]==[b[0]+4,b[1]+4])
        s.calls.append((s.scene,node))
        s.scene={'home_family':'family','family_blessing_wheel':'panel','family_blessing_button':'unknown',
                 'family_blessing_back':'family','family_return':'home'}[node]
        return True
    def pause():s.clock+=.4
    s.ready=ready;s.capture=capture;s.click=click;s.pause=pause
    s.block_gestures=lambda reason:setattr(s,'failure',reason)
    s.recognize=recognize;s.proofs=proofs
    class Journal:
        def __init__(self):self.images=[]
        def record_diagnostic(self,image):self.images.append(image);return {'path':image+'.png','sha256':'f'*64}
        def record_receipt(self,*a):raise AssertionError('unknown reward cannot be a receipt')
    j=Journal();f=FamilyBlessingFlow(s,recognize,journal=j,pause=pause,now=lambda:s.clock)
    return s,f,j


def test_free_dispatch_once_then_unknown_reward_is_diagnostic_not_completion():
    s,f,j=make();r=finish(f)
    assert r['state']=='checked_unverified' and s.calls==[('panel','family_blessing_button')]
    assert f.attempted and j.images==['panel','unknown']
    assert not any(e.get('kind')=='reward' for e in r['evidence'])


@pytest.mark.parametrize('defect',['free','panel','button','bad_count','wrong_denominator','ambiguous_count','guard','none_guard','player','journal'])
def test_incomplete_first_free_proof_cannot_dispatch(defect):
    s,f,j=make()
    if defect in ('free','panel','button'):
        s.proofs['panel'].remove('family_blessing_'+defect)
        if defect=='panel':s.proofs['panel'].remove('family_blessing_title')
    elif defect in ('bad_count','wrong_denominator','ambiguous_count'):
        original=f.recognize
        def reco(n,i):
            d=original(n,i)
            if n=='玩法_family_blessing_count':
                d.filtered_results[0].text='今日已祈福次数:0/6' if defect=='wrong_denominator' else '今日已祈福次数:O/5'
                if defect=='ambiguous_count':d.filtered_results*=2
            return d
        f.recognize=reco
    elif defect in ('guard','none_guard'):
        original=f.recognize
        f.recognize=lambda n,i:SimpleNamespace(hit=True if defect=='guard' else None) if n=='玩法_pve_navigation_guard' else original(n,i)
    elif defect=='player':s.scene='player'
    else:f.journal=None
    r=finish(f);assert r['state']=='checked_unverified' and not s.calls and not f.attempted


@pytest.mark.parametrize('count',[1,5])
def test_used_first_free_returns_home_without_claim_or_receipt(count):
    s,f,j=make(f'今日已祈福次数:{count}/5');s.proofs['panel'].remove('family_blessing_free')
    assert f.run()['state']=='skipped' and s.scene=='home'
    assert s.calls==[('panel','family_blessing_back'),('family','family_return')]


def test_nonzero_count_with_free_label_is_conflicting_not_an_authorization():
    s,f,j=make('今日已祈福次数:1/5');assert finish(f)['state']=='checked_unverified' and not s.calls


def test_new_action_frame_must_still_be_free():
    s,f,j=make();original=s.capture
    def capture():
        if s.captures==1:s.proofs['panel'].remove('family_blessing_free')
        return original()
    s.capture=capture
    assert finish(f)['state']=='checked_unverified' and not s.calls and not f.attempted


def test_wheel_two_stable_frames_then_fresh_current_box_not_old_coordinates():
    s,f,j=make(start='family');s.wheel=[395,430,50,56]
    assert finish(f)['state']=='checked_unverified'
    assert s.calls==[('family','family_blessing_wheel'),('panel','family_blessing_button')]


@pytest.mark.parametrize('defect',['moving','multiple','missing','outside','fresh_move'])
def test_wheel_unknown_or_unstable_never_clicks(defect):
    s,f,j=make(start='family');original=s.capture
    if defect=='multiple':s.matches=2
    if defect=='missing':s.proofs['family'].remove('family_blessing_wheel')
    if defect=='outside':s.wheel=[500,430,50,56]
    def capture():
        if defect=='moving':s.wheel[0]+=8
        if defect=='fresh_move' and s.captures==3:s.wheel[0]+=20
        return original()
    s.capture=capture
    assert finish(f)['state']=='checked_unverified' and not s.calls and s.clock<=6.4


def test_uncertain_dispatch_is_latched_and_never_retried():
    s,f,j=make();s.click=lambda *a:False
    with pytest.raises(RuntimeError):f.run()
    assert f.attempted and s.failure
    assert finish(f)['state']=='checked_unverified'


def test_unknown_reward_raises_to_registered_callback_and_retains_diagnostic():
    s,f,j=make()
    with pytest.raises(FlowStopped,match='奖励界面'):f.run()
    assert any(e.get('kind')=='diagnostic' and e['path']=='unknown.png' for e in f.result('failed','reason')['evidence'])


def test_known_panel_animation_wait_is_bounded_without_second_blessing():
    s,f,j=make();original=s.click
    def click(*args):
        result=original(*args);s.scene='panel';return result
    s.click=click
    assert finish(f)['state']=='checked_unverified' and len(s.calls)==1
    assert 12<=s.clock<13 and f.attempted


def test_before_proof_storage_failure_cannot_dispatch():
    s,f,j=make()
    def broken(*a):raise OSError('storage failed')
    j.record_diagnostic=broken
    with pytest.raises(OSError,match='storage'):f.run()
    assert not s.calls and not f.attempted


@pytest.mark.parametrize('failure',['cancel','stale'])
def test_final_readiness_failure_cannot_dispatch_free_action(failure):
    s,f,j=make();original=s.ready
    def ready(gesture=False):
        if gesture:
            if failure=='cancel':s.cancel=True
            else:s.clock+=1.75
        original(gesture)
    s.ready=ready
    with pytest.raises(RuntimeError):f.run()
    assert not s.calls and not f.attempted


def composite_observer(flow):
    """Native And children are evaluations, not the flow's Python cache."""
    original=flow.recognize;calls=[]
    graph={'family_blessing_panel':('family_blessing_title','family_blessing_count'),
           'family_blessing_back':('family_blessing_panel',)}
    def reco(name,image):
        n=name.removeprefix('玩法_');calls.append(n)
        for child in graph.get(n,()):
            if not reco('玩法_'+child,image).hit:return SimpleNamespace(hit=False,box=None)
        return original(name,image)
    flow.recognize=reco
    return calls


def test_count_keeps_title_and_number_proof_without_decoding_number_twice():
    s,f,j=make();calls=composite_observer(f);f.capture()
    assert f.count()==0
    assert calls.count('family_blessing_title')==calls.count('family_blessing_count')==1


@pytest.mark.parametrize('loading',['loading_black','loading_text','loading_bottom_text'])
def test_navigation_wait_accepts_only_known_loading_then_target_without_gestures(loading):
    s,f,j=make(start='loading');s.proofs['loading']={loading}
    original=s.capture
    def capture():
        if s.captures==2:s.scene='family'
        return original()
    s.capture=capture
    f.wait_page('family_home',('home',))
    assert s.captures==3 and s.scene=='family' and not s.calls and not f.attempted


def test_navigation_loading_cannot_restart_the_original_wait_deadline():
    s,f,j=make(start='loading');s.proofs['loading']={'loading_black'}
    with pytest.raises(FlowStopped,match='超时'):f.wait_page('family_home',('home',),seconds=1)
    assert s.clock<=1.2+.0001 and not s.calls and not f.attempted


@pytest.mark.parametrize('guard',['pve_navigation_guard','family_blessing_player_overlay'])
@pytest.mark.parametrize('value',[True,None])
def test_navigation_known_loading_still_checks_dangers_and_guard_execution(guard,value):
    s,f,j=make(start='loading');s.proofs['loading']={'loading_black','family_home'}
    original=f.recognize
    f.recognize=lambda n,i:SimpleNamespace(hit=value) if n=='玩法_'+guard else original(n,i)
    with pytest.raises(FlowStopped,match='弹窗或安全'):f.wait_page('family_home',('home',))
    assert s.captures==1 and s.clock==0 and not s.calls


@pytest.mark.parametrize('state',['unknown','cancel','missing_loading_result'])
def test_navigation_loading_does_not_accept_unknown_or_execution_failure(state):
    s,f,j=make(start='unknown')
    if state=='cancel':s.cancel=True
    if state=='missing_loading_result':
        original=f.recognize
        f.recognize=lambda n,i:None if n=='玩法_loading_black' else original(n,i)
    with pytest.raises((FlowStopped,RuntimeError)):f.wait_page('family_home',('home',))
    assert s.clock<2.5 and not s.calls


def test_navigation_brief_unknown_animation_waits_for_complete_page_without_actions():
    s,f,j=make(start='unknown');original=s.capture
    def capture():
        if s.captures==3:s.scene='panel'
        return original()
    s.capture=capture
    f.wait_page('family_blessing_panel',('family_home',))
    assert s.scene=='panel' and 1<=s.clock<2 and not s.calls and not f.attempted


def test_navigation_unknown_grace_is_fixed_not_renewed_by_each_capture():
    s,f,j=make(start='unknown')
    with pytest.raises(FlowStopped):f.wait_page('family_blessing_panel',('family_home',))
    assert 2<=s.clock<2.5 and not s.calls


def test_navigation_unknown_grace_cannot_outlive_shorter_original_deadline():
    s,f,j=make(start='unknown')
    with pytest.raises(FlowStopped):f.wait_page('family_blessing_panel',('family_home',),seconds=.5)
    assert s.clock<=.8+.0001 and not s.calls


def test_navigation_next_unknown_frame_danger_stops_before_target_even_during_grace():
    s,f,j=make(start='unknown');original=s.capture;reco=f.recognize
    def capture():
        if s.captures==1:s.scene='panel'
        return original()
    s.capture=capture
    f.recognize=lambda n,i:SimpleNamespace(hit=True) if i=='panel' and n=='玩法_pve_navigation_guard' else reco(n,i)
    with pytest.raises(FlowStopped,match='弹窗或安全'):f.wait_page('family_blessing_panel',('family_home',))
    assert s.captures==2 and s.clock==.4 and not s.calls


def test_back_target_reproves_panel_once_and_preserves_both_home_steps():
    s,f,j=make();calls=composite_observer(f)
    f.home()
    assert s.calls==[('panel','family_blessing_back'),('family','family_return')]
    assert calls.count('family_blessing_count')==1


@pytest.mark.parametrize('missing',['family_blessing_title','family_blessing_count'])
def test_count_and_back_both_refuse_a_missing_original_panel_leaf(missing):
    s,f,j=make();s.proofs['panel'].remove(missing);composite_observer(f);f.capture()
    with pytest.raises(FlowStopped):f.count()
    with pytest.raises(FlowStopped):f.home()
    assert not s.calls


def test_graph_uses_only_fixed_visual_leaves_and_no_generic_reward_click():
    path=Path(__file__).resolve().parents[1]/'scripts/family_blessing_graphs.py'
    assert path.exists(),'new graph missing'
    spec=importlib.util.spec_from_file_location('blessing_graph',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    g=m.family_blessing_graphs()['家族免费祈福']
    assert all(n['action']['type']=='DoNothing' and not n['next'] for k,n in g.items() if k.startswith('玩法_'))
    assert g['家族免费祈福entry']['action']['param']=={'custom_action':'FamilyBlessingFlow','custom_action_param':{'task':'family_blessing'}}
    reward=g['玩法_family_blessing_reward']['recognition']['param']
    assert reward=={'all_of':['玩法_family_blessing_'+n for n in ('reward_family_title','count_one','reward_title',
        'reward_currency','reward_amount','reward_confirm_text')],'box_index':5}
    assert g['玩法_family_blessing_reward_confirm']['recognition']['param']['all_of']==['玩法_family_blessing_reward']
    assert not g['玩法_family_blessing_title']['recognition']['param'].get('only_rec',False)
    assert g['玩法_family_blessing_reward_family_title']['recognition']['param']=={
        'roi':[100,5,270,90],'expected':['^家族祈福$'],'threshold':.8,'only_rec':True}
    wheel=g['玩法_family_blessing_wheel']['recognition']['param']
    assert wheel['template']==['家族祈福转盘.png'] and wheel['roi']==[240,405,245,150]
    assert g['玩法_family_blessing_panel']['recognition']['param']['all_of']==[
        '玩法_family_blessing_title','玩法_family_blessing_count']
    assert '玩法_family_blessing_panel' in g['玩法_family_blessing_back']['recognition']['param']['all_of']


@pytest.mark.parametrize('blue,info,outfit',[
    (False,False,False),(False,False,True),(False,True,False),(False,True,True),
    (True,False,False),(True,False,True),(True,True,False),(True,True,True)])
def test_player_overlay_checks_cheap_blue_first_preserving_truth_and_info_box(blue,info,outfit):
    path=Path(__file__).resolve().parents[1]/'scripts/family_blessing_graphs.py'
    spec=importlib.util.spec_from_file_location('blessing_overlay',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    g=m.family_blessing_graphs()['家族免费祈福']
    node=g['玩法_family_blessing_player_overlay']['recognition']['param']
    observations={'玩法_family_blessing_player_blue':(blue,[200,180,700,350]),
                  '玩法_family_blessing_player_info':(info,[143,76,100,30]),
                  '玩法_family_blessing_player_outfit':(outfit,[362,76,55,31])}
    visited=[];boxes=[];hit=True
    for name in node['all_of']:
        visited.append(name);ok,box=observations[name]
        if not ok:hit=False;break
        boxes.append(box)
    assert hit==(blue and info and outfit)
    if hit:assert boxes[node['box_index']]==[143,76,100,30]
    if not blue:assert visited==['玩法_family_blessing_player_blue']
