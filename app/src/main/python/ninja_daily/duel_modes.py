"""Closed arena / known beginner-or-difficult 3v3 / narrow duel routes."""
from .visual_flow import GuardedVisualFlow, FlowStopped, BlankCapture, MissingProof, MissingPreActionProof, StalePreAction
from .combat import BattleFlow
from .gameplay import validate_callback_plan, BEGINNER_3V3_MAPS, DIFFICULT_3V3_MAPS
from .daily_objectives import read_3v3_daily, read_narrow_rewards
from . import arena_daily, arena_rank

class SafeHomeStop(FlowStopped):
    """An unfinished queue has already returned through a guarded home path."""

class GameplayFlow(GuardedVisualFlow):
    def __init__(self, session, recognize, ledger=None, **kwargs):
        super().__init__(session,recognize,**kwargs); self.ledger=ledger; self.used=False
        self.completed=0; self.starts=0
        self.three_v_three_team_known=False; self.three_v_three_return_safe=False

    def result(self,state,reason):
        result=dict(state=state,reason=reason,evidence=[*self.evidence,
            dict(name='玩法_run_counts',success=True,kind='run_counts',started_runs=self.starts,completed_runs=self.completed)])
        save=getattr(self.journal,'record_diagnostic',None)
        if state=='checked_unverified' and self.image is not None and callable(save):
            try:
                result['evidence'].append({**save(self.image), 'name':'玩法_last_frame',
                                           'success':False, 'kind':'diagnostic'})
            except Exception:
                pass  # A diagnostic failure must preserve the original outcome.
        return result

    def _preproof(self,operation):
        # Scene transitions and button glints can temporarily hide a predicate.
        # Only a MissingProof is retried: reserve/gesture/timeouts never are.
        end=self.now()+6
        for attempt in range(3):
            try:return operation()
            except MissingProof:
                if any(self.hit(n) for n in ('friend_overlay','pause_dialog','unknown_dialog','navigation_revive')):
                    raise FlowStopped('页面出现弹窗或邀请，未重试操作。')
                if attempt==2 or self.now()>=end:raise
                self.pause()
                if self.now()>=end:raise

    def observe(self,*names):
        def read():
            self.capture();self.require(*names)
            return self.image
        return self._preproof(read)

    def act(self,target,authorizers=(),**kwargs):
        action=super().act
        # Combat/death/card state priorities and changing card identity must
        # return directly to their original state machine, without retry here.
        if kwargs.get('combat') or kwargs.get('priority_guard') or kwargs.get('text_guard'):
            return action(target,authorizers,**kwargs)
        return self._preproof(lambda:action(target,authorizers,**kwargs))

    def wait(self,names,seconds=12,allowed=()):
        # Known navigation can render a short text-free scene transition.
        # This grace only waits; each subsequent action still re-proves itself.
        names=(names,) if isinstance(names,str) else names
        end=self.now()+seconds; unknown_since=None
        for _ in range(int(seconds/.35)+2):
            self.capture()
            if any(self.hit(n) for n in ('friend_overlay','unknown_dialog','pause_dialog','navigation_revive')):
                raise FlowStopped('页面等待时出现弹窗或邀请，已停止。')
            if self.now()>=end:break
            if any(self.hit(n) for n in names):return self.image
            if any(self.hit(n) for n in (*allowed,'loading')):unknown_since=None
            else:
                unknown_since=self.now() if unknown_since is None else unknown_since
                if self.now()-unknown_since>=3:
                    raise FlowStopped('页面过渡后仍未知：'+'/'.join(names))
            self.pause()
        raise FlowStopped('页面等待超时：'+'/'.join(names))

    def home(self,task):
        if task=='3v3':return self._home_3v3()
        if task=='arena':return self._arena_menu_call(self._home_arena)
        lobby=() if task=='arena' else (task+'_lobby',)
        for _ in range(8):
            self.capture()
            for name in ('friend_overlay','pause_dialog','unknown_dialog','navigation_revive'):
                self.box(name)
                if self.details[name].hit is True:raise FlowStopped('返回主页时出现未知弹窗或邀请。')
            if self.hit('home'): return
            if self.hit('3v3_leave_team_dialog'):
                if task!='3v3' or not self.three_v_three_return_safe:
                    raise FlowStopped('未确认当前3v3队伍可安全退出，已保留页面。')
                self.act('3v3_leave_team_confirm',('3v3_leave_team_dialog',))
                self.three_v_three_team_known=False; self.three_v_three_return_safe=False
                continue
            page=next((n for n in (*lobby,'arena_prep','arena','duel','3v3_difficulty_page','3v3_matching_page') if self.hit(n)),None)
            if page is None: raise FlowStopped('无法确认返回主页的安全路径。')
            if task=='3v3' and self.three_v_three_team_known and page in ('3v3_lobby','3v3_difficulty_page','3v3_matching_page') and not self.three_v_three_return_safe:
                raise FlowStopped('未确认当前3v3队伍可安全退出，已保留页面。')
            self.act('back',(page,))
            if page=='duel':
                # The departing hall can remain visible after a successful tap.
                # Do not issue another back; confirm the destination read-only.
                self.wait('home',8,allowed=('duel',))
                return
        raise FlowStopped('返回主页达到上限。')

    def _three_v_three_safe(self,allow_leave=False,allow_leave_transition=False):
        for name in ('friend_overlay','pause_dialog','navigation_revive','unknown_dialog'):
            # Reuse the pinned model with the same full crops/text/.8 rules.
            node='pve_navigation_'+('pve_revive' if name=='navigation_revive' else name)
            self.box(node)
            if self.details[node].hit is not True:continue
            if (name=='unknown_dialog' and allow_leave and
                    (self.hit('3v3_leave_team_dialog') or
                     allow_leave_transition and self.hit('3v3_leave_team_transition'))):
                values=getattr(self.details[node],'filtered_results',None) or []
                if len(values)==1 and getattr(values[0],'text','').strip()=='提示':continue
            raise FlowStopped('3v3页面出现邀请、暂停、复活或未知提示，未继续。')
        return 'safe'

    def _home_3v3(self):
        # run() may request cleanup after this helper itself stopped. Never
        # reset an acknowledged navigation's bounded wait or dispatch it twice.
        if getattr(self,'_three_v_three_home_started',False):
            raise FlowStopped('3v3返回已尝试，未重新发出离队或返回动作。')
        self._three_v_three_home_started=True
        original=getattr(self.session,'deadline',None)
        end=min(self.now()+30,original if original is not None else float('inf'))
        pending=None;transition_end=None;unknown_since=None
        def ready():
            self.session.ready()
            if self.now()>=end:raise FlowStopped('3v3返回主页达到有界时限。')
        def safe():
            self._three_v_three_safe(allow_leave=self.three_v_three_return_safe,
                                    allow_leave_transition=pending=='3v3_lobby');ready()
            if getattr(self,'_three_v_three_cancel_return',False):
                if any(self.hit(name) for name in ('3v3_ready','3v3_map_page','hud','3v3_intro')):
                    raise FlowStopped('取消后的队伍已进入准备或战斗，未返回或离队。')
                ready()
            return 'safe'
        self.session.deadline=end
        try:
            for _ in range(90):
                ready();self.capture();safe()
                if (pending=='3v3_lobby' and self.three_v_three_return_safe and
                        self.hit('3v3_leave_team_transition') and not self.hit('3v3_leave_team_dialog')):
                    # Our own preceding back opened this exact prompt. Its
                    # buttons can animate in later; wait inside the same bound.
                    if self.now()>=transition_end:raise FlowStopped('3v3离队提示按钮未在时限内显示。')
                    self.pause();continue
                state=next((name for name in ('home','3v3_leave_team_dialog','3v3_matching_page',
                    '3v3_difficulty_page','3v3_lobby','duel') if self.hit(name)),None)
                ready()
                if state=='home':
                    self.three_v_three_team_known=False;self.three_v_three_return_safe=False
                    self._three_v_three_cancel_return=False
                    return
                if pending and (state==pending or state is None):
                    if self.now()>=transition_end:raise FlowStopped('3v3返回动作后页面未变化，未重复点击。')
                    if state is None:
                        unknown_since=self.now() if unknown_since is None else unknown_since
                        if self.now()-unknown_since>=3:raise FlowStopped('3v3返回时出现未知页面。')
                    else:unknown_since=None
                    self.pause();continue
                pending=None;unknown_since=None
                if state is None:raise FlowStopped('无法确认3v3返回主页的安全路径。')
                if state=='3v3_leave_team_dialog':
                    if not self.three_v_three_return_safe:
                        raise FlowStopped('未确认当前3v3队伍可安全退出，已保留页面。')
                    self.act('3v3_leave_team_confirm',priority_guard=(safe,'safe'))
                elif state=='3v3_matching_page':
                    if self.three_v_three_team_known and not self.three_v_three_return_safe:
                        raise FlowStopped('3v3已匹配但未确认结算，未退出队伍。')
                    proof='3v3_solo_team' if self.completed==0 or getattr(self,'_three_v_three_cancel_return',False) else '3v3_matching_page'
                    self.require(proof)
                    self.three_v_three_team_known=True;self.three_v_three_return_safe=True
                    self.act('back',(proof,),priority_guard=(safe,'safe'))
                elif state=='3v3_lobby':
                    if self.three_v_three_team_known and not self.three_v_three_return_safe:
                        raise FlowStopped('3v3已匹配但未确认结算，未返回或退出队伍。')
                    if self.hit('3v3_return_team') and not self.three_v_three_team_known:
                        self.act('3v3_return_team',priority_guard=(safe,'safe'))
                    else:self.act('back',('3v3_lobby',),priority_guard=(safe,'safe'))
                elif state=='3v3_difficulty_page':
                    if not self.three_v_three_team_known or not self.three_v_three_return_safe:
                        raise FlowStopped('未确认难度页属于本局安全单人队伍。')
                    self.act('back',(state,),priority_guard=(safe,'safe'))
                else:
                    self.three_v_three_team_known=False;self.three_v_three_return_safe=False
                    self.act('back',('duel',),priority_guard=(safe,'safe'))
                pending=state;transition_end=min(end,self.now()+6)
            raise FlowStopped('3v3返回主页达到轮询上限。')
        finally:self.session.deadline=original

    def _arena_menu_call(self,operation):
        # Arena menus and return use these already packaged OCR clones.
        # They preserve each original ROI, text and confidence. Combat owns its
        # separate scope, and no mapping survives this operation's exit.
        mapping={'玩法_'+name:'玩法_pve_navigation_'+clone for name,clone in (
            ('friend_overlay','friend_overlay'),('pause_dialog','pause_dialog'),
            ('unknown_dialog','unknown_dialog'),('navigation_revive','pve_revive'))}
        original=self.recognize;original_capture=self.capture
        def recognize(name,image):
            detail=original(mapping.get(name,name),image)
            if name in mapping:
                if type(getattr(detail,'hit',None)) is not bool:
                    raise FlowStopped('竞技场菜单守卫识别未能执行。')
                if detail.hit:
                    raise FlowStopped('竞技场菜单出现弹窗或邀请，未操作。')
            return detail
        self.recognize=recognize;self.cache.clear();self.details.clear()
        self.capture=lambda:self._arena_capture(original_capture,original)
        try:return operation()
        finally:
            self.capture=original_capture;self.recognize=original;self.cache.clear();self.details.clear()

    def _arena_capture(self,capture,recognize):
        # Menu captures may dismiss the proved previous-week information panel
        # or pinned invitation tab. No outer operation is replayed; the caller
        # receives a new, unconsumed frame after each dismissal.
        def invited():
            started=self.now()
            detail=recognize('玩法_pve_navigation_friend_overlay',self.image)
            self.frame_timings['pve_navigation_friend_overlay']=round((self.now()-started)*1000,1)
            if type(getattr(detail,'hit',None)) is not bool:
                raise FlowStopped('竞技场邀请识别未能执行。')
            self.details['friend_overlay']=detail
            self.cache['friend_overlay']=None
            if detail.hit is False:
                # The exact canonical predicate already ran on this immutable
                # captured image. Only its strict negative result is reusable;
                # capture clears both caches before the next epoch.
                self.details['pve_navigation_friend_overlay']=detail
                self.cache['pve_navigation_friend_overlay']=None
            return detail.hit
        capture()
        # An acknowledged start owns a read-only transition until battle
        # settlement. Invitations in that interval retain the stop behavior.
        if self.starts>self.completed:return self.image
        if self.hit('arena_previous_badge'):
            self._dismiss_previous_arena_result(capture)
        elif self.hit('arena_trophy_title'):
            self._dismiss_previous_arena_result(capture,trophy=True)
        elif self.hit('arena_downgrade_title'):
            self._dismiss_previous_arena_result(capture,downgrade=True)
        elif self.hit('arena_previous_coins_title'):
            self._dismiss_previous_arena_result(capture,coins=True)
        if not invited():return self.image
        self._arena_invite_epoch=getattr(self,'_arena_invite_epoch',0)+1
        if getattr(self,'_arena_invite_attempts',0)>=2:
            raise FlowStopped('竞技场邀请反复出现，收起次数已达上限。')
        original=getattr(self.session,'deadline',None)
        end=min(self.now()+6,original if original is not None else float('inf'))
        self.session.deadline=end
        try:
            # Re-prove on an independent frame; never click a stale tab or a
            # different dialog that replaced the invitation.
            self._arena_menu_ready(end);capture()
            if not invited():return self.image
            self.box('arena_menu_dialog_guard')
            if self.details['arena_menu_dialog_guard'].hit is True:
                raise FlowStopped('竞技场邀请收起前出现其他弹窗，未操作。')
            self.require('arena_invite_collapse')
            box=self.box('arena_invite_collapse');self.fresh_ready(pre_action=True)
            self._arena_menu_ready(end)
            self._arena_invite_attempts=getattr(self,'_arena_invite_attempts',0)+1
            self.frame_consumed=True
            self._dispatch(box,False)
            for _ in range(18):
                self._arena_menu_ready(end);capture()
                if not invited():return self.image
                self.pause()
            raise FlowStopped('悬赏邀请收起后未消失，未重复点击。')
        finally:self.session.deadline=original

    def _dismiss_previous_arena_result(self,capture,trophy=False,downgrade=False,coins=False):
        latch=('_arena_previous_coins_attempted' if coins else '_arena_downgrade_attempted' if downgrade else
               '_arena_trophy_attempted' if trophy else '_arena_previous_attempted')
        target=('arena_previous_coins' if coins else 'arena_downgrade_summary' if downgrade else
                'arena_trophy_summary' if trophy else 'arena_previous_result')
        if getattr(self,latch,False):
            raise FlowStopped('上次成绩提示已经尝试关闭，未重复点击。')
        original=getattr(self.session,'deadline',None)
        end=min(self.now()+12,original if original is not None else float('inf'))
        self.session.deadline=end
        def safe():
            self._arena_menu_ready(end)
            for name in ('arena_menu_dialog_guard','pve_navigation_friend_overlay'):
                self.box(name)
                if self.details[name].hit:
                    raise FlowStopped('上次成绩提示被其他弹窗遮挡，未确认。')
        try:
            capture();safe();self.require(target)
            if coins:
                import re
                amount=re.fullmatch(r'[xX×]([1-9]\d{0,7})',self.text('arena_previous_coins_amount'))
                active=getattr(self.journal,'data',{}).get('active_run')
                tasks=active.get('request',{}).get('tasks',[]) if isinstance(active,dict) else []
                task=next((n for n in ('arena','quiz') if n in tasks),None)
                if not amount or not task or not callable(getattr(self.journal,'record_receipt',None)):
                    raise FlowStopped('上次竞技币奖励无法保存来源和数量，未确认。')
                self.fresh_ready(pre_action=True)
                receipt=self.journal.record_receipt(task,self.image,'reward')
                self.evidence.append(dict(name='竞技场上次未领取竞技币',kind='previous_reward',
                    success=False,items=[dict(name='竞技币',quantity=int(amount[1]))],receipt=receipt))
                # Saving to disk cannot extend an input's freshness deadline.
            box=self.box(target);self.fresh_ready(pre_action=True)
            self._arena_menu_ready(end);setattr(self,latch,True)
            self.frame_consumed=True;self._dispatch(box,False)
            for _ in range(32):
                capture();safe()
                if not coins and self.hit('arena_previous_coins_title'):
                    self._dismiss_previous_arena_result(capture,coins=True)
                    return
                if not downgrade and not coins and self.hit('arena_downgrade_title'):
                    self._dismiss_previous_arena_result(capture,downgrade=True)
                    return
                if not trophy and not downgrade and not coins and self.hit('arena_trophy_title'):
                    self._dismiss_previous_arena_result(capture,trophy=True)
                    return
                if (not self.hit('arena_previous_badge') and not self.hit('arena_trophy_title')
                        and not self.hit('arena_downgrade_title')
                        and not self.hit('arena_previous_coins_title') and self.hit('arena')):
                    if coins:self.evidence[-1]['success']=True
                    self.evidence.append(dict(name='竞技场上次成绩关闭',kind='navigation',success=True))
                    return
                self.pause()
            raise FlowStopped('上次成绩确认后未证明返回竞技场，未重复点击。')
        finally:self.session.deadline=original

    def _arena_menu_ready(self,end):
        self.session.ready()
        if self.now()>=end:raise FlowStopped('竞技场菜单到达有界时限，未继续。')

    def _arena_menu_safe(self):
        for name in ('friend_overlay','arena_menu_dialog_guard'):
            self.box(name)
            if self.details[name].hit is True:
                raise FlowStopped('竞技场菜单出现弹窗或邀请，未操作。')
        self.session.ready()
        return 'safe'

    def _arena_action(self,target,authorizers=(),condition=None,end=None,**kwargs):
        # Only a missing/stale pre-action frame may be replaced. Reservation
        # callbacks and consumed dispatch frames never authorize another attempt.
        original=getattr(self.session,'deadline',None)
        limit=min(self.now()+6,original if original is not None else float('inf'),
                  end if end is not None else float('inf'))
        reserve=kwargs.pop('reserve',None);commit_started=False
        def safe():
            self._arena_menu_safe()
            if condition is not None and not condition():return 'changed'
            self._arena_menu_ready(limit)
            return 'safe'
        def commit():
            nonlocal commit_started
            self._arena_menu_ready(limit)
            commit_started=True
            if reserve is not None:reserve()
        self.session.deadline=limit
        try:
            for attempt in range(3):
                self._arena_menu_ready(limit)
                try:
                    return self.act(target,authorizers,priority_guard=(safe,'safe'),reserve=commit,**kwargs)
                except (MissingPreActionProof,StalePreAction):
                    if commit_started or self.frame_consumed or attempt==2:raise
                    self._arena_menu_ready(limit)
                    self.pause()
        finally:self.session.deadline=original

    def _arena_wait(self,names,seconds,allowed=(),unknown_seconds=3):
        names=(names,) if isinstance(names,str) else names
        original=getattr(self.session,'deadline',None)
        end=min(self.now()+seconds,original if original is not None else float('inf'))
        unknown_end=None
        self.session.deadline=end
        try:
            for _ in range(int(seconds/.35)+2):
                self._arena_menu_ready(end);self.capture();self._arena_menu_safe()
                arrived=any(self.hit(name) for name in names)
                self._arena_menu_ready(end)
                if arrived:return self.image
                known=any(self.hit(name) for name in (*allowed,'loading'))
                self._arena_menu_ready(end)
                if known:unknown_end=None
                else:
                    unknown_end=unknown_end if unknown_end is not None else min(end,self.now()+unknown_seconds)
                    if self.now()>=unknown_end:raise FlowStopped('竞技场页面过渡后仍未知，未继续。')
                self.pause()
            raise FlowStopped('竞技场页面等待达到轮询上限。')
        finally:self.session.deadline=original

    def _enter_arena(self):
        self._arena_wait(('home','duel','arena','arena_prep','plan_dialog'),8,unknown_seconds=8)
        if self.hit('plan_dialog'):
            self._arena_action('plan_cancel')
            self._arena_wait('arena_prep',12,allowed=('plan_dialog',))
        if self.hit('arena_prep'):
            self._arena_action('back',('arena_prep',))
            self._arena_wait('arena',12,allowed=('arena_prep',))
            return
        if self.hit('arena'):return
        if self.hit('home'):
            self._arena_action('home_duel')  # Target contains the complete HOME proof.
            self._arena_wait('duel',12,allowed=('home',))
        else:self.require('duel')
        self._arena_action('arena_entry',('duel',))
        self._arena_wait('arena',12,allowed=('duel',))

    def _arena_open_classic(self):
        original=getattr(self.session,'deadline',None)
        # Stable observations, up to two non-spending entry clicks and their
        # arrival share this bound. Device captures can lag the acknowledged
        # entry; keep waiting without relaxing the age of any click proof.
        end=min(self.now()+25,original if original is not None else float('inf'))
        attempts=0;stable=0;previous=None;first_box=None;retry_at=None;unknown_end=None
        observed_invites=getattr(self,'_arena_invite_epoch',0)
        self.session.deadline=end
        try:
            for _ in range(72):
                self._arena_menu_ready(end);self.capture();self._arena_menu_safe()
                current_invites=getattr(self,'_arena_invite_epoch',0)
                if current_invites!=observed_invites:
                    stable=0;previous=None;observed_invites=current_invites
                arrived=self.hit('plan_dialog') or self.hit('arena_prep')
                self._arena_menu_ready(end)
                if arrived:
                    if not attempts:raise FlowStopped('经典入口前页面已变化，未开始。')
                    return self.image
                arena=self.hit('arena')
                box=tuple(self.box('arena_classic') or ()) if arena else ()
                selected=attempts==1 and self.hit('arena_classic_selected')
                self._arena_menu_ready(end)
                if box:
                    stable=stable+1 if box==previous else 1;previous=box
                    eligible=attempts==0 or (attempts==1 and
                        (selected or (box==first_box and self.now()>=retry_at)))
                    if stable>=2 and eligible:
                        def same_target():
                            return (getattr(self,'_arena_invite_epoch',0)==observed_invites
                                and not self.hit('plan_dialog') and not self.hit('arena_prep')
                                and self.hit('arena') and tuple(self.box('arena_classic') or ())==box
                                and (not selected or self.hit('arena_classic_selected')))
                        acted=self._arena_action('arena_classic',('arena',),condition=same_target,end=end)
                        stable=0;previous=None
                        if acted:
                            attempts+=1
                            if attempts==1:first_box=box;retry_at=self.now()+3
                        else:self.pause()
                        continue
                else:stable=0;previous=None
                if arena or self.hit('loading'):unknown_end=None
                else:
                    unknown_end=unknown_end if unknown_end is not None else min(end,self.now()+3)
                    if self.now()>=unknown_end:raise FlowStopped('经典入口过渡后仍未知，未继续。')
                self._arena_menu_ready(end);self.pause()
            raise FlowStopped('经典入口等待达到轮询上限，未重复开始。')
        finally:self.session.deadline=original

    def _home_arena(self):
        if getattr(self,'_arena_home_started',False):
            raise FlowStopped('竞技场返回已经尝试，未重新发出返回动作。')
        self._arena_home_started=True
        original=getattr(self.session,'deadline',None)
        end=min(self.now()+30,original if original is not None else float('inf'))
        destinations={'arena_prep':'arena','arena':'duel','duel':'home','quiz_page':'arena',
                      'gathering_page':'home','shop_mystery_page':'home','shop_page':'home'}
        self.session.deadline=end
        try:
            self._arena_menu_ready(end);self.capture();self._arena_menu_safe()
            state=next((name for name in ('home',*destinations) if self.hit(name)),None)
            self._arena_menu_ready(end)
            for _ in range(4):
                if state=='home':return
                if state not in destinations:raise FlowStopped('无法确认竞技场返回主页的安全路径。')
                self._arena_action('back',(state,),end=end)
                # The old page can persist after ACK. No second back is issued
                # until the complete destination is freshly established.
                self._arena_wait(destinations[state],8,allowed=(state,))
                state=destinations[state]
            raise FlowStopped('竞技场返回主页达到步骤上限。')
        finally:self.session.deadline=original

    def enter(self,task):
        if task=='arena':return self._arena_menu_call(self._enter_arena)
        if task=='narrow':return self._arena_menu_call(self._enter_narrow)
        return self._enter(task)

    def _enter_narrow(self):
        self._arena_wait('home',8,unknown_seconds=8)
        # home_duel already contains the full HOME proof on this new frame.
        # Re-running HOME separately made current device frames expire before
        # dispatch; retain the complete target and both navigation guards.
        self._arena_action('home_duel')
        self._arena_wait('duel',12,allowed=('home',))
        self._arena_action('narrow_entry',('duel',))
        self._arena_wait('narrow_lobby',12,allowed=('duel',))

    def _enter(self,task):
        # Android activity switching can deliver a transitional first frame.
        # Startup only: bounded read-only settling; never click an unknown page.
        end=self.now()+8
        for _ in range(24):
            self.capture()
            if any(self.hit(n) for n in ('friend_overlay','pause_dialog','unknown_dialog','navigation_revive')):
                raise FlowStopped('启动主页出现邀请、暂停或未知弹窗，未操作。')
            if self.now()>=end: raise FlowStopped('启动主页稳定等待超时，未操作。')
            if self.hit('home'): break
            self.pause()
        else: raise FlowStopped('启动主页稳定等待达到上限，未操作。')
        self.act('home_duel',('home',)); self.wait('duel',12)
        self.act(task+'_entry',('duel',))
        self.wait('arena' if task=='arena' else task+'_lobby',12)

    def arena_prepare(self):
        return self._arena_menu_call(self._arena_prepare)

    def _arena_prepare(self):
        self._arena_open_classic()
        if self.hit('plan_dialog'):
            self._arena_action('plan_cancel'); self._arena_wait('arena_prep',12,allowed=('plan_dialog',))
        self.observe('ordinary_rice')
        # Scan from the identified first row to the identified last row twice.
        # Each unchecked row is positively recognized; absence of a tick alone
        # is never a no-extras authorization. Only item-bound tick boxes click.
        self.require('extras_top')
        for verification in (False,True):
            for scan in range(6):
                self.observe('ordinary_rice')
                cleared=0
                while self.hit('extra_clear') and cleared<8:
                    if verification: raise FlowStopped('复核仍有已选备战道具，未开始。')
                    self._arena_action('extra_clear',('ordinary_rice',)); cleared+=1; self.capture()
                self.require('extras_clear')
                if self.hit('extras_bottom'): break
                self._arena_action('arena_scroll',swipe=(0,-240,400))
            else: raise FlowStopped('备战道具未确认列表底部，未开始。')
            if not verification:
                for _ in range(6):
                    self.capture()
                    if self.hit('extras_top'): break
                    self._arena_action('arena_scroll_up',swipe=(0,240,400))
                else: raise FlowStopped('备战道具未确认回到顶部。')
        # All visible rows still need to be unchecked at actual start. Persistent
        # selection was verified over the entire bounded list above.
        # The target includes ordinary rice and all four unchecked bottom rows.
        self._arena_action('arena_start',
                 reserve=lambda:self.ledger.reserve('arena','rice',1))
        self.starts+=1
        self._wait_arena_start()

    def _wait_arena_start(self):
        # An acknowledged start can show a text-free background for several
        # seconds. Every frame is read-only until a complete surface arrives.
        original=getattr(self.session,'deadline',None)
        end=min(self.now()+45,original if original is not None else float('inf'))
        def ready():
            self.session.ready()
            if self.now()>=end:raise FlowStopped('竞技场开始后等待战斗画面超时，未重复开始。')
        for _ in range(129):
            ready()
            try:self.capture()
            except BlankCapture:
                # Acknowledged entry may fade through several black buffers.
                # Keep the original arrival bound; neither recognize a blank
                # frame nor replay the already spent start action.
                ready();self.pause();continue
            for name in ('friend_overlay','pause_dialog','unknown_dialog','navigation_revive'):
                self.box(name)
                if self.details[name].hit is True:raise FlowStopped('竞技场开始过渡出现弹窗，未继续。')
            arrived=self.hit('arena_surface');ready()
            if arrived:return self.image
            self.pause()
        raise FlowStopped('竞技场开始后等待达到轮询上限。')

    def queue(self,task,wait):
        if task=='narrow':return self._narrow_queue(wait)
        if task=='3v3':return self._queue_three_v_three(wait)
        end=self.now()+wait
        # Only 3v3 has a ready room and a map selection page. Narrow goes
        # straight from matching to its intro/HUD; querying absent nodes is
        # an execution error rather than a negative recognition result.
        destinations=('3v3_ready','3v3_map_page','hud','3v3_intro') if task=='3v3' else ('hud','narrow_intro')
        for _ in range(int(wait/.35)+1):
            self.capture()
            if any(self.hit(name) for name in destinations): return
            if not self.hit(task+'_queue'): raise FlowStopped('匹配后出现未知页面，未继续。')
            if self.now()>=end:
                if self.hit('queue_cancel'):
                    self.act('queue_cancel',(task+'_queue',)); self.wait(task+'_lobby',12)
                    self.home(task)
                    raise SafeHomeStop('匹配等待超时，已取消并返回主页，未确认本局完成。')
                raise FlowStopped('匹配等待超时，未确认本局完成。')
            self.pause()
        raise FlowStopped('匹配达到轮询上限。')

    def _queue_three_v_three(self,wait):
        mode=getattr(self,'_three_v_three_queue_mode',None)
        if mode not in ('beginner_public','difficult_public'):
            raise FlowStopped('3v3匹配缺少本次难度绑定，未继续。')
        difficulty='beginner' if mode=='beginner_public' else 'difficult'
        other='difficult' if difficulty=='beginner' else 'beginner'
        queued_name='3v3_queue_'+difficulty
        legacy_name='3v3_queue_legacy_'+difficulty
        original=getattr(self.session,'deadline',None)
        end=min(self.now()+wait,original if original is not None else float('inf'))
        initial_end=min(end,self.now()+3);transition_end=None;confirmed=False;confirmation_end=None
        def safe():self._three_v_three_safe();self.session.ready();return 'safe'
        def check_end():
            self.session.ready()
            if self.now()>=end:timeout()
            limit=transition_end if transition_end is not None else initial_end if not confirmed else end
            if self.now()>=limit:raise FlowStopped('3v3匹配过渡未在时限内到达，未重新匹配。')
        def timeout():
            self.session.ready()
            if original is not None and self.now()>=original:
                raise FlowStopped('本次运行时限已到，未继续取消匹配。')
            current_name='3v3_queue_cancel_estimate_'+difficulty
            legacy=self.hit(legacy_name) and self.hit('queue_cancel')
            current=self.hit(current_name)
            if legacy==current:
                raise FlowStopped('匹配等待超时，未确认唯一可取消页面。')
            target='queue_cancel' if legacy else current_name
            authorizers=(legacy_name,) if legacy else ()
            def cancel_safe():
                safe()
                if original is not None and self.now()>=original:
                    raise FlowStopped('本次运行时限已到，未继续取消匹配。')
                if self.hit('3v3_queue_'+other):raise FlowStopped('取消前匹配难度已变化。')
                if any(self.hit(name) for name in ('3v3_ready','3v3_map_page','hud','3v3_intro')):
                    raise FlowStopped('匹配已进入准备或战斗，未点击取消。')
                conflicting=self.hit(current_name) if legacy else self.hit(legacy_name) and self.hit('queue_cancel')
                if conflicting:raise FlowStopped('取消页面出现布局歧义，未点击。')
                return 'safe'
            if not self.act(target,authorizers,priority_guard=(cancel_safe,'safe')):
                raise FlowStopped('取消匹配未获确认，未重试。')
            # This separate bound begins only after the one acknowledged cancel.
            # Session's original deadline is never replaced or extended.
            cancel_end=min(self.now()+8,original if original is not None else float('inf'))
            def solo_ready():
                cancel_safe()
                if self.now()>=cancel_end:raise FlowStopped('取消后等待单人队伍达到有界时限。')
            for _ in range(24):
                solo_ready();self.capture();solo_ready()
                arrived=self.hit('3v3_solo_team');solo_ready()
                if arrived:break
                self.pause()
            else:raise FlowStopped('取消后未确认安全单人队伍，保留页面。')
            self.three_v_three_team_known=True;self.three_v_three_return_safe=True
            self._three_v_three_cancel_return=True
            self.home('3v3')
            raise SafeHomeStop('匹配等待超时，已取消并从已验证单人队伍返回。')
        for _ in range(int(wait/.35)+2):
            self.session.ready();self.capture();safe()
            # This short countdown needs an immediate handoff. The complete
            # success title/count/button proof is exclusive to confirmation;
            # do not spend it probing queue layouts or maps from other pages.
            if self.hit('3v3_ready'):
                confirmed=True
                check_end();return self.image
            if self.hit('3v3_confirmation'):
                # An immediate match can bypass the first full queue frame.
                # Its title + six-player count appear while the button is
                # still fading in. This is a known destination, but never a
                # click proof: wait for the unchanged full ready predicate.
                confirmed=True
                confirmation_end=confirmation_end or min(end,self.now()+20)
                transition_end=confirmation_end
                check_end();self.pause();continue
            queued=self.hit(queued_name)
            if self.hit('3v3_queue_'+other):raise FlowStopped('3v3匹配难度发生变化或有歧义，未继续。')
            if queued:
                # Full bound-difficulty queue proof ends unknown-entry grace.
                # Do not spend that grace on irrelevant destination OCR while
                # the complete waiting ribbon is still visible. The original
                # overall wait/session deadlines still govern every frame.
                confirmed=True;transition_end=None
                check_end();self.pause();continue
            # Even a complete destination cannot overrun the fixed wait limit.
            check_end()
            maps=BEGINNER_3V3_MAPS if difficulty=='beginner' else DIFFICULT_3V3_MAPS
            map_page=self.hit('3v3_map_page') and self.hit(difficulty) and sum(
                self.hit('map_'+name) for name in maps)==1
            arrived=map_page or self.hit('hud') or self.hit('3v3_intro')
            check_end()
            if arrived:return self.image
            if confirmed and transition_end is None:transition_end=min(end,self.now()+15)
            self.pause()
        raise FlowStopped('匹配等待超时或达到轮询上限，未重复匹配。')

    def _narrow_queue(self,wait):
        end=self.now()+wait;unknown_end=None;transition_end=None
        def safe():
            for name in ('friend_overlay','pause_dialog','unknown_dialog','navigation_revive'):
                self.box(name)
                if self.details[name].hit is True:
                    raise FlowStopped('狭路匹配过渡出现弹窗，未继续。')
            return 'safe'
        for _ in range(int(wait/.35)+2):
            self.capture();safe()
            queued=self.hit('narrow_queue')
            now=self.now()
            if now>=end:
                if queued and self.hit('queue_cancel'):
                    self.act('queue_cancel',('narrow_queue',),priority_guard=(safe,'safe'))
                    self.wait('narrow_lobby',12)
                    self.home('narrow')
                    raise SafeHomeStop('匹配等待超时，已取消并返回主页，未确认本局完成。')
                raise FlowStopped('匹配等待超时，未确认本局完成。')
            if transition_end is not None and now>=transition_end:
                raise FlowStopped('狭路匹配过渡达到时限，未继续。')
            arrived=self.hit('narrow_hud') or self.hit('narrow_intro')
            self.session.ready()
            if self.now()>=min(end,transition_end if transition_end is not None else end):
                raise FlowStopped('狭路匹配过渡达到时限，未继续。')
            if arrived:return
            if queued:
                unknown_end=None
            else:
                # A matched lobby briefly sheds its text before battle appears.
                # This grace only observes; it cannot authorize a control tap.
                transition_end=transition_end or min(end,now+15)
                if not self.hit('loading'):
                    unknown_end=unknown_end or min(transition_end,now+3)
                    if now>=unknown_end:
                        raise FlowStopped('狭路匹配过渡后仍未知，未继续。')
            self.pause()
        raise FlowStopped('匹配达到轮询上限。')

    def _wait_three_v_three_solo(self):
        original=getattr(self.session,'deadline',None)
        end=min(self.now()+12,original if original is not None else float('inf'))
        unknown_since=None
        def ready():
            self.session.ready()
            if self.now()>=end:raise FlowStopped('等待完整3v3单人队伍超时，未重复建队或匹配。')
        for _ in range(36):
            ready();self.capture();self._three_v_three_safe()
            arrived=self.hit('3v3_solo_team');ready()
            if arrived:return self.image
            known=self.hit('3v3_matching_page') or self.hit('loading');ready()
            if known:unknown_since=None
            else:
                unknown_since=self.now() if unknown_since is None else unknown_since
                if self.now()-unknown_since>=3:raise FlowStopped('3v3建队过渡后仍未知，未继续。')
            self.pause()
        raise FlowStopped('等待完整3v3单人队伍达到轮询上限。')

    def team_prepare(self,params):
        difficulty='beginner' if params['mode']=='beginner_public' else 'difficult'
        label='新手' if difficulty=='beginner' else '困难'
        safe=self._three_v_three_safe
        self.capture();safe()
        entry='3v3_return_team' if self.hit('3v3_return_team') else '3v3_mode'
        self.act(entry,('3v3_lobby',),priority_guard=(safe,'safe')); self._wait_three_v_three_solo()
        # The friends tab appears before the cards finish sliding in. Only the
        # complete solo layout is an arrival; each following tap re-proves it.
        self.require('3v3_solo_team');safe()
        self.three_v_three_team_known=True; self.three_v_three_return_safe=True
        if not self.hit('3v3_selected_'+difficulty):
            self.act('3v3_difficulty_open',priority_guard=(safe,'safe'))
            self.wait('3v3_difficulty_page',12)
            if difficulty=='difficult' and self.hit('3v3_difficult_locked'):
                raise FlowStopped('当前段位无法选择困难模式，未加入匹配。')
            if not self.hit('3v3_'+difficulty+'_checked'):
                self.act('3v3_'+difficulty+'_select',('3v3_difficulty_page','3v3_'+difficulty+'_available'),priority_guard=(safe,'safe'))
                self.wait('3v3_'+difficulty+'_checked',12,allowed=('3v3_difficulty_page',))
            self.act('3v3_difficulty_confirm',('3v3_difficulty_page','3v3_'+difficulty+'_checked'),priority_guard=(safe,'safe'))
            self.wait('3v3_matching_page',12)
        self.act('3v3_join',('3v3_selected_'+difficulty,),priority_guard=(safe,'safe'))
        self.three_v_three_return_safe=False; self.starts+=1
        self._three_v_three_queue_mode=params['mode']
        self.queue('3v3',params['room_wait_seconds'])
        if self.hit('3v3_ready'):
            self.act('3v3_prepare',priority_guard=(safe,'safe'))
            self._wait_three_v_three_map()
        if not self.hit('3v3_map_page'):
            raise FlowStopped('3v3未取得地图页面证明，未确认地图范围或操作战斗。')
        self.require('3v3_map_page',difficulty)
        maps=[m for m in params['maps'] if self.hit('map_'+m)]
        if len(maps)!=1: raise FlowStopped('当前地图不在所选难度的已识别范围，或地图名称存在歧义。')
        self.evidence.append(dict(name='玩法_map_'+maps[0],success=True,kind='scope_gate'))
        self.evidence.append(dict(name='玩法_3v3_'+difficulty,success=True,kind='scope_gate',label=label))
        self.act('3v3_finish',('3v3_map_page',difficulty,'map_'+maps[0]),priority_guard=(safe,'safe'))
        return maps[0]

    def _wait_three_v_three_map(self):
        original=getattr(self.session,'deadline',None)
        end=min(self.now()+20,original if original is not None else float('inf'))
        unknown_since=None
        def ready():
            self.session.ready()
            if self.now()>=end:raise FlowStopped('3v3准备后等待地图超时，未重复准备。')
        for _ in range(60):
            ready();self.capture();self._three_v_three_safe();ready()
            arrived=self.hit('3v3_map_page');ready()
            if arrived:return self.image
            known=self.hit('3v3_confirmation') or self.hit('3v3_ready') or self.hit('loading');ready()
            if known:unknown_since=None
            else:
                unknown_since=self.now() if unknown_since is None else unknown_since
                if self.now()-unknown_since>=3:
                    raise FlowStopped('3v3准备后出现未知页面，未重复准备。')
            self.pause()
        raise FlowStopped('3v3准备后等待地图达到轮询上限。')

    def narrow_prepare(self,params):
        def safe():
            for name in ('pve_navigation_friend_overlay','pve_navigation_pause_dialog',
                         'pve_navigation_unknown_dialog','pve_navigation_pve_revive'):
                self.box(name)
                if self.details[name].hit is True:
                    raise FlowStopped('狭路初始天赋页面出现弹窗，未继续。')
            self.session.ready()
            return 'safe'
        original=getattr(self.session,'deadline',None)
        try:
            if self.hit('narrow_talents'):
                self.act('narrow_talents',('narrow_lobby',),priority_guard=(safe,'safe'))
                selected=set();unknown_since=None
                end=min(self.now()+45,original if original is not None else float('inf'))
                self.session.deadline=end
                for _ in range(100):
                    if self.now()>=end:raise FlowStopped('等待新天赋卡组或开始按钮超时。')
                    self.capture();safe()
                    if self.hit('talent_page'):
                        unknown_since=None
                        title=self.text('talent_name')
                        if title not in selected:
                            if len(selected)>=3: raise FlowStopped('初始天赋已达三次选择上限。')
                            # StalePreAction proves that no gesture or reservation
                            # happened. Rebuild all proofs on each new frame;
                            # an acknowledged choice or any other error is final.
                            for attempt in range(3):
                                self.session.ready()
                                if self.now()>=end:
                                    raise FlowStopped('等待新天赋卡组或开始按钮超时。')
                                try:
                                    acknowledged=self.act('talent_select',('talent_page','talent_free'),
                                                         text_guard=('talent_name',title),priority_guard=(safe,'safe'))
                                except StalePreAction:
                                    if attempt==2:raise
                                    continue
                                if acknowledged is not True:
                                    raise FlowStopped('新天赋选择没有动作确认，未继续。')
                                break
                            selected.add(title)
                            self.evidence.append(dict(name='玩法_talent_choice',success=True,kind='free_initial_talent',title=title))
                            continue
                        # A still-visible selected draft cannot be clicked again.
                    elif self.hit('narrow_start'):
                        break
                    elif self.hit('talent_animation'):
                        unknown_since=None
                    else:
                        # The first three cards can still be scaling into place.
                        # This grace only captures; it never repeats the entry tap.
                        unknown_since=self.now() if unknown_since is None else unknown_since
                        if self.now()-unknown_since>=3:
                            raise FlowStopped('选卡过渡后仍是未知页面，未再次选择。')
                    if self.now()>=end: raise FlowStopped('等待新天赋卡组或开始按钮超时。')
                    self.pause()
                else: raise FlowStopped('初始天赋选择达到轮询上限。')
            self.act('narrow_start',('narrow_lobby',),priority_guard=(safe,'safe')); self.starts+=1
        finally:self.session.deadline=original
        self.queue('narrow',params['room_wait_seconds'])

    def _run_arena_objectives(self,params):
        # A goal check may run with zero rice. The existing ledger reservation
        # remains mandatory immediately before every actual start gesture.
        if self.ledger is None or self.journal is None:
            raise FlowStopped('竞技场需要持久化预算、挑战记录和结算日志。')
        scope=dict(name='玩法_arena_objective_scope',kind='arena_objective_scope',
                   success=False,all_terminal=False,returned_home=False,rank_checked=False,
                   max_runs=params['max_runs'],observations=[])
        self.evidence.append(scope)
        challenge_pending=arena_daily.has_pending(self)
        rank_pending=arena_rank.has_pending(self)
        if challenge_pending and rank_pending:
            raise FlowStopped('竞技场同时有两种未确认奖励记录，未猜测当前奖励来源。')
        if challenge_pending:
            self.capture()
            # Another independent task may have returned HOME after this
            # owned claim was confirmed. Use the existing guarded entry;
            # a visible reward keeps priority over any HOME underlay.
            if (self.hit('home') and not self.hit('arena_daily_reward_title')
                    and not self.hit('arena_daily_confirm')):
                self.enter('arena')
                if arena_daily.wait_page(self) is False:
                    raise FlowStopped('待确认竞技场奖励缺少领取后挑战页，保留记录。')
        recovered_rank=self._arena_menu_call(lambda:arena_rank.claim(self)) if rank_pending else None
        if not challenge_pending and not rank_pending:
            self._arena_menu_call(lambda:arena_daily.guard_historical_navigation(self))
            self.enter('arena')
            if arena_daily.wait_page(self) is False:
                # This complete reset announcement has no challenge rows. One
                # actual classic battle uses the same durable rice reservation,
                # no-extra-items preparation and saved settlement as every run.
                try:
                    self.ledger.available('arena')
                    active=self.journal.data['active_run']
                    self.journal.available(active['run_id'],'arena','rice',1,
                                           active['request'].get('daily_budgets',{}))
                except ValueError as exc:
                    raise FlowStopped(str(exc)) from exc
                self.arena_prepare()
                BattleFlow(self).run('arena')
                self.completed+=1
                BattleFlow(self).finish_arena_result()
                if arena_daily.wait_page(self) is False:
                    raise FlowStopped('竞技场首局后仍未出现周常挑战，未继续猜测或重复开始。')

        def inspect(rank_result=None):
            # Recovery may finish an older receipt while other rows became
            # claimable in later battles. Drain proved tiers before spending
            # rice again; each claim still proves and persists its own frame.
            seen=[]
            for _ in range(12):
                after=self._arena_menu_call(lambda:arena_daily.claim(self))['after']
                scope['observations'].append(dict(completed_runs=self.completed,check=after))
                if not after['claimable_ids']:break
                if after['objectives'] in seen:
                    raise FlowStopped('竞技场可领取目标未变化，未重复领取或开始新局。')
                seen.append(after['objectives'])
            else:
                raise FlowStopped('竞技场连续领奖达到检查上限，未开始新局。')
            scope['all_terminal']=after['all_terminal'] is True
            ranking=rank_result if rank_result is not None else self._arena_menu_call(lambda:arena_rank.claim(self))
            scope['rank_checked']=(ranking.get('success') is True and
                                   ranking.get('after',{}).get('state')=='cooldown')
            if not scope['rank_checked']:
                raise FlowStopped('竞技场排名奖励领取或冷却状态尚未确认。')

        inspect(recovered_rank)
        reason='已达到配置局数上限；周常三项目标尚未全部完成。'
        for _ in range(max(0,params['max_runs']-self.starts)):
            if scope['all_terminal']:break
            try:
                self.ledger.available('arena')
                active=self.journal.data['active_run']
                self.journal.available(active['run_id'],'arena','rice',1,
                                       active['request'].get('daily_budgets',{}))
            except ValueError as exc:
                reason=str(exc);break
            self.arena_prepare()
            BattleFlow(self).run('arena')
            self.completed+=1
            BattleFlow(self).finish_arena_result()
            inspect()
        self.home('arena')
        scope['returned_home']=True
        scope['success']=scope['all_terminal']
        if scope['all_terminal']:
            return self.result('completed','竞技场周常三项目标均有已完成证明，已处理可领取奖励并返回主页。')
        return self.result('checked_unverified',reason+' 已保存实际挑战进度并返回主页。')

    def run(self,params):
        params=validate_callback_plan(params); task=params['task']
        if task not in ('arena','3v3','narrow') or self.used: raise ValueError('不支持或重复的玩法回调')
        self.used=True
        try:
            if task=='arena' and params['mode']=='objective_progress':
                return self._run_arena_objectives(params)
            if task=='arena':
                if self.ledger is None or self.journal is None: raise FlowStopped('竞技场需要持久化预算和结算日志。')
                self.ledger.available('arena')
            self.enter(task)
            if task=='3v3' and self.hit('3v3_cooldown'):
                self.evidence.append(dict(name='玩法_3v3_cooldown',success=True,kind='availability'))
                self.home(task)
                return self.result('skipped','游戏显示3v3弃赛冷却中，未匹配，已返回主页。')
            if task=='3v3': read_3v3_daily(self,phase='before')
            if task=='narrow': read_narrow_rewards(self,phase='before')
            if task in ('3v3','narrow') and (self.hit(task+'_closed') or task=='3v3' and self.hit('3v3_daily_closed')):
                self.home(task); return self.result('skipped','当前页面显示活动未开放；已检查每日四项目标，未匹配或领取奖励。' if task=='3v3' else '当前页面显示活动未开放。')
            for _ in range(params['max_runs']):
                map_name=None
                if task=='arena':
                    try: self.ledger.available('arena')
                    except ValueError as exc: raise FlowStopped(str(exc))
                    self.arena_prepare()
                elif task=='3v3': map_name=self.team_prepare(params)
                else: self.narrow_prepare(params)
                BattleFlow(self).run(task,intro=() if task=='arena' else (task+'_intro',),map_name=map_name)
                if task=='3v3': self.three_v_three_return_safe=True
                self.completed+=1
                if task=='narrow':BattleFlow(self).finish_narrow_result()
                elif task=='arena':BattleFlow(self).finish_arena_result()
                elif task=='3v3':
                    from .three_v_three_results import finish
                    finish(self)
                else:
                    self.act('settlement_dismiss',(task+'_settlement',))
                    self.wait('arena' if task=='arena' else task+'_lobby',15)
                if task=='narrow': read_narrow_rewards(self,phase='after')
            if task=='3v3': read_3v3_daily(self,phase='after')
            self.home(task)
            return self.result('completed','已保存所选局数的逐局结算并返回主页；不代表胜利、每日任务或全部奖励完成。')
        except SafeHomeStop as exc:return self.result('checked_unverified',str(exc))
        except FlowStopped as exc:
            if task=='3v3' and self.three_v_three_return_safe:
                try: self.home(task)
                except FlowStopped as home_exc:
                    return dict(self.result('checked_unverified',str(exc)+' '+str(home_exc)),continuation_blocked=True)
                return self.result('checked_unverified',str(exc))
            return dict(self.result('checked_unverified',str(exc)),continuation_blocked=True)
