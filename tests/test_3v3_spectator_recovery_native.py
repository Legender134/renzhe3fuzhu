"""Mandatory immutable Oct8 frames, native recognition with host-only stubs."""
from pathlib import Path
from types import SimpleNamespace
import hashlib,json,time
import cv2,numpy as np
import pytest
from test_gameplay_visuals import native,in_native_context
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped
from ninja_daily.three_v_three_results import safe
from ninja_daily.three_v_three_result_recovery import _source
from test_3v3_result_recovery import setup

ROOT=Path(__file__).resolve().parents[1]
FILES={
 'spectator':('r219-oct08-source-spectator.png','6e2f183b15bfb17c77162763c063d3967d6803dbcefe615189872503492541c9'),
 'notice':('r219-oct08-victory-notice.png','bda25343769cea7812e697966f1e7eceaa73e3fda70d962b2a1247527462a5fe')}


def image(kind):
    name,sha=FILES[kind];path=ROOT/'.local/expanded-gameplay-20260907'/name
    assert path.is_file(), 'mandatory actual Oct8 fixture missing: '+name
    raw=path.read_bytes();assert hashlib.sha256(raw).hexdigest()==sha
    picture=cv2.imdecode(np.frombuffer(raw,np.uint8),1)
    return cv2.resize(picture,(1280,720),interpolation=cv2.INTER_AREA)


def test_actual_spectator_needs_every_original_leaf_and_never_authorizes_movement(native):
    img=image('spectator')
    def check(reco):
        node='玩法_3v3_spectator';assert reco(node,img).hit is True
        graph=json.loads((ROOT/'app/src/main/assets/mr3a/resource/pipeline/扩展玩法.json').read_text('utf8'))
        for part in graph[node]['recognition']['param']['all_of']:
            x,y,w,h=graph[part]['recognition']['param']['roi'];masked=img.copy();masked[y:y+h,x:x+w]=0
            assert reco(node,masked).hit is False,part
        calls=[]
        f=GuardedVisualFlow(SimpleNamespace(capture=lambda:img,ready=lambda *a:None,
            click=lambda *a:calls.append(a) or True,block_gestures=lambda *a:None),reco,pause=lambda:None)
        b=BattleFlow(f)
        def current(*a):
            f.capture();assert b.priority('3v3')=='3v3_spectator'
            assert not f.act('jump',('hud',),combat=True,priority_guard=(lambda:b.priority('3v3'),'combat'))
        b._run=current;b.run('3v3');assert not calls
    in_native_context(native,img,check)


@pytest.mark.parametrize('phrase',['继续游戏','提示','角色死亡','是否复活','正在加载'])
def test_original_positive_guard_over_complete_spectator_never_becomes_negative(native,phrase):
    from PIL import Image,ImageDraw,ImageFont
    img=image('spectator');canvas=Image.fromarray(img[:,:,::-1])
    ImageDraw.Draw(canvas).text((400,350),phrase,font=ImageFont.truetype('/mnt/c/Windows/Fonts/msyh.ttc',28),
        fill=(255,255,255),stroke_width=2,stroke_fill=(0,0,0))
    img=np.asarray(canvas)[:,:,::-1].copy()
    def check(reco):
        assert reco('玩法_3v3_spectator',img).hit is True
        assert reco('玩法_arena_battle_text_guard',img).hit is True
        f=GuardedVisualFlow(SimpleNamespace(capture=lambda:img,ready=lambda *a:None),reco)
        b=BattleFlow(f)
        def current(*a):
            f.capture();assert b.priority('3v3')!='combat'
            if phrase=='正在加载':assert f.hit('loading') is True
        b._run=current;b.run('3v3')
    in_native_context(native,img,check)


@pytest.mark.parametrize('valid',[True,False])
def test_recovery_source_diagnostic_requires_actual_spectator_identity(native,tmp_path,valid):
    s,f,j,source,path=setup(tmp_path);img=image('spectator')
    if not valid:img[649:685,592:691]=0
    raw=cv2.imencode('.png',img)[1].tobytes();diag=source['results'][0]['evidence'][-1]
    (tmp_path/diag['path']).write_bytes(raw);diag['sha256']=hashlib.sha256(raw).hexdigest()
    def check(reco):
        f.recognize=reco
        if valid:assert _source(f)==(source['run_id'],diag['sha256'])
        else:
            with pytest.raises(FlowStopped,match='完整观战身份'):_source(f)
        assert not s.calls and not j.receipts and not path.exists()
    in_native_context(native,img,check)


def test_actual_victory_notice_requires_all_three_fields_for_one_fresh_continue(native):
    img=image('notice')
    def check(reco):
        assert reco('玩法_3v3_result_victory_notice',img).hit is True
        for x,y,w,h in ([550,285,190,95],[510,380,260,65],[510,670,260,43]):
            masked=img.copy();masked[y:y+h,x:x+w]=0
            assert reco('玩法_3v3_result_notice',masked).hit is False
        calls=[]
        f=GuardedVisualFlow(SimpleNamespace(capture=lambda:img,ready=lambda *a:None,
            click=lambda *a:calls.append(a) or True,block_gestures=lambda *a:None),reco,pause=lambda:None)
        start=time.monotonic()
        assert f.act('3v3_notice_continue',priority_guard=(lambda:safe(f),'safe'))
        assert time.monotonic()-start<=1.7 and len(calls)==1 and f.journal is None
    in_native_context(native,img,check)
