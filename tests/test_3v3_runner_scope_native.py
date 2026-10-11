"""Actual S29 runner and spectator frames; host gestures are only stubs."""
import pytest,time
from types import SimpleNamespace
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context


@pytest.mark.parametrize('file',['oct02_r128_trace_d_13.png','oct02_r128_trace_d_14.png'])
def test_recorded_runner_hud_requires_all_components(native,graph,file):
    img=frame(file);name='玩法_3v3_runner_hud'
    def check(reco):
        result=reco(name,img)
        assert result.hit,result.raw_detail
        for part in graph[name]['recognition']['param']['all_of']:
            x,y,w,h=graph[part]['recognition']['param']['roi']
            masked=img.copy();masked[y:y+h,x:x+w]=0
            assert not reco(name,masked).hit,part
        assert not reco(name,(img*.45).astype('uint8')).hit
    in_native_context(native,img,check)


@pytest.mark.parametrize('file',['oct02_r128_trace_e_00.png','oct02_r128_trace_e_04.png','oct02_r128_trace_e_14.png'])
def test_actual_spectator_has_all_readonly_proofs(native,graph,file):
    img=frame(file);name='玩法_3v3_spectator'
    def check(reco):
        result=reco(name,img)
        assert result.hit,result.raw_detail
        assert not reco('玩法_3v3_hud',img).hit
        for part in graph[name]['recognition']['param']['all_of']:
            x,y,w,h=graph[part]['recognition']['param']['roi']
            masked=img.copy();masked[y:y+h,x:x+w]=0
            assert not reco(name,masked).hit,part
    in_native_context(native,img,check)


@pytest.mark.parametrize('file',['oct02_r128_trace_d_11.png','oct02_r127_trace_a_02.png',
    'oct02_3v3_flame_map.png','oct02_manual_3v3_result_stable1.png','oct02_manual_3v3_result_stable3.png',
    'oct02_r124_s29_daily_probe.png','shop_d_dialog.png'])
def test_unrelated_pages_never_authorize_runner_or_spectator(native,file):
    img=frame(file)
    def check(reco):
        assert not reco('玩法_3v3_hud',img).hit
        assert not reco('玩法_3v3_spectator',img).hit
    in_native_context(native,img,check)


def test_actual_scoped_runner_action_is_fresh_and_new_spectator_blocks_next_action(native):
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.combat import BattleFlow
    images=[frame('oct02_r128_trace_d_13.png'),frame('oct02_r128_trace_e_04.png')]
    calls=[];position=[0]
    s=SimpleNamespace(ready=lambda *a:None,capture=lambda:images[position[0]],
        click=lambda x,y:calls.append((x,y)) or True,block_gestures=lambda *a:None)
    def check(reco):
        f=GameplayFlow(s,reco,pause=lambda:None);b=BattleFlow(f)
        def controls(*args):
            start=time.monotonic()
            assert f.act('jump',('hud',),combat=True,priority_guard=(lambda:b.priority('3v3'),'combat'))
            assert time.monotonic()-start<1.7
            position[0]=1
            assert not f.act('jump',('hud',),combat=True,priority_guard=(lambda:b.priority('3v3'),'combat'))
        b._run=controls;b.run('3v3')
    in_native_context(native,images[0],check)
    assert len(calls)==1 and 1050<=calls[0][0]<=1136 and 576<=calls[0][1]<=666
