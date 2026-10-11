"""Private blue-chest samples; second opened slot remains a geometry transfer."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import time
import pytest
from test_gameplay_visuals import native as base_native,frame,in_native_context


@pytest.fixture(scope='module')
def native(base_native):
    root=Path(__file__).resolve().parents[1]
    spec=importlib.util.spec_from_file_location('quiz_weekly_candidate',root/'scripts/quiz_weekly_graphs.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    assert base_native.resource.override_pipeline(module.quiz_weekly_graphs())
    # Exercise the frozen source candidate without generating shared assets.
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(root/'scripts'))
        from prepare_vendor import free_graphs
        graph=free_graphs(root/'.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46')['老板娘问答']
    assert base_native.resource.override_pipeline(graph)
    return base_native


def test_native_actual_daily3000_and_weekly_rewards_use_exclusive_routes(native):
    cases=[('../task3-device/expansion-060-retry-state.png',True,False),
           ('goal_quiz_weekly_first_probe.png',False,True),
           ('goal_quiz_glow_reward_stale.png',False,True),
           ('goal_quiz_recovery_actual_daily_completion.png',False,False)]
    for file,daily,weekly in cases:
        image=frame(file)
        def check(reco):
            day=reco('离线问答奖励确认',image);week=reco('离线问答累计奖励恢复',image)
            assert day.hit is daily and week.hit is weekly,file
            assert reco('离线问答全部答完',image).hit
            if day.hit:
                x,y,w,h=day.box
                assert 533<=x<x+w<=744 and 604<=y<y+h<=683
            if file.endswith('actual_daily_completion.png'):
                assert reco('玩法_quiz_weekly_open_0',image).hit
                assert reco('玩法_quiz_weekly_open_1',image).hit
                assert not reco('玩法_quiz_weekly_closed_1',image).hit
            print('actual_quiz_route',file,'daily',day.hit,'weekly_recovery',week.hit)
        in_native_context(native,image,check)


@pytest.mark.parametrize('file',[
    '../task3-device/expansion-060-retry-state.png','goal_quiz_glow_reward_stale.png'])
def test_native_missing_reward_currency_or_amount_never_authorizes_either_confirmation(native,file):
    original=frame(file)
    for roi in [(580,420,130,48),(618,352,90,36)]:
        masked=original.copy();x,y,w,h=roi;masked[y:y+h,x:x+w]=0
        def check(reco):
            assert not reco('离线问答奖励确认',masked).hit,(file,roi)
            assert not reco('离线问答累计奖励恢复',masked).hit,(file,roi)
            assert not reco('玩法_quiz_weekly_reward_confirm',masked).hit,(file,roi)
        in_native_context(native,masked,check)


@pytest.mark.parametrize('file,opened',[
    ('goal_quiz_completed_reopen.png',False),('goal_quiz_weekly_first_closed.png',True),
    ('goal_quiz_weekly_glow_diagnostic.png',True),
    ('goal_quiz_weekly_glow_phase2.png',True),('goal_quiz_weekly_glow_phase3.png',True)])
def test_native_recorded_completed_and_two_blue_states(native,file,opened):
    img=frame(file)
    def check(reco):
        def hit(node):return reco('玩法_quiz_weekly_'+node,img).hit
        for node in ('count_label','count'):
            detail=reco('玩法_quiz_weekly_'+node,img)
            print(file,node,[(r.text,r.score) for r in detail.all_results])
        for node in ('completed','count_label','count','closed_1','glow_1','claim_1'):
            assert hit(node),node
        assert hit('open_0') is opened
        assert hit('closed_0') is not opened
        assert hit('glow_0') is not opened
        assert not hit('open_1') and not hit('reward')
    in_native_context(native,img,check)


@pytest.mark.parametrize('file',[
    'goal_quiz_weekly_first_probe.png','goal_quiz_glow_reward_stale.png','goal_quiz_glow_reward-01.png'])
def test_native_known_quiz_reward_proves_only_reward_layout(native,file):
    img=frame(file)
    def check(reco):
        amount=reco('玩法_quiz_weekly_reward_amount',img)
        print('reward_amount',[(r.text,r.score) for r in amount.all_results])
        for node in ('completed','reward_title','reward_currency','reward_amount','confirm_text','reward'):
            assert reco('玩法_quiz_weekly_'+node,img).hit,node
        confirm=reco('玩法_quiz_weekly_reward_confirm',img)
        assert confirm.hit
        x,y,w,h=confirm.box
        assert 533<=x<x+w<=744 and 604<=y<y+h<=683
        for node in ('claim_0','claim_1'):
            assert not reco('玩法_quiz_weekly_'+node,img).hit,node
    in_native_context(native,img,check)


def test_native_real_300_reward_confirmation_requires_every_same_frame_component(native):
    original=frame('goal_quiz_glow_reward_stale.png')
    for roi in [(590,225,450,65),(350,65,580,150),(580,420,130,48),
                (618,352,90,36),(533,604,211,79)]:
        masked=original.copy();x,y,w,h=roi;masked[y:y+h,x:x+w]=0
        assert not in_native_context(native,masked,
            lambda r:r('玩法_quiz_weekly_reward_confirm',masked).hit),roi


def test_native_shape_and_page_components_are_independent(native):
    for file,node,roi in [
        ('goal_quiz_completed_reopen.png','closed_0',(803,635,10,5)),
        ('goal_quiz_completed_reopen.png','closed_0',(838,613,10,15)),
        ('goal_quiz_weekly_first_closed.png','open_0',(838,613,10,15)),
        ('goal_quiz_weekly_first_closed.png','open_0',(850,647,7,10)),
        ('goal_quiz_completed_reopen.png','claim_1',(973,565,80,30)),
        ('goal_quiz_completed_reopen.png','count_label',(459,667,175,38)),
        ('goal_quiz_weekly_first_probe.png','reward',(580,420,130,48)),
    ]:
        img=frame(file);x,y,w,h=roi;img[y:y+h,x:x+w]=0
        assert not in_native_context(native,img,lambda r:r('玩法_quiz_weekly_'+node,img).hit),node


@pytest.mark.parametrize('file',[
    'goal_quiz_completed_reopen.png','goal_quiz_weekly_first_closed.png',
    'goal_quiz_weekly_glow_diagnostic.png','goal_quiz_weekly_glow_phase2.png',
    'goal_quiz_weekly_glow_phase3.png'])
def test_native_rotating_glow_requires_halo_above_the_closed_chest(native,file):
    original=frame(file)
    # Erase the whole above-chest halo, preserving the actual closed blue/gold
    # chest, the yellow progress bar and the exact cumulative count below it.
    missing=original.copy();missing[565:595,973:1053]=0
    # A dim phase of the old tiny corner must not hide the remaining halo.
    corner=original.copy();corner[580:593,982:994]=0
    def check(reco):
        for node in ('completed','count_label','count','closed_1'):
            assert reco('玩法_quiz_weekly_'+node,missing).hit,node
        for node in ('glow_1','claim_1'):
            assert not reco('玩法_quiz_weekly_'+node,missing).hit,node
            assert reco('玩法_quiz_weekly_'+node,corner).hit,node
    in_native_context(native,original,check)


@pytest.mark.parametrize('recover',[False,True])
def test_native_second_open_geometry_transfer_and_complete_fresh_protocol(native,recover):
    from ninja_daily.quiz_weekly import QuizWeeklyFlow
    first=frame('goal_quiz_weekly_first_closed.png');both=first.copy()
    # Synthetic transfer, never labelled as a recorded second-slot opening.
    both[598:690,963:1053]=first[598:690,785:875]
    images={'quiz':first,'reward':frame('goal_quiz_glow_reward_stale.png' if recover else 'goal_quiz_weekly_first_probe.png'),'ack':both,
            'arena':frame('arena_stable.png'),'duel':frame('duel_hall.png'),'home':frame('duel_back_home.png')}
    class Session:
        def __init__(self):self.scene='reward' if recover else 'quiz';self.calls=[]
        def ready(self,*a):pass
        def capture(self):return images[self.scene]
        def click(self,x,y):
            before=self.scene
            if before=='quiz':assert (x,y)==(1015,641)
            elif before=='reward':assert 533<=x<=744 and 604<=y<=683
            else:assert x<125 and y<100
            self.calls.append((before,x,y))
            self.scene={'quiz':'reward','reward':'ack','ack':'arena','arena':'duel','duel':'home'}[before]
            return True
    session=Session();timings=[];receipts=[]
    journal=SimpleNamespace(record_diagnostic=lambda im:dict(path='synthetic-proof.png',sha256='f'*64),
        record_receipt=lambda *a:receipts.append(a) or dict(path='manual-layout-replay.png'))
    def check(reco):
        assert reco('玩法_quiz_weekly_open_1',both).hit
        assert not reco('玩法_quiz_weekly_closed_1',both).hit
        flow=QuizWeeklyFlow(session,reco,journal=journal,pause=lambda:None)
        act=flow.act
        def timed(*a,**k):
            start=time.monotonic();result=act(*a,**k);timings.append((a[0],time.monotonic()-start));return result
        flow.act=timed
        result=flow.run()
        assert result['state']=='completed'
        if recover:
            assert not flow.attempted
            assert any(e.get('kind')=='reward_recovery' and e.get('confirmed') for e in result['evidence'])
            assert not any(e.get('status')=='claimed' for e in result['evidence'])
    in_native_context(native,images[session.scene],check)
    assert session.scene=='home' and len(receipts)==(0 if recover else 1)
    assert all(t<1.7 for _,t in timings),timings
    print('fresh_quiz_weekly_actions',timings)
