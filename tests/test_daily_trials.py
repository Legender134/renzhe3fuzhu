from pathlib import Path
from types import SimpleNamespace

import pytest

from ninja_daily.daily_trials import DailyTrialFlow
from ninja_daily.policy import prepare_task

ROOT=Path(__file__).resolve().parents[1]/'vendor/mr3a'


class Session:
    def __init__(self,frames):
        self.frames=list(frames); self.index=0; self.calls=[]; self.failure=''; self.cancel=False
    def ready(self,gesture=False):
        if self.cancel: raise InterruptedError('用户停止')
        if self.failure: raise RuntimeError(self.failure)
    def stopped(self): return self.cancel
    def capture(self): self.ready(); return self.frames[self.index]
    def click(self,x,y): self.ready(True); self.calls.append((x,y)); self.index+=1; return True
    def swipe(self,*args): self.ready(True); self.calls.append(tuple(args)); self.index+=1; return True
    def block_gestures(self,reason): self.failure=reason


def hit(): return SimpleNamespace(hit=True,box=(10,10,20,20))


def runner(frames,journal=None,pause=None):
    session=Session(frames)
    recognize=lambda name,image: hit() if name.removeprefix('日常试炼_') in image else None
    if pause is None:
        def pause():
            if session.index+1<len(session.frames) and 'prepared' in session.frames[session.index]: session.index+=1
    return session,DailyTrialFlow(session,recognize,journal=journal,pause=pause)


def test_catalog_default_bounty_is_readonly_and_trial_options_are_finite():
    item=prepare_task(ROOT,'bounty',{}, {})
    assert item['state']=='ready' and item['options']=={
        '执行方式':['只检查次数','公开队伍试运行'],
        '最多完成局数':['1','2','3','4'],
        '等待队伍秒数':['60','30','120']}
    assert item['trial']=={'mode':'readonly','max_runs':1,'room_wait_seconds':60}
    chosen=prepare_task(ROOT,'bounty',{'执行方式':'公开队伍试运行','最多完成局数':'3','等待队伍秒数':'30'}, {})
    assert chosen['trial']=={'mode':'public','max_runs':3,'room_wait_seconds':30}


def test_readonly_free_count_returns_without_preparing_or_claiming():
    session,flow=runner([{'bounty_lobby','remaining_4'},{'home'}])
    result=flow.run_bounty({'mode':'readonly','max_runs':1,'room_wait_seconds':60})
    assert result['state']=='checked_unverified' and result['remaining']==4
    assert len(session.calls)==1


def test_no_reward_count_is_checked_without_room_gestures():
    session,flow=runner([{'bounty_lobby','remaining_0'},{'home'}])
    result=flow.run_bounty({'mode':'public','max_runs':4,'room_wait_seconds':60})
    assert result['state']=='checked_unverified' and result['remaining']==0
    assert len(session.calls)==1


@pytest.mark.parametrize('frames,match',[
    ([{'unknown'}],'未知'),
    ([{'bounty_lobby','remaining_4'},{'room','boss_A_80'}],'卫鲤'),
    ([{'bounty_lobby','remaining_4'},{'actor_weili_jianxin'},{'room','boss_unknown'}],'BOSS'),
])
def test_unknown_page_actor_or_boss_stops_before_prepare(frames,match):
    session,flow=runner(frames)
    with pytest.raises(RuntimeError,match=match): flow.run_bounty({'mode':'public','max_runs':1,'room_wait_seconds':30})
    assert not any(call==(1120,665) for call in session.calls)


def test_timeout_leaves_only_recognized_room_and_reports_checked():
    clock=iter([0,0,31,31])
    session,flow=runner([{'bounty_lobby','remaining_4'},{'actor_weili_jianxin'},
                         {'room','boss_A_80'},{'room','boss_A_80'},{'bounty_parent'}],pause=lambda:None)
    flow.now=lambda:next(clock)
    result=flow.run_bounty({'mode':'public','max_runs':1,'room_wait_seconds':30})
    assert result['state']=='checked_unverified' and '超时' in result['reason']
    assert session.calls[-1]==(68,44)


def test_uncertain_receipt_never_completes_or_dismisses():
    frames=[{'bounty_lobby','remaining_4'},{'actor_weili_jianxin'},{'room','boss_A_80'},
            {'prepared','boss_A_80'},{'boss_hud_A_80'},{'ranking_A'}, {'bounty_lobby','remaining_3'}]
    session,flow=runner(frames)
    with pytest.raises(RuntimeError,match='奖励回执'): flow.run_bounty({'mode':'public','max_runs':1,'room_wait_seconds':60})
    assert session.index==5


def test_success_records_exact_receipt_before_dismissal_and_requires_rank_and_delta():
    events=[]
    class Journal:
        def record_receipt(self,task,image,label): events.append(('receipt',image,label)); return {'path':'receipts/x.png'}
    receipt={'reward_receipt'}
    frames=[{'bounty_lobby','remaining_4'},{'actor_weili_jianxin'},{'room','boss_A_80'},
            {'prepared','boss_A_80'},{'boss_hud_A_80'},receipt,{'ranking_A'},{'bounty_lobby','remaining_3'},{'home'}]
    session,flow=runner(frames,Journal())
    original=session.click
    def click(x,y): events.append(('click',session.index)); return original(x,y)
    session.click=click
    result=flow.run_bounty({'mode':'public','max_runs':1,'room_wait_seconds':60})
    assert result['state']=='completed' and result['completed_runs']==1
    assert events.index(('receipt',receipt,'reward')) < events.index(('click',5))


def test_stop_during_wait_never_fires_skill():
    session,flow=runner([{'bounty_lobby','remaining_4'},{'actor_weili_jianxin'},
                         {'room','boss_A_80'},{'prepared','boss_A_80'}])
    def pause(): session.cancel=True
    flow.pause=pause
    with pytest.raises(InterruptedError): flow.run_bounty({'mode':'public','max_runs':1,'room_wait_seconds':60})
    assert (90,360) not in session.calls


def test_treasure_is_readonly_manual_handoff_even_when_entry_is_present():
    session,flow=runner([{'gathering','treasure_entry'}])
    result=flow.run_treasure()
    assert result['state']=='checked_unverified' and '人工' in result['reason'] and session.calls==[]


@pytest.mark.skipif(not __import__('os').environ.get('MAA_NATIVE_DIR'),reason='MAA native opt-in required')
@pytest.mark.parametrize('file,node',[
    ('current_roster_probe.png','日常试炼_actor_weili_jianxin'),
    ('bounty_quick2.png','日常试炼_boss_A_80'),
    ('bounty_wait2.png','日常试炼_boss_hud_A_80'),
    ('bounty_wait3.png','日常试炼_reward_receipt'),
    ('bounty_result2.png','日常试炼_ranking_A'),
    ('bounty_daily_ready.png','日常试炼_remaining_4'),
    ('bounty_collapse_invite.png','日常试炼_remaining_3'),
])
def test_native_private_evidence_matches_exact_trial_predicates(tmp_path,file,node):
    import cv2,numpy as np,os
    from ninja_daily.runtime import Engine,bounded
    from maa.pipeline import JAnd,JOCR
    frame=ROOT.parents[1]/'.local/daily-core-device'/file
    assert frame.exists()
    class Bridge:
        def isReady(self): return True
        def isStopped(self): return False
        def isGameForeground(self): return True
        def tap(self,*args): pytest.fail('recognition probe cannot gesture')
        def swipe(self,*args): pytest.fail('recognition probe cannot gesture')
    engine=Engine(ROOT.parents[1]/'app/src/main/assets/mr3a',os.environ['MAA_NATIVE_DIR'],Bridge(),None,log_dir=tmp_path/'logs')
    image=cv2.imdecode(np.frombuffer(frame.read_bytes(),np.uint8),cv2.IMREAD_COLOR)
    image=cv2.resize(image,(1280,720),interpolation=cv2.INTER_AREA)
    data=engine.resource.get_node_data(node); kind=data['recognition']['type']
    param={'And':JAnd,'OCR':JOCR}[kind](**data['recognition']['param'])
    detail=bounded(engine.tasker.post_recognition(kind,param,image),20,require_success=False).get()
    assert any(n.recognition and n.recognition.hit for n in detail.nodes),node
