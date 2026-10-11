"""Finish a proved completed quiz and its two blue and one red weekly chests."""
import re
from .visual_flow import GuardedVisualFlow, FlowStopped, StalePreAction


class QuizWeeklyFlow(GuardedVisualFlow):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.attempted=set();self.used=False

    def safe(self):
        detail=self.recognize('玩法_pve_navigation_guard',self.image)
        if type(getattr(detail,'hit',None)) is not bool or detail.hit:
            raise FlowStopped('问答累计奖励出现弹窗或安全识别缺失，已停止。')
        return 'safe'

    def count(self):
        self.require('quiz_weekly_completed','quiz_weekly_count_label')
        text=self.text('quiz_weekly_count')
        if not re.fullmatch(r'\d{1,3}',text):
            raise FlowStopped('本周累计答对次数不完整，未领取宝箱。')
        return int(text)

    def slot_state(self,slot):
        opened=self.hit('quiz_weekly_open_'+str(slot))
        closed=self.hit('quiz_weekly_closed_'+str(slot))
        if opened==closed:
            raise FlowStopped('宝箱开闭状态未知或歧义，未点击。')
        return 'open' if opened else 'closed'

    def result(self,state,reason):
        return dict(state=state,reason=reason,evidence=[*self.evidence,
            dict(name='问答累计领取尝试',success=True,kind='claim_attempts',slots=sorted(self.attempted))])

    def confirm_reward(self):
        # The target's And already includes the full completed-quiz reward.
        # A separate reward authorizer repeats those OCR leaves on this frame.
        self.act('quiz_weekly_reward_confirm',priority_guard=(self.safe,'safe'))
        self.wait('quiz_weekly_completed',8,allowed=('quiz_weekly_reward',))
        self.safe()
        if self.hit('quiz_weekly_reward_title') or self.hit('quiz_weekly_confirm_text'):
            raise FlowStopped('确认后奖励弹窗仍在，未再次点击。')

    def return_step(self,source,target):
        # Only a pre-dispatch stale frame may be discarded. A gesture failure
        # or post-dispatch error remains terminal, including uncertain input.
        # quiz_weekly_back already includes the complete source conjunction.
        authorizers=() if target=='quiz_weekly_back' else (source,)
        for attempt in range(3):
            try:
                return self.act(target,authorizers,priority_guard=(self.safe,'safe'))
            except StalePreAction:
                if attempt==2:raise

    def wait_return_home(self):
        # The observed DUEL -> HOME animation can outlive dispatch's .4 s
        # pause. Give only this acknowledged return two read-only pauses,
        # within its original eight-second budget, before requiring the
        # unchanged complete HOME predicate. No transitional frame is proof.
        end=self.now()+8
        for _ in range(2):
            self.session.ready()
            self.pause()
            self.session.ready()
            if self.now()>=end:raise FlowStopped('等待超时：home')
        self.wait('home',end-self.now(),allowed=('duel',))
        self.session.ready()
        if self.now()>end:raise FlowStopped('等待超时：home')
        self.safe()
        self.require('home')
        self.session.ready()
        if self.now()>end:raise FlowStopped('等待超时：home')

    def run(self):
        if self.used:raise FlowStopped('问答累计奖励禁止自动重入。')
        self.used=True
        if not callable(getattr(self.journal,'record_receipt',None)) or not callable(getattr(self.journal,'record_diagnostic',None)):
            raise FlowStopped('问答完成证明和奖励无法持久化，未点击宝箱。')
        self.capture();self.safe()
        recovering=self.hit('quiz_weekly_reward')
        if recovering:
            recovery={**self.journal.record_diagnostic(self.image),'name':'问答遗留奖励弹窗',
                      'success':True,'kind':'reward_recovery','confirmed':False}
            self.evidence.append(recovery)
            self.confirm_reward()
            recovery['confirmed']=True
        elif self.hit('quiz_weekly_reward_title') or self.hit('quiz_weekly_confirm_text'):
            raise FlowStopped('问答奖励弹窗证明不完整，未确认或领取宝箱。')
        before=self.count();pending=False
        self.evidence.append({**self.journal.record_diagnostic(self.image),
            'name':'离线问答全部答完','success':True,'kind':'daily_completion','weekly_correct':before})
        # Fixed upstream 竞技场.json names the 10/20/30-answer rewards;
        # all three slots now have observed reward and opened-state evidence.
        for slot,threshold in enumerate((10,20,30)):
            label='问答'+('红箱' if slot==2 else '蓝箱')+str(slot)
            state=self.slot_state(slot)
            if state=='open' or before<threshold:
                self.evidence.append(dict(name=label,success=True,kind='weekly_chest',
                    slot=slot,threshold=threshold,weekly_correct=before,
                    status='already_open' if state=='open' else 'not_reached'))
                continue
            if recovering:
                pending=True
                self.evidence.append(dict(name=label,success=False,kind='weekly_chest',
                    slot=slot,threshold=threshold,weekly_correct=before,status='pending_after_recovery'))
                continue  # Recovery never dispatches a claim or invents a reward receipt.
            self.require('quiz_weekly_glow_'+str(slot))
            def claim_guard():
                self.safe()
                if self.count()!=before or self.slot_state(slot)!='closed' or slot in self.attempted:
                    raise FlowStopped('操作前累计次数或同槽闭箱证明改变，未再次领取。')
                if slot==2 and any(self.slot_state(blue)!='open' for blue in (0,1)):
                    raise FlowStopped('操作前未确认两个蓝箱均已打开，未领取红箱。')
                self.require('quiz_weekly_glow_'+str(slot))
                return 'safe'
            self.act('quiz_weekly_claim_'+str(slot),priority_guard=(claim_guard,'safe'),
                     reserve=lambda:self.attempted.add(slot))
            self.wait('quiz_weekly_reward',8,allowed=('quiz_weekly_completed',))
            receipt=self.save('quiz','quiz_weekly_reward','reward')
            amount=re.fullmatch(r'[xX×]?\s*([1-9]\d{0,5})',self.text('quiz_weekly_reward_amount'))
            if not amount:raise FlowStopped('问答累计奖励数量不完整，保留领奖页。')
            self.confirm_reward()
            if self.count()!=before or self.slot_state(slot)!='open':
                raise FlowStopped('领取后未确认同槽宝箱打开且累计次数不变，未再次点击。')
            self.evidence.append(dict(name=label,success=True,kind='weekly_chest',
                slot=slot,threshold=threshold,weekly_correct=before,status='claimed',
                currency='竞技币',amount=int(amount[1]),receipt=receipt))
        for source,destination,target in [('quiz_weekly_completed','arena','quiz_weekly_back'),
                                          ('arena','duel','back'),('duel','home','back')]:
            self.return_step(source,target)
            if destination=='home':self.wait_return_home()
            else:self.wait(destination,8,allowed=(source,))
        self.require('home')
        if pending:
            return self.result('checked_unverified','已确认遗留问答奖励弹窗并返回主页；仍有累计宝箱未领取，本轮未开箱。')
        if recovering:
            return self.result('completed','已确认遗留问答奖励弹窗，核对今天已答完及两个蓝箱和红箱，并返回主页；本轮未开箱或新增奖励回执。')
        return self.result('completed','今天问答已答完，已核对两个累计蓝箱和红箱并返回主页。')
