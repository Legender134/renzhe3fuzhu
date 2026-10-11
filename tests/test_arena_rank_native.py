"""Recorded ranking states, with host-only acknowledgements for integration."""
import json
import shutil
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_gameplay_visuals import native as base_native, frame, in_native_context

ROOT=Path(__file__).resolve().parents[1]
FILES={state:'goal_arena_rank_sample_'+suffix+'.png' for state,suffix in
       [('lobby','lobby'),('modal','reward'),('reward','claim'),('cooldown','after')]}


@pytest.fixture(scope='module')
def graph():
    import sys
    sys.path.insert(0,str(ROOT/'scripts'))
    from arena_rank_graphs import arena_rank_graphs
    return arena_rank_graphs()['竞技场排名奖励']


@pytest.fixture(scope='module')
def native(base_native,tmp_path_factory,graph):
    from ninja_daily.runtime import bounded
    bundle=tmp_path_factory.mktemp('arena-rank-source')
    (bundle/'pipeline').mkdir();(bundle/'image').mkdir()
    for name in ('local-arena-challenge-title.png','local-arena-quiz-label.png','local-arena-challenge-title-reward.png'):
        shutil.copyfile(ROOT/'vendor/mr3a/resource/image'/name,bundle/'image'/name)
    (bundle/'pipeline/arena-rank.json').write_text(json.dumps(graph,ensure_ascii=False),'utf8')
    assert base_native.resource.use_cpu()
    bounded(base_native.resource.post_bundle(bundle),15)
    return base_native


def test_native_ranking_four_actual_states(native):
    images={state:frame(file) for state,file in FILES.items()}
    wanted={
        'lobby':('page','label','claim_text','claimable'),
        'modal':('modal_source','modal_title','modal_rank','modal_weekday','modal_row_amount','modal_total_text','modal_total_amount','modal'),
        'reward':('reward_source','reward_title','reward_name','reward_amount','confirm','reward'),
        'cooldown':('page','label','cooldown_amount','cooldown_timer','cooldown'),
    }
    def check(reco):
        failures=[]
        for state,names in wanted.items():
            for name in names:
                result=reco('玩法_arena_rank_'+name,images[state])
                print(json.dumps(dict(state=state,node=name,hit=result.hit,raw=result.raw_detail),ensure_ascii=False),flush=True)
                if not result.hit:failures.append((state,name))
        assert not failures,failures
        assert not reco('玩法_arena_rank_claimable',images['cooldown']).hit
        assert not reco('玩法_arena_rank_cooldown',images['lobby']).hit
    in_native_context(native,images['lobby'],check)


@pytest.mark.parametrize('state,node', [
    ('modal','arena_quiz'),('modal','arena_shop'),('modal','modal_rank'),
    ('modal','modal_weekday'),('modal','modal_row_amount'),('modal','modal_total_amount'),
    ('reward','challenge_title'),('reward','reward_name'),('reward','reward_amount'),
])
def test_native_missing_identity_or_amount_never_authorizes(native,graph,state,node):
    image=frame(FILES[state])
    x,y,w,h=graph['玩法_arena_rank_'+node]['recognition']['param']['roi']
    image[y:y+h,x:x+w]=0  # Explicit synthetic missing-field negative.
    def operation(reco):
        assert not reco('玩法_arena_rank_'+state,image).hit
    in_native_context(native,image,operation)


@pytest.mark.parametrize('fade_frames',[0,2])
def test_native_complete_rank_chain_fake_ack_real_receipt(native,tmp_path,fade_frames):
    from ninja_daily.arena_rank import claim
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.journal import Journal
    from ninja_daily.visual_flow import GuardedVisualFlow
    images=[frame(FILES[state]) for state in ('lobby','modal','reward','cooldown')]
    def operation(reco):
        class Session:
            def __init__(self):
                self.index=0;self.calls=[];self.fade=fade_frames
                self.deadline=time.monotonic()+15
            def ready(self,*args):
                assert time.monotonic()<self.deadline
            def capture(self):
                if self.index==3 and self.fade:
                    self.fade-=1
                    return images[2]
                return images[self.index]
            def click(self,x,y):
                rois=[(718,423,156,40),(683,550,123,66),(601,626,78,43)]
                assert self.index<3
                rx,ry,rw,rh=rois[self.index]
                assert rx<=x<rx+rw and ry<=y<ry+rh
                self.calls.append((self.index,x,y));self.index+=1
                return True
            def block_gestures(self,reason):
                raise RuntimeError(reason)
        session=Session()
        journal=Journal(tmp_path/'journal');journal.start_run({'tasks':['arena']})
        context=GuardedContext(SimpleNamespace(run_recognition=reco),session)
        flow=GuardedVisualFlow(session,context.run_recognition,journal=journal,pause=lambda:None)
        ages=[]
        original_fresh=flow.fresh_ready
        def fresh(*args,**kwargs):
            result=original_fresh(*args,**kwargs)
            ages.append(dict(frame=session.index,pre_action=kwargs.get('pre_action',False),
                             seconds=flow.now()-flow.captured_at))
            return result
        flow.fresh_ready=fresh
        result=claim(flow)
        assert result['success'] and result['claimed']
        assert result['rank']==38 and result['weekday']=='周二' and result['amount']==1515
        assert result['items']==[{'name':'竞技币','quantity':1515}]
        assert result['after']['state']=='cooldown' and result['after']['amount']==1510
        assert len(session.calls)==3 and len(journal.data['receipts'])==1
        action_ages=[row['seconds'] for row in ages if row['pre_action']]
        assert len(action_ages)==3 and all(age<1.7 for age in action_ages)
        assert claim(flow)['claimed'] is False
        assert len(session.calls)==3 and len(journal.data['receipts'])==1
        print('actual-rank-frame-chain-fake-ACK-only',json.dumps(
            dict(calls=session.calls,result=result,action_ages=action_ages),ensure_ascii=False))
    in_native_context(native,images[0],operation)
