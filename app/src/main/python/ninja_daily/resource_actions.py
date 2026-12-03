"""Narrow resource flows: capture -> recognize -> ready -> reserve -> one gesture.

Maa only calls a closed custom action. No consuming native Click node is enabled;
uncertain dispatch or receipt irrevocably closes this session. Reservations are
not game deductions. Receipt candidates need post-spend device validation.
"""
import re
import time

MODES = {'house_start':'house_training', 'house_continue':'house_training',
         'village_sweep':'village', 'patrol_start':'patrol',
         'patrol_start_2h':'patrol','patrol_start_4h':'patrol','patrol_start_8h':'patrol'}
RECEIPTS = {'house_training':'house_active', 'patrol':'patrol_active', 'village':'village_receipt'}


class ResourceFlow:
    def __init__(self,session,ledger,recognize,pause=None,journal=None):
        self.session=session; self.ledger=ledger; self.recognize=recognize
        self.journal=journal; self.image=None
        self.pause=pause or (lambda:time.sleep(.4))
        self.pending=False; self.entered=False; self.evidence=[]
        self.house_start_opened=False; self.house_first_confirmed=False
        self.village_stage=None; self.last_village_reward=None

    def _capture(self):
        # Match the visual flow's bounded retry for wholly black bridge frames.
        # Every retry is a new capture, before recognition, reservation or action.
        for attempt in range(3):
            self.session.ready()
            image=self.session.capture()
            if image is None: raise RuntimeError('资源操作截图失败')
            self.image=image
            if getattr(image,'ndim',0)!=3 or image.any(): return image
            if attempt<2: self.pause()
        raise RuntimeError('连续获取到空白资源画面，未发出动作。')

    @staticmethod
    def _valid_box(detail):
        if not detail or not getattr(detail,'hit',False) or getattr(detail,'box',None) is None: return None
        box=list(detail.box)
        if len(box)!=4 or any(type(v) is not int for v in box): return None
        x,y,w,h=box
        if w<=0 or h<=0 or x<0 or y<0 or x+w>1280 or y+h>720: return None
        return box

    @staticmethod
    def _detail_text(detail):
        if not detail or getattr(detail,'hit',None) is not True: return None
        filtered=getattr(detail,'filtered_results',None)
        if isinstance(filtered,list):
            if len(filtered)!=1: return None
            text=getattr(filtered[0],'text',None)
            return re.sub(r'\s+','',text) if isinstance(text,str) and text.strip() else None
        best=getattr(detail,'best_result',None)
        text=getattr(best,'text',None)
        return re.sub(r'\s+','',text) if isinstance(text,str) and text.strip() else None

    def _read_village_stage(self,image):
        detail=self.recognize('预算_village_stage_any',image)
        text=self._detail_text(detail)
        if text and re.fullmatch(r'第[1-9]\d{0,2}关',text):
            return text
        return None

    def _match_village_receipt_any(self,image):
        frame_box=self._valid_box(self.recognize('预算_village_reward_generic_frame',image))
        if frame_box is None: return None
        stage=self._read_village_stage(image)
        if stage is None: return None
        # Stage 50 retains its stricter exact sum==4 predicate; never relax stage 50.
        if stage=='第50关': return None
        if self.village_stage is not None and stage!=self.village_stage:
            self._fail(f'忍村扫荡奖励关卡({stage})与扫荡前关卡({self.village_stage})不一致，已停止。')
        # Select exact layout strictly from outer-most slots inward checking BOTH name and count crops
        # (so visible exterior counts with unreadable names cannot silently degrade 4-item -> 2-item).
        def _hit(key):
            d=self.recognize('预算_'+key,image)
            return getattr(d,'hit',None) is True
        if any(_hit(k) for k in ('village_any_4_name_0','village_any_4_count_0',
                                  'village_any_4_name_3','village_any_4_count_3')):
            layout=4
        elif any(_hit(k) for k in ('village_any_3_name_0','village_any_3_count_0',
                                    'village_any_3_name_2','village_any_3_count_2')):
            layout=3
        elif any(_hit(k) for k in ('village_any_2_name_0','village_any_2_count_0',
                                    'village_any_2_name_1','village_any_2_count_1')):
            layout=2
        else:
            layout=1
        items=[]
        for slot in range(layout):
            stone=self._detail_text(self.recognize(f'预算_village_any_{layout}_name_{slot}',image))
            count_text=self._detail_text(self.recognize(f'预算_village_any_{layout}_count_{slot}',image))
            if not stone or not re.fullmatch(r'(?:风|火|水|雷)纹石',stone):
                return None
            m=re.fullmatch(r'[xX×]([1-9]\d?)',count_text or '')
            if not m:
                return None
            items.append({'name':stone,'count':int(m.group(1))})
        total=sum(item['count'] for item in items)
        if total<1: return None
        self.last_village_reward={'stage':stage,'items':items,'total_stones':total}
        if self.village_stage is None:
            self.village_stage=stage
        return frame_box

    def _match(self,name,image):
        if name=='village_receipt':
            self.last_village_reward=None
            # A positively observed outer item identifies the four-item layout.
            # Its middle two slots can resemble an old two-item reward, so never
            # fall back to that layout if any four-item field is missing.
            outer=self.recognize('预算_village_four_outer_present',image)
            if type(getattr(outer,'hit',None)) is not bool:
                self._fail('忍村奖励布局识别未能执行，未操作。')
            if outer.hit:
                detail=self.recognize('预算_village_receipt_four',image)
                box=self._valid_box(detail)
                if box is not None:
                    if self.village_stage is not None and self.village_stage!='第50关':
                        self._fail(f'忍村扫荡奖励关卡(第50关)与扫荡前关卡({self.village_stage})不一致，已停止。')
                    self.last_village_reward={'stage':'第50关','pinned':'four'}
                    return box
                if getattr(detail,'hit',None) is False:
                    return self._match_village_receipt_any(image)
                return None
            detail=self.recognize('预算_village_receipt',image)
            box=self._valid_box(detail)
            if box is not None:
                if self.village_stage is not None and self.village_stage!='第50关':
                    self._fail(f'忍村扫荡奖励关卡(第50关)与扫荡前关卡({self.village_stage})不一致，已停止。')
                self.last_village_reward={'stage':'第50关','pinned':'stage50'}
                return box
            if getattr(detail,'hit',None) is False:
                return self._match_village_receipt_any(image)
            return None
        return self._valid_box(self.recognize('预算_'+name,image))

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
        spec=self.ledger.task_plan(task); expected=spec[3]
        allowed=mode in expected if isinstance(expected,tuple) else mode==expected
        if task=='patrol' and expected=='patrol_start_2h' and mode=='patrol_start': allowed=True
        if MODES.get(mode)!=task or not allowed: self._fail('资源动作与任务计划不匹配')
        self.ledger.available(task)
        image=self._capture()
        target=self._house_first_box(image) if mode=='house_start' else self._match(mode,image)
        if target is None: self._fail('当前画面、精确费用/币种或目标识别不完整，未发出消费手势。')
        if task=='village' and (self.village_stage is not None or getattr(image,'ndim',None)==3):
            observed_stage=self._read_village_stage(image)
            if observed_stage is None:
                self._fail('忍村扫荡动作帧未能确认当前关卡，已停止以避免误扣饭团。')
            if self.village_stage is not None and observed_stage!=self.village_stage:
                self._fail(f'忍村扫荡关卡发生变化({self.village_stage}->{observed_stage})，已停止以避免误扣饭团。')
            self.village_stage=observed_stage
        # Gesture freshness is checked BEFORE reservation and again by click().
        self.session.ready(True)
        self.ledger.reserve(task,*spec[:2])
        self.pending=True
        reservation=dict(name='预算_'+mode,success=True,kind='authorization_reservation',
                         task=task,resource=spec[0],amount=spec[1],dispatch_acknowledged=False)
        if task=='village' and self.village_stage is not None:
            reservation['stage']=self.village_stage
        self.evidence.append(reservation)
        self._click(target)
        reservation['dispatch_acknowledged']=True
        if mode=='house_start': self.house_first_confirmed=True

    def _house_first_safe(self,image,known_confirmation=False):
        # The full first-confirmation predicate proves its own "提示" dialog.
        # Only that known state can omit the generic unknown-dialog leaf.
        names=('pve_navigation_friend_overlay','pve_navigation_pause_dialog',
               'pve_navigation_pve_revive','relay_selector') if known_confirmation else ('pve_navigation_guard',)
        for name in names:
            detail=self.recognize('玩法_'+name,image)
            if type(getattr(detail,'hit',None)) is not bool:
                self._fail('首次修炼安全识别未能执行，未操作。')
            if detail.hit: self._fail('首次修炼出现邀请、暂停或未知弹窗，未操作。')

    def _house_first_box(self,image):
        target=self._match('house_start',image)
        if target is not None: self._house_first_safe(image,known_confirmation=True)
        return target

    def _open_house_first(self):
        if self.house_start_opened: self._fail('首次修炼确认已打开过，禁止重复导航。')
        self.house_start_opened=True
        image=self._capture()
        if self._house_first_box(image) is not None: return
        self._house_first_safe(image)
        target=self._match('house_start_open',image)
        if target is None: self._fail('首次修炼预览已变化，未打开确认。')
        self._click(target)
        end=time.monotonic()+6
        for _ in range(12):
            self.session.ready()
            if time.monotonic()>=end: break
            self.pause(); image=self._capture()
            if time.monotonic()>=end: break
            target=self._house_first_box(image)
            self.session.ready()
            if time.monotonic()>=end: break
            if target is not None: return
            self._house_first_safe(image)
            if self._match('house_start_open',image) is None:
                self._fail('首次修炼等待确认时出现未知页面，未消费。')
        self._fail('未等到精确首次修炼确认，未消费。')

    def _village_reward_safe(self,image):
        guard=self.recognize('玩法_pve_navigation_guard',image)
        if type(getattr(guard,'hit',None)) is not bool:
            self._fail('忍村奖励安全识别未能执行，未操作。')
        if guard.hit: self._fail('忍村奖励出现邀请、暂停或未知弹窗，未操作。')

    def _village_reward_box(self,image):
        self._village_reward_safe(image)
        return self._match('village_receipt',image)

    def _village_reward_cleared(self,image):
        self._village_reward_safe(image)
        # Every receipt variant requires this title on the same frame. Once
        # absent, running all item/source OCR again cannot find a receipt and
        # needlessly ages the capture before the separately proven back tap.
        detail=self.recognize('预算_village_reward_title',image)
        if type(getattr(detail,'hit',None)) is not bool:
            self._fail('忍村奖励消失状态未能安全识别，未操作。')
        return not detail.hit

    def _stable(self,name):
        if name=='village_receipt' and self.pending:
            # The sweep acknowledgement can precede its reward animation.
            # Wait read-only for two full consecutive agreeing receipts; never dispatch
            # another sweep while this reservation is awaiting its receipt.
            end=time.monotonic()+6; stable=0; prev_reward=None
            for _ in range(12):
                self.session.ready()
                if time.monotonic()>=end: break
                self.pause(); image=self._capture()
                target=self._village_reward_box(image)
                cur_reward=self.last_village_reward
                self.session.ready()
                if time.monotonic()>=end: break
                if target is not None:
                    if stable>0 and cur_reward==prev_reward:
                        stable+=1
                    else:
                        stable=1; prev_reward=cur_reward
                else:
                    stable=0; prev_reward=None
                if stable==2: return target
            return None
        if name=='house_active' and self.house_first_confirmed:
            end=time.monotonic()+6; stable=0
            for _ in range(12):
                self.session.ready()
                if time.monotonic()>=end: break
                self.pause(); image=self._capture()
                if time.monotonic()>=end: break
                if self._house_first_box(image) is not None:
                    stable=0; continue  # An acknowledged dialog is never clicked again.
                self._house_first_safe(image)
                target=self._match(name,image)
                self.session.ready()
                if time.monotonic()>=end: break
                stable=stable+1 if target is not None else 0
                if stable==2: return target
            return None
        if name=='patrol_active':
            # Dispatch can leave one departing route frame. Wait read-only for
            # two consecutive complete states; never resend or release pending.
            end=time.monotonic()+6; stable=0
            for _ in range(12):
                self.session.ready()
                if time.monotonic()>=end: break
                self.pause()
                self.session.ready()
                if time.monotonic()>=end: break
                image=self._capture()
                guard=self.recognize('玩法_pve_navigation_guard',image)
                if type(getattr(guard,'hit',None)) is not bool:
                    self._fail('巡逻等待安全识别未能执行，未操作。')
                if guard.hit: self._fail('巡逻等待出现邀请、暂停或未知弹窗，未操作。')
                target=self._match(name,image)
                self.session.ready()
                if time.monotonic()>=end: break
                stable=stable+1 if target is not None else 0
                if stable==2: return target
            return None
        match=self._village_reward_box if name=='village_receipt' else lambda image:self._match(name,image)
        self.pause()
        first=match(self._capture())
        first_reward=self.last_village_reward if name=='village_receipt' else None
        self.pause()
        second=match(self._capture())
        second_reward=self.last_village_reward if name=='village_receipt' else None
        if first is None or second is None: return None
        if name=='village_receipt' and first_reward!=second_reward: return None
        return second

    def _record_check(self,task,name,kind):
        check=dict(name='预算_'+name,success=True,kind=kind)
        self.evidence.append(check)
        if task=='village' and name=='village_receipt':
            if self.last_village_reward is not None:
                check['reward_detail']=dict(self.last_village_reward)
            save=getattr(self.journal,'record_receipt',None)
            if callable(save): check['receipt']=save(task,self.image,'reward')
        else:
            # A running timer is a state check, never a claimed reward.
            save=getattr(self.journal,'record_diagnostic',None)
            if callable(save): check.update(save(self.image))

    def receipt(self,task):
        if not self.pending: self._fail('没有消费尝试，不能记录完成回执')
        if self._stable(RECEIPTS[task]) is None:
            self._fail('未识别稳定消费回执，已停止；预算预留保留，不能确认实际完成。')
        self._record_check(task,RECEIPTS[task],'candidate_receipt')
        self.pending=False

    def _navigate(self,name,village_recovery=False):
        image=self._capture()
        if self.house_first_confirmed: self._house_first_safe(image)
        if village_recovery and not self._village_reward_cleared(image):
            self._fail('忍村收尾返回前仍有奖励弹窗，未操作。')
        expected_reward=self.last_village_reward if name=='village_receipt' else None
        target=self._village_reward_box(image) if name=='village_receipt' else self._match(name,image)
        if (name=='village_receipt' and target is not None and expected_reward is not None
                and self.last_village_reward!=expected_reward):
            self._fail('忍村奖励内容在确认前发生变化，未确认。')
        # A successful entrance tap can leave one departing hall frame behind.
        # Arrival only returns to the outer scan; spending keeps its own proof.
        if target is None and name=='enter_village' and self._match('village_page',image): return
        if target is None and name=='enter_house' and self._match('house_page',image): return
        # The previous back gesture may finish between the scan and this
        # fresh capture. An observed home needs no second back gesture.
        if (target is None and name in ('house_back','village_back','hall_back','spirit_back')
                and self._match('home',image)): return
        if target is None: self._fail('资源入口画面已变化，停止导航：'+name)
        self._click(target); self.pause()

    def _return_home(self,village_recovery=False):
        # Three guarded navigation attempts still need a final arrival read.
        for attempt in range(4):
            image=self._capture()
            if self.house_first_confirmed: self._house_first_safe(image)
            if village_recovery and not self._village_reward_cleared(image):
                self._fail('忍村收尾返回前仍有奖励弹窗，未操作。')
            if self._match('home',image): return
            if attempt==3: break
            for name in ('house_back','village_back','hall_back','spirit_back'):
                if self._match(name,image):
                    self._navigate(name,village_recovery=village_recovery); break
            else:
                # A departing page may retain its identity while its back
                # button is animating. Spend one bounded read, never guess a
                # coordinate or repeat the last gesture without new proof.
                self.pause()
        self._fail('未能确认返回主页，已停止。')

    def _recover_village_reward(self):
        if self.pending: self._fail('本次消费仍待回执，不能改为先前奖励收尾。')
        save=getattr(self.journal,'record_diagnostic',None)
        if not callable(save): self._fail('忍村奖励收尾需要可用的诊断日志。')
        if self._stable('village_receipt') is None:
            self._fail('已有忍村奖励画面不稳定，未确认。')
        self.session.ready()
        evidence=dict(name='预算_village_receipt',success=False,kind='reward_recovery',
                      diagnostic=save(self.image),new_reservations=0,new_receipts=0)
        self.evidence.append(evidence)
        # This target includes every source, item and amount proof. It captures
        # again and can only acknowledge the already displayed reward once.
        self._navigate('village_receipt')
        end=time.monotonic()+6; stable=0
        for _ in range(12):
            image=self._capture()
            if time.monotonic()>=end: break
            after_ok=self._match('village_after_reward',image)
            if after_ok and self.village_stage is not None and self.village_stage!='第50关':
                after_ok=None
            if not after_ok and self._match('village_after_reward_any',image):
                post_stage=self._read_village_stage(image)
                after_ok=post_stage is not None and (self.village_stage is None or post_stage==self.village_stage)
            arrived=self._village_reward_cleared(image) and bool(after_ok)
            stable=stable+1 if arrived else 0
            if stable==2:
                self._return_home(village_recovery=True); evidence['success']=True
                return dict(state='checked_unverified',reason='已收尾先前显示的忍村奖励并返回主页；未新扫荡、未预留预算、未新增奖励回执。',evidence=self.evidence)
            self.pause()
        self._fail('忍村奖励收尾后未确认第50关剩余次数或今日次数用完，已停止。')

    def _wait_village_card(self):
        # A single acknowledged hall swipe can keep moving after the first
        # frame. Wait read-only for the complete existing title template;
        # navigation recaptures independently, and spending is unchanged.
        end=time.monotonic()+6
        for _ in range(12):
            self.session.ready()
            if time.monotonic()>=end:break
            image=self._capture();self._village_reward_safe(image)
            if self._match('enter_village',image):return image
            if not self._match('hall_page',image):
                self._fail('集会所滑动后出现未知页面，未继续。')
            self.pause()
        self._fail('集会所滑动后未等到完整忍村入口，未重复滑动。')

    def run(self,task,claim=None,recovery_only=False):
        self.session.ready()
        if self.entered: self._fail('本项流程已尝试，禁止原生自动重入。')
        self.entered=True
        if type(recovery_only) is not bool or (recovery_only and task!='village'):
            self._fail('无效的忍村奖励收尾模式。')
        initial=None
        if task=='village':
            initial=self._capture()
            if self._match('village_receipt',initial): return self._recover_village_reward()
            if recovery_only:
                return dict(state='skipped',reason='预算不足；未识别到可安全收尾的忍村扫荡奖励，未操作。',evidence=self.evidence)
        self.ledger.available(task)  # Before ANY navigation/claim gesture.
        consumed=0; claimed=False; scrolled=False; selected=False
        for _ in range(12):
            image=initial if initial is not None else self._capture(); initial=None
            if task=='village' and self._match('village_exhausted',image):
                if self._stable('village_exhausted') is None:
                    self._fail('剩余挑战次数耗尽状态不稳定，已停止。')
                self.evidence.append(dict(name='预算_village_exhausted',success=True,kind='exhaustion_check'))
                self._return_home()
                if consumed:
                    return dict(state='completed',reason='已确认扫荡回执，剩余挑战次数耗尽，已返回主页。',evidence=self.evidence)
                return dict(state='checked_unverified',reason='剩余挑战次数已为0，本次未扫荡、未预留消费预算。',evidence=self.evidence)
            active=RECEIPTS[task] if task!='village' else None
            if active and self._match(active,image):
                if self._stable(active) is None: self._fail('已运行状态不稳定，已停止。')
                self._record_check(task,active,'active_check')
                self._return_home()
                return dict(state='checked_unverified',reason='已在修炼/巡逻，未重新开始，未预留新预算。',evidence=self.evidence)
            action=self.ledger.task_plan(task)[3]
            modes=action if isinstance(action,tuple) else (action,)
            if task=='patrol' and action=='patrol_start_2h': modes+=("patrol_start",)
            for mode in modes:
                if self._match(mode,image):
                    if task=='village':
                        observed_stage=self._read_village_stage(image)
                        if observed_stage is None and getattr(image,'ndim',None)==3:
                            self._fail('忍村扫荡前未能读取当前关卡号，已停止以避免误扣饭团。')
                        if observed_stage is not None:
                            if self.village_stage is not None and observed_stage!=self.village_stage:
                                self._fail(f'忍村扫荡关卡发生变化({self.village_stage}->{observed_stage})，已停止以避免误扣饭团。')
                            self.village_stage=observed_stage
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
                navigation={'house_training':('house_start_open','training_idle','enter_house'),
                            'village':('enter_village','enter_hall'),
                            'patrol':('enter_patrol','enter_spirit')}[task]
                for name in navigation:
                    if self._match(name,image):
                        if name=='house_start_open': self._open_house_first()
                        else: self._navigate(name)
                        break
                else:
                    if task=='village' and not scrolled and self._match('hall_page',image):
                        self.session.ready(True)
                        if not self.session.swipe(1100,360,425,360,600): self._fail('集会所导航滑动失败')
                        scrolled=True; self.pause(); initial=self._wait_village_card(); continue
                    select=self.ledger.task_plan(task)[4] if task=='patrol' else None
                    if select and not selected and self._match(select,image):
                        self._navigate(select); selected=True; continue
                    self._fail('资源流程画面、费用或入口未知，已停止。')
                continue
            # A sweep may continue only after confirmed/dismissed receipt, with a
            # new frame and another independent reservation on the next iteration.
            if task=='village':
                try: self.ledger.available(task)
                except ValueError: pass
                else: continue
            self._return_home()
            return dict(state='completed',reason='消费后连续两帧确认运行或奖励状态，已返回主页。',evidence=self.evidence)
        self._fail('资源流程步骤超限，已停止。')
