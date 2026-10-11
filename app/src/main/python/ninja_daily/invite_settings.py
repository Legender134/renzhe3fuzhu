"""A persisted lease for the game's team-invitation checkbox."""
import json
import os
from pathlib import Path
from .visual_flow import FlowStopped, StalePreAction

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
    def __init__(self,flow):self.f=flow;self.opened=False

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
            from . import arena_daily,arena_rank
            journal=getattr(f,'journal',None)
            active=getattr(journal,'data',{}).get('active_run') or {}
            if (journal is not None and '3v3' in active.get('request',{}).get('tasks',[])
                    and any(f.hit(name) for name in ('3v3_result_notice','3v3_result_progress',
                                                    '3v3_result_personal','3v3_settlement'))):
                from .three_v_three_result_recovery import recover_navigation
                recover_navigation(f)
                f.capture();f.require('home')
            challenge_recovered=False
            if (journal is not None
                    and (f.hit('arena_daily_reward_title') or f.hit('arena_daily_page'))
                    and 'arena' in active.get('request',{}).get('tasks',[])
                    and arena_daily.has_pending(f)):
                # The visible challenge modal owns this recovery. An older
                # retained battle-loot marker must not intercept its route.
                if arena_rank.has_pending(f):
                    raise FlowStopped('竞技场同时有两种待确认奖励，未操作邀请设置。')
                f._arena_menu_call(lambda:arena_daily.claim(f))
                f.home('arena');f.capture();f.require('home')
                challenge_recovered=True
            if 'arena' in active.get('request',{}).get('tasks',[]) and not challenge_recovered:
                from . import arena_result_recovery
                ration = arena_result_recovery.has_pending(f, True) or f.hit('arena_result_classic_ration1_chest')
                if ration or arena_result_recovery.has_pending(f) or f.hit('arena_result_best_pair_chest'):
                    # Existing failed-run loot only. The durable source and
                    # single-confirm marker precede generic final navigation.
                    arena_result_recovery.recover(f, classic_ration=True) if ration else arena_result_recovery.recover(f)
                    f.home('arena');f.capture();f.require('home')
            if (f.hit('arena_result_score') or f.hit('arena_result_classic_score')
                    or self.observe_arena_score()):
                # A complete final score can remain after a stopped return.
                # Navigation only: never create a receipt or count this as a
                # new battle. The shared dismiss re-proves every field/guard.
                from .combat import BattleFlow
                BattleFlow(f).finish_arena_result()
                f.home('arena');f.capture();f.require('home')
                f.evidence.append(dict(name='竞技场结算页恢复',kind='navigation',
                                       success=True,new_battle=False))
            journal=getattr(f,'journal',None)
            if (journal is not None and f.hit('quiz_weekly_reward')
                    and 'quiz' in (journal.data.get('active_run') or {}).get('request',{}).get('tasks',[])):
                # A stopped quiz claim can leave its fully proved modal ahead
                # of invitation restoration. Recovery only confirms that
                # existing modal; QuizWeeklyFlow never opens another chest
                # or creates a fresh-claim receipt in its recovery branch.
                from .quiz_weekly import QuizWeeklyFlow
                recovery=QuizWeeklyFlow(f.session,f.recognize,pause=f.pause,now=f.now,journal=journal)
                try:recovery.run()
                finally:f.evidence.extend(recovery.evidence)
                f.capture();f.require('home')
            rank_recovery=f.hit('arena_rank_modal_title') or f.hit('arena_rank_reward')
            if not rank_recovery and journal is not None and f.hit('arena_rank_page'):
                active=journal.data.get('active_run') or {}
                if 'arena' in active.get('request',{}).get('tasks',[]):
                    rank_recovery=arena_rank.has_pending(f)
            if rank_recovery:
                # A ranking claim can stop before invitation restoration. Its
                # durable marker owns recovery; never infer or replay a claim
                # just because a modal remains visible.
                if not arena_rank.has_pending(f) or arena_daily.has_pending(f):
                    raise FlowStopped('排名奖励缺少唯一待确认记录，未操作邀请设置。')
                f._arena_menu_call(lambda:arena_rank.claim(f))
                f.home('arena');f.capture();f.require('home')
            if f.hit('3v3_daily_participation_reward'):
                from .three_v_three_daily_rewards import confirm_participation_reward,reward_safe
                confirm_participation_reward(f,recovering=True)
                f.act('3v3_daily_close',priority_guard=(lambda:reward_safe(f),'safe'))
                f.wait('3v3_daily_lobby',8)
                f.home('3v3');f.capture();f.require('home')
            if f.hit('village_reward'):
                # A failed sweep can leave its reward ahead of invitation
                # restoration. Reuse the full guarded recovery, which neither
                # reserves resources nor creates a new reward receipt.
                from .resource_actions import ResourceFlow
                recovery=ResourceFlow(f.session,None,f.recognize,
                                      pause=f.pause,journal=f.journal)
                try:
                    recovery._recover_village_reward()
                finally:
                    f.evidence.extend(recovery.evidence)
                f.capture();f.require('home')
            if (f.hit('weekly_prepare_settlement') or any(f.hit(n) for n in
                    ('prepare_lobby','family_main','family_adventure','family_home'))):
                from .pve_modes import PveFlow
                recovery=PveFlow(f.session,f.recognize,pause=f.pause,now=f.now,journal=f.journal)
                try:
                    recovery.capture()
                    if recovery.hit('weekly_prepare_settlement'):
                        recovery.recover_prepare_settlement()
                    else:recovery.home()
                finally:f.evidence.extend(recovery.evidence)
                f.capture();f.require('home')
            if f.hit('3v3_solo_team'):
                # A stopped, unqueued solo captain room has an existing full
                # return route. It re-proves the room before every gesture.
                f.home('3v3');f.capture();f.require('home')
            if f.hit('3v3_lobby'):
                # Retry may start on the idle lobby after a daily-panel read
                # failed. Never use this path for a team or a reward overlay.
                from .daily_objectives import _season_reward_blocks_lobby
                if (f.hit('3v3_daily_lobby') and (f.hit('3v3_mode') or f.hit('3v3_daily_closed'))
                        and not f.hit('3v3_return_team')
                        and not _season_reward_blocks_lobby(f)):
                    f.home('3v3')
                    f.capture();f.require('home')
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
        original=getattr(f.session,'deadline',None)
        end=min(f.now()+6,original if original is not None else float('inf'))
        def safe_close():
            self.clear_overlay()
            if f.now()>=end:raise FlowStopped('邀请设置关闭前校验超时。')
            return 'safe'
        f.session.deadline=end
        try:
            for attempt in range(3):
                try:
                    f.act('dnd_close',priority_guard=(safe_close,'safe'))
                    break
                except StalePreAction:
                    if attempt==2 or f.now()>=end:raise
                    f.pause()
        finally:f.session.deadline=original
        f._arena_menu_call(lambda:f.wait(('home',),seconds=6,allowed=('dnd_page',)))
        self.opened=False
