"""Three preparation labels use tiny; dimmed level titles retain default OCR."""
from pathlib import Path
from copy import deepcopy
import sys

import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from pve_graphs import pve_graphs
from test_gameplay_visuals import native as base_native,frame,in_native_context

SOURCE=ROOT/'.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46'
LEAVES={
    'prepare_loadout_expanded':([610,440,390,32],r'Lv[.]?\d+'),
    'prepare_lobby_title':([82,0,210,85],r'^备战副本$'),
    'prepare_challenge_text':([1028,415,122,57],r'^挑战$'),
    'prepare_title_逃离森林':([235,108,260,54],r'^逃离森林$'),
}
MIGRATED=('prepare_loadout_expanded','prepare_lobby_title','prepare_challenge_text')


@pytest.fixture(scope='module')
def graph():return pve_graphs(SOURCE)['公共周常']


@pytest.mark.parametrize('name',LEAVES)
def test_preparation_leaves_keep_exact_roi_text_confidence_and_detection(graph,name):
    roi,text=LEAVES[name]
    params=dict(roi=roi,expected=[text],threshold=.8,only_rec=False)
    if name in MIGRATED:params['model']='pve_navigation'
    assert graph['玩法_'+name]['recognition']=={
        'type':'OCR','param':params}


def test_progress_and_all_level_labels_stay_on_the_original_model(graph):
    migrated={name for name,node in graph.items() if name.startswith('玩法_prepare_')
        and node.get('recognition',{}).get('param',{}).get('model')}
    assert migrated=={'玩法_'+name for name in MIGRATED}
    assert graph['玩法_prepare_progress']['recognition']=={'type':'OCR','param':dict(
        roi=[155,418,280,48],expected=[r'^个人累计进度[:：]\d+$'],threshold=.8,only_rec=False)}
    assert graph['玩法_prepare_progress_value']['recognition']=={'type':'OCR','param':dict(
        roi=[328,425,100,30],expected=[r'^\d{1,6}$'],threshold=.8,only_rec=True)}
    for level in ('拯救神木','逃离森林','消灭蝙蝠','收集金币','消灭河豚','收集礼带','切西瓜','守护春日'):
        title=r'^(?:守护春日|守护春日祭)$' if level=='守护春日' else '^'+level+'$'
        if level=='收集礼带':title=r'^收集礼[带帶]$'
        assert graph['玩法_prepare_title_'+level]['recognition']=={'type':'OCR','param':dict(
            roi=[235,108,260,54],expected=[title],threshold=.8,only_rec=False)}


def test_collapse_keeps_all_page_layout_and_count_proofs_with_the_same_action_box(graph):
    assert graph['玩法_prepare_loadout_collapse']['recognition']=={'type':'And','param':dict(
        all_of=['玩法_prepare_lobby','玩法_prepare_loadout_expanded','玩法_prepare_loadout_collapse_box'],box_index=2)}
    assert graph['玩法_prepare_lobby']['recognition']=={'type':'And','param':dict(
        all_of=['玩法_prepare_lobby_title','玩法_prepare_progress','玩法_prepare_challenge_text'],box_index=0)}
    assert graph['玩法_prepare_loadout_collapse_box']['recognition']=={'type':'DirectHit','param':dict(roi=[591,426,19,33])}
    assert graph['玩法_pve_navigation_guard']['recognition']=={'type':'Or','param':dict(any_of=[
        '玩法_pve_navigation_friend_overlay','玩法_pve_navigation_pause_dialog',
        '玩法_pve_navigation_unknown_dialog','玩法_pve_navigation_pve_revive','玩法_relay_selector'])}


@pytest.fixture(scope='module')
def collapse_native(base_native,tmp_path_factory,graph):
    import json
    from ninja_daily.runtime import bounded
    bundle=tmp_path_factory.mktemp('prepare-positive-model')
    (bundle/'pipeline').mkdir()
    native_graph=deepcopy(graph)
    # Maa merges bundles. Explicitly apply this source default so an older
    # packaged X4 model cannot leak into the rollback candidate's native test.
    title='玩法_prepare_title_逃离森林'
    native_graph[title]['recognition']['param'].setdefault('model','')
    (bundle/'pipeline/prepare.json').write_text(json.dumps(native_graph,ensure_ascii=False),encoding='utf8')
    assert base_native.resource.use_cpu()
    bounded(base_native.resource.post_bundle(bundle),15)
    assert base_native.resource.get_node_data(title)['recognition']['param']['model']==graph[title]['recognition']['param'].get('model','')
    return base_native


@pytest.mark.parametrize('file,expanded,forest,lobby,challenge',[
    ('goal_family_readonly_diagnostic.png',True,True,True,True),
    ('prepare_second_level.png',True,True,True,True),
    ('prepare_levels.png',True,False,True,True),
    ('prepare_third_level.png',False,False,True,True),
    ('goal_family_reward_stopped.png',False,False,True,True),
    ('prepare_rewards.png',False,False,True,True),
    ('goal_first_reward_diagnostic.png',False,False,False,False),
    ('prepare_live2.png',False,False,False,False),
    ('shop_d_dialog.png',False,False,False,False),
    ('expanded_arena_fix9_paused.png',False,False,False,False),
    ('goal_black_frame_live2.png',False,False,False,False),
])
def test_native_exact_four_leaf_truths(collapse_native,file,expanded,forest,lobby,challenge):
    image=frame(file)
    def check(reco):
        for name,expected in [('prepare_loadout_expanded',expanded),('prepare_title_逃离森林',forest),
                              ('prepare_lobby_title',lobby),('prepare_challenge_text',challenge)]:
            actual=reco('玩法_'+name,image)
            assert type(actual.hit) is bool and actual.hit==expected,(file,name,actual.raw_detail)
    in_native_context(collapse_native,image,check)


def test_native_forest_title_remains_whole_on_recorded_dimmed_reward_panel(collapse_native,graph):
    from ninja_daily.pve_modes import PveFlow
    image=frame('goal_family_forest_x4_diagnostic.png')
    class Session:
        def ready(self,*args):pass
        def capture(self):return image
        def click(self,*args):raise AssertionError('read-only title proof must not click')
        def swipe(self,*args):raise AssertionError('read-only title proof must not swipe')
    def check(reco):
        flow=PveFlow(Session(),reco,pause=lambda:None)
        flow.capture();flow.require('prepare_reward_panel','prepare_title_逃离森林')
        assert flow.text('prepare_title_逃离森林')=='逃离森林'
        masked=image.copy()
        x,y,w,h=graph['玩法_prepare_title_逃离森林']['recognition']['param']['roi']
        masked[y:y+h,x:x+w]=0
        assert not reco('玩法_prepare_title_逃离森林',masked).hit
    in_native_context(collapse_native,image,check)


def fresh_collapse(reco,image,*,original=False,expired=False):
    import time
    from ninja_daily.pve_modes import PveFlow
    override={'玩法_'+name:{'recognition':{'param':{'model':''}}} for name in LEAVES} if original else None
    class Session:
        calls=0;offset=0
        def ready(self,*args):
            if expired:self.offset+=1.71
        def capture(self):return image
        def click(self,*args):self.calls+=1;return True
        def swipe(self,*args):raise AssertionError('no swipe')
        def pause(self):self.offset+=7  # End retry window after first failed proof; no rescan of an identical fixture.
    session=Session()
    def recognize(name,current):return reco(name,current,override) if override is not None else reco(name,current)
    flow=PveFlow(session,recognize,pause=session.pause,now=lambda:time.monotonic()+session.offset)
    started= time.monotonic();error=None
    try:flow.act('prepare_loadout_collapse',('prepare_lobby','prepare_title_逃离森林','prepare_loadout_expanded'))
    except Exception as caught:error=caught
    return session.calls,error,time.monotonic()-started


@pytest.mark.parametrize('file',['goal_family_readonly_diagnostic.png','prepare_second_level.png'])
def test_native_full_fresh_collapse_keeps_all_proofs(collapse_native,file):
    image=frame(file)
    def check(reco):
        timings=[]
        for original in (True,False,False,True):
            calls,error,elapsed=fresh_collapse(reco,image,original=original)
            assert error is None and calls==1 and elapsed<1.7,(original,elapsed,error)
            timings.append((original,round(elapsed,3)))
        print('fresh_collapse',file,timings,flush=True)
    in_native_context(collapse_native,image,check)


@pytest.mark.parametrize('field',[*LEAVES,'prepare_progress'])
def test_native_collapse_requires_every_original_field(collapse_native,graph,field):
    image=frame('goal_family_readonly_diagnostic.png');x,y,w,h=graph['玩法_'+field]['recognition']['param']['roi']
    image[y:y+h,x:x+w]=0
    def check(reco):
        assert not reco('玩法_'+field,image).hit,field
        for original in (True,False):
            calls,error,_=fresh_collapse(reco,image,original=original)
            assert calls==0 and error is not None,(field,original)
    in_native_context(collapse_native,image,check)


@pytest.mark.parametrize('file',[
    'prepare_levels.png','prepare_third_level.png','prepare_rewards.png',
    'goal_first_reward_diagnostic.png','shop_d_dialog.png','expanded_arena_fix9_paused.png','goal_black_frame_live2.png',
])
def test_native_collapse_rejects_other_level_reward_and_danger_pages(collapse_native,file):
    image=frame(file)
    def check(reco):
        calls,error,_=fresh_collapse(reco,image)
        assert calls==0 and error is not None,file
    in_native_context(collapse_native,image,check)


def test_native_collapse_does_not_extend_the_original_fresh_limit(collapse_native):
    from ninja_daily.visual_flow import StalePreAction
    image=frame('goal_family_readonly_diagnostic.png')
    def check(reco):
        calls,error,_=fresh_collapse(reco,image,expired=True)
        assert calls==0 and isinstance(error,StalePreAction)
    in_native_context(collapse_native,image,check)
