"""Private narrow panel replay, opt-in only; never a device completion claim."""
import importlib.util
import shutil
import time
from pathlib import Path
import pytest
from test_gameplay_visuals import native as base_native, frame, in_native_context

ROOT=Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def native(base_native, tmp_path_factory):
    from ninja_daily.runtime import bounded
    # Keep candidate replay independent of root's generated assets. This is a
    # temporary native resource image, copied from the fixed original asset.
    source=ROOT/'.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46/assets/resource/image/决胜狭路亮色宝箱.png'
    if not source.exists(): pytest.skip('pinned upstream chest image unavailable')
    bundle=tmp_path_factory.mktemp('narrow-panel-template'); (bundle/'image').mkdir(); missing=False
    for candidate in (source, ROOT/'vendor/mr3a/resource/image/local-narrow-reward-close.png'):
        name=candidate.name; packaged=base_native.root/'resource/image'/name
        if packaged.exists():
            assert packaged.read_bytes()==candidate.read_bytes(),name
        else:
            shutil.copyfile(candidate,bundle/'image'/name); missing=True
    if missing:bounded(base_native.resource.post_bundle(bundle),20)
    spec=importlib.util.spec_from_file_location('narrow_daily_candidate',ROOT/'scripts/duel_daily_graphs.py')
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    assert base_native.resource.override_pipeline(module.duel_daily_graphs()['决斗每日目标'])
    return base_native


@pytest.mark.parametrize('file', ['goal_day8_narrow_rewards.png','goal_day8_narrow_detail_dismissed.png'])
def test_native_recorded_narrow_panel_reads_exact_rules_and_three_present_only_slots(native,file):
    image=frame(file)
    def check(reco):
        missing=[]
        for name in ('title','rule_1','rule_2','close_x','panel',
                     *[s+'_'+p for s in ('left','middle','right') for p in ('icon','quantity')]):
            detail=reco('玩法_narrow_daily_'+name,image)
            print('narrow_panel_leaf',file,name,detail.hit,detail.raw_detail,flush=True)
            if not detail.hit:missing.append(name)
            if detail.hit and name.endswith('_icon'):assert len(detail.filtered_results)==1
        assert not missing,missing
        assert not reco('玩法_narrow_daily_detail',image).hit
    in_native_context(native,image,check)


@pytest.mark.parametrize('name,roi', [
    ('title',(595,108,115,45)), ('rule_1',(317,360,640,34)), ('rule_2',(317,394,485,34)),
    ('close_x',(965,57,94,94)), ('left_icon',(407,208,103,102)),
    ('middle_icon',(588,208,103,102)), ('right_icon',(768,208,103,102)),
    ('left_quantity',(486,273,15,25)),('middle_quantity',(666,273,15,25)),
    ('right_quantity',(846,273,15,25))])
def test_native_each_masked_rule_slot_or_quantity_cannot_pass_complete_read(native,name,roi):
    image=frame('goal_day8_narrow_rewards.png'); x,y,w,h=roi; image[y:y+h,x:x+w]=0
    def check(reco):
        assert not reco('玩法_narrow_daily_'+name,image).hit
        # Every read still requires the full panel before close is reachable.
        # The later fresh X action has a separate modal identity contract.
        assert not reco('玩法_narrow_daily_panel',image).hit
    in_native_context(native,image,check)


def test_native_lobby_exact_task_entry_and_detail_are_independent(native):
    image=frame('goal_day8_narrow_lobby.png'); detail=frame('goal_day8_narrow_chest_detail.png')
    def check(reco):
        assert reco('玩法_narrow_daily_open',image).hit
        assert not reco('玩法_narrow_daily_title',image).hit
        assert reco('玩法_narrow_daily_detail',detail).hit
        masked=image.copy(); masked[65:100,865:930]=0
        assert not reco('玩法_narrow_daily_open',masked).hit
    in_native_context(native,image,check)


@pytest.mark.parametrize('file', ['goal_day8_narrow_chest_detail.png','expanded_arena_fix9_paused.png',
    'goal_day8_3v3_daily_panel.png','goal_quiz_glow_reward_stale.png'])
def test_native_other_pages_or_chest_details_cannot_authorize_any_narrow_panel_gesture(native,file):
    image=frame(file)
    from ninja_daily.daily_objectives import read_narrow_rewards
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.visual_flow import FlowStopped
    class Session:
        def ready(self,*a):pass
        def capture(self):return image
        def click(self,*a):pytest.fail('unexpected native negative gesture')
    class Journal:
        def record_diagnostic(self,*a):pytest.fail('unexpected successful negative inspection')
    def check(reco):
        with pytest.raises(FlowStopped):read_narrow_rewards(GameplayFlow(Session(),reco,journal=Journal(),pause=lambda:None))
    in_native_context(native,image,check)


def test_native_complete_read_and_fresh_close_persist_real_panel_png_with_no_receipt(native,tmp_path):
    from ninja_daily.daily_objectives import read_narrow_rewards
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.journal import Journal
    images={'lobby':frame('goal_day8_narrow_lobby.png'), 'panel':frame('goal_day8_narrow_rewards.png')}
    class Session:
        def __init__(self):self.scene='lobby'; self.calls=[]
        def ready(self,*a):pass
        def capture(self):return images[self.scene]
        def click(self,x,y):
            if self.scene=='lobby':assert 865<=x<=930 and 65<=y<=100
            else:assert 965<=x<=1059 and 57<=y<=151
            self.calls.append((self.scene,x,y)); self.scene='panel' if self.scene=='lobby' else 'lobby';return True
    s=Session(); j=Journal(tmp_path/'journal'); j.start_run({'tasks':['narrow']}); timings=[]
    class TimedFlow(GameplayFlow):
        def act(self,*a,**kw):
            started=time.monotonic();value=super().act(*a,**kw)
            timings.append((a[0],time.monotonic()-started));return value
    def check(reco):
        f=TimedFlow(s,reco,journal=j,pause=lambda:None); evidence=read_narrow_rewards(f)
        assert evidence['inspection_complete'] and not j.data['receipts']
        d=next(e for e in f.evidence if e['kind']=='diagnostic')
        assert (j.root/d['path']).exists() and d['sha256']
    in_native_context(native,images['lobby'],check)
    assert len(s.calls)==2 and s.scene=='lobby' and all(t<1.7 for _,t in timings)
    print('narrow_read_fake_host_fresh',timings,flush=True)
