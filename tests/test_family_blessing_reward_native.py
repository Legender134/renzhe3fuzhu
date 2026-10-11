"""Private recorded reward proofs; fake host gestures are not Android receipts."""
import json
import time
from pathlib import Path
from types import SimpleNamespace
import pytest
from test_family_blessing_native import native,base_native
from test_gameplay_visuals import frame,in_native_context


def test_native_full_family_reward_requires_current_names_not_early_animation(native):
    current=frame('goal_family_blessing_actual_reward_current.png')
    early=frame('goal_family_blessing_actual_reward.png')
    def check(reco):
        for part in ('reward_family_title','count_one','reward_title','reward_currency','reward_amount','reward_confirm_text','reward'):
            d=reco('玩法_family_blessing_'+part,current)
            assert d.hit,(part,d.raw_detail)
        assert not reco('玩法_family_blessing_reward',early).hit
        assert not reco('玩法_family_blessing_free',current).hit
    in_native_context(native,current,check)


@pytest.mark.parametrize('part,roi',[
    ('reward_family_title',[100,5,270,90]),('count_one',[210,580,230,36]),
    ('reward_title',[550,85,190,65]),('reward_currency',[220,420,120,48]),
    ('reward_amount',[270,350,65,45]),('reward_confirm_text',[590,620,110,50])])
def test_native_family_reward_confirm_refuses_each_missing_original_component(native,part,roi):
    image=frame('goal_family_blessing_actual_reward_current.png');x,y,w,h=roi;image[y:y+h,x:x+w]=0
    def check(reco):
        assert not reco('玩法_family_blessing_'+part,image).hit
        assert not reco('玩法_family_blessing_reward_confirm',image).hit
    in_native_context(native,image,check)


@pytest.mark.parametrize('file',[
    'goal_family_blessing_panel.png','goal_quiz_weekly_first_probe.png','goal_quiz_glow_reward_stale.png',
    'goal_first_reward_diagnostic.png','shop_d_dialog.png','expanded_arena_fix9_paused.png'])
def test_native_family_reward_confirm_rejects_other_rewards_and_counts(native,file):
    image=frame(file)
    in_native_context(native,image,lambda reco:assert_no_reward(reco,image))


def assert_no_reward(reco,image):
    assert not reco('玩法_family_blessing_reward_confirm',image).hit


@pytest.mark.parametrize('recovering',[False,True])
def test_native_registered_reward_callback_reproves_before_confirm_and_preserves_receipt_scope(native,tmp_path,monkeypatch,recovering):
    from ninja_daily import family_blessing
    from ninja_daily.callbacks import register_callbacks
    from ninja_daily.journal import Journal
    root=Path(__file__).resolve().parents[1]
    images={'panel':frame('goal_family_blessing_panel.png'),
            'reward':frame('goal_family_blessing_actual_reward_current.png')}
    class Session:
        def __init__(self):self.scene='reward' if recovering else 'panel';self.failure='';self.calls=[]
        def ready(self,*a):
            if self.failure:raise RuntimeError(self.failure)
        def capture(self):
            if self.scene=='after':raise RuntimeError('post-confirm actual frame awaits device validation')
            return images[self.scene]
        def click(self,x,y):
            if self.scene=='panel':assert 260<=x<=355 and 622<=y<=664
            else:assert self.scene=='reward' and 590<=x<=700 and 620<=y<=670
            self.calls.append(self.scene);self.scene='reward' if self.scene=='panel' else 'after';return True
        def block_gestures(self,reason):self.failure=reason
    session=Session();journal=Journal(tmp_path/'journal');journal.start_run({'tasks':['family_blessing']})
    class Registration:
        def __init__(self):self.actions={}
        def register_custom_action(self,name,instance):
            self.actions[name]=instance;return native.resource.register_custom_action(name,instance)
        def register_custom_recognition(self,name,instance):
            return native.resource.register_custom_recognition(name,instance)
    registration=Registration();base=family_blessing.FamilyBlessingFlow;timings=[]
    class TimedFlow(base):
        def __init__(self,*a,**kw):super().__init__(*a,**kw,pause=lambda:None)
        def act(self,*a,**kw):
            started=time.monotonic();value=super().act(*a,**kw);timings.append((a[0],time.monotonic()-started));return value
    monkeypatch.setattr(family_blessing,'FamilyBlessingFlow',TimedFlow)
    retained=register_callbacks(registration,session,root/'vendor/mr3a',journal=journal)
    def check(reco):
        result=registration.actions['FamilyBlessingFlow'].run(SimpleNamespace(run_recognition=reco),
            SimpleNamespace(custom_action_param=json.dumps({'task':'family_blessing'})))
        assert not result.success and 'post-confirm actual frame' in session.failure
    in_native_context(native,images[session.scene],check)
    assert session.calls==(['reward'] if recovering else ['panel','reward'])
    assert len(journal.data['receipts'])==(0 if recovering else 1)
    evidence=session.gameplay_failure['evidence']
    assert any(e.get('kind')=='claim_attempts' and e.get('attempted') is not recovering for e in evidence)
    if recovering:assert any(e.get('kind')=='reward_recovery' for e in evidence)
    assert all(elapsed<1.7 for _,elapsed in timings)
    print('family_reward_registered_fresh',recovering,timings,flush=True)
