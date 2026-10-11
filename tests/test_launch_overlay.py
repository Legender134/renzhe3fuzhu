"""Home icons visible behind sign-in must not terminate startup."""
import json
import sys
from pathlib import Path

import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from prepare_vendor import free_graphs


@pytest.fixture(scope='module')
def launch_graph():
    source=ROOT/'.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46'
    if not source.exists():pytest.skip('pinned upstream source unavailable')
    return free_graphs(source)['启动游戏']


def test_modal_routes_precede_home_and_cannot_fall_through_to_it(launch_graph):
    graph=launch_graph
    assert graph['启动游戏entry']['next']==[
        '离线启动退出取消','离线启动退出提示任务出错','离线启动收起悬赏邀请','离线启动邀请任务出错','离线启动登录','离线启动签到页面','离线启动山海签到等待','离线启动山海签到关闭','离线启动过期提示确认',
        '离线启动3v3公告关闭','离线启动同庆公告关闭','离线启动皮肤赠送关闭','离线启动提示未完整','离线启动签到奖励恢复','离线启动奖励阻挡','离线启动主页等待']
    assert graph['离线启动主页等待']['post_delay']==2000
    assert graph['离线启动主页等待']['recognition']==graph['启动游戏到了主页面']['recognition']
    assert graph['离线启动主页等待'].get('action',{'type':'DoNothing'})=={'type':'DoNothing'}
    assert graph['离线启动主页等待']['next']==[
        '离线启动退出取消','离线启动退出提示任务出错','离线启动收起悬赏邀请','离线启动邀请任务出错','离线启动签到页面','离线启动山海签到等待','离线启动山海签到关闭','离线启动过期提示确认',
        '离线启动3v3公告关闭','离线启动同庆公告关闭','离线启动皮肤赠送关闭','离线启动提示未完整','离线启动签到奖励恢复','离线启动奖励阻挡','启动游戏到了主页面']
    assert graph['离线启动签到页面']['next']==['离线启动退出取消','离线启动退出提示任务出错','离线启动收起悬赏邀请','离线启动邀请任务出错','离线启动签到没有右侧勾勾','离线启动签到关闭']
    assert graph['离线启动签到等待关闭']['next']==['离线启动退出取消','离线启动退出提示任务出错','离线启动收起悬赏邀请','离线启动邀请任务出错','离线启动签到关闭']
    assert graph['离线启动签到奖励确认']['next']==['启动游戏entry']
    assert graph['离线启动签到奖励恢复']['recognition']['param']=={
        'all_of':['离线启动奖励标题','离线启动签到恢复物品','离线启动奖励确定字样'],'box_index':2}
    assert graph['启动游戏到了主页面']['recognition']['param']['all_of']==['玩法_home']
    for name in ('离线启动签到没有右侧勾勾','离线启动签到没有上层勾勾'):
        assert graph[name]['inverse'] is True and graph[name]['next']
    for node in graph.values():
        for child in node.get('recognition',{}).get('param',{}).get('all_of',[]):
            assert not graph.get(child,{}).get('inverse',False)


@pytest.mark.parametrize('file,expected',[
    ('oct02_game_loaded.png','离线启动登录'),
    ('oct02_r90_signin_stable.png','离线启动签到页面'),
    ('oct02_r90_progress_b.png','离线启动山海签到等待'),
    ('oct02_expired_stable.png','离线启动过期提示确认'),
    ('oct02_r95_stable.png','离线启动3v3公告关闭'),
    ('oct02_r96_invitation_diagnostic.png','离线启动3v3公告关闭'),
    ('sep22_after_launch.png','离线启动签到页面'),
    ('sep22_launch_r11_result.png','离线启动签到奖励恢复'),
    ('sep22_recovery_home.png',None),  # Seasonal sign-in is still a modal.
    ('goal_arena_r9_bounded_reset_home.png','离线启动主页等待'),
])
def test_native_current_signin_background_cannot_report_home(launch_graph,tmp_path,native,file,expected):
    from ninja_daily.runtime import bounded
    from test_gameplay_visuals import frame,in_native_context
    bundle=tmp_path/'launch'
    (bundle/'pipeline').mkdir(parents=True)
    (bundle/'image').mkdir()
    import shutil
    for asset in ('local-launch-shanhai-signin.png','local-launch-3v3-notice-title.png','local-launch-3v3-notice-close.png'):
        shutil.copyfile(ROOT/'vendor/mr3a/resource/image'/asset,bundle/'image'/asset)
    (bundle/'pipeline/launch.json').write_text(json.dumps(launch_graph,ensure_ascii=False),'utf8')
    assert native.resource.use_cpu()
    bounded(native.resource.post_bundle(bundle),15)
    image=frame(file)
    def check(reco):
        assert reco('离线启动登录',image).hit is (expected=='离线启动登录')
        # This small information popup leaves the existing HOME anchors visible.
        # The ordered notice proofs must intercept it before HOME termination.
        assert reco('启动游戏到了主页面',image).hit is (expected in ('离线启动主页等待','离线启动过期提示确认'))
        if expected=='离线启动签到页面':
            assert reco('离线启动签到页面',image).hit
        first=next((name for name in launch_graph['启动游戏entry']['next'] if reco(name,image).hit),None)
        assert first==expected
        for unrelated in ('离线启动山海签到关闭','离线启动过期提示确认','离线启动3v3公告关闭'):
            assert reco(unrelated,image).hit is (expected==unrelated or
                (unrelated=='离线启动山海签到关闭' and expected=='离线启动山海签到等待'))
        # Replay the second captured frame: a late sign-in routes into its
        # modal handler instead of completing from a previous HOME image.
        if expected=='离线启动签到页面':
            second=next((name for name in launch_graph['离线启动主页等待']['next'] if reco(name,image).hit),None)
            assert second=='离线启动签到页面'
        if expected=='离线启动签到页面':
            assert reco('离线启动签到领取',image).hit or reco('离线启动签到首日领取',image).hit
        elif expected=='离线启动签到奖励恢复':
            # Removing any of the three observed recovery proofs must prevent
            # dismissal of an arbitrary reward with a similar confirm button.
            for x,y,w,h in ((350,60,580,160),(475,417,340,45),(519,596,241,95)):
                masked=image.copy();masked[y:y+h,x:x+w]=0
                assert not reco('离线启动签到奖励恢复',masked).hit
    in_native_context(native,image,check)


@pytest.mark.parametrize('file,node',[
    ('oct02_r90_progress_b.png','离线启动山海签到标题'),
    ('oct02_r90_progress_b.png','离线启动山海签到首日'),
    ('oct02_r90_progress_b.png','离线启动山海签到次日'),
    ('oct02_expired_stable.png','离线启动过期提示标题'),
    ('oct02_expired_stable.png','离线启动过期提示正文'),
    ('oct02_expired_stable.png','离线启动过期提示按钮'),
    ('oct02_r95_stable.png','离线启动3v3公告标题'),
    ('oct02_r95_stable.png','离线启动3v3公告文字'),
    ('oct02_r95_stable.png','离线启动3v3公告叉叉'),
])
def test_known_notice_missing_identity_cannot_dismiss(launch_graph,tmp_path,native,file,node):
    from ninja_daily.runtime import bounded
    from test_gameplay_visuals import frame,in_native_context
    import shutil
    bundle=tmp_path/'launch';(bundle/'pipeline').mkdir(parents=True);(bundle/'image').mkdir()
    for asset in ('local-launch-shanhai-signin.png','local-launch-3v3-notice-title.png','local-launch-3v3-notice-close.png'):
        shutil.copyfile(ROOT/'vendor/mr3a/resource/image'/asset,bundle/'image'/asset)
    (bundle/'pipeline/launch.json').write_text(json.dumps(launch_graph,ensure_ascii=False),'utf8')
    bounded(native.resource.post_bundle(bundle),15)
    image=frame(file);x,y,w,h=launch_graph[node]['recognition']['param']['roi']
    image[y:y+h,x:x+w]=0  # Explicit synthetic mask, not a recorded device state.
    target=('离线启动山海签到关闭' if '山海' in node else
            '离线启动3v3公告关闭' if '3v3' in node else '离线启动过期提示确认')
    def check(reco):
        assert reco(target,image).hit is False
        if node=='离线启动山海签到标题':
            # With the entire event title removed, no known modal identity
            # remains. Its full-screen body still prevents HOME completion.
            assert reco('启动游戏到了主页面',image).hit is False
        else:
            assert reco('离线启动提示未完整',image).hit is True
        assert launch_graph['离线启动提示未完整']['action']=={'type':'StopTask'}
    in_native_context(native,image,check)


from test_gameplay_visuals import native


def test_native_ad_close_click_stays_inside_cross_and_requires_home(launch_graph,tmp_path,native):
    """Real pipeline actions use fake capture/ACK; not device acceptance."""
    from ninja_daily.runtime import bounded
    from ninja_daily.evidence import classify
    from test_gameplay_visuals import frame
    import shutil
    bundle=tmp_path/'launch';(bundle/'pipeline').mkdir(parents=True);(bundle/'image').mkdir()
    for asset in ('local-launch-shanhai-signin.png','local-launch-3v3-notice-title.png','local-launch-3v3-notice-close.png'):
        shutil.copyfile(ROOT/'vendor/mr3a/resource/image'/asset,bundle/'image'/asset)
    (bundle/'pipeline/launch.json').write_text(json.dumps(launch_graph,ensure_ascii=False),'utf8')
    bounded(native.resource.post_bundle(bundle),15)
    ad=frame('oct02_r96_invitation_diagnostic.png');home=frame('goal_arena_r9_bounded_reset_home.png')
    original_capture,original_click=native.session.capture,native.session.click
    try:
        for closes in (True,False):
            calls=[];scene=[ad]
            native.session.capture=lambda:scene[0]
            def click(x,y):
                # Central white cross, excluding the recorded missed bottom-left
                # point (1198,216) and all transparent template corners.
                assert 1221<=x<1229 and 180<=y<188
                calls.append((x,y))
                if closes:scene[0]=home
                return True
            native.session.click=click
            job=bounded(native.tasker.post_task('启动游戏entry'),30,require_success=False)
            rows=[dict(name=n.name,success=n.completed and (n.action is None or n.action.success)) for n in job.get().nodes]
            assert len(calls)==1
            result=classify('launch',rows,job.succeeded,False)
            assert result['state']==('completed' if closes else 'failed')
            assert any(r['name']==('启动游戏到了主页面' if closes else '离线启动提示未完整') for r in rows)
    finally:
        native.session.capture,native.session.click=original_capture,original_click


@pytest.mark.parametrize('reward_claimed',[False,True])
def test_startup_modal_block_cannot_be_hidden_by_an_earlier_signin_reward(reward_claimed):
    from ninja_daily.evidence import classify
    names=(['离线启动签到首日领取','离线启动签到奖励确认'] if reward_claimed else [])+['离线启动提示未完整']
    assert classify('launch',[dict(name=name,success=True) for name in names],True,False)['state']=='failed'
