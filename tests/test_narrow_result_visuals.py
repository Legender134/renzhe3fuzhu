"""Recorded narrow loss pages: intermediate notices never imply a receipt."""
import json
import shutil
import sys
import time
from pathlib import Path
from types import SimpleNamespace
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from gameplay_graphs import gameplay_graphs
from test_gameplay_visuals import native as base_native,frame,in_native_context

SOURCE=ROOT/'.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46'
TARGETS=('narrow_defeat_notice','narrow_progress_result','narrow_defeat_settlement')
PAGES=('goal_narrow_ready_current.png','goal_narrow_result_progress_stable.png',
       'goal_narrow_final_result_stable.png')


@pytest.fixture(scope='module')
def graph():return gameplay_graphs(SOURCE)['扩展玩法']


def test_narrow_intermediates_are_readonly_and_final_has_exact_loss_damage_and_button(graph):
    for name in TARGETS:
        node=graph['玩法_'+name]
        assert node['action']=={'type':'DoNothing'} and node['next']==node['on_error']==[]
        assert node['recognition']['type']=='And'
    assert graph['玩法_narrow_settlement']['recognition']['param']['any_of']==[
        '玩法_narrow_legacy_settlement','玩法_narrow_defeat_settlement','玩法_narrow_victory_settlement']
    final=graph['玩法_narrow_defeat_settlement']['recognition']['param']
    assert final==dict(all_of=['玩法_'+n for n in ('narrow_final_confirm','narrow_friendly_defeat','narrow_enemy_victory',
        'narrow_friendly_damage','narrow_enemy_damage')],box_index=0)
    assert graph['玩法_narrow_defeat_dismiss']['recognition']['param']==dict(
        all_of=['玩法_narrow_defeat_settlement'],box_index=0)
    assert graph['玩法_narrow_dismiss']['recognition']['param']['any_of']==[
        '玩法_narrow_legacy_dismiss','玩法_narrow_defeat_dismiss','玩法_narrow_victory_dismiss']


@pytest.fixture(scope='module')
def native(base_native,tmp_path_factory,graph):
    from ninja_daily.runtime import bounded
    bundle=tmp_path_factory.mktemp('narrow-result-source');(bundle/'pipeline').mkdir()
    (bundle/'pipeline/current.json').write_text(json.dumps(graph,ensure_ascii=False),'utf8')
    (bundle/'image').mkdir()
    for slot in ('jump','drop','slide'):
        name='local-arena-'+slot+'-shape.png'
        shutil.copyfile(ROOT/'vendor/mr3a/resource/image'/name,bundle/'image'/name)
    assert base_native.resource.use_cpu()
    bounded(base_native.resource.post_bundle(bundle),15)
    assert base_native.resource.get_node_data('玩法_narrow_settlement')['recognition']['type']=='Or'
    return base_native


@pytest.mark.parametrize('file,expected',[
    (PAGES[0],0),('goal_narrow_failure_continue_research.png',1),(PAGES[1],1),
    ('goal_narrow_final_result_research.png',2),(PAGES[2],2),
    ('goal_narrow_post_result_stable.png',None),('expanded_arena_fix9_paused.png',None),
    ('shop_d_dialog.png',None),('goal_family_blessing_actual_reward_current.png',None)])
def test_native_recorded_result_pages_have_mutually_exclusive_meanings(native,file,expected):
    image=frame(file)
    def check(reco):
        for index,name in enumerate(TARGETS):
            result=reco('玩法_'+name,image)
            assert result.hit==(index==expected),(file,name,result.raw_detail)
        assert reco('玩法_narrow_settlement',image).hit==(expected==2)
        if expected==2:
            result=reco('玩法_narrow_dismiss',image)
            assert result.hit and list(result.box)==list(reco('玩法_narrow_final_confirm',image).box)
    in_native_context(native,image,check)


@pytest.mark.parametrize('index',[0,1,2])
def test_native_every_recorded_result_component_is_required(native,graph,index):
    image=frame(PAGES[index]);target='玩法_'+TARGETS[index]
    def check(reco):
        assert reco(target,image).hit
        for name in graph[target]['recognition']['param']['all_of']:
            x,y,w,h=graph[name]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=255 if name.endswith('_black') else 0
            assert not reco(target,masked).hit,name
    in_native_context(native,image,check)


def test_native_all_result_leaf_table(native,graph):
    rows=[]
    def check(reco):
        for file,target in zip(PAGES,TARGETS):
            image=frame(file)
            for name in graph['玩法_'+target]['recognition']['param']['all_of']:
                result=reco(name,image);rows.append(dict(file=file,node=name,hit=result.hit,raw=result.raw_detail))
            result=reco('玩法_'+target,image)
            rows.append(dict(file=file,node=target,hit=result.hit,raw=result.raw_detail))
        print('result-leaf-table',json.dumps(rows,ensure_ascii=False))
        assert all(row['hit'] for row in rows)
    in_native_context(native,frame(PAGES[0]),check)


def test_native_complete_fresh_result_chain_persists_only_final_and_dismisses_its_button(native,tmp_path):
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.combat import BattleFlow
    from ninja_daily.journal import Journal
    images=[frame(p) for p in (*PAGES,'goal_narrow_post_result_stable.png')]
    class Session:
        index=0;deadline=time.monotonic()+30;calls=[]
        def ready(self,*args):
            if time.monotonic()>=self.deadline:raise RuntimeError('deadline')
        def capture(self):return images[self.index]
        def click(self,x,y):
            self.calls.append((self.index,x,y));self.index+=1;return True
        def swipe(self,*a):raise AssertionError('result acknowledgments never swipe')
        def block_gestures(self,reason):raise AssertionError(reason)
    def check(reco):
        s=Session();context=GuardedContext(SimpleNamespace(run_recognition=reco),s)
        journal=Journal(tmp_path/'journal');journal.start_run({'tasks':['narrow']})
        flow=GameplayFlow(s,context.run_recognition,journal=journal,pause=lambda:None)
        battle=BattleFlow(flow)
        # Recognition/clicks are host fakes. The current-run HUD admission is
        # separately exercised in the behavioral caller tests, not inferred here.
        for image,target in zip(images,TARGETS):assert reco('玩法_'+target,image).hit,target
        elapsed=[];act=flow.act
        def timed(*a,**kw):
            start=time.monotonic();value=act(*a,**kw);elapsed.append((a[0],time.monotonic()-start));return value
        flow.act=timed
        assert battle._narrow_results(s.deadline,battle_seen=True)==2
        assert s.index==2 and len([e for e in flow.evidence if e.get('kind')=='settlement'])==1
        assert len(journal.data['receipts'])==1 and journal.data['receipts'][0]['label']=='settlement'
        battle.dismiss_narrow_result()
        assert s.index==3 and len(s.calls)==3
        assert reco('玩法_narrow_lobby',images[3]).hit
        print('fresh-result-chain',elapsed)
    in_native_context(native,images[0],check)
