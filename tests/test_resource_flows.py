import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from ninja_daily import budget, resource_actions
from ninja_daily.budget import BudgetLedger
from ninja_daily.callbacks import GuardedContext

ROOT=Path(__file__).resolve().parents[1]


def flow(session,ledger,recognize):
    assert hasattr(resource_actions,'ResourceFlow'), 'current-frame budget action is required'
    def guarded(name,image):
        if name in {'玩法_pve_navigation_guard','玩法_pve_navigation_friend_overlay',
                    '玩法_pve_navigation_pause_dialog','玩法_pve_navigation_pve_revive',
                    '玩法_relay_selector','预算_village_four_outer_present'}: return SimpleNamespace(hit=False,box=None)
        return recognize(name,image)
    return resource_actions.ResourceFlow(session,ledger,guarded,pause=lambda:None)


class Session:
    def __init__(self): self.calls=[]; self.failure=''; self.cancel=False; self.image=object(); self.ok=True
    def ready(self,gesture=False):
        if self.cancel or self.failure: raise RuntimeError('stopped')
    def stopped(self): return self.cancel
    def capture(self): self.ready(); return self.image
    def click(self,x,y): self.ready(True); self.calls.append((x,y)); return self.ok
    def block_gestures(self,reason): self.failure=reason


def hit(box=(900,630,60,35)): return SimpleNamespace(hit=True,box=box)


@pytest.mark.parametrize('mode,task,resource,amount',[('house_start','house_training','rice',5),('house_continue','house_training','rice',5),('village_sweep','village','rice',5),('patrol_start','patrol','patrol_rations',2)])
def test_each_action_recaptures_checks_same_frame_then_reserves_before_click(mode,task,resource,amount):
    session=Session(); ledger=BudgetLedger({resource:amount}); images=[]
    def recognize(name,image): images.append(image); return hit()
    original=session.click
    def click(x,y):
        assert ledger.snapshot()['reserved'][resource]==amount
        return original(x,y)
    session.click=click
    value=flow(session,ledger,recognize)
    value.attempt(task,mode)
    assert session.calls==[(930,647)] and images==[session.image]
    assert ledger.snapshot()['remaining'][resource]==0


@pytest.mark.parametrize('timing',['before','recognition','after_reserve'])
def test_cancel_before_action_never_dispatches_and_retains_any_existing_reservation(timing):
    session=Session(); ledger=BudgetLedger({'rice':5})
    def recognize(name,image):
        if timing=='recognition': session.cancel=True
        return hit()
    value=flow(session,ledger,recognize)
    if timing=='before': session.cancel=True
    if timing=='after_reserve':
        reserve=ledger.reserve
        def cancel(*args): reserve(*args); session.cancel=True
        ledger.reserve=cancel
    with pytest.raises(RuntimeError): value.attempt('house_training','house_start')
    assert session.calls==[]
    assert ledger.snapshot()['reserved']['rice']==(5 if timing=='after_reserve' else 0)


def test_unknown_cost_or_insufficient_budget_cannot_dispatch():
    session=Session(); ledger=BudgetLedger({'rice':10})
    value=flow(session,ledger,lambda *args:None)
    with pytest.raises(RuntimeError,match='识别'): value.attempt('village','village_sweep')
    assert session.calls==[] and ledger.snapshot()['reserved']['rice']==0
    session=Session(); value=flow(session,BudgetLedger({'rice':4}),lambda *args:hit())
    with pytest.raises(ValueError,match='预算'): value.attempt('village','village_sweep')
    assert session.calls==[]


def test_uncertain_click_blocks_any_native_reentry_without_refunding():
    session=Session(); session.ok=False; ledger=BudgetLedger({'rice':20})
    value=flow(session,ledger,lambda *args:hit())
    with pytest.raises(RuntimeError): value.attempt('village','village_sweep')
    with pytest.raises(RuntimeError): value.attempt('village','village_sweep')
    assert len(session.calls)==1 and ledger.snapshot()['reserved']['rice']==5


def test_missing_or_unstable_receipt_blocks_next_attempt_and_cannot_complete():
    session=Session(); ledger=BudgetLedger({'rice':20})
    value=flow(session,ledger,lambda *args:hit())
    value.attempt('village','village_sweep')
    values=iter([hit(),None]*6)
    value.recognize=lambda name,image:SimpleNamespace(hit=False,box=None) if name in ('玩法_pve_navigation_guard','预算_village_four_outer_present') else next(values)
    with pytest.raises(RuntimeError,match='回执'): value.receipt('village')
    with pytest.raises(RuntimeError): value.attempt('village','village_sweep')
    assert len(session.calls)==1 and ledger.snapshot()['reserved']['rice']==5


def test_receipt_requires_two_frames_and_task_limit_still_applies():
    session=Session(); ledger=BudgetLedger({'rice':20}); images=[]
    def recognize(name,image): images.append(image); return hit()
    value=flow(session,ledger,recognize)
    for _ in range(2): value.attempt('village','village_sweep'); value.receipt('village')
    with pytest.raises(ValueError,match='次数'): value.attempt('village','village_sweep')
    assert len(session.calls)==2 and len(images)==6
    assert ledger.snapshot()['reserved']['rice']==10


def test_readonly_callbacks_cannot_replace_resource_or_legacy_actions():
    session=Session(); calls=[]
    context=GuardedContext(SimpleNamespace(override_pipeline=lambda value:calls.append(value)),session)
    for name in ('确定继续修炼','点击开始巡逻','预算修炼entry','预算扫荡entry'):
        with pytest.raises(ValueError): context.override_pipeline({name:{'enabled':True,'action':{'type':'Click'}}})
    assert calls==[]
    for method in ('run_task','run_action','tasker','controller'):
        with pytest.raises(AttributeError): getattr(context,method)


def test_budget_graphs_have_only_closed_custom_entry_actions_and_readonly_visual_nodes():
    path=ROOT/'vendor/mr3a/resource/pipeline/预算资源.json'
    assert path.exists(), 'curated resource graph is required'
    nodes=json.loads(path.read_text('utf-8'))
    for name,node in nodes.items():
        assert node.get('on_error')==[]
        if name.endswith('entry'):
            assert node['action']['type']=='Custom'
            assert node['action']['param']['custom_action']=='BudgetedResourceFlow'
            assert set(node['action']['param']['custom_action_param'])=={'task'}
        else:
            assert node.get('action',{}).get('type','DoNothing')=='DoNothing'
        assert node.get('next',[])==[]

def test_house_flow_navigates_once_and_completes_only_after_stable_running_receipt():
    session=Session(); frames=[{'enter_house'},{'training_idle'},{'house_start'},{'house_active','house_back'},{'home'}]; index=[0]
    session.capture=lambda:frames[index[0]]
    def click(x,y): session.calls.append((x,y)); index[0]+=1; return True
    session.click=click
    recognize=lambda name,image:hit() if name.removeprefix('预算_') in image else None
    result=flow(session,BudgetLedger({'rice':5}),recognize).run('house_training')
    assert result['state']=='completed' and len(session.calls)==4


def test_village_flow_takes_second_sweep_only_after_dismissed_known_first_receipt():
    session=Session(); frames=[{'village_sweep'},{'village_receipt'},{'village_sweep'},{'village_receipt'},{'village_back'},{'hall_back'},{'home'}]; index=[0]
    session.capture=lambda:frames[index[0]]
    def click(x,y): session.calls.append((x,y)); index[0]+=1; return True
    session.click=click
    recognize=lambda name,image:hit() if name.removeprefix('预算_') in image else None
    ledger=BudgetLedger({'rice':15})
    result=flow(session,ledger,recognize).run('village')
    assert result['state']=='completed' and ledger.snapshot()['reserved']['rice']==10
    assert len(session.calls)==6


def test_already_running_task_never_reserves_or_restarts():
    session=Session(); images=[{'patrol_active','spirit_back'},{'home'}]; index=[0]
    session.capture=lambda:images[index[0]]
    def click(*args): session.calls.append(args); index[0]+=1; return True
    session.click=click
    ledger=BudgetLedger({'patrol_rations':2})
    result=flow(session,ledger,lambda name,image:hit() if name.removeprefix('预算_') in image else None).run('patrol')
    assert result['state']=='checked_unverified' and ledger.snapshot()['reserved']['patrol_rations']==0
    assert len(session.calls)==1


def test_finished_patrol_invokes_only_the_supplied_claim_then_checks_again():
    session=Session(); frames=[{'patrol_finished'},{'patrol_start'},{'patrol_active','spirit_back'},{'home'}]; index=[0]; claims=[]
    session.capture=lambda:frames[index[0]]
    def claim(task): claims.append(task); index[0]+=1
    def click(*args): session.calls.append(args); index[0]+=1; return True
    session.click=click
    value=flow(session,BudgetLedger({'patrol_rations':2}),lambda name,image:hit() if name.removeprefix('预算_') in image else None)
    result=value.run('patrol',claim)
    assert result['state']=='completed' and claims==['patrol']


@pytest.mark.parametrize(('route','select_mode','start_mode','cost'),[
    ('忍之谷（4小时）','select_patrol_4h','patrol_start_4h',4),
    ('竹叶寨（8小时）','select_patrol_8h','patrol_start_8h',8),
])
def test_patrol_flow_selects_requested_route_then_reserves_its_exact_cost(route,select_mode,start_mode,cost):
    session=Session(); frames=[{select_mode},{start_mode},{'patrol_active','spirit_back'},{'home'}]; index=[0]
    session.capture=lambda:frames[index[0]]
    def click(*args): session.calls.append(args); index[0]+=1; return True
    session.click=click
    names=[]
    def recognize(name,image):
        names.append(name.removeprefix('预算_'))
        return hit() if name.removeprefix('预算_') in image else None
    plan=budget.resolve_resource_plan({'patrol':{'巡逻路线':route}})
    ledger=BudgetLedger({'patrol_rations':cost},plan=plan)
    result=flow(session,ledger,recognize).run('patrol')
    assert result['state']=='completed' and ledger.snapshot()['reserved']['patrol_rations']==cost
    assert select_mode in names and start_mode in names
    assert len(session.calls)==3


def test_patrol_plan_refuses_mismatched_start_mode_before_recognition_or_reservation():
    plan=budget.resolve_resource_plan({'patrol':{'巡逻路线':'忍之谷（4小时）'}})
    ledger=BudgetLedger({'patrol_rations':4},plan=plan); session=Session(); recognized=[]
    value=flow(session,ledger,lambda *args:recognized.append(args) or hit())
    with pytest.raises(RuntimeError,match='不匹配'):
        value.attempt('patrol','patrol_start_2h')
    assert recognized==[] and session.calls==[] and ledger.snapshot()['reserved']['patrol_rations']==0


def test_one_sweep_option_never_dispatches_a_second_sweep_with_spare_budget():
    session=Session(); frames=[{'village_sweep'},{'village_receipt'},{'village_sweep','village_back'},{'hall_back'},{'home'}]; index=[0]
    session.capture=lambda:frames[index[0]]
    def click(*args): session.calls.append(args); index[0]+=1; return True
    session.click=click
    plan=budget.resolve_resource_plan({'village':{'最多扫荡次数':'1'}})
    ledger=BudgetLedger({'rice':10},plan=plan)
    result=flow(session,ledger,lambda name,image:hit() if name.removeprefix('预算_') in image else None).run('village')
    assert result['state']=='completed' and ledger.snapshot()['reserved']['rice']==5
    assert len(session.calls)==4


import os
NATIVE=os.environ.get('MAA_NATIVE_DIR')
FRAMES=Path(os.environ.get('NINJA_RESOURCE_FRAMES',str(ROOT/'.local/task3-device')))


@pytest.fixture
def native_probe(tmp_path,monkeypatch):
    if not NATIVE: pytest.skip('MAA_NATIVE_DIR required')
    monkeypatch.setenv('MAAFW_BINARY_PATH',NATIVE)
    import numpy as np
    from ninja_daily.runtime import Engine,bounded
    from maa.pipeline import JAnd,JOr
    class Bridge:
        def isReady(self): return True
        def isStopped(self): return False
        def isGameForeground(self): return True
        def tap(self,*args): pytest.fail('recorded recognition must never gesture')
        def swipe(self,*args): pytest.fail('recorded recognition must never gesture')
    engine=Engine(ROOT/'app/src/main/assets/mr3a',NATIVE,Bridge(),None,log_dir=tmp_path/'logs')
    def probe(name,image):
        node=engine.resource.get_node_data('预算_'+name)
        from maa.pipeline import JOCR,JTemplateMatch
        kind=node['recognition']['type']; param={'And':JAnd,'Or':JOr,'OCR':JOCR,'TemplateMatch':JTemplateMatch}[kind](**node['recognition']['param'])
        job=bounded(engine.tasker.post_recognition(kind,param,image),20,require_success=False)
        return any(n.recognition and n.recognition.hit for n in job.get().nodes)
    return probe


def test_native_closed_resource_graph_loads_and_rejects_blank(native_probe):
    import numpy as np
    for mode in ('house_start','house_continue','village_sweep','patrol_start','house_active','patrol_active','village_receipt'):
        assert not native_probe(mode,np.zeros((720,1280,3),np.uint8)),mode


@pytest.mark.parametrize(('file','route','other_files','cost_roi','selected_roi'),[
 ('patrol_2h_restored.png','2h',('patrol_4h.png','patrol_8h.png'),[1068,185,55,55],[2,143,163,20]),
 ('patrol_4h.png','4h',('patrol_2h_restored.png','patrol_8h.png'),[1065,315,60,55],[0,256,1280,8]),
 ('patrol_8h.png','8h',('patrol_2h_restored.png','patrol_4h.png'),[1065,445,60,55],[0,387,1280,8]),
])
def test_native_selected_patrol_routes_require_exact_compound_state(native_probe,file,route,other_files,cost_roi,selected_roi):
    import cv2,numpy as np
    root=ROOT/'.local/daily-bounty-20260907'
    image=cv2.resize(cv2.imdecode(np.frombuffer((root/file).read_bytes(),np.uint8),1),(1280,720))
    assert native_probe('patrol_start_'+route,image)
    for candidate in ('patrol_routes.png','patrol_4h.png','patrol_8h.png','patrol_2h_restored.png'):
        rows=cv2.resize(cv2.imdecode(np.frombuffer((root/candidate).read_bytes(),np.uint8),1),(1280,720))
        assert native_probe('select_patrol_'+route,rows),candidate
    for wrong in other_files:
        other=cv2.resize(cv2.imdecode(np.frombuffer((root/wrong).read_bytes(),np.uint8),1),(1280,720))
        assert not native_probe('patrol_start_'+route,other),wrong
    x,y,w,h=cost_roi
    missing_cost=image.copy(); missing_cost[y:y+h,x:x+w]=0
    assert not native_probe('patrol_start_'+route,missing_cost)
    missing_currency=image.copy(); missing_currency[y:y+h,x-55:x]=0
    assert not native_probe('patrol_start_'+route,missing_currency)
    missing_food=image.copy(); missing_food[y-12:y+85,1160:1255]=0
    assert not native_probe('patrol_start_'+route,missing_food)
    a,b,c,d=selected_roi; missing_selection=image.copy(); missing_selection[b:b+d,a:a+c]=0
    assert not native_probe('patrol_start_'+route,missing_selection)


def test_native_initial_patrol_routes_frame_is_valid_selected_two_hour_start(native_probe):
    import cv2,numpy as np
    path=ROOT/'.local/daily-bounty-20260907/patrol_routes.png'
    image=cv2.resize(cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),1),(1280,720))
    assert native_probe('patrol_start_2h',image)


@pytest.mark.parametrize('file,mode,cost_roi,other_digit_roi',[
 ('expansion-004-training-panel.png','house_start_open',[1035,669,27,27],None),
 ('41-house-third-result.png','house_continue',[577,353,17,36],None),
 ('expansion-009-village.png','village_sweep',[948,638,29,31],None),
 ('03-patrol-detail.png','patrol_start',[1070,187,53,49],[1070,348,53,49]),
])
def test_recorded_cost_positive_and_missing_or_changed_cost_negative(native_probe,file,mode,cost_roi,other_digit_roi):
    if not (FRAMES/file).exists(): pytest.skip('private controller frame not shipped')
    import cv2
    import numpy as np
    image=cv2.imdecode(np.frombuffer((FRAMES/file).read_bytes(),np.uint8),cv2.IMREAD_COLOR)
    image=cv2.resize(image,(1280,720),interpolation=cv2.INTER_AREA)
    assert native_probe(mode,image),mode
    x,y,w,h=cost_roi
    missing=image.copy(); missing[y:y+h,x:x+w]=0
    assert not native_probe(mode,missing),'missing cost must fail'
    changed=image.copy()
    if other_digit_roi:
        a,b,c,d=other_digit_roi; changed[y:y+h,x:x+w]=cv2.resize(image[b:b+d,a:a+c],(w,h))
    else:
        changed[y:y+h,x:x+w]=0
        cv2.putText(changed,'8',(x+1,y+h-3),cv2.FONT_HERSHEY_SIMPLEX,.75,(255,255,255),2)
    assert not native_probe(mode,changed),'changed cost must fail'

def test_readonly_recognition_cannot_smuggle_pipeline_mutation():
    calls=[]
    underlying=SimpleNamespace(run_recognition=lambda *args,**kwargs:calls.append((args,kwargs)))
    context=GuardedContext(underlying,Session())
    with pytest.raises(TypeError):
        context.run_recognition('read',object(),{'点击开始巡逻':{'enabled':True}})
    assert calls==[]


def test_stopped_before_resource_tasks_still_reports_original_and_zero_reservations():
    from ninja_daily import api
    class Stopped:
        def isStopped(self): return True
        def onStatus(self,*args): pass
    result=json.loads(api.run(str(ROOT/'vendor/mr3a'),'unused',Stopped(),json.dumps({'tasks':['house_training','village'],'budgets':{'rice':5}})))
    assert result['state']=='stopped'
    assert result['budget']['limits']['rice']==5
    assert result['budget']['reserved']['rice']==0
    assert result['budget']['remaining']['rice']==5


@pytest.mark.parametrize('file,names',[
 ('expansion-003-house-settled.png',('house_page','training_idle','house_back')),
 ('expansion-007-hall.png',('hall_page','hall_back')),
 ('expansion-008-hall-scroll.png',('enter_village',)),
 ('02-patrol-entry.png',('enter_patrol','spirit_back')),
])
def test_recorded_resource_navigation(native_probe,file,names):
    if not (FRAMES/file).exists(): pytest.skip('private controller frame not shipped')
    import cv2,numpy as np
    image=cv2.imdecode(np.frombuffer((FRAMES/file).read_bytes(),np.uint8),cv2.IMREAD_COLOR)
    image=cv2.resize(image,(1280,720),interpolation=cv2.INTER_AREA)
    for name in names: assert native_probe(name,image),name

def test_one_remaining_challenge_with_budget10_completes_and_allows_later_task(monkeypatch):
    from ninja_daily import api,runtime
    # Starting count1 permits one sweep, then a known count0 trial frame follows
    # its stable reward. The loop must not spend the remaining five-rice allowance.
    session=Session(); frames=[{'village_sweep'},{'village_receipt'},
        {'village_exhausted','village_back'},{'hall_back'},{'home'}]; index=[0]; executed=[]
    session.capture=lambda:frames[index[0]]
    def click(*args): session.calls.append(args); index[0]+=1; return True
    session.click=click
    class Engine:
        def __init__(self,*args,ledger=None,**kwargs): self.ledger=ledger
        def execute(self,item):
            executed.append(item['id'])
            result=flow(session,self.ledger,lambda name,image:hit() if name.removeprefix('预算_') in image else None).run('village') if item['id']=='village' else dict(state='checked_unverified',reason='later task ran',evidence=[])
            return dict(id=item['id'],name=item['name'],**result)
    bridge=SimpleNamespace(isStopped=lambda:False,onStatus=lambda value:None)
    monkeypatch.setattr(runtime,'Engine',Engine)
    result=json.loads(api.run(str(ROOT/'vendor/mr3a'),'unused',bridge,json.dumps({'tasks':['village','mail'],'budgets':{'rice':10}})))
    assert result['state']=='finished' and executed==['village','mail']
    assert result['results'][0]['state']=='completed'
    assert '耗尽' in result['results'][0]['reason']
    assert result['budget']['reserved']['rice']==5 and result['budget']['remaining']['rice']==5
    assert index[0]==4 and len(session.calls)==4  # One sweep, one receipt dismissal, two safe returns.


def test_initial_zero_challenges_is_checked_without_consumption_or_false_receipt():
    session=Session(); frames=[{'village_exhausted','village_back'},{'hall_back'},{'home'}]; index=[0]
    session.capture=lambda:frames[index[0]]
    def click(*args): session.calls.append(args); index[0]+=1; return True
    session.click=click
    ledger=BudgetLedger({'rice':10})
    result=flow(session,ledger,lambda name,image:hit() if name.removeprefix('预算_') in image else None).run('village')
    assert result['state']=='checked_unverified' and '未扫荡' in result['reason']
    assert ledger.snapshot()['reserved']['rice']==0 and len(session.calls)==2
    assert not any(row.get('kind')=='candidate_receipt' for row in result['evidence'])


def test_unknown_trial_after_receipt_still_stops_without_a_second_consumption():
    session=Session(); frames=[{'village_sweep'},{'village_receipt'},{'village_page','village_back'}]; index=[0]
    session.capture=lambda:frames[index[0]]
    def click(*args): session.calls.append(args); index[0]+=1; return True
    session.click=click
    ledger=BudgetLedger({'rice':10})
    with pytest.raises(RuntimeError,match='未知'):
        flow(session,ledger,lambda name,image:hit() if name.removeprefix('预算_') in image else None).run('village')
    assert len(session.calls)==2 and ledger.snapshot()['reserved']['rice']==5


def test_native_exhaustion_predicate_distinguishes_zero_from_available_and_missing_count(native_probe):
    if not (FRAMES/'expansion-009-village.png').exists(): pytest.skip('private controller frame not shipped')
    import cv2,numpy as np
    image=cv2.imdecode(np.frombuffer((FRAMES/'expansion-009-village.png').read_bytes(),np.uint8),cv2.IMREAD_COLOR)
    image=cv2.resize(image,(1280,720),interpolation=cv2.INTER_AREA)
    assert not native_probe('village_exhausted',image)  # Recorded real count2.
    one=image.copy(); one[583:616,1195:1228]=0
    cv2.putText(one,'1',(1200,609),cv2.FONT_HERSHEY_SIMPLEX,.75,(255,255,255),2)
    assert native_probe('village_sweep',one)  # Synthetic count1 before the single sweep.
    assert not native_probe('village_exhausted',one)
    # Synthetic zero inserted only into the already inspected count ROI. This
    # tests recognition arithmetic; it is NOT an observed post-spend screenshot.
    zero=image.copy(); zero[583:616,1195:1228]=0
    cv2.putText(zero,'0',(1200,609),cv2.FONT_HERSHEY_SIMPLEX,.75,(255,255,255),2)
    assert native_probe('village_exhausted',zero)
    assert not native_probe('village_sweep',zero)
    missing=image.copy(); missing[583:616,1195:1228]=0
    assert not native_probe('village_exhausted',missing)
    unrelated=zero.copy(); unrelated[:110,:380]=0
    assert not native_probe('village_exhausted',unrelated)
