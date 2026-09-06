"""Evidence-gated daily battle trials with finite, fresh-frame actions."""
import re
import time


class DailyTrialFlow:
    def __init__(self,session,recognize,journal=None,pause=None,now=None):
        self.session=session; self.recognize=recognize; self.journal=journal
        self.pause=pause or (lambda:time.sleep(.5)); self.now=now or time.monotonic
        self.evidence=[]

    def _capture(self):
        self.session.ready()
        image=self.session.capture()
        if image is None: self._fail('日常试炼截图失败')
        return image

    def _hit(self,name,image):
        value=self.recognize('日常试炼_'+name,image)
        return bool(value and value.hit)

    def _fail(self,reason):
        self.session.block_gestures(reason)
        raise RuntimeError(reason)

    def _click(self,x,y):
        self.session.ready(True)
        if not self.session.click(x,y): self._fail('日常试炼动作结果不确定，已停止。')
        self.pause()

    def _remaining(self,image):
        for value in range(5):
            if self._hit('remaining_%d'%value,image): return value
        return None

    def _return_from_lobby(self):
        image=self._capture()
        if self._hit('home',image): return
        if not self._hit('bounty_lobby',image): self._fail('悬赏返回路径未知，已停止。')
        self._click(68,44)
        if not self._hit('home',self._capture()): self._fail('悬赏只读检查后未确认返回主页。')

    def run_treasure(self):
        image=self._capture()
        if not self._hit('gathering',image): self._fail('藏宝图入口检查不在已知集会所页面。')
        present=self._hit('treasure_entry',image)
        return dict(state='checked_unverified',reason=('检测到藏宝图入口，请人工继续；试运行不使用自有地图。' if present else
            '已有限检查集会所入口，当前未识别藏宝图；请人工确认。'),evidence=[],available=present)

    def run_bounty(self,trial):
        if set(trial)!={'mode','max_runs','room_wait_seconds'} or trial['mode'] not in ('readonly','public'):
            self._fail('悬赏试运行参数无效。')
        image=self._capture(); initial=self._remaining(image)
        if not self._hit('bounty_lobby',image) or initial is None: self._fail('悬赏页面或剩余次数未知，已停止。')
        self.evidence.append(dict(name='日常试炼_remaining_%d'%initial,success=True,kind='readonly_count'))
        if trial['mode']=='readonly' or initial==0:
            self._return_from_lobby()
            return dict(state='checked_unverified',reason=('悬赏奖励次数为0，本次未加入队伍。' if initial==0 else
                '只读检查悬赏奖励剩余次数，未加入或创建队伍。'),evidence=self.evidence,remaining=initial)

        # The caller's closed entry graph reaches the current roster page before
        # this callback is resumed. The scoped predicate accepts only 卫鲤 plus
        # 剑心, including the documented OCR-only 创心 substitution.
        self._click(640,360)
        actor=self._capture()
        if not self._hit('actor_weili_jianxin',actor): self._fail('当前忍者不是已验证的剑心·卫鲤，未准备。')
        self._click(68,44)
        completed=0; remaining=initial
        while completed < trial['max_runs'] and remaining>0:
            room=self._capture()
            if not self._hit('room',room): self._fail('公开悬赏房间页面未知，已停止。')
            if not self._hit('boss_A_80',room): self._fail('公开房间BOSS不是已验证的A刀疤蝠Lv80，未准备。')
            self._click(1120,665)  # 准备; only after actor and room gates.
            started=self.now(); hud_seen=False
            while self.now()-started <= trial['room_wait_seconds']:
                frame=self._capture()
                if self._hit('reward_receipt',frame):
                    if not hud_seen: self._fail('奖励回执前未识别已验证战斗HUD。')
                    if self.journal is None: self._fail('奖励回执无法持久化，禁止关闭。')
                    receipt=self.journal.record_receipt('bounty',frame,'reward')
                    self.evidence.append(dict(name='日常试炼_reward_receipt',success=True,kind='reward_receipt',receipt=receipt))
                    self._click(640,650)
                    ranking=self._capture()
                    if not self._hit('ranking_A',ranking): self._fail('奖励后未识别A级每日悬赏排行，不能确认完成。')
                    self._click(650,670)
                    lobby=self._capture(); after=self._remaining(lobby)
                    if not self._hit('bounty_lobby',lobby) or after != remaining-1:
                        self._fail('奖励次数未确认恰好减少1，不能确认完成。')
                    remaining=after; completed+=1; break
                if self._hit('ranking_A',frame):
                    self._fail('未保存并识别奖励回执，不能从排行页确认完成。')
                if self._hit('boss_hud_A_80',frame):
                    hud_seen=True
                    # Each bounded skill action is authorized by this fresh HUD frame.
                    self._click(90,360)
                    continue
                if not ((self._hit('prepared',frame) or self._hit('room',frame)) and self._hit('boss_A_80',frame)):
                    self._fail('等待队伍时页面、房间或BOSS发生变化，已停止。')
                self.pause()
            else:
                frame=self._capture()
                if not (self._hit('room',frame) or self._hit('prepared',frame)):
                    self._fail('等待超时且当前不在已知房间，需人工处理。')
                self._click(68,44)
                if not self._hit('bounty_parent',self._capture()): self._fail('退出房间后的页面未知，需人工处理。')
                return dict(state='checked_unverified',reason='公开队伍等待超时，已从已知房间返回；没有奖励回执。',
                            evidence=self.evidence,remaining=remaining,completed_runs=completed)
        self._return_from_lobby()
        return dict(state='completed',reason='已保存精确奖励帧，并确认A级排行及奖励次数逐局减少。',
                    evidence=self.evidence,remaining=remaining,completed_runs=completed)
