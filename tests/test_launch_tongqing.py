"""Close only the observed seasonal gift notice through its complete cross."""
import json
import pytest
from test_launch_overlay import launch_graph
from test_gameplay_visuals import native, frame, in_native_context, REPO


@pytest.fixture
def notice(launch_graph,native,tmp_path):
    import shutil
    from ninja_daily.runtime import bounded
    bundle=tmp_path/'notice';(bundle/'pipeline').mkdir(parents=True);(bundle/'image').mkdir()
    for name in ('local-launch-tongqing-title.png','local-launch-tongqing-close.png'):
        shutil.copyfile(REPO/'vendor/mr3a/resource/image'/name,bundle/'image'/name)
    (bundle/'pipeline/notice.json').write_text(json.dumps(launch_graph,ensure_ascii=False),encoding='utf8')
    bounded(native.resource.post_bundle(bundle),15)
    return launch_graph,native


def test_full_notice_and_every_identity_field_are_required(notice):
    graph,engine=notice;im=frame('oct02_r117_cold_progress2.png')
    def check(reco):
        assert reco('离线启动同庆公告关闭',im).hit
        assert next(n for n in graph['启动游戏entry']['next'] if reco(n,im).hit)=='离线启动同庆公告关闭'
        for n in ('离线启动同庆公告标题','离线启动同庆公告文字','离线启动同庆公告叉叉'):
            x,y,w,h=graph[n]['recognition']['param']['roi'];bad=im.copy();bad[y:y+h,x:x+w]=0
            assert not reco('离线启动同庆公告关闭',bad).hit
            assert reco('离线启动提示未完整',bad).hit
        for file in ('oct02_r95_stable.png','oct02_expired_stable.png','goal_arena_r9_bounded_reset_home.png'):
            assert not reco('离线启动同庆公告关闭',frame(file)).hit
    in_native_context(engine,im,check)


@pytest.mark.parametrize('closes',[False,True])
def test_close_hits_cross_only_and_home_must_follow(notice,closes):
    from ninja_daily.runtime import bounded
    from ninja_daily.evidence import classify
    graph,engine=notice;im=frame('oct02_r117_cold_progress2.png');home=frame('goal_arena_r9_bounded_reset_home.png')
    capture,click=engine.session.capture,engine.session.click;scene=[im];calls=[]
    def tap(x,y):
        assert 1169<=x<1177 and 110<=y<118
        calls.append((x,y))
        if closes:scene[0]=home
        return True
    engine.session.capture=lambda:scene[0];engine.session.click=tap
    try:
        job=bounded(engine.tasker.post_task('启动游戏entry'),30,require_success=False)
        rows=[dict(name=n.name,success=n.completed and (n.action is None or n.action.success)) for n in job.get().nodes]
        assert len(calls)==1
        assert classify('launch',rows,job.succeeded,False)['state']==('completed' if closes else 'failed')
    finally:engine.session.capture,engine.session.click=capture,click
    node=graph['离线启动同庆公告关闭']
    assert node['max_hit']==1 and node['next']==['启动游戏entry']
