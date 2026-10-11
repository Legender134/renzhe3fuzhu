"""Opt-in recorded-image calibration; no device control and no reward fiction."""
from pathlib import Path
import importlib.util
import json
import shutil
import time
import pytest
from test_gameplay_visuals import native as base_native,frame,in_native_context


@pytest.fixture(scope='module')
def native(base_native,tmp_path_factory):
    # Use precisely the pinned wheel template; this isolated test overlay does
    # not generate vendor or claim that APK asset packaging has been verified.
    root=Path(__file__).resolve().parents[1]
    spec=importlib.util.spec_from_file_location('family_blessing_graphs',root/'scripts/family_blessing_graphs.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    bundle=tmp_path_factory.mktemp('family-blessing-native')
    (bundle/'image').mkdir();(bundle/'pipeline').mkdir()
    source=root/'.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46/assets/resource/image/家族祈福转盘.png'
    packaged=root/'app/src/main/assets/mr3a/resource/image/家族祈福转盘.png'
    if packaged.exists():
        # Maa appends images across bundles. Reuse the verified packaged image
        # rather than loading a second identical match into filtered_results.
        assert packaged.read_bytes()==source.read_bytes()
    else:
        shutil.copyfile(source,bundle/'image/家族祈福转盘.png')
    (bundle/'pipeline/blessing.json').write_text(json.dumps(module.family_blessing_graphs()['家族免费祈福'],ensure_ascii=False),'utf8')
    from ninja_daily.runtime import bounded
    bounded(base_native.resource.post_bundle(bundle),20)
    return base_native


def test_native_actual_free_panel_requires_each_independent_component(native):
    image=frame('goal_family_blessing_panel.png')
    def check(reco):
        for name in ('title','count','panel','free','button'):
            assert reco('玩法_family_blessing_'+name,image).hit,name
        for name,roi in [('title',(100,5,270,90)),('count',(210,580,230,36)),
                         ('free',(240,661,155,31)),('button',(260,622,95,42))]:
            masked=image.copy();x,y,w,h=roi;masked[y:y+h,x:x+w]=0
            assert not reco('玩法_family_blessing_'+name,masked).hit,name
    in_native_context(native,image,check)


def test_native_actual_blessing_loading_waits_readonly_and_rejects_broken_structure(native):
    from types import SimpleNamespace
    from ninja_daily.family_blessing import FamilyBlessingFlow
    from ninja_daily.visual_flow import FlowStopped
    loading=frame('goal_family_blessing_first_diagnostic.png')
    home=frame('goal_family_blessing_back.png')
    def check(reco):
        assert reco('玩法_loading_black',loading).hit
        for roi in ((0,110,1280,610),(0,0,480,110),(820,0,395,110)):
            masked=loading.copy();x,y,w,h=roi;masked[y:y+h,x:x+w]=255
            assert not reco('玩法_loading_black',masked).hit
        captures=iter((loading,home));s=SimpleNamespace(ready=lambda *a:None,capture=lambda:next(captures))
        f=FamilyBlessingFlow(s,reco,pause=lambda:None)
        f.wait_page('family_home',('home',))
        assert not f.attempted and f.image is home
        masked=loading.copy();masked[110:720,:]=255
        s.capture=lambda:masked
        with pytest.raises(FlowStopped):f.wait_page('family_home',('home',))
    in_native_context(native,loading,check)


def test_native_blessing_loading_wait_refuses_recorded_pause(native):
    from types import SimpleNamespace
    from ninja_daily.family_blessing import FamilyBlessingFlow
    from ninja_daily.visual_flow import FlowStopped
    image=frame('expanded_arena_fix9_paused.png')
    def check(reco):
        assert reco('玩法_pve_navigation_guard',image).hit
        s=SimpleNamespace(ready=lambda *a:None,capture=lambda:image)
        f=FamilyBlessingFlow(s,reco,pause=lambda:None)
        with pytest.raises(FlowStopped,match='弹窗或安全'):f.wait_page('family_home',('home',))
        assert not f.attempted
    in_native_context(native,image,check)


def test_native_actual_blessing_entry_animation_waits_for_complete_stable_panel(native):
    from types import SimpleNamespace
    from ninja_daily.family_blessing import FamilyBlessingFlow
    animation=frame('goal_family_blessing_retry_diagnostic.png')
    stable=frame('goal_family_blessing_retry_after_wait.png')
    def check(reco):
        assert not reco('玩法_family_blessing_panel',animation).hit
        assert reco('玩法_family_blessing_panel',stable).hit
        captures=iter((animation,stable));s=SimpleNamespace(ready=lambda *a:None,capture=lambda:next(captures))
        f=FamilyBlessingFlow(s,reco,pause=lambda:None)
        f.wait_page('family_blessing_panel',('family_home',))
        assert not f.attempted and f.image is stable and f.count()==0
        assert f.hit('family_blessing_free')
    in_native_context(native,animation,check)


@pytest.mark.parametrize('file',['goal_family_home_for_blessing.png','goal_family_blessing_back.png',
                                'goal_family_player_popup_closed.png','oct02_r97_family_diagnostic.png'])
def test_native_recorded_wheel_is_unique_and_inside_the_fixed_search_region(native,file):
    from ninja_daily.family_blessing import FamilyBlessingFlow
    from types import SimpleNamespace
    image=frame(file)
    def check(reco):
        f=FamilyBlessingFlow(SimpleNamespace(ready=lambda *a:None),reco);f.image=image
        f.safe();box=f.wheel()
        assert 240<=box[0]<box[0]+box[2]<=485 and 405<=box[1]<box[1]+box[3]<=555
        masked=image.copy();x,y,w,h=box;masked[y:y+h,x:x+w]=0
        assert not reco('玩法_family_blessing_wheel',masked).hit
    in_native_context(native,image,check)


@pytest.mark.parametrize('file',['goal_family_blessing_back.png','oct02_r97_family_diagnostic.png'])
def test_family_home_label_keeps_all_four_glyphs(native,file):
    image=frame(file)
    def check(reco):
        assert reco('玩法_family_dress',image).hit
        assert reco('玩法_family_home',image).hit
        for x in (1032,1057,1082,1107):
            masked=image.copy();masked[677:710,x:x+23]=0
            assert not reco('玩法_family_home',masked).hit
        masked=image.copy();masked[677:720,1130:1280]=0
        assert not reco('玩法_family_home',masked).hit
    in_native_context(native,image,check)


def test_native_actual_player_popup_is_a_stop_not_a_free_blessing_page(native):
    image=frame('goal_family_blessing_free_before.png')
    def check(reco):
        overlay=reco('玩法_family_blessing_player_overlay',image)
        assert overlay.hit
        assert list(overlay.box)==list(reco('玩法_family_blessing_player_info',image).box)
        for roi in ((140,66,120,50),(345,65,75,45),(200,180,700,350)):
            masked=image.copy();x,y,w,h=roi;masked[y:y+h,x:x+w]=0
            assert not reco('玩法_family_blessing_player_overlay',masked).hit
        assert not reco('玩法_family_blessing_panel',image).hit
        assert not reco('玩法_family_blessing_free',image).hit
    in_native_context(native,image,check)


def test_native_registered_callback_home_wheel_free_then_unknown_preserves_diagnostic(native,tmp_path,monkeypatch):
    """Real registration/body/GuardedContext; host capture and clicks are fake."""
    from types import SimpleNamespace
    from ninja_daily import family_blessing
    from ninja_daily.callbacks import register_callbacks
    from ninja_daily.journal import Journal
    root=Path(__file__).resolve().parents[1]
    images={'home':frame('goal_family_blessing_home.png'),
            'family':frame('goal_family_blessing_back.png'),
            'panel':frame('goal_family_blessing_panel.png')}
    images['unknown']=images['panel'].copy();images['unknown'][:]=30
    class Session:
        def __init__(self):self.scene='home';self.calls=[];self.failure='';self.captures=0
        def ready(self,*args):
            if self.failure:raise RuntimeError(self.failure)
        def capture(self):self.captures+=1;return images[self.scene]
        def click(self,x,y):
            scene=self.scene
            if scene=='home':assert 760<=x<=1010 and 370<=y<=540
            elif scene=='family':assert (x,y)==(416,476)
            elif scene=='panel':assert 260<=x<=355 and 622<=y<=664
            else:pytest.fail('unknown page must not be clicked')
            self.calls.append((scene,x,y));self.scene={'home':'family','family':'panel','panel':'unknown'}[scene];return True
        def swipe(self,*a):pytest.fail('no swipe in blessing')
        def block_gestures(self,reason):self.failure=reason
    session=Session();journal=Journal(tmp_path/'journal');journal.start_run({'tasks':['family_blessing']})
    class Registration:
        def __init__(self):self.actions={}
        def register_custom_action(self,name,instance):
            self.actions[name]=instance;return native.resource.register_custom_action(name,instance)
        def register_custom_recognition(self,name,instance):
            return native.resource.register_custom_recognition(name,instance)
    registration=Registration();timings=[];base=family_blessing.FamilyBlessingFlow
    class TimedFlow(base):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs,pause=lambda:None)
        def act(self,*args,**kwargs):
            started=time.monotonic();result=super().act(*args,**kwargs)
            timings.append((args[0],time.monotonic()-started))
            return result
    # Fake host pause/capture/click; real fresh checks, callback class and latch.
    monkeypatch.setattr(family_blessing,'FamilyBlessingFlow',TimedFlow)
    retained=register_callbacks(registration,session,root/'vendor/mr3a',journal=journal)
    def check(reco):
        result=registration.actions['FamilyBlessingFlow'].run(SimpleNamespace(run_recognition=reco),
            SimpleNamespace(custom_action_param=json.dumps({'task':'family_blessing'})))
        assert not result.success and '奖励界面' in session.failure
    in_native_context(native,images['home'],check)
    assert [c[0] for c in session.calls]==['home','family','panel'] and session.scene=='unknown'
    assert not journal.data['receipts']
    evidence=session.gameplay_failure['evidence']
    assert any(e.get('kind')=='claim_attempts' and e['attempted'] for e in evidence)
    assert any(e.get('kind')=='diagnostic' for e in evidence)
    assert all(elapsed<1.7 for _,elapsed in timings),timings
    print('blessing_fresh_registered_actions_with_fake_pause',timings)


def test_native_complete_panel_family_home_return_fresh_path(native):
    """Return navigation only; no synthetic paid count or reward inference."""
    from ninja_daily.family_blessing import FamilyBlessingFlow
    from ninja_daily.callbacks import GuardedContext
    from types import SimpleNamespace
    images={'panel':frame('goal_family_blessing_panel.png'),
            'family':frame('goal_family_blessing_back.png'),
            'home':frame('goal_family_blessing_home.png')}
    calls=[];scene=['panel'];timings=[]
    def click(x,y):
        assert x<125 and y<100
        calls.append((scene[0],x,y));scene[0]={'panel':'family','family':'home'}[scene[0]];return True
    session=SimpleNamespace(ready=lambda *a:None,capture=lambda:images[scene[0]],click=click)
    def check(reco):
        f=FamilyBlessingFlow(session,GuardedContext(SimpleNamespace(run_recognition=reco),session).run_recognition,pause=lambda:None)
        original=f.act
        def timed(*a,**k):
            started=time.monotonic();result=original(*a,**k);timings.append((a[0],time.monotonic()-started));return result
        f.act=timed;f.home()
    in_native_context(native,images['panel'],check)
    assert scene[0]=='home' and [c[0] for c in calls]==['panel','family']
    assert all(elapsed<1.7 for _,elapsed in timings),timings
    print('blessing_fresh_return_actions',timings)
