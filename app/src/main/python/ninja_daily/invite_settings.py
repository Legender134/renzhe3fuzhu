"""A persisted lease for the game's team-invitation checkbox."""
import json
import os
from pathlib import Path
from .recovery_registry import default_recovery_registry
from .visual_flow import FlowStopped, StalePreAction, clamp_local_deadline, local_deadline

FILE='invitation-settings.json'

class StaleSettingsObservation(FlowStopped):
    """A read-only frame expired before it could establish checkbox state."""

class InvitationLease:
    def __init__(self,root):self.path=Path(root)/FILE

    def pending(self):
        if not self.path.exists():return None
        data=json.loads(self.path.read_text('utf8'))
        if (not isinstance(data,dict) or data.get('version')!=1
                or type(data.get('original')) is not bool or type(data.get('pending')) is not bool):
            raise FlowStopped('邀请设置恢复记录无效，未改动游戏设置。')
        return data if data['pending'] else None

    def write(self,data):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        temp=self.path.with_suffix('.tmp')
        with temp.open('w',encoding='utf8') as stream:
            json.dump(data,stream,ensure_ascii=False);stream.flush();os.fsync(stream.fileno())
        os.replace(temp,self.path)

    def restore(self,ui):
        data=self.pending()
        if data is None:return {'state':'unchanged','restore_pending':False}
        ui.set(data['original'])
        # Clear only after the desired state AND return to HOME are proved.
        ui.close()
        self.write(dict(data,pending=False))
        return {'state':'restored','restore_pending':False,'original_blocked':data['original']}

    def begin(self,ui):
        if self.pending() is not None:self.restore(ui)
        original=ui.read()
        data=dict(version=1,original=original,pending=True)
        self.write(data)  # Durable before the first possible toggle.
        ui.set(True)
        ui.close()
        return {'state':'blocked_during_run','restore_pending':True,'original_blocked':original}


def checkbox(image,box):
    """Read the complete blue square beside the exact invitation label."""
    import cv2
    import numpy as np
    x,y,w,h=box
    # The recorded 2026-10-02 scroll position returned a 44 px OCR box for
    # the same complete line. The adjacent full square still proves the row.
    if not (640<=x<700 and 185<=w<=235 and 14<=h<=46 and 130<=y<=448):
        raise FlowStopped('邀请设置文字位置或尺寸未知。')
    cy=y+h//2
    region=image[max(120,cy-26):min(475,cy+27),864:905]
    if region.size==0:raise FlowStopped('邀请设置勾选框缺失。')
    blue=cv2.inRange(region,np.array([185,155,140]),np.array([235,200,190]))
    # The black tick can split the blue square into disconnected components.
    # Bound their union inside the one label-adjacent cell, then require the
    # complete square's dimensions and sufficient blue area in either state.
    points=cv2.findNonZero(blue)
    if points is None:raise FlowStopped('邀请设置勾选框缺失。')
    bx,by,bw,bh=cv2.boundingRect(points)
    if not (30<=bw<=40 and 29<=bh<=42):
        raise FlowStopped('邀请设置勾选框不完整或有歧义。')
    part=region[by:by+bh,bx:bx+bw]
    dark=((part[:,:,0]<90)&(part[:,:,1]<90)&(part[:,:,2]<90)).sum()
    blue_count=(blue[by:by+bh,bx:bx+bw]>0).sum()
    if 150<=dark<=500 and blue_count>=550:state=True
    elif dark<=10 and blue_count>=800:state=False
    else:raise FlowStopped('邀请设置勾选状态未知。')
    return state,(864+bx+bw//2,max(120,cy-26)+by+bh//2)


class InvitationUI:
    def __init__(self,flow,*,recovery_registry=None):
        self.f=flow;self.opened=False
        self.recovery_registry=recovery_registry if recovery_registry is not None else default_recovery_registry()

    def clear_overlay(self):
        f=self.f
        for name in ('pve_navigation_friend_overlay','arena_menu_dialog_guard'):
            f.box(name)
            if f.details[name].hit:raise FlowStopped('邀请设置被其他弹窗遮挡。')

    def safe(self):
        self.clear_overlay()
        self.f.require('dnd_page')

    def observe_arena_score(self):
        """Replace a title-animation frame only; partial fields never authorize input."""
        f=self.f
        # Other recovery routes retain their original interface and path.
        # This existing color leaf selects only a possible score animation.
        if not f.hit('arena_result_score_yellow'):return False
        end=f.now()+6
        from .combat import BattleFlow
        def ready():
            f.session.ready()
            if f.now()>=end:raise FlowStopped('邀请恢复结算页只读检查超时。')
        for attempt in range(3):
            ready();full=f.hit('arena_result_score');ready()
            if not full:full=f.hit('arena_result_classic_score');ready()
            if full:return True
            # These unchanged leaves only select a read-only recapture. The
            # full title and every original guard remain required by dismiss.
            fields=('arena_result_score_yellow','arena_result_total','arena_result_highest',
                    'arena_result_distance','arena_result_coins','arena_result_score_button')
            for name in fields:
                ready();hit=f.hit(name);ready()
                if not hit:return False
            BattleFlow(f).arena_result_safe()
            ready()
            if attempt==2:
                raise FlowStopped('邀请恢复结算页仍缺少完整标题，未发出确认。')
            f.pause();ready()
            f.capture()
        return False

    def enter(self):
        if self.opened:return
        f=self.f;f.capture()
        if not f.hit('dnd_page'):
            self.recovery_registry.run_all(f,ui=self)
            if not f.hit('home'):
                f.home('arena')  # Only known menus with proved HOME destinations.
            f._preproof(lambda:f.act('dnd_open',('home',),
                priority_guard=(lambda:(self.clear_overlay() or 'safe'),'safe')))
            f._arena_menu_call(lambda:f.wait(('dnd_page',),seconds=6,allowed=('home',)))
        self.opened=True

    def scroll(self,down=False):
        f=self.f;end=f.now()+6
        for attempt in range(3):
            try:
                f.capture();self.safe();f.fresh_ready(pre_action=True)
                if f.now()>=end:raise FlowStopped('邀请设置滚动前校验超时。')
                break
            except StalePreAction:
                if attempt==2 or f.now()>=end:raise
                f.pause()
                if f.now()>=end:raise
        f.frame_consumed=True
        # Inside the settings' scrollable right column, away from checkboxes.
        if not f.session.swipe(1120,260 if down else 420,1120,420 if down else 260,500):
            raise FlowStopped('邀请设置滚动未确认。')
        f.pause();f.pause()

    def observe(self,*,pre_action=False):
        f=self.f;f.capture();self.safe()
        if not f.hit('dnd_label'):return None
        if f.text('dnd_label')!='屏蔽所有组队邀请':raise FlowStopped('邀请设置名称未知。')
        state,target=checkbox(f.image,f.box('dnd_label'))
        if pre_action:
            f.fresh_ready(pre_action=True)
        else:
            # Two agreeing observations read state only. An input always
            # captures and proves the complete row again below.
            f.session.ready()
            if f.now()-f.captured_at>3:
                raise StaleSettingsObservation('邀请设置只读截图已过期。')
        return state,target

    def read(self):
        self.enter()
        previous=None;stale_reads=0
        for attempt in range(16):
            try:value=self.observe()
            except StaleSettingsObservation:
                # Cold model initialization can expire a read-only frame.
                # Discard its state completely; two new agreeing observations
                # are still required, then a separate fresh input proof.
                previous=None;stale_reads+=1
                if stale_reads>=3:raise
                self.f.session.ready();self.f.pause();continue
            stale_reads=0
            if value is not None:
                if value==previous:return value[0]
                previous=value;self.f.pause();continue
            previous=None
            # Reset a previously scrolled settings page, then search downward.
            if attempt<2:self.scroll(down=True)
            elif attempt<7:self.scroll()
            else:raise FlowStopped('未找到完整的屏蔽组队邀请开关。')
        raise FlowStopped('邀请设置画面未稳定。')

    def set(self,blocked):
        before=self.read()
        if before==blocked:return
        f=self.f;end=f.now()+6
        for attempt in range(3):
            try:
                current=self.observe(pre_action=True)
                if current is None or current[0]!=before:
                    raise FlowStopped('邀请设置点击前状态改变。')
                f.fresh_ready(pre_action=True)
                if f.now()>=end:raise FlowStopped('邀请设置点击前校验超时。')
                break
            except StalePreAction:
                # This exception is possible only before dispatch. Never
                # retry an acknowledged/uncertain toggle or changed state.
                if attempt==2 or f.now()>=end:raise
                f.pause()
                if f.now()>=end:raise
        event=dict(name='邀请设置切换',kind='invitation_toggle',success=False,
                   before=before,desired=blocked,target=list(current[1]),
                   frame_age_ms=round((f.now()-f.captured_at)*1000,1))
        f.evidence.append(event)
        f.frame_consumed=True
        if not f.session.click(*current[1]):raise FlowStopped('邀请设置切换未确认。')
        event['gesture_acknowledged']=True
        f.pause()
        if self.read()!=blocked:raise FlowStopped('邀请设置切换后未验证，保留恢复记录。')
        event['success']=True

    def close(self):
        f=self.f
        # dnd_close already contains the complete settings page. Repeating
        # that OCR in safe() aged the current device frame before dispatch.
        # Only the shared pre-action retry may recapture; ACK is never replayed.
        end=clamp_local_deadline(f,f.now()+6)
        def safe_close():
            self.clear_overlay()
            if f.now()>=end:raise FlowStopped('邀请设置关闭前校验超时。')
            return 'safe'
        with local_deadline(f,end,'邀请设置关闭前校验超时。'):
            for attempt in range(3):
                try:
                    f.act('dnd_close',priority_guard=(safe_close,'safe'))
                    break
                except StalePreAction:
                    if attempt==2 or f.now()>=end:raise
                    f.pause()
        f._arena_menu_call(lambda:f.wait(('home',),seconds=6,allowed=('dnd_page',)))
        self.opened=False
