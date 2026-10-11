"""Actual arena result pages; recorded screenshots are not device completion."""
import json
import re
import time
from types import SimpleNamespace
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

PAGES=('goal_arena_first_settlement.png','goal_arena_first_final_stable.png','goal_arena_first_score_page.png')
TARGETS=('arena_result_chest','arena_result_rank','arena_result_score')


@pytest.mark.parametrize('value,expected',[
    ('距离2135米',True),('距离 12 米',True),('距离•2135米',True),
    ('距离•米',False),('距离2135',False),('距离2135忍币',False),
    ('距离1•35米',False),('距离-2135米',False),('距离2135.5米',False)])
def test_distance_keeps_complete_label_integer_and_unit_with_only_recorded_separator(graph,value,expected):
    pattern=graph['玩法_arena_result_distance']['recognition']['param']['expected'][0]
    assert bool(re.fullmatch(pattern,value)) is expected


def test_result_graph_preserves_legacy_and_uses_distinct_complete_button_targets(graph):
    assert graph['玩法_arena_legacy_settlement']['recognition']['param']['all_of']==[
        '玩法_arena_score','玩法_arena_distance','玩法_arena_confirm']
    assert graph['玩法_arena_settlement']['recognition']['param']['any_of']==[
        '玩法_arena_result_score','玩法_arena_result_classic_score','玩法_arena_legacy_settlement']
    for name,target in zip(TARGETS,('arena_result_chest_confirm','arena_result_rank_confirm','arena_result_score_dismiss')):
        node=graph['玩法_'+name]
        assert node['action']=={'type':'DoNothing'} and node['next']==node['on_error']==[]
        proof=graph['玩法_arena_result_best_chest'] if name=='arena_result_chest' else node
        parts=proof['recognition']['param']['all_of']
        assert len(set(parts))==len(parts) and parts[0].endswith('_yellow')
        assert parts[proof['recognition']['param']['box_index']].endswith('_button')
        assert graph['玩法_'+target]['recognition']['param']==dict(all_of=['玩法_'+name],box_index=0)
    for field in ('total','highest','distance','coins'):
        param=graph['玩法_arena_result_'+field]['recognition']['param']
        assert param['only_rec'] is True and param['threshold']==.8
        assert '2644583' not in param['expected'][0]
    animation=graph['玩法_arena_result_rank_animation']
    assert animation['action']=={'type':'DoNothing'} and animation['next']==animation['on_error']==[]
    parts=animation['recognition']['param']['all_of']
    assert len(parts)==7 and parts[-1]=='玩法_arena_result_best_title'
    assert all(graph[p]['recognition']['type']=='ColorMatch' for p in parts[:-1])


def test_native_known_ranking_animation_full_layout_and_each_missing_component(native,graph):
    image=frame('goal_arena_first_final_result.png');target='玩法_arena_result_rank_animation'
    def check(reco):
        rows=[]
        for name in graph[target]['recognition']['param']['all_of']:
            result=reco(name,image);rows.append(dict(name=name,hit=result.hit,raw=result.raw_detail))
        print('arena-rank-animation-leaves',json.dumps(rows,ensure_ascii=False),flush=True)
        assert all(r['hit'] for r in rows)
        assert reco(target,image).hit
        for name in graph[target]['recognition']['param']['all_of']:
            x,y,w,h=graph[name]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=0
            assert not reco(target,masked).hit,name
        for file in (*PAGES,'goal_arena_first_manual_jump.png','shop_d_dialog.png',
                     'goal_narrow_final_result_stable.png'):
            assert not reco(target,frame(file)).hit,file
    in_native_context(native,image,check)


def test_native_arena_result_full_leaf_table_and_page_identity(native,graph):
    def check(reco):
        rows=[]
        for image_name,target in zip(PAGES,TARGETS):
            image=frame(image_name)
            proof=graph['玩法_arena_result_best_chest'] if target=='arena_result_chest' else graph['玩法_'+target]
            for name in proof['recognition']['param']['all_of']:
                result=reco(name,image);rows.append(dict(file=image_name,name=name,hit=result.hit,raw=result.raw_detail))
        print('arena-result-leaves',json.dumps(rows,ensure_ascii=False),flush=True)
        assert all(r['hit'] for r in rows)
        for i,image_name in enumerate(PAGES):
            for j,target in enumerate(TARGETS):
                result=reco('玩法_'+target,frame(image_name))
                assert result.hit==(i==j),(image_name,target,result.raw_detail)
        for image_name in ('goal_arena_first_final_result.png','goal_arena_first_manual_jump.png'):
            for target in TARGETS:assert not reco('玩法_'+target,frame(image_name)).hit,(image_name,target)
    in_native_context(native,frame(PAGES[0]),check)


def test_native_arena_each_component_mask_and_wrong_reward_pages_forbid_confirmation(native,graph):
    def check(reco):
        for image_name,target in zip(PAGES,TARGETS):
            image=frame(image_name);assert reco('玩法_'+target,image).hit
            proof=graph['玩法_arena_result_best_chest'] if target=='arena_result_chest' else graph['玩法_'+target]
            for name in proof['recognition']['param']['all_of']:
                x,y,w,h=graph[name]['recognition']['param']['roi']
                masked=image.copy();masked[y:y+h,x:x+w]=0
                assert not reco('玩法_'+target,masked).hit,(image_name,name)
                if target!='arena_result_score':
                    assert not reco('玩法_arena_result_score',masked).hit,(image_name,'underlay',name)
        for image_name in ('shop_d_dialog.png','goal_family_blessing_actual_reward_current.png',
                           'goal_narrow_final_result_stable.png'):
            for target in TARGETS:assert not reco('玩法_'+target,frame(image_name)).hit,(image_name,target)
    in_native_context(native,frame(PAGES[0]),check)


def test_native_full_registered_fresh_arena_chain_and_final_receipt(native,tmp_path):
    from ninja_daily.combat import BattleFlow
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.journal import Journal
    # The supplied back_lobby filename still contains a score frame. Use the
    # independently recorded lobby already used by the original native suite.
    images=[frame(n) for n in (*PAGES,'arena_stable.png')]
    class Session:
        def __init__(self):self.index=0;self.calls=[];self.deadline=time.monotonic()+35
        def ready(self,*a):
            if time.monotonic()>=self.deadline:raise RuntimeError('deadline')
        def capture(self):return images[self.index]
        def click(self,x,y):self.calls.append((self.index,x,y));self.index+=1;return True
        def block_gestures(self,r):raise RuntimeError(r)
    def check(reco):
        s=Session();journal=Journal(tmp_path/'journal');journal.start_run({'tasks':['arena']})
        context=GuardedContext(SimpleNamespace(run_recognition=reco),s)
        f=GameplayFlow(s,context.run_recognition,journal=journal,pause=lambda:None)
        b=BattleFlow(f);ages=[];fresh=f.fresh_ready
        def timed(*a,**kw):
            value=fresh(*a,**kw);ages.append(f.now()-f.captured_at);return value
        f.fresh_ready=timed
        # Enter through the real arena run scope (including its original
        # guard aliases). The earlier HUD is a supplied behavioral precondition
        # here; this recorded-page test does not pretend to play a live battle.
        b._run=lambda *a,**kw:b._arena_results(time.monotonic()+35,battle_seen=True)
        assert b.run('arena')==2
        assert [r['label'] for r in journal.data['receipts']]==['reward','settlement']
        b.finish_arena_result()
        assert s.index==3 and [r[0] for r in s.calls]==[0,1,2]
        assert len(journal.data['receipts'])==2
        print('arena-result-full-fresh',dict(ages=ages,calls=s.calls),flush=True)
    in_native_context(native,images[0],check)
