"""Dismiss only the observed gift panel; never dispatch a social request."""
import json
import pytest
from test_launch_overlay import launch_graph
from test_gameplay_visuals import native,frame,in_native_context

@pytest.fixture
def gift(launch_graph,native,tmp_path):
    from ninja_daily.runtime import bounded
    bundle=tmp_path/'gift';(bundle/'pipeline').mkdir(parents=True)
    (bundle/'pipeline/gift.json').write_text(json.dumps(launch_graph,ensure_ascii=False),'utf8')
    bounded(native.resource.post_bundle(bundle),15)
    return launch_graph,native

def test_actual_gift_and_every_identity_field_are_required(gift):
    graph,engine=gift;im=frame('oct03_anniversary_gift.png')
    def check(reco):
        assert reco('离线启动皮肤赠送关闭',im).hit
        assert next(n for n in graph['启动游戏entry']['next'] if reco(n,im).hit)=='离线启动皮肤赠送关闭'
        for part in ('标题','好友','推荐','说明','叉叉'):
            x,y,w,h=graph['离线启动皮肤赠送'+part]['recognition']['param']['roi']
            bad=im.copy();bad[y:y+h,x:x+w]=0
            assert not reco('离线启动皮肤赠送关闭',bad).hit
            assert reco('离线启动提示未完整',bad).hit
        for file in ('oct03_anniversary_home.png','oct02_r95_stable.png','oct02_expired_stable.png','shop_d_dialog.png'):
            assert not reco('离线启动皮肤赠送关闭',frame(file)).hit
    in_native_context(engine,im,check)

@pytest.mark.parametrize('masked',[None,'首日','次日'])
def test_actual_shanhai_fixed_day_words_still_require_both(gift,masked):
    graph,engine=gift;im=frame('oct03_shanhai_fixed_words.png').copy()
    for part in ('首日','次日'):
        assert graph['离线启动山海签到'+part]['recognition']['param']['only_rec'] is True
    if masked:
        x,y,w,h=graph['离线启动山海签到'+masked]['recognition']['param']['roi']
        im[y:y+h,x:x+w]=0
    def check(reco):
        assert reco('离线启动山海签到关闭',im).hit is (masked is None)
    in_native_context(engine,im,check)

@pytest.mark.parametrize('closes',[False,True])
def test_one_close_only_and_home_must_follow(gift,closes):
    from ninja_daily.runtime import bounded
    from ninja_daily.evidence import classify
    graph,engine=gift;im=frame('oct03_anniversary_gift.png');home=frame('oct03_anniversary_home.png')
    capture,click=engine.session.capture,engine.session.click;scene=[im];calls=[]
    def tap(x,y):
        assert 1232<=x<1236 and 43<=y<47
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
    assert graph['离线启动皮肤赠送关闭']['max_hit']==1
