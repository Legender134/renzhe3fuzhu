"""Production summon proofs on saved frames; the join ACK is offline only."""
import json
import time
from collections import Counter
from types import SimpleNamespace

import pytest

from test_gameplay_visuals import native,frame,in_native_context
from test_weekly_summon_current import ROOT,TEMPLATE,graph

CURRENT='goal_weekly_summon_night_failure.png'
PROOFS=('summon_lobby','summon_row_summon_S','summon_unlocked','filter_S_on','filter_SS+_off','summon_S_count')
LEAVES=('summon_title','summon_owned','summon_grade_S','summon_public_size','summon_plus',
        'summon_join_available','filter_label_S','filter_dark_S','filter_label_SS+',
        'filter_light_SS+','summon_S_count')


def assert_s_join_proof(result):
    """Verify actual nested native proofs, including their selected target box."""
    assert result.hit
    children=result.raw_detail
    expected=('summon_row_summon_S','summon_available','filter_label_S','filter_dark_S',
              'filter_label_SS+','filter_light_SS+','summon_plus')
    assert isinstance(children,list) and [n['name'] for n in children]==['玩法_'+n for n in expected]
    def nodes(items):
        for item in items:
            yield item
            if isinstance(item.get('detail'),list):yield from nodes(item['detail'])
    nested=list(nodes(children));counts=Counter(n['name'] for n in nested)
    assert counts['玩法_summon_title']==counts['玩法_summon_owned']==1
    assert counts['玩法_summon_plus']==2
    for name in LEAVES:
        if name!='summon_S_count':
            assert any(n['name']=='玩法_'+name and n.get('box') is not None for n in nested),name
    assert list(result.box)==children[-1]['box']
    return dict(title_reads=counts['玩法_summon_title'],owned_reads=counts['玩法_summon_owned'],plus_box=list(result.box))


@pytest.fixture(scope='module')
def current_native(native,graph,tmp_path_factory):
    from ninja_daily.runtime import bounded
    bundle=tmp_path_factory.mktemp('summon-current-production')
    (bundle/'pipeline').mkdir();(bundle/'image').mkdir()
    (bundle/'pipeline/current.json').write_text(json.dumps(graph,ensure_ascii=False),'utf8')
    (bundle/'image'/TEMPLATE).write_bytes((ROOT/'vendor/mr3a/resource/image'/TEMPLATE).read_bytes())
    assert native.resource.use_cpu();bounded(native.resource.post_bundle(bundle),10)
    return native


def test_native_current_s_card_requires_every_original_join_component(current_native,graph):
    image=frame(CURRENT)
    def check(reco):
        def authorized(picture):return all(reco('玩法_'+name,picture).hit for name in PROOFS)
        assert authorized(image)
        for name in (*LEAVES,'summon_cooldown','summon_SS+_count'):
            assert reco('玩法_'+name,image).hit,name
        for name in LEAVES:
            x,y,w,h=graph['玩法_'+name]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=0
            assert not reco('玩法_'+name,masked).hit,name
            assert not authorized(masked),name
    in_native_context(current_native,image,check)


def test_native_old_s_and_ssplus_filters_keep_states_and_reject_wrong_pages(current_native):
    def check(reco):
        for file in ('summon_stable_live.png','summon_s_filter_live.png','summon_both_restored.png'):
            picture=frame(file);s_on=file!='summon_s_filter_live.png'
            for name,expected in (('filter_label_S',True),('summon_unlocked',True),
                    ('filter_S_on',s_on),('filter_S_off',not s_on),('filter_SS+_on',True),
                    ('filter_SS+_off',False),('summon_row_summon_S',False),('summon_row_summon_SS+',False)):
                assert reco('玩法_'+name,picture).hit is expected,(file,name)
            for name,box in (('filter_S',[867,157,22,22]),('filter_SS+',[967,157,22,22])):
                result=reco('玩法_'+name,picture);assert result.hit and list(result.box)==box
        for file in ('summon_rules_live.png','summon_rules_page2.png','bounty_parent_current.png',
                     'goal_black_frame_live2.png','shop_d_dialog.png',
                     'goal_weekly_summon_night_back_home.png','goal_weekly_summon_night_back_gathering.png'):
            picture=frame(file)
            for name in ('filter_label_S','summon_row_summon_S','summon_row_summon_SS+'):
                assert reco('玩法_'+name,picture).hit is False,(file,name)
    in_native_context(current_native,frame(CURRENT),check)


def test_native_timer_icon_and_isolated_letters_are_not_join_proofs(current_native,graph):
    image=frame(CURRENT)
    def check(reco):
        no_timer=image.copy();no_timer[150:190,1130:1195]=0
        assert not reco('玩法_summon_cooldown',no_timer).hit
        no_icon=image.copy();no_icon[145:200,1090:1130]=0
        assert reco('玩法_summon_cooldown',no_icon).hit
        grade_only=image.copy();grade_only[:]=0;grade_only[188:248,90:175]=image[188:248,90:175]
        assert not reco('玩法_summon_row_summon_S',grade_only).hit
        letter_only=image.copy();letter_only[:]=0;letter_only[158:186,901:923]=image[158:186,901:923]
        assert not reco('玩法_filter_S_on',letter_only).hit
    in_native_context(current_native,image,check)


class StopAfterAcknowledgedJoin(Exception):pass


@pytest.mark.parametrize('scenario',[
    'one_fake_ACK','missing_grade_on_fresh','count_changes_on_fresh',
    'pause_on_fresh','stale_before_dispatch','cancel_on_fresh'])
def test_native_fresh_join_preserves_all_proofs_and_original_limits(current_native,scenario):
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.pve_modes import PveFlow
    from ninja_daily.visual_flow import FlowStopped,MissingPreActionProof,StalePreAction
    image=frame(CURRENT);fresh_image=image.copy()
    if scenario=='missing_grade_on_fresh':fresh_image[188:248,90:175]=0
    elif scenario=='count_changes_on_fresh':
        # Synthetic count transition: reuse the real SS+ digit 1 at the S slot.
        fresh_image[154:189,352:372]=image[154:189,503:523]
    elif scenario=='pause_on_fresh':fresh_image=frame('expanded_arena_fix9_paused.png')
    def check(reco):
        captures=[];calls=[];recognitions=[];target_audits=[];offset=[0.0];cancel=[False];injected=set()
        def now():return time.monotonic()+offset[0]
        deadline=now()+30
        class Session:
            def ready(self,gesture=False):
                if cancel[0]:raise RuntimeError('private_session_cancelled')
                if now()>=self.deadline:raise RuntimeError('private_session_deadline')
                if gesture and now()-flow.captured_at>2:raise RuntimeError('private_session_frame_age')
            def capture(self):
                self.ready()
                if calls:raise StopAfterAcknowledgedJoin('room is not fabricated')
                captures.append(len(captures)+1)
                if len(captures)>=3 and scenario=='cancel_on_fresh':cancel[0]=True
                return image if len(captures)<3 else fresh_image
            def click(self,x,y):
                self.ready(True)
                assert scenario=='one_fake_ACK' and len(captures)==3 and not calls and (x,y)==(398,305)
                calls.append((x,y,now()-flow.captured_at));return True
            def swipe(self,*args):raise AssertionError('join cannot swipe')
            def block_gestures(self,reason):raise AssertionError(reason)
        session=Session();session.deadline=deadline
        def measured(name,picture):
            result=reco(name,picture);number=len(captures)
            if number>=3 and name=='玩法_summon_join_summon_S' and result.hit:
                target_audits.append((number,assert_s_join_proof(result)))
            if scenario=='stale_before_dispatch' and number>=3 and name=='玩法_summon_S_count' and number not in injected:
                offset[0]+=1.71;injected.add(number)
            recognitions.append((number,name,result.hit,now()-flow.captured_at))
            return result
        context=GuardedContext(SimpleNamespace(run_recognition=measured),session)
        flow=PveFlow(session,context.run_recognition,pause=lambda:None,now=now)
        expected={'one_fake_ACK':StopAfterAcknowledgedJoin,'missing_grade_on_fresh':MissingPreActionProof,
            'count_changes_on_fresh':FlowStopped,'pause_on_fresh':FlowStopped,
            'stale_before_dispatch':StalePreAction,'cancel_on_fresh':RuntimeError}[scenario]
        with pytest.raises(expected) as caught:
            flow.capture();extra=flow.filters('S')
            flow.join('summon',('summon_S',),60,counter='summon_S_count',maximum=7,extra=extra)
        assert flow.starts==flow.completed==0 and not flow.used and not flow.evidence
        assert flow.before_count==7 and session.deadline==deadline
        if scenario=='one_fake_ACK':
            assert len(calls)==1 and calls[0][2]<=1.7
            fresh=[name for number,name,_,_ in recognitions if number==3]
            assert fresh==['玩法_'+name for name in ('pve_navigation_guard','summon_join_summon_S','summon_S_count')]
            assert len(target_audits)==1 and target_audits[0][0]==3
            assert next(hit for number,name,hit,_ in recognitions if number==3 and name=='玩法_pve_navigation_guard') is False
        else:
            assert not calls
            if scenario=='count_changes_on_fresh':assert '身份发生变化' in str(caught.value)
            if scenario=='pause_on_fresh':assert '未知弹窗' in str(caught.value)
            if scenario=='cancel_on_fresh':assert 'private_session_cancelled' in str(caught.value)
        print('summon-production-fresh',dict(scenario=scenario,calls=calls,captures=captures,target_audits=target_audits,
              recognitions=recognitions,exception=type(caught.value).__name__,offset=offset[0]),flush=True)
    in_native_context(current_native,image,check)
