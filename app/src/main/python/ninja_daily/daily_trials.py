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
    def _result(self,name,image): return self.recognize('日常试炼_'+name,image)
    def _hit(self,name,image):
        value=self._result(name,image); return bool(value and value.hit)
    def _box(self,name,image):
        value=self._result(name,image)
        if not value or not value.hit or value.box is None: return None
        box=[int(x) for x in value.box]
        return box if len(box)==4 and box[2]>0 and box[3]>0 else None
    def _image(self):
        image=self._raw()
        if self._hit('known_invite',image): self._act_on(image,'invite_collapse'); return self._raw()
        if self._hit('friend_overlay',image): self._fail('出现未支持的好友邀请遮罩，已停止。')
        return image
    def _act_on(self,image,target):
        if self._box(target,image) is None: self._fail('当前画面缺少操作目标：'+target)
        fresh=self._raw()
        if self._hit('known_invite',fresh) and target!='invite_collapse':
            self._act_on(fresh,'invite_collapse'); fresh=self._raw()
        if self._hit('friend_overlay',fresh) and not self._hit('known_invite',fresh): self._fail('操作前出现未支持邀请遮罩，已停止。')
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
    def _preflight(self):
        home=self._image()
        if not self._hit('home',home): self._fail('任务必须从已识别主页开始。')
        self._act_on(home,'home_actor'); actor=self._wait('actor_weili_jianxin',8,'忍者页面')
        self.evidence.append(dict(name='日常试炼_actor_weili_jianxin',success=True,kind='scope_gate'))
        self._act_on(actor,'back'); home=self._wait('home',8,'返回主页')
        self._act_on(home,'home_gathering'); return self._wait('gathering',8,'进入集会所')
    def _enter_lobby(self,gathering):
        self._act_on(gathering,'gathering_bounty'); parent=self._wait('bounty_parent',8,'进入悬赏令')
        self._act_on(parent,'daily_card'); return self._wait('bounty_lobby',8,'进入每日悬赏')
    def _return_home(self,image):
        chain=[('bounty_lobby','bounty_parent'),('bounty_parent','gathering'),('gathering','home')]
        start=next((i for i,(page,_) in enumerate(chain) if self._hit(page,image)),None)
        if start is None: self._fail('返回链起点未知。')
        for page,next_page in chain[start:]:
            if not self._hit(page,image): self._fail('返回链缺少已知页面：'+page)
            self._act_on(image,'back'); image=self._wait(next_page,8,'返回'+next_page)
        return image
    def _join(self,lobby,seconds):
        end=self.now()+seconds
        for _ in range(4):
            if self.now()>end: break
            if self._hit('known_A_row',lobby): self._act_on(lobby,'join_A')
            elif self._hit('empty_lobby',lobby): self._act_on(lobby,'refresh')
            else: self._fail('公开队伍列表状态未知，未加入。')
            image=self._image()
            if self._hit('room_not_ready',image) and self._hit('boss_A_80',image): return image
            if self._hit('join_expired',image):
                self._act_on(image,'expired_close'); lobby=self._wait('bounty_lobby',8,'关闭失效提示')
            elif self._hit('bounty_lobby',image): lobby=image
            else: self._fail('加入公开队伍后的页面未知。')
        return None
    def run_bounty(self,trial):
        if set(trial)!={'mode','max_runs','room_wait_seconds'} or trial['mode'] not in ('readonly','public'): self._fail('悬赏试运行参数无效。')
        lobby=self._enter_lobby(self._preflight()); initial=self._remaining(lobby)
        if initial is None: self._fail('悬赏奖励剩余次数未知。')
        self.evidence.append(dict(name='日常试炼_remaining_%d'%initial,success=True,kind='readonly_count'))
        if trial['mode']=='readonly' or initial==0:
            self._return_home(lobby)
            return dict(state='checked_unverified',reason='只读检查悬赏次数，未加入队伍。',evidence=self.evidence,remaining=initial)
        room=self._join(lobby,trial['room_wait_seconds'])
        if room is None:
            self._return_home(lobby); return dict(state='checked_unverified',reason='限定等待内未加入已验证公开队伍。',evidence=self.evidence,remaining=initial)
        # Only not-ready exit is observed. No Prepare/skill until controller evidence.
        self._act_on(room,'back'); parent=self._wait('bounty_parent',8,'退出未准备房间'); self._return_home(parent)
        return dict(state='checked_unverified',reason='已核对A刀疤蝠Lv80公开房间；战斗契约未验证，未准备并安全退出。',evidence=self.evidence,remaining=initial,completed_runs=0)
    def run_treasure(self):
        gathering=self._preflight(); found=False
        for image,direction in [(gathering,'right'),(None,'left')]:
            image=image or self._image()
            if not self._hit('gathering',image): self._fail('藏宝图扫描离开已知集会所页面。')
            found=found or self._hit('treasure_entry',image)
            args=(1080,360,260,360,600) if direction=='right' else (260,360,1080,360,600)
            self._swipe('gathering',*args)
        final=self._image()
        if not self._hit('gathering',final): self._fail('藏宝图两端扫描未完成。')
        found=found or self._hit('treasure_entry',final)
        self._act_on(final,'back'); self._wait('home',8,'藏宝图检查返回主页')
        return dict(state='checked_unverified',reason=('检测到藏宝图入口，请人工继续；不使用自有地图。' if found else '已完成集会所两端六入口有限检查，未识别藏宝图；请人工确认。'),evidence=[],available=found)
