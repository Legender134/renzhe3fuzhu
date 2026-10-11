"""Real count images and guarded offline joins; fake ACKs are not device joins."""
from copy import deepcopy
from hashlib import sha256
import json
import time
from types import SimpleNamespace

import pytest

from test_gameplay_visuals import native,frame,in_native_context
from test_weekly_summon_current import ROOT,graph
from test_weekly_summon_current_native import current_native,PROOFS,LEAVES,assert_s_join_proof

OLD='goal_weekly_summon_night_failure.png'
CURRENT='goal_s_size_list.png'
FULL='TestSummonFullSize'


def actual_image(file):
    image=frame(file)
    expected={OLD:'750f8ce1575aff3e201a22cda49870f1f13d0bdd0a0e701dd0b9faaa84eb0e29',
              CURRENT:'34255d5d20dd274b25f12d8e0ebf7eef408a6f24e0de51c3ad81bbde00fe546a'}
    assert sha256((ROOT/'.local/expanded-gameplay-20260907'/file).read_bytes()).hexdigest()==expected[file]
    return image


def synthetic_full_room(image):
    """Copy the actual denominator 5 into the numerator; not a real room."""
    full=image.copy();full[208:240,402:418]=image[208:240,426:442]
    return full


@pytest.fixture(scope='module')
def size_native(current_native,graph,tmp_path_factory):
    from ninja_daily.runtime import bounded
    bundle=tmp_path_factory.mktemp('summon-size-synthetic-validator');(bundle/'pipeline').mkdir()
    node=deepcopy(graph['玩法_summon_public_size']);node['recognition']['param']['expected']=['^5/5$']
    (bundle/'pipeline/fixture.json').write_text(json.dumps({FULL:node},ensure_ascii=False),'utf8')
    bounded(current_native.resource.post_bundle(bundle),10)
    return current_native


def authorized(reco,image):return all(reco('玩法_'+name,image).hit for name in PROOFS)


@pytest.mark.parametrize('file,text',[(OLD,'1/5'),(CURRENT,'4/5')])
def test_native_real_sizes_keep_every_original_s_proof(size_native,file,text):
    image=actual_image(file)
    def check(reco):
        count=reco('玩法_summon_public_size',image)
        assert count.hit and count.raw_detail['best']['text']==text
        assert all(reco('玩法_'+name,image).hit for name in LEAVES)
        assert authorized(reco,image)
        target=reco('玩法_summon_join_summon_S',image)
        assert_s_join_proof(target)
        assert list(target.box)==list(reco('玩法_summon_plus',image).box)
        assert not reco('玩法_summon_row_summon_SS+',image).hit
        assert not reco('玩法_pve_navigation_guard',image).hit
        print('summon-size-real',dict(file=file,count=count.raw_detail),flush=True)
    in_native_context(size_native,image,check)


def test_native_each_missing_component_still_refuses_complete_join(size_native,graph):
    image=actual_image(CURRENT)
    def check(reco):
        assert authorized(reco,image)
        for name in LEAVES:
            x,y,w,h=graph['玩法_'+name]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=0
            assert not reco('玩法_'+name,masked).hit,name
            assert not authorized(reco,masked),name
            if name!='summon_S_count':assert not reco('玩法_summon_join_summon_S',masked).hit,name
    in_native_context(size_native,image,check)


def test_native_icon_isolation_validated_synthetic_full_room_and_wrong_pages(size_native):
    image=actual_image(CURRENT)
    def check(reco):
        no_icon=image.copy();no_icon[205:240,362:396]=0
        assert reco('玩法_summon_public_size',no_icon).raw_detail['best']['text']=='4/5'
        assert authorized(reco,no_icon)
        assert_s_join_proof(reco('玩法_summon_join_summon_S',no_icon))
        only_count=image.copy();only_count[:]=0;only_count[202:242,398:448]=image[202:242,398:448]
        assert reco('玩法_summon_public_size',only_count).hit
        assert not reco('玩法_summon_row_summon_S',only_count).hit
        assert not authorized(reco,only_count)
        assert not reco('玩法_summon_join_summon_S',only_count).hit
        full=synthetic_full_room(image);validator=reco(FULL,full)
        assert validator.hit and validator.raw_detail['best']['text']=='5/5','synthetic fixture must be valid'
        assert not reco('玩法_summon_public_size',full).hit
        assert not reco('玩法_summon_row_summon_S',full).hit and not authorized(reco,full)
        assert not reco('玩法_summon_join_summon_S',full).hit
        for file in ('summon_stable_live.png','summon_s_filter_live.png','summon_both_restored.png',
                     'summon_rules_live.png','bounty_parent_current.png','goal_black_frame_live2.png','shop_d_dialog.png'):
            wrong=frame(file)
            assert not reco('玩法_summon_public_size',wrong).hit,file
            assert not reco('玩法_summon_row_summon_S',wrong).hit and not authorized(reco,wrong),file
            assert not reco('玩法_summon_join_summon_S',wrong).hit,file
        print('summon-size-synthetic-full',validator.raw_detail,flush=True)
    in_native_context(size_native,image,check)


class StopAfterAcknowledgedJoin(Exception):pass


def fresh_join_case(engine,file,scenario):
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.pve_modes import PveFlow
    from ninja_daily.visual_flow import FlowStopped,MissingPreActionProof,StalePreAction
    image=actual_image(file);fresh=image.copy()
    if scenario=='missing_size':fresh[202:242,398:448]=0
    elif scenario=='missing_reward_count':fresh[154:189,352:372]=0
    elif scenario=='full_room':fresh=synthetic_full_room(image)
    elif scenario=='reward_count_changed':fresh[154:189,352:372]=image[154:189,503:523]
    elif scenario=='pause':fresh=frame('expanded_arena_fix9_paused.png')
    def check(reco):
        if scenario=='full_room':
            proof=reco(FULL,fresh)
            assert proof.hit and proof.raw_detail['best']['text']=='5/5'
        if scenario=='reward_count_changed':
            assert reco('玩法_summon_S_count',fresh).raw_detail['best']['text']=='1'
        captures=[];calls=[];recognitions=[];target_audits=[];offset=[0.];cancel=[False];injected=set()
        expected_xy=(398,305) if file==OLD else (410,300)  # Observed native boxes for these exact images.
        def now():return time.monotonic()+offset[0]
        deadline=now()+30
        class Session:
            def ready(self,gesture=False):
                if cancel[0]:raise RuntimeError('private_session_cancelled')
                if now()>=self.deadline:raise RuntimeError('private_session_deadline')
                if gesture and now()-flow.captured_at>2:raise RuntimeError('private_session_frame_age')
            def capture(self):
                self.ready()
                if calls:raise StopAfterAcknowledgedJoin('post-ACK room is not fabricated')
                captures.append(len(captures)+1)
                if len(captures)>=3 and scenario=='cancel':cancel[0]=True
                return image if len(captures)<3 else fresh
            def click(self,x,y):
                self.ready(True)
                assert scenario=='one_fake_ACK' and len(captures)==3 and not calls and (x,y)==expected_xy
                calls.append((x,y,now()-flow.captured_at));return True
            def swipe(self,*args):raise AssertionError('join cannot swipe')
            def block_gestures(self,reason):raise AssertionError(reason)
        session=Session();session.deadline=deadline
        def measured(name,picture):
            result=reco(name,picture);number=len(captures)
            if number>=3 and name=='玩法_summon_join_summon_S' and result.hit:
                target_audits.append((number,assert_s_join_proof(result)))
            if scenario=='stale' and number>=3 and name=='玩法_summon_S_count' and number not in injected:
                offset[0]+=1.71;injected.add(number)
            recognitions.append((number,name,result.hit,now()-flow.captured_at))
            return result
        context=GuardedContext(SimpleNamespace(run_recognition=measured),session)
        flow=PveFlow(session,context.run_recognition,pause=lambda:None,now=now)
        expected={'one_fake_ACK':StopAfterAcknowledgedJoin,'missing_size':MissingPreActionProof,
            'full_room':MissingPreActionProof,'reward_count_changed':FlowStopped,
            'missing_reward_count':FlowStopped,'pause':FlowStopped,'stale':StalePreAction,'cancel':RuntimeError}[scenario]
        with pytest.raises(expected) as caught:
            flow.capture();extra=flow.filters('S')
            flow.join('summon',('summon_S',),60,counter='summon_S_count',maximum=7,extra=extra)
        assert flow.starts==flow.completed==0 and not flow.used and not flow.evidence
        assert flow.before_count==7 and session.deadline==deadline
        if scenario=='one_fake_ACK':
            assert len(calls)==1 and calls[0][2]<=1.7
            last=[name for number,name,_,_ in recognitions if number==3]
            assert last==['玩法_'+n for n in ('pve_navigation_guard','summon_join_summon_S','summon_S_count')]
            assert len(target_audits)==1 and target_audits[0][0]==3
            assert next(hit for number,name,hit,_ in recognitions if number==3 and name=='玩法_pve_navigation_guard') is False
        else:
            assert not calls
            if scenario=='reward_count_changed':assert '身份发生变化' in str(caught.value)
            if scenario=='pause':assert '未知弹窗' in str(caught.value)
            if scenario=='cancel':assert 'private_session_cancelled' in str(caught.value)
        print('summon-size-production-fresh',dict(file=file,scenario=scenario,calls=calls,captures=captures,target_audits=target_audits,
            recognitions=recognitions,exception=type(caught.value).__name__,offset=offset[0],
            device_actions=0,receipts=0),flush=True)
    in_native_context(engine,image,check)


@pytest.mark.parametrize('file',[OLD,CURRENT])
def test_native_fresh_join_from_each_real_count(size_native,file):
    fresh_join_case(size_native,file,'one_fake_ACK')


@pytest.mark.parametrize('scenario',['missing_size','full_room','missing_reward_count','reward_count_changed','pause','stale','cancel'])
def test_native_fresh_join_refuses_changed_proof(size_native,scenario):
    fresh_join_case(size_native,CURRENT,scenario)
