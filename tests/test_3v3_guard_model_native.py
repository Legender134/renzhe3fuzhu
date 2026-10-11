"""Recorded 3v3 guard parity and fresh input costs, with no device access."""
import json,time
from types import SimpleNamespace
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context
from test_3v3_guard_model import MAPPING


@pytest.mark.parametrize('file,positive',[
    ('goal_3v3_solo_fixed_failure.png',None),
    ('goal_3v3_return_team_research.png',None),
    ('goal_3v3_team_leave_confirmation_research.png','unknown_dialog'),
    ('expanded_arena_fix9_paused.png','pause_dialog'),
    ('expanded_closed_duels_fix10_after.png','friend_overlay'),
    ('expanded_fix10_arena_exit_dialog.png','unknown_dialog')])
def test_native_four_guards_keep_recorded_positive_and_negative_truth(native,file,positive):
    image=frame(file)
    def check(reco):
        rows=[]
        for name,target in MAPPING.items():
            old=reco('玩法_'+name,image);new=reco('玩法_'+target,image)
            rows.append(dict(name=name,old=old.hit,new=new.hit,old_raw=old.raw_detail,new_raw=new.raw_detail))
        print('3v3-guard-parity',file,json.dumps(rows,ensure_ascii=False),flush=True)
        assert all(row['old']==row['new'] for row in rows),(file,rows)
        if positive:assert next(row for row in rows if row['name']==positive)['new'] is True
    in_native_context(native,image,check)


@pytest.mark.parametrize('phrase,expected',[(s,True) for s in (
    '是否复活','立即复活','复活','继续接力','接力','免费接力','勾玉接力','复活倒计时3秒')]+
    [('最大接力次数',False),('复活人偶',False)])
def test_native_navigation_revive_keeps_exact_full_label_semantics(native,phrase,expected):
    from PIL import Image,ImageDraw,ImageFont
    import numpy as np
    page=Image.new('RGB',(1280,720),(220,210,180))
    ImageDraw.Draw(page).text((320,350),phrase,font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',28),fill=(20,20,20))
    image=np.asarray(page)[:,:,::-1].copy()
    def check(reco):
        old=reco('玩法_navigation_revive',image);new=reco('玩法_'+MAPPING['navigation_revive'],image)
        print('synthetic-navigation-label',phrase,old.hit,new.hit,old.raw_detail,new.raw_detail,flush=True)
        assert old.hit is expected and new.hit is expected
    in_native_context(native,image,check)


def test_native_interleaved_full_fresh_mode_preserves_original_gate_and_box(native):
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.visual_flow import StalePreAction
    image=frame('goal_3v3_solo_fixed_failure.png');reverse={v:k for k,v in MAPPING.items()}
    class Session:
        def __init__(self):self.calls=[];self.deadline=time.monotonic()+20
        def ready(self,*args):
            if time.monotonic()>=self.deadline:raise RuntimeError('deadline')
        def capture(self):return image
        def click(self,x,y):self.calls.append((x,y));return True
        def block_gestures(self,reason):raise RuntimeError(reason)
    def check(reco):
        rows=[]
        for variant in ('current','original','current','original'):
            s=Session()
            def scoped(node,picture):
                if variant=='original':node='玩法_'+reverse.get(node.removeprefix('玩法_'),node.removeprefix('玩法_'))
                return reco(node,picture)
            ctx=GuardedContext(SimpleNamespace(run_recognition=scoped),s)
            f=GameplayFlow(s,ctx.run_recognition,pause=lambda:None)
            try:
                f.act('3v3_mode',('3v3_lobby',),priority_guard=(f._three_v_three_safe,'safe'))
                outcome='ack'
            except StalePreAction:outcome='stale'
            rows.append(dict(variant=variant,age=time.monotonic()-f.captured_at,outcome=outcome,calls=s.calls))
        print('3v3-mode-full-fresh',json.dumps(rows),flush=True)
        assert all(row['outcome']=='ack' for row in rows if row['variant']=='current'),rows
        assert all(row['age']<=1.7 and len(row['calls'])==1 for row in rows if row['outcome']=='ack')
        assert len({tuple(row['calls'][0]) for row in rows if row['calls']})==1
    in_native_context(native,image,check)
