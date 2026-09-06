"""Narrow resource flows: capture -> recognize -> ready -> reserve -> one gesture.

Maa only calls a closed custom action. No consuming native Click node is enabled;
uncertain dispatch or receipt irrevocably closes this session. Reservations are
not game deductions. Receipt candidates need post-spend device validation.
"""
import time
from .budget import TASK_COSTS

MODES = {'house_start':'house_training', 'house_continue':'house_training',
         'village_sweep':'village', 'patrol_start':'patrol'}
RECEIPTS = {'house_training':'house_active', 'patrol':'patrol_active', 'village':'village_receipt'}


class ResourceFlow:
    def __init__(self,session,ledger,recognize,pause=None):
        self.session=session; self.ledger=ledger; self.recognize=recognize
        self.pause=pause or (lambda:time.sleep(.4))
        self.pending=False; self.entered=False; self.evidence=[]

    def _capture(self):
        self.session.ready()
        image=self.session.capture()
        if image is None: raise RuntimeError('资源操作截图失败')
        return image

    def _match(self,name,image):
        detail=self.recognize('预算_'+name,image)
        if not detail or not detail.hit or detail.box is None: return None
        box=list(detail.box)
        if len(box)!=4 or any(type(v) is not int for v in box): return None
        x,y,w,h=box
        if w<=0 or h<=0 or x<0 or y<0 or x+w>1280 or y+h>720: return None
        return box

    def _fail(self,reason):
        self.session.block_gestures(reason)
        raise RuntimeError(reason)

    def _click(self,box):
        x,y,w,h=box
        self.session.ready(True)
        if not self.session.click(x+w//2,y+h//2): self._fail('动作结果不确定，已停止；预留预算不退回。')

    def attempt(self,task,mode):
        self.session.ready()
        if self.pending: self._fail('前次消费缺少稳定回执，禁止再次消费。')
        if MODES.get(mode)!=task: self._fail('资源动作与任务不匹配')
        self.ledger.available(task)
        image=self._capture()
        target=self._match(mode,image)
        if target is None: self._fail('当前画面、精确费用/币种或目标识别不完整，未发出消费手势。')
        # Gesture freshness is checked BEFORE reservation and again by click().
        self.session.ready(True)
        self.ledger.reserve(task,*TASK_COSTS[task][:2])
        self.pending=True
        self._click(target)
        self.evidence.append(dict(name='预算_'+mode,success=True,kind='authorization_reservation'))

    def _stable(self,name):
        self.pause()
        first=self._match(name,self._capture())
        self.pause()
        second=self._match(name,self._capture())
        return second if first is not None and second is not None else None

    def receipt(self,task):
        if not self.pending: self._fail('没有消费尝试，不能记录完成回执')
        if self._stable(RECEIPTS[task]) is None:
            self._fail('未识别稳定消费回执，已停止；预算预留保留，不能确认实际完成。')
        self.pending=False
        self.evidence.append(dict(name='预算_'+RECEIPTS[task],success=True,kind='candidate_receipt'))

    def _navigate(self,name):
        target=self._match(name,self._capture())
        if target is None: self._fail('资源入口画面已变化，停止导航：'+name)
        self._click(target); self.pause()

    def _return_home(self):
        for _ in range(3):
            image=self._capture()
            if self._match('home',image): return
            for name in ('house_back','village_back','hall_back','spirit_back'):
                if self._match(name,image):
                    self._navigate(name); break
            else: self._fail('无法识别安全返回路径，已停止。')
        self._fail('未能确认返回主页，已停止。')

    def run(self,task,claim=None):
        self.session.ready()
        if self.entered: self._fail('本项流程已尝试，禁止原生自动重入。')
        self.entered=True
        self.ledger.available(task)  # Before ANY navigation/claim gesture.
        consumed=0; claimed=False; scrolled=False; selected=False
        for _ in range(12):
            image=self._capture()
            if task=='village' and self._match('village_exhausted',image):
                if self._stable('village_exhausted') is None:
                    self._fail('剩余挑战次数耗尽状态不稳定，已停止。')
                self.evidence.append(dict(name='预算_village_exhausted',success=True,kind='exhaustion_check'))
                self._return_home()
                if consumed:
                    return dict(state='completed',reason='已确认扫荡回执，剩余挑战次数耗尽，已返回主页；实际消费尚未设备验证。',evidence=self.evidence)
                return dict(state='checked_unverified',reason='剩余挑战次数已为0，本次未扫荡、未预留消费预算。',evidence=self.evidence)
            active=RECEIPTS[task] if task!='village' else None
            if active and self._match(active,image):
                if self._stable(active) is None: self._fail('已运行状态不稳定，已停止。')
                self._return_home()
                return dict(state='checked_unverified',reason='已在修炼/巡逻，未重新开始，未预留新预算。',evidence=self.evidence)
            modes={'house_training':('house_continue','house_start'), 'village':('village_sweep',), 'patrol':('patrol_start',)}[task]
            for mode in modes:
                if self._match(mode,image):
                    self.attempt(task,mode); self.receipt(task); consumed+=1
                    if task=='village':
                        # Only the specific sweep reward predicate may dismiss a
                        # receipt. Unknown purchase/ordinary confirm is not clicked.
                        self._navigate('village_receipt')
                    break
            else:
                finished='training_finished' if task=='house_training' else 'patrol_finished'
                if task!='village' and self._match(finished,image):
                    if claimed or claim is None: self._fail('已完成奖励需要先运行免费领取项目。')
                    # Only fixed, policy-guarded existing claim-only flows are supplied
                    # here by our own callback. Never expose the context to upstream.
                    self.session.ready(); claim(task); self.session.ready(); claimed=True; continue
                navigation={'house_training':('training_idle','enter_house'),
                            'village':('enter_village','enter_hall'),
                            'patrol':('enter_patrol','enter_spirit')}[task]
                for name in navigation:
                    if self._match(name,image): self._navigate(name); break
                else:
                    if task=='village' and not scrolled and self._match('hall_page',image):
                        self.session.ready(True)
                        if not self.session.swipe(1100,360,425,360,600): self._fail('集会所导航滑动失败')
                        scrolled=True; self.pause(); continue
                    if task=='patrol' and not selected and self._match('select_patrol',image):
                        self._navigate('select_patrol'); selected=True; continue
                    self._fail('资源流程画面、费用或入口未知，已停止。')
                continue
            # A sweep may continue only after confirmed/dismissed receipt, with a
            # new frame and another independent reservation on the next iteration.
            if task=='village' and consumed < 2:
                try: self.ledger.available(task)
                except ValueError: pass
                else: continue
            self._return_home()
            return dict(state='completed',reason='消费后连续两帧命中限定回执；该消费流程尚无设备消费实测。',evidence=self.evidence)
        self._fail('资源流程步骤超限，已停止。')
