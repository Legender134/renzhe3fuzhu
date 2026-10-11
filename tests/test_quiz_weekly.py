"""Two recorded blue quiz chests, exact acknowledgements, and home return."""
from types import SimpleNamespace
from pathlib import Path
import json

import pytest
from test_flow_diagnostics import callback_resource


def make_weekly(*, count=20, first_open=True, second_open=False, red_open=False):
    from test_pve_modes import Session
    from ninja_daily.quiz_weekly import QuizWeeklyFlow
    s=Session();s.scene='quiz'
    base={'quiz_weekly_completed','quiz_weekly_count_label','quiz_weekly_count','quiz_weekly_back'}
    def page(a,b,c=red_open):
        nodes=base.copy()
        for slot,opened in enumerate((a,b,c)):
            nodes.add('quiz_weekly_'+('open_' if opened else 'closed_')+str(slot))
            if not opened and count >= (10,20,30)[slot]:
                nodes.update({'quiz_weekly_glow_'+str(slot),'quiz_weekly_claim_'+str(slot)})
        return nodes
    s.scenes={'quiz':page(first_open,second_open),'after0':page(True,second_open),'after1':page(True,True),
              'after2':page(True,True,True),
              'reward0':{'quiz_weekly_reward','quiz_weekly_reward_confirm','quiz_weekly_reward_amount',
                         'quiz_weekly_reward_title','quiz_weekly_confirm_text'},
              'reward1':{'quiz_weekly_reward','quiz_weekly_reward_confirm','quiz_weekly_reward_amount',
                         'quiz_weekly_reward_title','quiz_weekly_confirm_text'},
              'reward2':{'quiz_weekly_reward','quiz_weekly_reward_confirm','quiz_weekly_reward_amount',
                         'quiz_weekly_reward_title','quiz_weekly_confirm_text'},
              'arena':{'arena','back'},'duel':{'duel','back'},'home':{'home'}}
    for scene in ('quiz','after0','after1','after2'):
        s.texts[(scene,'quiz_weekly_count')]=str(count)
        s.transitions[(scene,'quiz_weekly_back')]='arena'
    for scene in ('quiz','after0','after1'):
        for slot in (0,1,2):s.transitions[(scene,'quiz_weekly_claim_'+str(slot))]='reward'+str(slot)
    for slot in (0,1,2):
        s.texts[('reward'+str(slot),'quiz_weekly_reward_amount')]='x'+str(200+slot*100)
        s.transitions[('reward'+str(slot),'quiz_weekly_reward_confirm')]='after'+str(slot)
    s.transitions.update({('arena','back'):'duel',('duel','back'):'home'})
    class Journal:
        def __init__(self):self.receipts=[];self.proofs=[]
        def record_receipt(self,task,image,label):
            item=dict(task_id=task,image=image,label=label);self.receipts.append(item);return item
        def record_diagnostic(self,image):
            self.proofs.append(image);return dict(path='diagnostics/local.png',sha256='f'*64,run_id='a'*32)
    journal=Journal()
    f=QuizWeeklyFlow(s,s.recognize,journal=journal,pause=s.pause,now=lambda:s.clock)
    return s,f,journal


def test_completed_page_claims_only_remaining_second_blue_box_then_reaches_home():
    s,f,j=make_weekly();result=f.run()
    assert result['state']=='completed' and s.scene=='home'
    assert s.calls==[('quiz','quiz_weekly_claim_1'),('reward1','quiz_weekly_reward_confirm'),
                     ('after1','quiz_weekly_back'),('arena','back'),('duel','back')]
    assert j.receipts==[dict(task_id='quiz',image='reward1',label='reward')]
    checks=[e for e in result['evidence'] if e.get('kind')=='weekly_chest']
    assert [(e['slot'],e['status']) for e in checks]==[(0,'already_open'),(1,'claimed'),(2,'not_reached')]
    assert checks[1]['amount']==300
    assert j.proofs==['quiz'] and any(e.get('kind')=='daily_completion' for e in result['evidence'])


def test_both_recorded_closed_blue_boxes_each_have_one_attempt_and_independent_acknowledgement():
    s,f,j=make_weekly(first_open=False);result=f.run()
    assert result['state']=='completed' and len(j.receipts)==2 and s.scene=='home'
    assert sum(n=='quiz_weekly_claim_0' for _,n in s.calls)==1
    assert sum(n=='quiz_weekly_claim_1' for _,n in s.calls)==1
    assert [e['amount'] for e in result['evidence'] if e.get('status')=='claimed']==[200,300]


def test_reward_confirm_reproves_its_and_target_once_within_original_fresh_limit():
    s,f,j=make_weekly();recognize=f.recognize;reward_reads=[]
    def timed(name,image):
        if image=='reward1':
            reward_reads.append((s.clock,name))
            # The confirm And includes the complete reward, as asserted below.
            s.clock+= {'玩法_quiz_weekly_reward':.5,'玩法_quiz_weekly_reward_confirm':1.1,
                       '玩法_pve_navigation_guard':.2}.get(name,0)
        return recognize(name,image)
    f.recognize=timed
    assert f.run()['state']=='completed' and len(j.receipts)==1
    assert sum(n=='quiz_weekly_reward_confirm' for _,n in s.calls)==1


def test_existing_quiz_reward_is_only_confirmed_without_a_new_claim_or_reward_receipt():
    s,f,j=make_weekly(first_open=True,second_open=True);s.scene='reward1'
    result=f.run()
    assert result['state']=='completed' and s.scene=='home'
    assert s.calls[0]==('reward1','quiz_weekly_reward_confirm')
    assert not f.attempted and not j.receipts
    assert not any('claim_' in n for _,n in s.calls)
    assert any(e.get('kind')=='reward_recovery' for e in result['evidence'])
    assert not any(e.get('status')=='claimed' for e in result['evidence'])
    assert j.proofs==['reward1','after1']


def test_recovery_never_claims_a_remaining_closed_box_and_reports_it_unverified():
    s,f,j=make_weekly();s.scene='reward0'
    result=f.run()
    assert result['state']=='checked_unverified' and s.scene=='home'
    assert not f.attempted and not j.receipts
    assert not any('claim_' in n for _,n in s.calls)
    assert any(e.get('status')=='pending_after_recovery' for e in result['evidence'])


@pytest.mark.parametrize('defect',['partial_reward','changed_before_confirm','cancel','stale','journal','confirm_failed'])
def test_reward_recovery_requires_full_fresh_proof_and_never_retries(defect):
    s,f,j=make_weekly(first_open=True,second_open=True);s.scene='reward1'
    if defect=='partial_reward':
        s.scenes['reward1'].remove('quiz_weekly_reward')
        # Visible completed-page details behind an unsupported modal must not
        # authorize a box or back click after the full reward proof misses.
        s.scenes['reward1'].update(s.scenes['quiz'])
        s.texts[('reward1','quiz_weekly_count')]='20'
    elif defect=='journal':f.journal=None
    elif defect=='confirm_failed':s.click=lambda *a:False
    else:
        capture=s.capture;calls=0
        def changed():
            nonlocal calls
            calls+=1
            if calls==2:
                if defect=='changed_before_confirm':s.scenes['reward1'].remove('quiz_weekly_reward_confirm')
                elif defect=='cancel':s.cancel=True
            return capture()
        s.capture=changed
        if defect=='stale':
            recognize=f.recognize
            def slow(name,image):
                if name=='玩法_quiz_weekly_reward_confirm':s.clock+=2
                return recognize(name,image)
            f.recognize=slow
    with pytest.raises(Exception):f.run()
    assert not f.attempted and not j.receipts and not s.calls


def test_recovery_confirmation_still_showing_reward_never_repeats_or_reports_complete():
    s,f,j=make_weekly(first_open=True,second_open=True);s.scene='reward1'
    s.scenes['reward1'].add('quiz_weekly_completed')
    s.transitions[('reward1','quiz_weekly_reward_confirm')]='reward1'
    with pytest.raises(Exception,match='奖励弹窗仍在'):f.run()
    assert s.calls==[('reward1','quiz_weekly_reward_confirm')]
    assert not f.attempted and not j.receipts
    assert [e['confirmed'] for e in f.evidence if e.get('kind')=='reward_recovery']==[False]


@pytest.mark.parametrize('count,opened',[(20,True),(0,False)])
def test_already_open_or_not_reached_chests_have_no_reward_receipt(count,opened):
    s,f,j=make_weekly(count=count,first_open=opened,second_open=opened);result=f.run()
    assert result['state']=='completed' and not j.receipts and s.scene=='home'
    assert not any('claim_' in n for _,n in s.calls)
    assert j.proofs==['quiz']


@pytest.mark.parametrize('defect',['not_complete','count','journal','ambiguous','unknown','no_glow'])
def test_incomplete_or_ambiguous_preconditions_never_click_a_box(defect):
    s,f,j=make_weekly()
    if defect=='not_complete':s.scenes['quiz'].remove('quiz_weekly_completed')
    elif defect=='count':s.texts[('quiz','quiz_weekly_count')]='2?'
    elif defect=='journal':f.journal=None
    elif defect=='ambiguous':s.scenes['quiz'].add('quiz_weekly_open_1')
    elif defect=='unknown':s.scenes['quiz'].remove('quiz_weekly_closed_1')
    else:s.scenes['quiz'].remove('quiz_weekly_glow_1')
    with pytest.raises(Exception):f.run()
    assert not s.calls and not j.receipts


@pytest.mark.parametrize('defect',['count_changed','opened','guard_true_no_box','cancel'])
def test_claim_reproves_same_count_and_closed_slot_on_its_fresh_frame(defect):
    s,f,j=make_weekly();original=s.capture;captures=0
    def capture():
        nonlocal captures
        captures+=1
        if captures==2:
            if defect=='count_changed':s.texts[('quiz','quiz_weekly_count')]='21'
            elif defect=='opened':s.scenes['quiz'].discard('quiz_weekly_closed_1');s.scenes['quiz'].add('quiz_weekly_open_1')
            elif defect=='cancel':s.cancel=True
        return original()
    s.capture=capture
    if defect=='guard_true_no_box':
        original_reco=f.recognize
        f.recognize=lambda n,i:SimpleNamespace(hit=True,box=None) if n=='玩法_pve_navigation_guard' and captures>=2 else original_reco(n,i)
    with pytest.raises(Exception):f.run()
    assert not s.calls and not j.receipts


@pytest.mark.parametrize('defect',['no_reward','no_open','count_changed','reward_confirm_failed','receipt_failed'])
def test_after_claim_failure_never_clicks_same_box_again_or_reports_complete(defect):
    s,f,j=make_weekly()
    if defect=='no_reward':s.scenes['reward1']=set()
    elif defect=='no_open':s.scenes['after1'].remove('quiz_weekly_open_1');s.scenes['after1'].add('quiz_weekly_closed_1')
    elif defect=='count_changed':s.texts[('after1','quiz_weekly_count')]='19'
    elif defect=='reward_confirm_failed':
        original=s.click
        s.click=lambda *a:False if s.scene=='reward1' else original(*a)
    else:
        def broken(*args):raise OSError('reward storage failed')
        j.record_receipt=broken
    with pytest.raises(Exception):f.run()
    assert sum(n=='quiz_weekly_claim_1' for _,n in s.calls)==1
    assert s.scene!='home' and f.attempted=={1}


def test_return_path_requires_each_page_before_back_and_the_final_home():
    s,f,j=make_weekly(first_open=True,second_open=True);s.scenes['duel']=set()
    with pytest.raises(Exception):f.run()
    assert s.calls==[('quiz','quiz_weekly_back'),('arena','back')]


def test_weekly_graph_contains_only_the_three_observed_slot_targets(monkeypatch):
    root=Path(__file__).resolve().parents[1];monkeypatch.syspath_prepend(str(root/'scripts'))
    from quiz_weekly_graphs import quiz_weekly_graphs
    graph=quiz_weekly_graphs()
    assert {n for n in graph if n.startswith('玩法_quiz_weekly_claim_')}=={
        '玩法_quiz_weekly_claim_0','玩法_quiz_weekly_claim_1','玩法_quiz_weekly_claim_2'}
    assert all(n['action']['type']=='DoNothing' and not n['next'] and not n['on_error'] for n in graph.values())


def quiz_route_graph(monkeypatch):
    root=Path(__file__).resolve().parents[1];monkeypatch.syspath_prepend(str(root/'scripts'))
    from prepare_vendor import free_graphs
    return free_graphs(root/'.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46')['老板娘问答']


def first_quiz_route(graph,visible):
    # Leaves model simultaneous evidence behind the real pending reward modal;
    # the generated And and next ordering decide which action can receive it.
    def hit(name):
        if name in visible:return True
        reco=graph[name]['recognition']
        if reco['type']=='Or':return any(hit(n) for n in reco['param']['any_of'])
        return reco['type']=='And' and all(hit(n) for n in reco['param']['all_of'])
    return next(n for n in graph['离线问答页面']['next'] if hit(n))


@pytest.mark.parametrize('currency,expected',[
    ('离线问答日奖忍币','离线问答奖励确认'),
    ('玩法_quiz_weekly_reward_currency','离线问答累计奖励恢复')])
def test_pending_daily_and_weekly_rewards_route_before_the_same_completed_background(monkeypatch,currency,expected):
    graph=quiz_route_graph(monkeypatch)
    visible={'离线问答页面','离线问答完成字样','离线问答奖励标题','离线问答确定字样',
             '玩法_quiz_weekly_reward_amount',currency}
    assert first_quiz_route(graph,visible)==expected
    assert graph['离线问答领取奖励']['next']==['离线问答奖励确认']


@pytest.mark.parametrize('missing',['currency','amount'])
def test_incomplete_weekly_reward_cannot_fall_through_to_generic_confirmation(monkeypatch,missing):
    graph=quiz_route_graph(monkeypatch)
    visible={'离线问答页面','离线问答完成字样','离线问答奖励标题','离线问答确定字样',
             '玩法_quiz_weekly_reward_currency','玩法_quiz_weekly_reward_amount'}
    visible.remove('玩法_quiz_weekly_reward_'+missing)
    assert first_quiz_route(graph,visible)=='离线问答全部答完'
    # The existing callback stops on title/confirm without the full reward.
    s,f,j=make_weekly();s.scene='reward1';s.scenes['reward1'].remove('quiz_weekly_reward')
    with pytest.raises(Exception,match='证明不完整'):f.run()
    assert not s.calls and not j.receipts and not f.attempted


def test_missing_daily_currency_cannot_authorize_generic_confirmation(monkeypatch):
    graph=quiz_route_graph(monkeypatch)
    visible={'离线问答页面','离线问答完成字样','离线问答奖励标题','离线问答确定字样',
             '玩法_quiz_weekly_reward_amount'}
    assert first_quiz_route(graph,visible)=='离线问答全部答完'
    daily=graph['离线问答奖励确认']['recognition']['param']
    assert '离线问答日奖忍币' in daily['all_of']


def test_exact_weekly_recovery_dispatch_is_once_and_ends_at_home_without_reentering_claim(monkeypatch):
    graph=quiz_route_graph(monkeypatch)
    route=graph['离线问答累计奖励恢复']
    assert route['recognition']['param']['all_of']==['玩法_quiz_weekly_reward']
    assert route['action']==graph['离线问答累计蓝箱']['action']
    assert route['max_hit']==1 and route['next']==['离线问答退出完成']
    assert graph['离线问答退出完成']['action']['type']=='StopTask'


def test_generated_quiz_enters_weekly_flow_only_after_completed_and_finishes_at_home(monkeypatch):
    root=Path(__file__).resolve().parents[1];monkeypatch.syspath_prepend(str(root/'scripts'))
    from prepare_vendor import free_graphs
    graph=free_graphs(root/'.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46')['老板娘问答']
    assert graph['离线问答全部答完']['next']==['离线问答累计蓝箱']
    action=graph['离线问答累计蓝箱']
    assert action['recognition']['param']['all_of']==['离线问答页面','离线问答完成字样']
    assert action['action']['param']=={'custom_action':'QuizWeeklyFlow','custom_action_param':{'task':'quiz'}}
    assert action['max_hit']==1 and action['next']==['离线问答退出完成']
    assert graph['离线问答退出完成']['recognition']==graph['离线问答主页']['recognition']
    assert graph['离线问答退出完成']['action']['type']=='StopTask'
    assert graph['离线问答页面']['next'][:3]==[
        '离线问答累计奖励恢复','离线问答奖励确认','离线问答全部答完']
    # Full weekly and daily currency proofs route before the shared completed
    # background; recovery ends at home without entering the claiming path.
    assert graph['玩法_quiz_weekly_reward_confirm']['recognition']['param']['all_of']==[
        '玩法_quiz_weekly_reward','玩法_quiz_weekly_confirm_text']
    assert graph['玩法_quiz_weekly_reward']['recognition']['param']['all_of']==[
        '玩法_quiz_weekly_reward_completed','玩法_quiz_weekly_reward_title','玩法_quiz_weekly_reward_currency',
        '玩法_quiz_weekly_reward_amount','玩法_quiz_weekly_confirm_text']
    assert graph['玩法_quiz_weekly_reward_completed']['recognition']['param']['all_of']==[
        '玩法_quiz_weekly_page','玩法_quiz_weekly_reward_completed_sentence']
    assert graph['玩法_quiz_weekly_reward_completed_text']['recognition']['param']=={
        'roi':[605,243,420,32],'expected':[r'^.*题已经全部答完了，?$'],
        'threshold':.8,'only_rec':True}


@pytest.mark.parametrize('recover',[False,True])
def test_registered_weekly_flow_and_runtime_use_this_quiz_result_not_previous_shop(monkeypatch,callback_resource,recover):
    from ninja_daily import quiz_weekly, runtime
    from ninja_daily.callbacks import register_callbacks
    s,f,j=make_weekly();s.day=None;s.day_provider=None;s.stopped=lambda:False
    if recover:s.scene='reward1'
    original=quiz_weekly.QuizWeeklyFlow
    monkeypatch.setattr(quiz_weekly,'QuizWeeklyFlow',lambda *a,**k:original(*a,**k,pause=s.pause,now=lambda:s.clock))
    register_callbacks(callback_resource,s,Path(__file__).resolve().parents[1]/'vendor/mr3a',journal=j)
    s.resource_result=dict(state='completed',reason='old shop result',evidence=[dict(name='wrong_shop')])
    s.quiz_weekly_result=dict(state='completed',reason='old quiz result',evidence=[dict(name='wrong_quiz')])
    def post_task(*args):
        graph=quiz_route_graph(monkeypatch)
        visible={'离线问答页面','离线问答完成字样'}
        if recover:visible.update({'离线问答奖励标题','离线问答确定字样',
            '玩法_quiz_weekly_reward_currency','玩法_quiz_weekly_reward_amount'})
        route=first_quiz_route(graph,visible)
        if route=='离线问答全部答完':route=graph[route]['next'][0]
        assert graph[route]['action']['param']['custom_action']=='QuizWeeklyFlow'
        result=callback_resource.actions['QuizWeeklyFlow'].run(SimpleNamespace(run_recognition=s.recognize),
            SimpleNamespace(custom_action_param=json.dumps(graph[route]['action']['param']['custom_action_param'])))
        assert result.success
        assert graph[route]['next']==['离线问答退出完成']
        nodes=[SimpleNamespace(name=n,completed=True,action=None) for n in ('离线问答全部答完','离线问答退出完成')]
        return SimpleNamespace(done=True,succeeded=True,get=lambda:SimpleNamespace(nodes=nodes))
    e=runtime.Engine.__new__(runtime.Engine);e.session=s;e.tasker=SimpleNamespace(post_task=post_task)
    result=e.execute(dict(id='quiz',name='quiz',entry='unused',overrides={}))
    assert result['state']=='completed' and s.scene=='home'
    assert all(e['name'] not in ('wrong_shop','wrong_quiz') for e in result['evidence'])
    assert any(e.get('kind')=='daily_completion' for e in result['evidence'])
    if recover:
        assert not j.receipts and not any('claim_' in n for _,n in s.calls)
        assert any(e.get('kind')=='reward_recovery' for e in result['evidence'])
        assert not any(e.get('status')=='claimed' for e in result['evidence'])
    else:
        assert any(e.get('kind')=='weekly_chest' and e.get('slot')==1 and e.get('status')=='claimed' for e in result['evidence'])


def test_both_generated_routes_share_one_registered_callback_attempt(monkeypatch,callback_resource):
    from ninja_daily import quiz_weekly
    from ninja_daily.callbacks import register_callbacks
    s,f,j=make_weekly(first_open=True,second_open=True);s.scene='reward1'
    original=quiz_weekly.QuizWeeklyFlow
    monkeypatch.setattr(quiz_weekly,'QuizWeeklyFlow',lambda *a,**k:original(*a,**k,pause=s.pause,now=lambda:s.clock))
    register_callbacks(callback_resource,s,Path(__file__).resolve().parents[1]/'vendor/mr3a',journal=j)
    graph=quiz_route_graph(monkeypatch);action=callback_resource.actions['QuizWeeklyFlow']
    def invoke(route):
        return action.run(SimpleNamespace(run_recognition=s.recognize),SimpleNamespace(
            custom_action_param=json.dumps(graph[route]['action']['param']['custom_action_param'])))
    assert invoke('离线问答累计奖励恢复').success
    calls=list(s.calls)
    assert not invoke('离线问答累计蓝箱').success
    assert s.calls==calls and not j.receipts and not any('claim_' in name for _,name in calls)


@pytest.mark.parametrize('defect',['invalid_plan','journal_missing','receipt_failed','stopped'])
def test_registered_failure_keeps_native_failure_or_stop_and_zero_repeated_claims(monkeypatch,callback_resource,defect):
    from ninja_daily import quiz_weekly, runtime
    from ninja_daily.callbacks import register_callbacks
    s,f,j=make_weekly();s.day=None;s.day_provider=None;s.stopped=lambda:defect=='stopped'
    original=quiz_weekly.QuizWeeklyFlow
    monkeypatch.setattr(quiz_weekly,'QuizWeeklyFlow',lambda *a,**k:original(*a,**k,pause=s.pause,now=lambda:s.clock))
    if defect in ('receipt_failed','stopped'):
        def broken(*args):raise RuntimeError('original reward error')
        j.record_receipt=broken
    register_callbacks(callback_resource,s,Path(__file__).resolve().parents[1]/'vendor/mr3a',
                       journal=None if defect=='journal_missing' else j)
    params={'task':'quiz','extra':True} if defect=='invalid_plan' else {'task':'quiz'}
    def post_task(*args):
        result=callback_resource.actions['QuizWeeklyFlow'].run(SimpleNamespace(run_recognition=s.recognize),
            SimpleNamespace(custom_action_param=json.dumps(params)))
        assert not result.success
        return SimpleNamespace(done=True,succeeded=False,get=lambda:None)
    e=runtime.Engine.__new__(runtime.Engine);e.session=s;e.tasker=SimpleNamespace(post_task=post_task)
    result=e.execute(dict(id='quiz',name='quiz',entry='unused',overrides={}))
    assert result['state']==('stopped' if defect=='stopped' else 'failed') and result['reason']==s.failure
    assert sum(n=='quiz_weekly_claim_1' for _,n in s.calls)==(1 if defect in ('receipt_failed','stopped') else 0)
    if defect in ('receipt_failed','stopped'):
        assert any(e.get('kind')=='daily_completion' for e in result['evidence'])
        assert any(e.get('kind')=='diagnostic' for e in result['evidence'])
    assert s.scene!='home'


def test_quiz_success_nodes_cannot_reuse_an_old_unproduced_quiz_or_shop_result():
    from ninja_daily import runtime
    s=SimpleNamespace(failure='',stopped=lambda:False,
        resource_result=dict(state='completed',reason='old shop',evidence=[]),
        quiz_weekly_result=dict(state='completed',reason='old quiz',evidence=[]))
    nodes=[SimpleNamespace(name=n,completed=True,action=None) for n in ('离线问答全部答完','离线问答退出完成')]
    job=SimpleNamespace(done=True,succeeded=True,get=lambda:SimpleNamespace(nodes=nodes))
    e=runtime.Engine.__new__(runtime.Engine);e.session=s;e.tasker=SimpleNamespace(post_task=lambda *a:job)
    result=e.execute(dict(id='quiz',name='quiz',entry='unused',overrides={}))
    assert result['state']=='checked_unverified' and result['reason'] not in ('old shop','old quiz')
