"""First free family blessing and a separately proved family reward recovery."""
import re
from .visual_flow import GuardedVisualFlow, FlowStopped


class FamilyBlessingFlow(GuardedVisualFlow):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.used=False;self.attempted=False;self.claiming=False

    def safe(self):
        for name in ('pve_navigation_guard','family_blessing_player_overlay'):
            detail=self.recognize('玩法_'+name,self.image)
            if type(getattr(detail,'hit',None)) is not bool or detail.hit:
                raise FlowStopped('家族祈福出现弹窗或安全识别缺失，未操作。')
        return 'safe'

    def count(self):
        # The panel is exactly title AND count. Read the count once for both
        # its positive proof and its text on this same captured frame.
        self.require('family_blessing_title')
        match=re.fullmatch(r'今日已祈福次数[:：]([0-5])/5',self.text('family_blessing_count'))
        if not match:raise FlowStopped('今日祈福次数不完整，未操作。')
        return int(match[1])

    def result(self,state,reason):
        evidence=[*self.evidence,dict(name='家族首次免费祈福尝试',kind='claim_attempts',attempted=self.attempted)]
        return dict(state=state,reason=reason,evidence=evidence)

    def _dispatch(self,box,swipe):
        # This is a local once-only latch, never a resource reservation.
        if self.claiming:
            if self.attempted:raise FlowStopped('首次免费祈福已经尝试，禁止重复点击。')
            self.attempted=True
        return super()._dispatch(box,swipe)

    def wait_page(self,name,allowed,seconds=8):
        end=self.now()+seconds;unknown_end=None
        for _ in range(int(seconds/.35)+1):
            self.capture();self.safe()
            if self.now()>=end or (unknown_end is not None and self.now()>=unknown_end):break
            if self.hit(name):
                if self.now()>=end or (unknown_end is not None and self.now()>=unknown_end):break
                return
            # Loading is read-only and uses this wait's original deadline.
            # The full per-frame safety check above still precedes every page.
            if not any(self.hit(n) for n in (*allowed,'loading_black','loading_text','loading_bottom_text')):
                if unknown_end is None:unknown_end=min(end,self.now()+2)
            self.pause()
        raise FlowStopped('家族祈福页面等待超时。')

    def wheel(self):
        self.require('family_home','family_blessing_wheel')
        values=getattr(self.details['family_blessing_wheel'],'filtered_results',None) or []
        box=self.box('family_blessing_wheel')
        if len(values)!=1 or list(getattr(values[0],'box',()))!=box:
            raise FlowStopped('祈福转盘匹配缺失或不唯一。')
        x,y,w,h=box
        if not (240<=x<x+w<=485 and 405<=y<y+h<=555):
            raise FlowStopped('祈福转盘超出已验证区域。')
        return list(box)

    @staticmethod
    def same_position(a,b):
        return a[2:]==b[2:] and abs(a[0]-b[0])<=4 and abs(a[1]-b[1])<=4

    def enter_wheel(self):
        # Oct04 live guards plus both complete page labels take >3 seconds
        # across consecutive frames. Extend only this read-only observation.
        previous=None;stable=None;end=self.now()+6
        for _ in range(18):
            self.capture();self.safe()
            if self.now()>=end:break
            # The family camera can still be zooming after its page labels
            # appear. A missing wheel permits only a bounded read-only wait;
            # retain the original template, uniqueness and fixed region.
            if not self.hit('family_home') or not self.hit('family_blessing_wheel'):
                previous=None;self.pause();continue
            current=self.wheel()
            if self.now()>=end:break
            if previous is not None and self.same_position(previous,current):stable=current;break
            previous=current;self.pause()
        if stable is None:raise FlowStopped('祈福转盘仍在移动，未点击。')
        def guard():
            self.safe()
            if not self.same_position(stable,self.wheel()):raise FlowStopped('操作前祈福转盘位置改变。')
            if self.now()>=end:raise FlowStopped('祈福转盘观察期限已过，未点击。')
            return 'safe'
        self.act('family_blessing_wheel',('family_home',),priority_guard=(guard,'safe'))
        self.wait_page('family_blessing_panel',('family_home',))

    def home(self):
        # The back target already contains the complete panel conjunction.
        self.act('family_blessing_back',priority_guard=(self.safe,'safe'))
        self.wait_page('family_home',('family_blessing_panel',))
        self.act('family_return',('family_home',),priority_guard=(self.safe,'safe'))
        self.wait_page('home',('family_home',))

    def finish_reward(self,recovering):
        # Consecutive full proofs; missing text during animation never clicks.
        previous=None;stable=None;end=self.now()+12
        for _ in range(35):
            self.capture();self.safe()
            if self.now()>=end:break
            layout=('reward' if self.hit('family_blessing_reward') else
                    'event' if self.hit('family_blessing_event_reward') else None)
            if layout is not None:
                amount_node='family_blessing_'+layout+'_amount'
                amount_text=self.text(amount_node)
                match=re.fullmatch(r'[xX×]?\s*([1-9]\d{0,5})',amount_text)
                if not match:raise FlowStopped('家族祈福奖励数量不完整，未确认。')
                if self.hit('family_blessing_free'):raise FlowStopped('奖励后的次数与免费文案冲突，未确认。')
                if (layout,amount_text)==previous and self.now()<end:
                    stable=(amount_text,int(match[1]),layout);break
                previous=(layout,amount_text)
            else:previous=None
            self.pause()
        if stable is None:raise FlowStopped('祈福奖励界面尚无连续完整证明，保留画面未确认或重复点击。')
        self.session.ready()
        if self.now()>=end:raise FlowStopped('家族祈福奖励证明等待超时，未确认。')
        if recovering:
            proof={**self.journal.record_diagnostic(self.image),'name':'家族祈福遗留奖励',
                   'kind':'reward_recovery','confirmed':False,'currency':'家族币','amount':stable[1]}
        else:
            receipt=self.journal.record_receipt('family_blessing',self.image,'reward')
            proof=dict(name='家族首次免费祈福奖励',kind='reward',success=True,receipt=receipt,
                       currency='家族币',amount=stable[1],count_before=0,count_after=1,confirmed=False)
        self.evidence.append(proof)
        # Full reward is entailed by this target; guard and text identity are
        # rechecked on act()'s new image before its unchanged freshness gates.
        def confirm_guard():
            self.safe()
            if self.hit('family_blessing_free'):raise FlowStopped('确认前首次免费文案重新出现，未点击。')
            return 'safe'
        self.act('family_blessing_'+stable[2]+'_confirm',priority_guard=(confirm_guard,'safe'),
                 text_guard=('family_blessing_'+stable[2]+'_amount',stable[0]))
        self.wait_reward_closed()
        proof['confirmed']=True
        self.home()
        return self.result('completed','已恢复家族祈福奖励并核对1/5、返回主页；本轮未祈福或新增奖励回执。' if recovering
                           else '已完成首次免费祈福，保存家族币奖励并核对1/5后返回主页。')

    def wait_reward_closed(self):
        end=self.now()+8
        for _ in range(24):
            self.capture();self.safe()
            if self.now()>=end:break
            if self.hit('family_blessing_panel'):
                if self.count()!=1 or self.hit('family_blessing_free'):
                    raise FlowStopped('确认后祈福次数或免费状态不符，未再次点击。')
                if not self.hit('family_blessing_reward_title') and not self.hit('family_blessing_reward_confirm_text'):
                    if self.now()<end:return
                    break
            self.pause()
        raise FlowStopped('确认后未证明1/5且免费已用、奖励弹窗已关闭，未再次点击。')

    def run(self):
        try:return self._run()
        except FlowStopped:
            save=getattr(self.journal,'record_diagnostic',None)
            if self.image is not None and callable(save):
                try:self.evidence.append({**save(self.image),'name':'家族祈福最后画面','kind':'diagnostic','success':False})
                except Exception:pass  # Never replace the original stop reason.
            raise

    def _run(self):
        if self.used:raise FlowStopped('家族首次免费祈福禁止自动重入。')
        self.used=True
        if not callable(getattr(self.journal,'record_diagnostic',None)):
            raise FlowStopped('祈福前证明无法保存，未操作。')
        self.capture();self.safe()
        if any(self.hit('family_blessing_'+n) for n in ('reward_title','reward_confirm_text','reward_currency')):
            return self.finish_reward(recovering=True)
        if self.hit('home'):
            self.act('home_family',('home',),priority_guard=(self.safe,'safe'))
            self.wait_page('family_home',('home',))
        if self.hit('family_home'):self.enter_wheel()
        before=self.count();free=self.hit('family_blessing_free')
        if before:
            if free:raise FlowStopped('祈福次数与首次免费文案冲突。')
            self.evidence.append(dict(name='家族首次免费祈福检查',kind='eligibility_check',count_before=before,denominator=5,status='already_used'))
            self.home()
            return self.result('skipped','今日已有祈福，未再次点击，已返回主页。')
        self.require('family_blessing_free','family_blessing_button')
        if not callable(getattr(self.journal,'record_receipt',None)):
            raise FlowStopped('祈福奖励回执无法保存，未操作。')
        self.evidence.append({**self.journal.record_diagnostic(self.image),'name':'家族首次免费祈福前证明',
            'kind':'eligibility_check','count_before':0,'denominator':5,'price_text':'每日首次免费'})
        def claim_guard():
            self.safe()
            if self.attempted or self.count()!=0:raise FlowStopped('首次免费祈福次数改变或已经尝试。')
            self.require('family_blessing_free','family_blessing_button')
            return 'safe'
        self.claiming=True
        try:self.act('family_blessing_button',priority_guard=(claim_guard,'safe'))
        finally:self.claiming=False
        return self.finish_reward(recovering=False)
