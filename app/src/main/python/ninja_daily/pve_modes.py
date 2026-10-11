"""Closed public PVE and family routes. No owned tickets, purchases or social actions."""
import re
from .visual_flow import GuardedVisualFlow, FlowStopped, StalePreAction, MissingPreActionProof
from .combat import BattleFlow
from .gameplay import validate_callback_plan

class BountyJoinExpired(FlowStopped):
    """Only the uncommitted join's local dispatch deadline was exceeded."""

class SafeHomeStop(FlowStopped):
    """A local wait ended after guarded return to the current home screen."""

BOUNTY_BOSSES=('刀疤蝠','血影','青炎剑','歼灭者V型','鬼头陀','焰纹黑龙')
TREASURE_QUALITIES=('凡品','珍品','绝品')
TREASURE_AREAS=('云之国','海之国','神炎国','雷王山')
PREPARE_LEVELS=('拯救神木','逃离森林','消灭蝙蝠','收集金币','消灭河豚','收集礼带','切西瓜','守护春日')

# These positive And targets already prove the listed authorizers on the same
# newly captured frame. Keep dynamic level/count checks and all danger guards.
NAVIGATION_ENTAILMENTS={
    'summon_refresh_S':('summon_lobby','summon_unlocked','filter_S_on','filter_SS+_off'),
    'summon_refresh_SS+':('summon_lobby','summon_unlocked','filter_SS+_on','filter_S_off'),
    'summon_join_summon_S':('summon_lobby','summon_row_summon_S','summon_unlocked','filter_S_on','filter_SS+_off'),
    'family_portal':('family_adventure',),
    'family_intro_close':('family_intro',),
    'prepare_entry':('family_main',),
    'prepare_challenge':('prepare_lobby',),
    'prepare_rewards':('prepare_lobby',),
    'prepare_reward_close':('prepare_reward_panel',),
    'prepare_claim_0':('prepare_reward_panel',),
    'prepare_claim_1':('prepare_reward_panel',),
    'prepare_loadout_collapse':('prepare_lobby','prepare_loadout_expanded'),
    'prepare_continue':('weekly_prepare_settlement',),
    'prepare_reward_dismiss':('prepare_reward',),
}

# Every listed native And target already proves hud, or a branch of its Or.
# This implication applies only to successful targets in the current cache.
COMBAT_HUD_TARGETS=('jump','slide','drop','flip','weapon_left','weapon_right','ultimate')

class PveFlow(GuardedVisualFlow):
    def __init__(self,session,recognize,ledger=None,**kwargs):
        super().__init__(session,recognize,**kwargs)
        self.used=False; self.starts=0; self.completed=0
        self._bounty_join_end=None

    def hit(self,name):
        if name=='hud' and any(self.cache.get(n) is not None for n in COMBAT_HUD_TARGETS):
            return True
        # A room's maximum relay count is not a revival dialog.
        name='pve_revive' if name=='revive' else name
        # Reuse the independently cropped light stop predicates in combat too.
        # Default-v5 positive target and settlement proofs stay intact.
        if name in ('friend_overlay','pause_dialog','unknown_dialog','pve_revive'):
            name='pve_navigation_'+name
        elif name in ('death','card_shop','opponent_wait','prepare_intro','loading'):
            name='pve_fast_'+name
        return super().hit(name)

    def navigation_blocked(self):
        # Native Or preserves four independent crops. Use it during read-only
        # waiting too, so first model loading precedes the fresh action frame.
        detail=self.recognize('玩法_pve_navigation_guard',self.image)
        if type(getattr(detail,'hit',None)) is not bool:
            raise FlowStopped('安全弹窗识别结果缺失，未操作。')
        return detail.hit

    def act(self,target,authorizers=(),**kwargs):
        if not kwargs.get('combat',False):
            entailed=NAVIGATION_ENTAILMENTS.get(target,())
            authorizers=tuple(name for name in authorizers if name not in entailed)
        original=kwargs.pop('priority_guard',None)
        def guard():
            if not kwargs.get('combat',False) and original is None:
                blocked=self.navigation_blocked()
            else:
                blocked=any(self.hit(n) for n in ('friend_overlay','pause_dialog','unknown_dialog','revive'))
            if blocked:
                raise FlowStopped('出现邀请、暂停、接力或未知弹窗，未操作。')
            if kwargs.get('combat',False) and original is not None and original[1]=='combat' and target in COMBAT_HUD_TARGETS:
                # Read-only target proof before classification avoids decoding
                # the same HUD twice. All priority states are still checked,
                # and a new capture clears this proof before the next action.
                self.hit(target)
            return original[0]() if original else 'safe'
        action=super().act
        def attempt():
            return action(target,authorizers,priority_guard=(guard,original[1] if original else 'safe'),**kwargs)
        if kwargs.get('combat',False) or original is not None or kwargs.get('reserve') is not None:
            return attempt()
        # Android transitions may expose a missing proof or age a frame. Only
        # these explicit pre-action failures permit a new capture; never reuse
        # its proofs or retry a reservation, gesture, combat or priority change.
        end=self.now()+6
        if self._bounty_join_end is not None:end=min(end,self._bounty_join_end)
        for index in range(3):
            try:return attempt()
            except (StalePreAction,MissingPreActionProof):
                if index==2 or self.now()>=end:raise
                self.pause()
                if self.now()>=end:raise

    def _dispatch(self,box,swipe):
        # The selected public card may finish OCR/readiness after its local
        # wait ends. Keep this check after those steps without blocking the
        # session, whose overall deadline and safe return path stay intact.
        if self._bounty_join_end is not None and self.now()>=self._bounty_join_end:
            raise BountyJoinExpired('公开队伍加入达到局部等待时限，未发出动作。')
        return super()._dispatch(box,swipe)

    def result(self,state,reason):
        result=dict(state=state,reason=reason,evidence=[*self.evidence,dict(
            name='玩法_pve_counts',success=True,kind='run_counts',started_runs=self.starts,completed_runs=self.completed)])
        save=getattr(self.journal,'record_diagnostic',None)
        if state=='checked_unverified' and self.image is not None and callable(save):
            try:
                result['evidence'].append({**save(self.image), 'name':'玩法_last_frame',
                                           'success':False, 'kind':'diagnostic'})
            except Exception:
                pass  # A diagnostic failure must preserve the original outcome.
        return result

    def wait(self,names,seconds=12,allowed=()):
        # Family panels visibly slide between layouts. Permit up to three
        # seconds of read-only settling; no action uses this grace as proof.
        names=(names,) if isinstance(names,str) else names
        end=self.now()+seconds; unknown_since=None
        for _ in range(int(seconds/.35)+2):
            self.capture()
            if self.navigation_blocked():
                raise FlowStopped('页面等待时出现未知弹窗或邀请，已停止。')
            if any(self.hit(n) for n in names): return self.image
            if self.now()>=end: break
            if any(self.hit(n) for n in (*allowed,'loading')): unknown_since=None
            else:
                unknown_since=self.now() if unknown_since is None else unknown_since
                if self.now()-unknown_since>=3: raise FlowStopped('页面过渡后仍未知：'+'/'.join(names))
            self.pause()
        raise FlowStopped('页面等待超时：'+'/'.join(names))

    def number(self,node,maximum=999999):
        value=re.sub(r'\s','',self.text(node))
        if node=='prepare_progress': value=re.sub(r'^个人累计进度[:：]','',value)
        if node=='bounty_count': value=re.sub(r'^今日奖励剩余次数[:：]','',value)
        # Count nodes crop only the numeric value; labels cannot be silently
        # parsed as another number (e.g. the SS+ row when requesting S).
        if not re.fullmatch(r'\d{1,6}',value) or int(value)>maximum:
            raise FlowStopped('次数或进度未知：'+node)
        return int(value)

    def home(self):
        pages=('bounty_lobby','summon_lobby','bounty_parent','treasure_lobby','treasure_main','gathering',
               'prepare_lobby','abyss_lobby','family_main','family_adventure','family_home')
        destinations=dict(bounty_lobby='bounty_parent',summon_lobby='bounty_parent',bounty_parent='gathering',
            treasure_lobby='treasure_main',treasure_main='gathering',gathering='home',prepare_lobby='family_main',
            abyss_lobby='family_main',family_main=('family_adventure','family_home'),family_adventure='home',family_home='home')
        for _ in range(8):
            self.capture()
            if self.navigation_blocked():raise FlowStopped('返回主页时出现未知弹窗或邀请。')
            if self.hit('home'): return
            page=next((n for n in pages if self.hit(n)),None)
            if not page: raise FlowStopped('没有已识别的安全返回路径。')
            self.act('family_return' if page in ('family_home','family_adventure') else 'back',(page,))
            self.wait(destinations[page],8,allowed=(page,))
        raise FlowStopped('返回主页达到次数上限。')

    def gathering(self):
        self.wait('home',8,allowed=('home',)); self.act('home_gathering',('home',)); self.wait('gathering',12)

    def _find_bounty_entry(self):
        # Activity cards and the remembered scroll position change. Inspect
        # both directions with at most eight short proved swipes each. A
        # 700 px fast swipe can skip the card between two observed frames.
        for endpoint,dx in (('right_endpoint',-350),('left_endpoint',350)):
            for step in range(9):
                self.capture()
                if self.navigation_blocked():raise FlowStopped('集会所扫描出现弹窗或邀请，未继续。')
                self.require('gathering')
                if self.hit('gathering_bounty'):return True
                if self.hit(endpoint) or step==8:break
                self.act('gathering_scan_left' if dx<0 else 'gathering_scan_right',
                         ('gathering',),swipe=(dx,0,600))
                self.pause()  # The acknowledged swipe can still be gliding.
                self.wait('gathering',6)
        return False

    def enter_public(self,mode):
        self.gathering()
        if mode=='treasure':
            # Scan both directions with short bounded gestures. Exact activity
            # images supplement the old OCR-only readonly scan.
            for endpoint,dx in [('right_endpoint',-350),('left_endpoint',350)]:
                for _ in range(9):
                    if self.hit('treasure_entry'):
                        self.act('treasure_entry',('gathering',)); self.wait('treasure_main',12)
                        self.act('treasure_find',('treasure_main',)); self.wait('treasure_lobby',12)
                        return True
                    if self.hit(endpoint) or _==8: break
                    self.act('gathering_scan_left' if dx<0 else 'gathering_scan_right',('gathering',),swipe=(dx,0,600))
                    self.pause()
                    self.wait('gathering',6)
            self.home(); return False
        if not self._find_bounty_entry():
            self.home()
            raise SafeHomeStop('有限双向扫描未找到完整悬赏令入口，已返回主页。')
        self.act('gathering_bounty',('gathering',)); self.wait('bounty_parent',12)
        self.act('daily_card' if mode=='bounty' else 'summon_entry',('bounty_parent',))
        self.wait(mode+'_lobby',12,allowed=('summon_locked',))
        return True

    def filters(self,grade):
        other='SS+' if grade=='S' else 'S'
        self.require('summon_unlocked')
        if not self.hit('filter_'+grade+'_on'):
            self.act('filter_'+grade,('summon_lobby','filter_'+grade+'_off'))
            self.wait('filter_'+grade+'_on',5,allowed=('summon_lobby',))
        if not self.hit('filter_'+other+'_off'):
            self.act('filter_'+other,('summon_lobby','filter_'+grade+'_on','filter_'+other+'_on'))
            self.wait('filter_'+other+'_off',5,allowed=('summon_lobby',))
        self.require('filter_'+grade+'_on','filter_'+other+'_off')
        return ('summon_unlocked','filter_'+grade+'_on','filter_'+other+'_off')

    def bounty_rows(self,slot,identities):
        """Read each fixed card leaf once; act still reproves the full row."""
        if slot not in ('','slot_1_'):raise FlowStopped('公开队伍卡片位置未知。')
        self.require('bounty_lobby')
        prefix='bounty_slot_1_' if slot else 'bounty_'
        grade_prefix=prefix+'grade_' if slot else 'bounty_row_grade_'
        grades=[grade for grade in ('B','A') if self.hit(grade_prefix+grade)]
        if len(grades)>1: raise FlowStopped('公开队伍等级有歧义。')
        if not grades:return []
        found=[identity for identity in identities
               if identity.startswith('bounty_'+grades[0]+'_')
               and self.hit((prefix if slot else '')+identity+'_name')]
        if len(found)>1:raise FlowStopped('公开队伍身份有歧义。')
        team=prefix+'team' if slot else 'bounty_row_team'
        return found if found and self.hit(team) and self.hit(prefix+'plus') else []

    def join(self,mode,identities,seconds,counter=None,maximum=7,extra=()):
        end=self.now()+seconds; joins=0; refreshes=0; last_refresh=-100; pending=False; unsettled=None; expected=None
        pending_expired=mode+'_expired'
        for _ in range(int(seconds/.35)+2):
            self.capture()
            if self.hit(mode+'_room'):
                found=[i for i in identities if self.hit(mode+'_room_'+i)]
                if len(found)!=1: raise FlowStopped('进入房间后的等级、BOSS或地图身份不符。')
                if not pending or found[0]!=expected: raise FlowStopped('实际房间与刚选择的公开队伍身份不同。')
                return found[0]
            if self.hit(mode+'_closed'): raise FlowStopped('活动窗口关闭，未确认完成。')
            if pending and not self.hit(mode+'_lobby'):
                unsettled=self.now() if unsettled is None else unsettled
                if self.now()-unsettled<3 and self.now()<end:
                    self.pause(); continue
                raise FlowStopped('加入公开队伍后的过渡页面未稳定。')
            unsettled=None
            self.require(mode+'_lobby')
            if self.now()>=end: break
            if pending:
                # A late room wins over list cooldown and even the local timer.
                if not self.hit(pending_expired):
                    self.pause(); continue
                pending=False
            # Only the two recorded top-row bounty cards have known geometry.
            # The old expired predicate includes the first card, so it cannot
            # veto the independently proved second card's live join button.
            if mode=='bounty' and self.hit('bounty_join_failed_toast'):
                # A confirmed rejection ends only the pending join. Wait for
                # its transient toast to clear before selecting a fresh card.
                self.pause();continue
            selected=None
            for slot in (('', 'slot_1_') if mode=='bounty' else ('',)):
                expired=mode+'_expired' if not slot else 'bounty_slot_1_expired'
                if self.hit(expired): continue
                found=(self.bounty_rows(slot,identities) if mode=='bounty' else
                       [i for i in identities if self.hit(mode+'_row_'+slot+i)])
                if len(found)>1: raise FlowStopped('公开队伍身份有歧义。')
                if found:
                    selected=(found[0],mode+'_row_'+slot+found[0],mode+'_join_'+slot+found[0],expired)
                    break
            if selected:
                if joins>=4: break
                if counter:
                    self.before_count=self.number(counter,maximum)
                    if self.before_count==0: raise FlowStopped('当前奖励次数已用尽。')
                kwargs={'text_guard':(counter,self.text(counter))} if counter else {}
                if self.now()>=end:break
                identity,row,target,pending_expired=selected
                # Each bounty row is the complete same-card And, including
                # lobby. The join target alone only proves the plus glyph.
                proofs=(row,*extra) if mode=='bounty' else (mode+'_lobby',row,*extra)
                previous_end=self._bounty_join_end
                if mode=='bounty':self._bounty_join_end=end
                try:
                    try:acted=self.act(target,proofs,**kwargs)
                    except BountyJoinExpired:break
                    except (MissingPreActionProof,StalePreAction) as error:
                        if mode!='bounty':raise
                        self.evidence.append(dict(name='玩法_public_queue',kind='pre_action_replan',
                            reason_type=type(error).__name__,reason=str(error),identity=identity,
                            target=target,dispatched=False))
                        # These typed errors precede every dispatch/reservation.
                        # Forget the selected identity and rescan a new frame;
                        # never turn this into a retry of an uncertain gesture.
                        pending=False;expected=None
                        if self.now()>=end:break
                        self.pause();continue
                finally:self._bounty_join_end=previous_end
                if mode=='bounty' and not acted:raise FlowStopped('公开队伍加入未获动作确认，已停止。')
                joins+=1; pending=True; expected=identity; continue
            if self.hit(mode+'_cooldown') or self.now()-last_refresh<5:
                self.pause(); continue
            # An unsupported card does not make the surrounding lobby unknown.
            # Re-prove the existing refresh target and all eligibility/filter
            # authorizers on act()'s fresh frame; never extend this to abyss.
            public_refresh=mode in ('bounty','summon','treasure') and self.hit(mode+'_refresh')
            if not (self.hit(mode+'_empty') or self.hit(mode+'_expired') or public_refresh):
                raise FlowStopped('公开列表没有已验证队伍，未尝试未知房间。')
            if refreshes>=min(25,seconds//5+1): break
            refresh_target=mode+'_refresh'
            if mode=='summon' and identities in (('summon_S',),('summon_SS+',)):
                refresh_target+='_'+identities[0].removeprefix('summon_')
            self.act(refresh_target,(mode+'_lobby',*extra))
            refreshes+=1; last_refresh=self.now()
        self.evidence.append(dict(name='玩法_public_queue',success=False,kind='queue',joins=joins,refreshes=refreshes))
        self.home(); raise SafeHomeStop('限定等待内没有可确认的公开队伍，已返回主页。')

    def public_runs(self,task,params):
        mode='summon' if task.startswith('weekly_summon') else task
        if not self.enter_public(mode): return self.result('skipped','有限扫描未发现藏宝图活动入口，已返回主页。')
        extra=()
        if mode=='summon':
            extra=self.filters(params['grade']); identities=('summon_'+params['grade'],)
            counter='summon_'+params['grade']+'_count'; maximum=7 if params['grade']=='S' else 1
        elif mode=='bounty':
            identities=tuple('bounty_'+g+'_'+b for g in ('B','A') for b in BOUNTY_BOSSES)
            counter='bounty_count'; maximum=4
        else:
            identities=tuple('treasure_'+q+'_'+a for q in TREASURE_QUALITIES for a in TREASURE_AREAS)
            # Each quality's independent assist count must be positively read.
            counts=self.treasure_counts()
            identities=tuple(i for i in identities if counts[i.split('_')[1]]>0)
            if not identities: self.home(); return self.result('skipped','所支持品质的协助奖励次数均为0。')
            counter=None; maximum=9
        for _ in range(params['max_runs']):
            if counter and self.number(counter,maximum)==0: break
            ident=self.join(mode,identities,params['room_wait_seconds'],counter,maximum,extra)
            if mode=='treasure':
                counter='treasure_'+ident.split('_')[1]+'_count'
                before=counts[ident.split('_')[1]]
            else:
                # List value belongs to this invocation, read before navigating.
                before=self.before_count
            try:
                self.act(mode+'_prepare',(mode+'_room',mode+'_room_'+ident))
            except MissingPreActionProof as error:
                # A public bounty room can dissolve after join() proved it.
                # This typed failure precedes dispatch; only the complete
                # current lobby permits the original guarded return route.
                if mode!='bounty' or self.frame_consumed or not self.hit('bounty_lobby'):
                    raise
                if self.navigation_blocked():raise
                self.fresh_ready(pre_action=True)
                self.home()
                self.evidence.append(dict(name='玩法_bounty_room_lost',kind='pre_action_stop',
                    success=False,identity=ident,reason=str(error),dispatched=False,returned_home=True))
                raise FlowStopped('悬赏房间在准备前消失，未发出准备动作，已返回主页。') from error
            self.starts+=1
            BattleFlow(self).run(task,intro=(mode+'_prepared',mode+'_intro'),map_name=ident)
            self.require('pve_reward'); self.save(task,'pve_reward','reward')
            self.act('reward_dismiss',('pve_reward',))
            self.wait(mode+'_ranking',12)
            self.act(mode+'_rank_dismiss',(mode+'_ranking',))
            self.wait(mode+'_lobby',15)
            if mode=='treasure':
                refreshed=self.treasure_counts(); after=refreshed[ident.split('_')[1]]
            else: after=self.number(counter,maximum)
            if after!=before-1: raise FlowStopped('奖励已保存，但对应奖励次数未确认恰好减少1。')
            self.evidence.append(dict(name='玩法_counter_change',success=True,kind='counter',counter=counter,before=before,after=after))
            self.completed+=1
            if mode=='treasure':
                counts[ident.split('_')[1]]=after
                identities=tuple(i for i in identities if counts[i.split('_')[1]]>0); counter=None
                if not identities: break
            elif mode=='summon': extra=self.filters(params['grade'])
        self.home()
        return self.result('completed' if self.completed else 'skipped','已保存逐局结算、奖励并验证次数减少；已返回主页。' if self.completed else '当前奖励次数为0，未加入队伍。')

    def treasure_counts(self):
        opened=False
        if not all(self.hit('treasure_'+q+'_count') for q in TREASURE_QUALITIES):
            self.act('treasure_counts_toggle',('treasure_lobby',)); self.wait('treasure_counts_panel',6)
            opened=True
        counts={q:self.number('treasure_'+q+'_count',9) for q in TREASURE_QUALITIES}
        if opened:
            self.act('treasure_counts_toggle',('treasure_lobby','treasure_counts_panel')); self.wait('treasure_lobby',6)
        return counts

    def recover_prepare_settlement(self):
        # A previous interrupted run can leave this complete result visible.
        # Persist it as recovery evidence, never as a new battle or reward.
        save=getattr(self.journal,'record_diagnostic',None)
        if not callable(save):raise FlowStopped('备战结算收尾需要可用的诊断日志。')
        values=[]
        for _ in range(2):
            self.capture()
            if self.navigation_blocked():raise FlowStopped('备战结算收尾被弹窗遮挡，未继续。')
            self.require('weekly_prepare_settlement')
            values.append(self.number('prepare_contribution'))
            self.pause()
        if values[0]!=values[1]:raise FlowStopped('先前备战贡献未稳定，未确认。')
        evidence=dict(name='玩法_weekly_prepare_settlement',kind='settlement_recovery',success=False,
                      contribution=values[1],diagnostic=save(self.image),new_receipts=0,new_runs=0)
        self.evidence.append(evidence)
        self.act('prepare_continue',('weekly_prepare_settlement',),
                 text_guard=('prepare_contribution',str(values[1])))
        self.wait('prepare_lobby',12)
        self.capture();self.require('prepare_lobby')
        if self.hit('weekly_prepare_settlement'):raise FlowStopped('备战旧结算未消失，未重复点击。')
        self.home();evidence['success']=True

    def family(self):
        self.capture()
        if self.hit('weekly_prepare_settlement'):
            self.recover_prepare_settlement();self.capture()
        if self.hit('prepare_reward'):
            # An earlier run may have claimed/saved a reward but stopped before
            # dismissal. Close this known popup without recording a new claim.
            self.act('prepare_reward_dismiss',('prepare_reward',))
            self.wait('prepare_reward_panel',10)
        if self.hit('prepare_reward_panel'):
            self.act('prepare_reward_close',('prepare_reward_panel',))
            self.wait('prepare_lobby',8)
        if not self.hit('home') and any(self.hit(n) for n in ('prepare_lobby','family_main','family_adventure','family_home')):
            # Retry may begin on the previous run's known preparation page.
            # home() re-proves each back step and checks all navigation stops.
            self.home()
        # home_family already proves both home and the exact family icon.
        self.wait('home',8,allowed=('home',)); self.act('home_family')
        self.wait(('family_home','family_welcome'),15)
        if self.hit('family_welcome'):
            self.act('family_welcome_close',('family_welcome',)); self.wait('family_home',12)
        self.act('family_right',('family_home',)); self.wait('family_adventure',12)
        self.act('family_portal',('family_adventure',)); self.wait(('family_main','family_intro'),12)
        if self.hit('family_intro'):
            self.act('family_intro_close',('family_intro',)); self.wait('family_main',12)

    def prepare_rewards(self,level,ceiling=None):
        title='prepare_title_'+level
        if self.hit('prepare_loadout_expanded'):
            self.act('prepare_loadout_collapse',('prepare_lobby',title,'prepare_loadout_expanded'))
            self.wait('prepare_rewards',5,allowed=('prepare_lobby',))
        self.act('prepare_rewards',('prepare_lobby',title)); self.wait('prepare_reward_panel',8)
        claimed=[]
        for row in range(2):
            suffix=str(row); predicate='prepare_claimed_'+suffix
            self.require('prepare_reward_panel',title)
            if not self.hit(predicate):
                node='prepare_reward_fraction_'+suffix
                fraction=self.text(node); match=re.fullmatch(r'\s*(\d{1,6})\s*/\s*(\d{1,6})\s*',fraction)
                if not match or int(match[2])==0: raise FlowStopped('备战奖励阈值未知。')
                if row==1:
                    # Keep this level's observed second reward threshold even
                    # when claiming later hides its fraction. Never borrow a
                    # ceiling from another level or silently replace its proof.
                    if ceiling is not None and ceiling!=int(match[2]):
                        raise FlowStopped('备战第二档奖励阈值变化，未继续挑战。')
                    ceiling=int(match[2])
                if int(match[1])>=int(match[2]):
                    self.act('prepare_claim_'+suffix,('prepare_reward_panel',title),text_guard=(node,fraction))
                    self.wait('prepare_reward',10); self.save('weekly_prepare','prepare_reward','reward')
                    self.act('prepare_reward_dismiss',('prepare_reward',)); self.wait('prepare_reward_panel',10)
                    self.require(title,predicate)
            claimed.append(self.hit(predicate))
        if all(claimed):
            self.save('weekly_prepare','prepare_all_claimed','reward')
            self.evidence.append(dict(name='玩法_prepare_rewards',success=True,kind='earned_rewards',level=level))
        self.act('prepare_reward_close',('prepare_reward_panel',title)); self.wait('prepare_lobby',8)
        return all(claimed),ceiling

    def prepare_runs(self,params):
        self.family()
        if self.hit('prepare_closed'):
            self.evidence.append(dict(name='玩法_prepare_closed',success=True,kind='availability'))
            self.home()
            return self.result('skipped','当前页面显示本周副本挑战结束；已返回主页，未推断奖励已全部领取。')
        self.act('prepare_entry',('family_main',)); self.wait('prepare_lobby',12)
        levels=[]
        for slot in range(3):
            found=[name for name in PREPARE_LEVELS if self.hit('prepare_slot_'+str(slot)+'_'+name)]
            if len(found)!=1: raise FlowStopped('备战三关标题未知或有歧义。')
            levels.append(found[0])
        if len(set(levels))!=3: raise FlowStopped('备战关卡身份重复。')
        earned=[]
        for slot,level in enumerate(levels):
            title='prepare_title_'+level
            self.act('prepare_slot_'+str(slot)+'_'+level,('prepare_lobby',))
            self.wait(title,8,allowed=('prepare_lobby',))
            done,ceiling=self.prepare_rewards(level)
            while not done and self.starts<params['max_runs']:
                if ceiling is None: raise FlowStopped('备战第二档奖励阈值未知，未继续挑战。')
                before=self.number('prepare_progress')
                self.act('prepare_challenge',('prepare_lobby',title),text_guard=('prepare_progress',self.text('prepare_progress')))
                self.starts+=1
                BattleFlow(self).run('weekly_prepare',seconds=180,intro=('prepare_intro',),map_name=level)
                contribution=self.number('prepare_contribution')
                self.act('prepare_continue',('weekly_prepare_settlement',))
                self.wait('prepare_lobby',12); self.require(title)
                after=self.number('prepare_progress')
                capped=before<ceiling<before+contribution and after==ceiling
                if after!=before+contribution and not capped:
                    raise FlowStopped('备战累计进度未与本局贡献相符，不能确认本关。')
                self.completed+=1
                self.evidence.append(dict(name='玩法_prepare_progress',success=True,kind='progress',level=level,
                    before=before,after=after,contribution=contribution,credited_delta=after-before,ceiling=ceiling,capped=capped))
                if contribution==0:
                    self.home()
                    return self.result('checked_unverified','本局贡献为0，累计进度没有进展；已停止后续挑战并返回主页，奖励未全部完成。')
                done,ceiling=self.prepare_rewards(level,ceiling)
            earned.append(done)
        self.home()
        return self.result('completed' if all(earned) else 'checked_unverified',
            '三关两行奖励均已领取并保存证明。' if all(earned) else '已检查三关；达到总挑战局数上限，仍有累计进度奖励未完成。')

    def abyss_cards(self):
        self.act('abyss_cards_open',('abyss_room',)); self.wait('abyss_card_page',8)
        selected=[]
        for slot in range(6):
            self.capture(); self.require('abyss_card_page')
            empty='abyss_slot_'+str(slot)+'_empty'; filled='abyss_slot_'+str(slot)+'_name'
            if self.hit('abyss_visible_cards_empty'):
                # Six empty slots AND the actual blank inventory region. No
                # global inventory, acquisition or equipment is inferred.
                self.require(*('abyss_slot_'+str(i)+'_empty' for i in range(6)))
                break
            if self.hit(filled):
                selected.append(self.text(filled)); continue
            self.require(empty)
            self.act('abyss_slot_'+str(slot),('abyss_card_page',empty))
            self.wait('abyss_owned_cards',8)
            name=self.text('abyss_owned_card_name')
            self.act('abyss_owned_card',('abyss_owned_cards',),text_guard=('abyss_owned_card_name',name))
            self.wait('abyss_equip',8,allowed=('abyss_owned_cards',))
            self.act('abyss_equip',('abyss_owned_cards',),text_guard=('abyss_owned_card_name',name))
            self.wait('abyss_card_page',8)
            if self.text(filled)!=name: raise FlowStopped('装备后的卡槽身份未确认，未准备。')
            selected.append(name)
        self.evidence.append(dict(name='玩法_abyss_cards',success=True,kind='equipment_checked',selected=selected))
        self.act('abyss_cards_close',('abyss_card_page',)); self.wait('abyss_room',8)

    def abyss_runs(self,params):
        self.family()
        if self.hit('abyss_closed'):
            self.home(); return self.result('skipped','当前页面显示深渊未开放；未等待开放、未加入队伍。')
        self.act('abyss_entry',('family_main','abyss_open')); self.wait('abyss_lobby',12)
        if self.hit('abyss_ended'):
            self.evidence.append(dict(name='玩法_abyss_ended',success=True,kind='availability'))
            self.home()
            return self.result('skipped','深渊详情显示本周挑战已结束；已返回主页，未推断宝箱已领取。')
        for _ in range(params['max_runs']):
            self.join('abyss',('public',),params['room_wait_seconds'])
            self.abyss_cards()
            self.act('abyss_prepare',('abyss_room','abyss_room_public')); self.starts+=1
            BattleFlow(self).run('weekly_abyss',intro=('abyss_prepared','abyss_intro'))
            self.completed+=1
            self.act('abyss_result_dismiss',('weekly_abyss_settlement',)); self.wait('abyss_lobby',15)
        self.home(); return self.result('completed','所选公开深渊局数已有战斗及持久化结算；不代表周奖励或胜利。')

    def run(self,params):
        params=validate_callback_plan(params); task=params['task']
        if self.used or task not in ('bounty','treasure','weekly_summon','weekly_summon_ssplus','weekly_prepare','weekly_abyss'):
            raise ValueError('不支持或重复的PVE回调')
        if task=='bounty' and params['mode']!='public_general' or task=='treasure' and params['mode']!='public':
            raise ValueError('旧只读和悬赏试运行必须使用原流程')
        self.used=True
        try:
            if task=='weekly_prepare': return self.prepare_runs(params)
            if task=='weekly_abyss': return self.abyss_runs(params)
            return self.public_runs(task,params)
        except SafeHomeStop as exc:return self.result('checked_unverified',str(exc))
        except FlowStopped as exc:
            return dict(self.result('checked_unverified',str(exc)),continuation_blocked=True)
