"""Recorded exit/sign-in regression; fake ACKs are not device completion."""
import hashlib
import json
import os
from pathlib import Path

import pytest

from test_launch_overlay import launch_graph
from test_gameplay_visuals import native, in_native_context, frame

ROOT=Path(__file__).resolve().parents[1]
FILES={
    'exit':('r185_oct07_launch_prepare_start_checked.png','a1330ef29cc28bea2694f6e66a97b94d705d5c8f62238430c31066379a340b70'),
    'signin':('r185_oct07_exit_cancel_1201.png','8252b4c69f386866666288fd9fcbb81aba12832bdc7a826f6ba449fa0165694d'),
}

def actual(name):
    import cv2
    import numpy as np
    filename,sha=FILES[name]
    path=ROOT/'.local/expanded-gameplay-20260907'/filename
    if not path.exists():
        base=Path(os.environ.get('NINJA_DAILY_FRAME_DIR') or Path.home()/'.codex/tmp/ninja-daily-20261003')
        path=base/filename
    assert path.is_file(), 'mandatory recorded Oct7 frame missing'
    raw=path.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==sha
    return cv2.resize(cv2.imdecode(np.frombuffer(raw,np.uint8),1),(1280,720),interpolation=cv2.INTER_AREA)

def load(native,launch_graph,tmp_path):
    from ninja_daily.runtime import bounded
    bundle=tmp_path/'launch-exit';(bundle/'pipeline').mkdir(parents=True)
    (bundle/'pipeline/launch.json').write_text(json.dumps(launch_graph,ensure_ascii=False),'utf8')
    assert native.resource.use_cpu()
    bounded(native.resource.post_bundle(bundle),15)

def first(graph,reco,image,entry='启动游戏entry'):
    return next((name for name in graph[entry]['next'] if reco(name,image).hit),None)

def test_actual_exit_intercepts_signin_underlay_and_cancel_target(native,launch_graph,tmp_path):
    load(native,launch_graph,tmp_path);image=actual('exit')
    def check(reco):
        # The old predicate still hits: only one tick survives the occlusion.
        assert reco('离线启动签到领取',image).hit
        assert first(launch_graph,reco,image)=='离线启动退出取消'
        for entry in ('离线启动主页等待','离线启动签到页面','离线启动签到没有右侧勾勾','离线启动签到没有上层勾勾','离线启动签到等待关闭'):
            assert first(launch_graph,reco,image,entry)=='离线启动退出取消'
        box=reco('离线启动退出取消',image).box
        assert 430<=box.x<505 and 490<=box.y<540 and box.x+box.w<555
        assert launch_graph['离线启动退出取消']['action']=={'type':'Click'}
        assert launch_graph['离线启动退出取消']['max_hit']==1
    in_native_context(native,image,check)

def test_actual_bright_signin_keeps_original_three_ticks_day4_target(native,launch_graph,tmp_path):
    load(native,launch_graph,tmp_path);image=actual('signin')
    def check(reco):
        assert not reco('离线启动退出取消',image).hit
        assert not reco('离线启动退出提示任务出错',image).hit
        assert first(launch_graph,reco,image)=='离线启动签到页面'
        result=reco('离线启动签到上层勾勾',image)
        assert len(result.filtered_results)==3
        assert result.box.x==693 and result.box.y==465
        assert launch_graph['离线启动签到领取']['action']['param']['target_offset']==[117,-115,38,50]
    in_native_context(native,image,check)

@pytest.mark.parametrize('missing',['离线启动退出标题','离线启动退出正文','离线启动退出取消字样'])
def test_partial_exit_stops_without_clicking_underlying_signin(native,launch_graph,tmp_path,missing):
    from ninja_daily.runtime import bounded
    from ninja_daily.evidence import classify
    load(native,launch_graph,tmp_path);image=actual('exit')
    x,y,w,h=launch_graph[missing]['recognition']['param']['roi']
    image[y:y+h,x:x+w]=0  # Explicit synthetic missing-identity negative.
    def check(reco):
        assert not reco('离线启动退出取消',image).hit
        assert first(launch_graph,reco,image)=='离线启动退出提示任务出错'
    in_native_context(native,image,check)
    capture,click=native.session.capture,native.session.click
    calls=[]
    try:
        native.session.capture=lambda:image
        native.session.click=lambda x,y:calls.append((x,y)) or True
        job=bounded(native.tasker.post_task('启动游戏entry'),30,require_success=False)
        rows=[dict(name=n.name,success=n.completed and (n.action is None or n.action.success)) for n in job.get().nodes]
        assert not calls
        assert classify('launch',rows,job.succeeded,False)['state']=='failed'
    finally:
        native.session.capture,native.session.click=capture,click

def test_native_cancel_recaptures_before_original_day4_claim(native,launch_graph,tmp_path):
    from ninja_daily.runtime import bounded
    load(native,launch_graph,tmp_path)
    capture,click=native.session.capture,native.session.click
    scene=[actual('exit')];calls=[]
    try:
        native.session.capture=lambda:scene[0]
        def tap(x,y):
            calls.append((x,y))
            if len(calls)==1:
                assert 441<=x<503 and 500<=y<538
                scene[0]=actual('signin')
            elif len(calls)==2:
                assert 810<=x<890 and 350<=y<442  # Day4, not occluded Day2.
                scene[0]=frame('sep22_launch_r11_result.png')
            elif len(calls)==3:
                assert 519<=x<760 and 596<=y<691
                scene[0]=frame('goal_arena_r9_bounded_reset_home.png')
            else:pytest.fail('unexpected extra click')
            return True
        native.session.click=tap
        job=bounded(native.tasker.post_task('启动游戏entry'),45,require_success=False)
        assert job.succeeded and len(calls)==3
        names=[n.name for n in job.get().nodes]
        assert names.index('离线启动退出取消')<names.index('离线启动签到领取')<names.index('离线启动签到奖励确认')
        assert names[-1]=='启动游戏到了主页面'
    finally:
        native.session.capture,native.session.click=capture,click
