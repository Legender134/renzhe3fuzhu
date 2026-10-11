"""Recorded match confirmation, including fresh guarded input; no device clicks."""
import time
from types import SimpleNamespace
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context


def test_current_ready_complete_and_each_missing_component_blocks(native,graph):
    image=frame('sep22-3v3-r16.png')
    def check(reco):
        for name in ('3v3_ready_title','3v3_ready_count','3v3_prepare_gold','3v3_prepare_text','3v3_ready'):
            result=reco('玩法_'+name,image)
            assert result.hit,(name,result.raw_detail)
        for name in graph['玩法_3v3_ready']['recognition']['param']['all_of']:
            if name=='玩法_3v3_ready_count_proof':
                name='玩法_3v3_ready_count'
            x,y,w,h=graph[name]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=0
            assert not reco('玩法_3v3_prepare',masked).hit,name
        for filename in ('sep22-3v3-r15.png','sep22_r16_stopped_current.png','shop_d_dialog.png'):
            assert not reco('玩法_3v3_prepare',frame(filename)).hit,filename
    in_native_context(native,image,check)


def test_current_ready_guarded_fresh_action_uses_own_button(native):
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    image=frame('sep22-3v3-r16.png')
    def check(reco):
        calls=[]
        s=SimpleNamespace(capture=lambda:image,ready=lambda *a:None,deadline=time.monotonic()+20,
            click=lambda x,y:calls.append((x,y)) or True,block_gestures=lambda reason:None)
        ctx=GuardedContext(SimpleNamespace(run_recognition=reco),s)
        f=GameplayFlow(s,ctx.run_recognition,pause=lambda:None)
        f._three_v_three_queue_mode='beginner_public'
        start=time.monotonic();f.queue('3v3',20)
        assert not calls
        assert f.act('3v3_prepare',priority_guard=(f._three_v_three_safe,'safe'))
        assert len(calls)==1 and 593<=calls[0][0]<=690 and 579<=calls[0][1]<=628
        print('ready recognition plus independent fresh action seconds',time.monotonic()-start,'fake click',calls,flush=True)
    in_native_context(native,image,check)


def test_actual_cooldown_needs_all_three_lines_and_lobby(native,graph):
    image=frame('sep22_r16_stopped_current.png')
    def check(reco):
        for name in ('3v3_cooldown_reason','3v3_cooldown_block','3v3_cooldown_remaining','3v3_cooldown'):
            result=reco('玩法_'+name,image)
            assert result.hit,(name,result.raw_detail)
        for name in ('3v3_cooldown_reason','3v3_cooldown_block','3v3_cooldown_remaining'):
            x,y,w,h=graph['玩法_'+name]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=0
            assert not reco('玩法_3v3_cooldown',masked).hit
        assert not reco('玩法_3v3_cooldown',frame('sep22-3v3-r16.png')).hit
    in_native_context(native,image,check)
