"""An arriving event panel cannot click until the entire identity is rendered."""
from pathlib import Path
import json,shutil
import cv2,numpy as np
import pytest
from test_gameplay_visuals import native,in_native_context
from test_launch_overlay import launch_graph,ROOT

def actual(name):
    path=ROOT/'.local/expanded-gameplay-20260907'/name
    assert path.is_file(),'mandatory actual launch frame missing'
    return cv2.resize(cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),1),(1280,720),interpolation=cv2.INTER_AREA)

@pytest.fixture
def engine(native,launch_graph,tmp_path):
    from ninja_daily.runtime import bounded
    bundle=tmp_path/'launch';(bundle/'pipeline').mkdir(parents=True);(bundle/'image').mkdir()
    for name in ('local-launch-shanhai-signin.png','local-launch-3v3-notice-title.png','local-launch-3v3-notice-close.png'):
        shutil.copyfile(ROOT/'vendor/mr3a/resource/image'/name,bundle/'image'/name)
    (bundle/'pipeline/launch.json').write_text(json.dumps(launch_graph,ensure_ascii=False),'utf8')
    bounded(native.resource.post_bundle(bundle),15)
    return native

def test_actual_panel_waits_without_authorizing_incomplete_day_word(engine):
    panel=actual('oct04_shanhai_day2.png')
    def check(r):
        assert r('离线启动山海签到等待',panel).hit
        assert r('离线启动山海签到关闭',panel).hit
        for roi in ((190,294,107,46),(392,294,104,46)):
            x,y,w,h=roi;partial=panel.copy();partial[y:y+h,x:x+w]=0
            assert r('离线启动山海签到等待',partial).hit
            assert not r('离线启动山海签到关闭',partial).hit
    in_native_context(engine,panel,check)

@pytest.mark.parametrize('stabilizes',[False,True])
def test_partial_then_complete_panel_only_dismisses_once_after_new_capture(engine,stabilizes):
    from ninja_daily.runtime import bounded
    from ninja_daily.evidence import classify
    panel=actual('oct04_shanhai_day2.png');partial=panel.copy();partial[294:340,392:496]=0
    home=actual('oct04_shanhai_home.png');count=[0];closed=[False];calls=[]
    capture,click=engine.session.capture,engine.session.click
    def shot():
        count[0]+=1
        return home if closed[0] else panel if stabilizes and count[0]>1 else partial
    def tap(x,y):
        assert stabilizes and count[0]>1 and (x,y)==(40,45)
        calls.append((x,y));closed[0]=True;return True
    engine.session.capture,engine.session.click=shot,tap
    try:
        job=bounded(engine.tasker.post_task('启动游戏entry'),25,require_success=False)
        rows=[dict(name=n.name,success=n.completed and (n.action is None or n.action.success)) for n in job.get().nodes]
        assert len(calls)==int(stabilizes)
        assert classify('launch',rows,job.succeeded,False)['state']==('completed' if stabilizes else 'failed')
    finally:engine.session.capture,engine.session.click=capture,click
