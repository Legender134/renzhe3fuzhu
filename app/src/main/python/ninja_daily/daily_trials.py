"""Closed daily routes: every gesture consumes a fresh recognized target."""
import time

class DailyTrialFlow:
    def __init__(self,session,recognize,journal=None,pause=None,now=None):
        self.session=session; self.recognize=recognize; self.journal=journal
        self.pause=pause or (lambda:time.sleep(.4)); self.now=now or time.monotonic; self.evidence=[]
    def _fail(self,reason): self.session.block_gestures(reason); raise RuntimeError(reason)
    def _raw(self):
        self.session.ready(); image=self.session.capture()
        if image is None: self._fail('日常试炼截图失败')
        return image
    def _result(self,name,image):
        value=self.recognize('日常试炼_'+name,image)
        if type(getattr(value,'hit',None)) is not bool:
            self._fail('日常试炼识别未能执行：'+name)
        return value
    def _hit(self,name,image):
        return self._result(name,image).hit
    def _box(self,name,image):
        value=self._result(name,image)
        if not value.hit or value.box is None: return None
        box=[int(x) for x in value.box]
        return box if len(box)==4 and box[0]>=0 and box[1]>=0 and box[2]>0 and box[3]>0 and box[0]+box[2]<=1280 and box[1]+box[3]<=720 else None
    def _image(self):
        for _ in range(2):
            image=self._raw()
            if not self._hit('friend_overlay',image): return image
            if not self._hit('known_invite',image): self._fail('出现未支持的好友邀请遮罩，已停止。')
            self._act_on(image,'invite_collapse',('known_invite',),screen_overlays=False)
        image=self._raw()
        if self._hit('friend_overlay',image): self._fail('邀请遮罩收起后仍存在，已停止。')
        return image
    def _act_on(self,image,target,authorizers=(),screen_overlays=True):
        if self._box(target,image) is None: self._fail('当前画面缺少操作目标：'+target)
        fresh=self._image() if screen_overlays else self._raw()
        if any(not self._hit(name,fresh) for name in authorizers): self._fail('操作前授权画面发生变化：'+'/'.join(authorizers))
        box=self._box(target,fresh)
        if box is None: self._fail('操作目标在新画面消失：'+target)
        x,y,w,h=box; self.session.ready(True)
        if not self.session.click(x+w//2,y+h//2): self._fail('日常试炼动作结果不确定，已停止。')
        self.pause()
    def _wait(self,predicate,seconds,phase):
        end=self.now()+seconds
        while self.now()<=end:
            image=self._image()
            if self._hit(predicate,image): return image
            self.pause()
        self._fail(phase+'等待超时。')
    def _swipe(self,page,*args):
        fresh=self._image()
        if not self._hit(page,fresh): self._fail('滑动前页面发生变化：'+page)
        self.session.ready(True)
        if not self.session.swipe(*args): self._fail('集会所扫描失败。')
        self.pause()
    def _remaining(self,image):
        return next((n for n in range(5) if self._hit('remaining_%d'%n,image)),None)
    def _home(self):
        end=self.now()+8
        while self.now()<=end:
            image=self._raw()
            if self._hit('home',image): return image
            self.pause()
        self._fail('识别主页等待超时。')
    def _actor_preflight(self,home):
        self._act_on(home,'home_actor',('home',)); actor=self._wait('actor_weili_jianxin',8,'忍者页面')
        self.evidence.append(dict(name='日常试炼_actor_weili_jianxin',success=True,kind='scope_gate'))
        self._act_on(actor,'back',('actor_weili_jianxin',)); return self._wait('home',8,'返回主页')
    def _enter_gathering(self,home):
        self._act_on(home,'home_gathering',('home',)); return self._wait('gathering',8,'进入集会所')
    def _enter_lobby(self,gathering):
        self._act_on(gathering,'gathering_bounty',('left_endpoint',)); parent=self._wait('bounty_parent',8,'进入悬赏令')
        self._act_on(parent,'daily_card',('bounty_parent',)); return self._wait('bounty_lobby',8,'进入每日悬赏')
    def _return_home(self,image):
        chain=[('bounty_lobby','bounty_parent'),('bounty_parent','gathering'),('gathering','home')]
        start=next((i for i,(page,_) in enumerate(chain) if self._hit(page,image)),None)
        if start is None: self._fail('返回链起点未知。')
        for page,next_page in chain[start:]:
            if not self._hit(page,image): self._fail('返回链缺少已知页面：'+page)
            self._act_on(image,'back',(page,)); image=self._wait(next_page,8,'返回'+next_page)
        return image
    def _join(self,lobby,seconds):
        end=self.now()+seconds
        joins=0; refreshes=0
        # Empty lists must not spend the four room attempts. The observed refresh
        # cooldown is five seconds; retain a finite bound as well as the deadline.
        refresh_limit=min(25,max(1,seconds//5+1))
        pending_join=False
        while True:
            if self._hit('room_not_ready',lobby):
                if self._hit('boss_A_80',lobby): return lobby
                self._fail('加入公开队伍后的页面未知。')
            if not self._hit('bounty_lobby',lobby):
                self._fail('加入公开队伍后的页面未知。' if pending_join else '公开队伍列表状态未知，未加入。')
            if self.now()>end: break
            expired=self._hit('join_expired',lobby) and self._hit('bounty_lobby',lobby)
            known=self._hit('known_A_row',lobby)
            cooldown=self._hit('refresh_cooldown',lobby)
            if pending_join and cooldown:
                self.pause()
                if self.now()>end: break
                lobby=self._image(); continue
            if joins>=4: break
            if known and not expired:
                self._act_on(lobby,'join_A',('bounty_lobby','known_A_row')); joins+=1; pending_join=True
            elif cooldown:
                self.pause()
                if self.now()>end: break
                lobby=self._image(); continue
            elif expired or self._hit('empty_lobby',lobby):
                if refreshes>=refresh_limit: break
                self._act_on(lobby,'refresh',('bounty_lobby','join_expired' if expired else 'empty_lobby'))
                refreshes+=1; pending_join=False
            else: self._fail('公开队伍列表状态未知，未加入。')
            if self.now()>end: break
            lobby=self._image()
        return None
    def _cancel_prepared_and_exit(self,prepared):
        self._act_on(prepared,'cancel_prepare',('room_prepared','boss_A_80'))
        room=self._wait('room_not_ready',8,'取消准备')
        if not self._hit('boss_A_80',room): self._fail('取消准备后BOSS变化，需人工处理。')
        self._act_on(room,'back',('room_not_ready','boss_A_80'))
        return self._wait('bounty_parent',8,'退出未准备房间')
    def _battle(self,room,remaining):
        self._act_on(room,'prepare',('room_not_ready','boss_A_80'))
        start_end=self.now()+60; combat_end=None; receipt_end=None; attempted=False; activated=False; battle_seen=False
        activation_evidence=None
        while True:
            image=self._image(); now=self.now()
            if receipt_end is not None and now>receipt_end: self._fail('战斗与奖励等待超过限定时间，需人工处理。')
            if self._hit('reward_receipt',image):
                if not battle_seen: self._fail('奖励前没有已识别战斗阶段。')
                if self.journal is None: self._fail('奖励回执无法持久化，禁止关闭。')
                receipt=self.journal.record_receipt('bounty',image,'reward')
                self.evidence.append(dict(name='日常试炼_reward_receipt',success=True,kind='reward_receipt',receipt=receipt))
                self._act_on(image,'receipt_dismiss',('reward_receipt',))
                ranking=self._wait('ranking_A',12,'战斗排行')
                self._act_on(ranking,'ranking_button',('ranking_A',))
                lobby=self._wait('bounty_lobby',12,'返回悬赏大厅'); after=self._remaining(lobby)
                if after != remaining-1: self._fail('奖励次数未确认恰好减少1，不能确认完成。')
                return lobby,after,dict(ultimate_attempted=attempted,ultimate_activated=activated)
            cut_in=attempted and self._hit('ultimate_cut_in',image)
            if attempted and (cut_in or self._hit('ultimate_ready',image)):
                battle_seen=True
                if cut_in:
                    activated=True
                    if activation_evidence is not None: activation_evidence['activated']=True
                self.pause(); continue
            if combat_end is None and (self._hit('battle_intro',image) or (self._hit('ultimate_ready',image) and not self._hit('boss_hud_A_80',image))):
                battle_seen=True
                if now>start_end: self._fail('战斗HUD等待超过60秒，需人工处理。')
                self.pause(); continue
            if self._hit('battle_hud_ready',image):
                battle_seen=True; combat_end=combat_end or now+180; receipt_end=receipt_end or combat_end+30
                if not attempted:
                    # Accessibility gesture matching the single observed 50 ms probe.
                    self._swipe('battle_hud_ready',80,340,80,340,50); attempted=True
                    activation_evidence=dict(name='日常试炼_ultimate',success=True,kind='single_attempt',activated=False)
                    self.evidence.append(activation_evidence)
                else: self.pause()
                continue
            if attempted and self._hit('boss_hud_A_80',image):
                battle_seen=True; self.pause(); continue
            if self._hit('room_prepared',image) and self._hit('boss_A_80',image):
                if now>start_end:
                    parent=self._cancel_prepared_and_exit(image)
                    return parent,None,dict(timeout='start',ultimate_attempted=False,ultimate_activated=False)
                self.pause(); continue
            self._fail('准备后出现未知页面，已停止。')
    def run_bounty(self,trial):
        if set(trial)!={'mode','max_runs','room_wait_seconds'} or trial['mode'] not in ('readonly','public'): self._fail('悬赏试运行参数无效。')
        home=self._home()
        if trial['mode']=='public': home=self._actor_preflight(home)
        lobby=self._enter_lobby(self._enter_gathering(home)); initial=self._remaining(lobby)
        if initial is None: self._fail('悬赏奖励剩余次数未知。')
        self.evidence.append(dict(name='日常试炼_remaining_%d'%initial,success=True,kind='readonly_count'))
        if trial['mode']=='readonly' or initial==0:
            self._return_home(lobby)
            return dict(state='checked_unverified',reason='只读检查悬赏次数，未加入队伍。',evidence=self.evidence,remaining=initial)
        remaining=initial; completed=0; activation=[]
        while completed<trial['max_runs'] and remaining>0:
            room=self._join(lobby,trial['room_wait_seconds'])
            if room is None:
                self._return_home(lobby); return dict(state='checked_unverified',reason='限定等待内未加入已验证公开队伍。',evidence=self.evidence,remaining=remaining,completed_runs=completed)
            lobby,after,skill=self._battle(room,remaining)
            if after is None:
                self._return_home(lobby)
                return dict(state='checked_unverified',reason='准备等待超时，已取消准备并安全退出。',evidence=self.evidence,remaining=remaining,completed_runs=completed)
            remaining=after; completed+=1; activation.append(skill)
        self._return_home(lobby)
        return dict(state='completed',reason='已保存逐局奖励帧，并确认排行与奖励次数逐局减少。',evidence=self.evidence,
                    remaining=remaining,completed_runs=completed,skill_activation=activation)
    def run_treasure(self):
        gathering=self._enter_gathering(self._home())
        image=gathering; found=self._hit('treasure_entry',image)
        for endpoint,args in [('right_endpoint',(1080,360,260,360,600)),('left_endpoint',(260,360,1080,360,600))]:
            if not self._hit(endpoint,image):
                for _ in range(3):
                    self._swipe('gathering',*args); image=self._image()
                    found=found or self._hit('treasure_entry',image)
                    if self._hit(endpoint,image): break
                else: self._fail('藏宝图扫描未确认'+endpoint)
        final=image
        self._act_on(final,'back',('gathering',)); self._wait('home',8,'藏宝图检查返回主页')
        return dict(state='checked_unverified',reason=('检测到藏宝图入口，请人工继续；不使用自有地图。' if found else '已完成集会所两端六入口有限检查，未识别藏宝图；请人工确认。'),evidence=[],available=found)
