"""Read daily objectives; handle the separately proved free season offer."""
import re
from .visual_flow import FlowStopped, MissingPreActionProof, StalePreAction, clamp_local_deadline, local_deadline

OBJECTIVES = {
    'participate': ('参加3场3V3比赛', 3),
    'win': ('获得1场3V3胜利', 1),
    'goldfish': ('收集2000个金鱼币', 2000),
    'boss': ('累计击杀1个BOSS', 1),
}
PAGE_OBJECTIVES = {'top': ('participate', 'win', 'goldfish'),
                   'bottom': ('win', 'goldfish', 'boss')}
S29_OBJECTIVES = {
    'participate': OBJECTIVES['participate'],
    'boss': ('3V3中累计击杀2个BOSS', 2),
    'goldfish': OBJECTIVES['goldfish'],
    'damage': ('累计对BOSS造成10万伤害', 100000),
}
S29_PAGE_OBJECTIVES = {'top': ('participate', 'boss', 'goldfish'),
                       'bottom': ('boss', 'goldfish', 'damage')}
S29_CLAIMED_PAGE_OBJECTIVES = {'top': ('boss','goldfish','damage'),
                              'bottom': ('goldfish','damage','participate')}


def _season_reward_blocks_lobby(flow):
    return any(flow.hit('3v3_daily_season_reward_'+part) for part in ('surface','received'))


def claim_3v3_season_reward(flow):
    """One current S28 beginner offer; no retry after an attempted claim."""
    def safe():
        detail=flow.recognize('玩法_pve_navigation_guard',flow.image)
        if type(getattr(detail,'hit',None)) is not bool or detail.hit:
            raise FlowStopped('3v3赛季奖励出现其它弹窗或识别失败，未继续。')
        return 'safe'
    flow.capture();safe()
    reward_node=None
    season='S28'; tier='初心'; offered_jade=50
    if flow.hit('3v3_daily_season_reward'):
        reward_node='3v3_daily_season_reward'
    elif flow.hit('3v3_daily_season_reward_any'):
        title_txt=re.sub(r'\s+','',flow.text('3v3_daily_season_reward_title_any'))
        rank_txt=re.sub(r'\s+','',flow.text('3v3_daily_season_reward_rank_any'))
        qty_txt=re.sub(r'\s+','',flow.text('3v3_daily_season_reward_quantity_any'))
        tm=re.fullmatch(r'(S(?:29|[3-9]\d|[1-9]\d{2}))赛季奖励',title_txt)
        rm=re.fullmatch(r'(.+?)奖励',rank_txt)
        qm=re.fullmatch(r'([1-9]\d{1,3})',qty_txt)
        if tm and int(tm.group(1)[1:])>=29 and rm and qm:
            season=tm.group(1); tier=rm.group(1); offered_jade=int(qm.group(1))
            reward_node='3v3_daily_season_reward_any'
    if reward_node is None:
        if _season_reward_blocks_lobby(flow):
            raise FlowStopped('3v3奖励遮罩仍在但完整奖励未知，未点击背后大厅。')
        return
    if getattr(flow,'_three_v_three_season_reward_attempted',False):
        raise FlowStopped('3v3赛季奖励已尝试领取，未重复点击。')
    end=clamp_local_deadline(flow,flow.now()+8)
    evidence=dict(name='玩法_'+reward_node,kind='season_reward',
                  season=season,tier=tier,offered_jade=offered_jade,acknowledged=False,
                  lobby_confirmed=False)
    def ready():
        flow.session.ready()
        if flow.now()>=end:raise FlowStopped('3v3赛季奖励领取后等待超时。')
    with local_deadline(flow,end,'3v3赛季奖励领取后等待超时。'):
        flow._three_v_three_season_reward_attempted=True
        flow.evidence.append(evidence)
        ready()
        if not flow.act(reward_node,priority_guard=(safe,'safe')):
            raise FlowStopped('3v3赛季奖励领取未确认，未重试。')
        evidence['acknowledged']=True
        stable=0
        for _ in range(24):
            ready();flow.capture();safe()
            if flow.hit('3v3_daily_season_reward_received'):
                raise FlowStopped('3v3赛季奖励出现领取结果页，已保留供核验。')
            notice=flow.hit(reward_node)
            lobby=(not notice and not _season_reward_blocks_lobby(flow)
                   and flow.hit('3v3_lobby') and flow.hit('3v3_daily_lobby'))
            ready();stable=stable+1 if lobby else 0
            if stable>=2:
                evidence['lobby_confirmed']=True;return
            flow.pause()
        raise FlowStopped('3v3赛季奖励领取后达到等待上限。')


def dismiss_3v3_season_notice(flow):
    """One proved informational notice, before opening the daily panel."""
    def safe():
        if _season_reward_blocks_lobby(flow):
            raise FlowStopped('3v3赛季公告被奖励页遮挡，未继续。')
        detail=flow.recognize('玩法_pve_navigation_guard',flow.image)
        if type(getattr(detail,'hit',None)) is not bool or detail.hit:
            raise FlowStopped('3v3赛季公告出现其它弹窗或识别失败，未继续。')
        return 'safe'
    flow.capture();safe()
    if not flow.hit('3v3_daily_season_notice'):return
    if getattr(flow,'_three_v_three_season_notice_attempted',False):
        raise FlowStopped('3v3赛季公告已尝试关闭，未重复点击。')
    end=clamp_local_deadline(flow,flow.now()+8)
    def ready():
        flow.session.ready()
        if flow.now()>=end:raise FlowStopped('3v3赛季公告关闭等待超时。')
    with local_deadline(flow,end,'3v3赛季公告关闭等待超时。'):
        flow._three_v_three_season_notice_attempted=True
        flow.act('3v3_daily_season_notice',priority_guard=(safe,'safe'))
        for _ in range(24):
            ready();flow.capture();safe()
            notice=flow.hit('3v3_daily_season_notice');ready()
            if not notice and flow.hit('3v3_lobby') and flow.hit('3v3_daily_lobby'):
                ready();return
            flow.pause()
        raise FlowStopped('3v3赛季公告关闭达到等待上限。')


def read_3v3_daily(flow, phase='before'):
    if phase not in ('before', 'after'):
        raise ValueError('未知3v3每日任务检查阶段')

    def safe():
        # Reuse the existing independent navigation stop crops. Every action
        # calls this on act()'s fresh frame, including panel close and scroll.
        if _season_reward_blocks_lobby(flow):
            raise FlowStopped('3v3每日任务被奖励页遮挡，未点击背后入口。')
        detail = flow.recognize('玩法_pve_navigation_guard', flow.image)
        if type(getattr(detail, 'hit', None)) is not bool:
            raise FlowStopped('3v3每日任务安全弹窗识别结果缺失，未操作。')
        if detail.hit:
            raise FlowStopped('3v3每日任务检查出现邀请、暂停或未知弹窗，已停止。')
        return 'safe'

    def act(target, swipe=False):
        end=flow.now()+8
        for attempt in range(3):
            try:return flow.act('3v3_daily_'+target, priority_guard=(safe, 'safe'), swipe=swipe)
            except StalePreAction:
                # No gesture has been reserved or sent. Every retry captures
                # a new frame and repeats the full panel and dialog checks.
                flow.session.ready()
                if attempt==2 or flow.now()>=end:raise

    def go_to(page):
        opposite = 'bottom' if page == 'top' else 'top'
        for attempt in range(3):
            safe()
            if flow.hit('3v3_daily_'+page):
                return
            if attempt == 2:
                raise FlowStopped('3v3每日任务列表达到两次滚动上限，未确认完整布局。')
            flow.require('3v3_daily_panel', '3v3_daily_'+opposite)
            upward = page == 'bottom'
            act('scroll_down' if upward else 'scroll_up', (0, -200 if upward else 200, 400))
            flow.wait(('3v3_daily_top', '3v3_daily_bottom'), 6, allowed=('3v3_daily_panel',))

    def read_page(page):
        flow.observe('3v3_daily_panel', '3v3_daily_'+page)
        safe()
        rows = {}
        for ident in pages[page]:
            label, target = objectives[ident]
            prefix = '3v3_daily_'+profile+page+'_'+ident
            observed_label = re.sub(r'\s+', '', flow.text(prefix+'_label'))
            if observed_label.upper() != label.upper():
                raise FlowStopped('3v3每日任务同行标题未知，未按位置推断目标。')
            if profile=='s29_claimed_' and ident=='participate':
                flow.require(prefix+'_claimed')
                rows[ident]=dict(id=ident,label=label,current=target,target=target,reached=True,claimed=True)
                continue
            if profile=='s29_' and page=='top' and ident=='participate' and flow.hit(prefix+'_claimable'):
                if flow.hit(prefix+'_value'):
                    raise FlowStopped('3v3每日任务领取与进度状态冲突，未领取。')
                rows[ident]=dict(id=ident,label=label,current=target,target=target,reached=True,claimed=False)
                continue
            fraction = flow.text(prefix+'_value')
            match = re.fullmatch(r'\s*(\d{1,6})\s*/\s*(\d{1,6})\s*', fraction)
            if not match or int(match[2]) != target or int(match[1]) > target:
                raise FlowStopped('3v3每日任务进度或分母未知：'+label)
            current = int(match[1])
            rows[ident] = dict(id=ident, label=label, current=current, target=target,
                               reached=current == target, claimed='unknown')
        return rows

    claim_3v3_season_reward(flow)
    dismiss_3v3_season_notice(flow)
    flow.observe('3v3_lobby', '3v3_daily_lobby')
    safe()
    act('open')
    flow.wait('3v3_daily_panel', 8)
    profile=None;objectives=None;pages=None
    def inspect():
        nonlocal profile,objectives,pages
        go_to('top')
        # Complete row identities also distinguish the game's post-claim sort.
        profile='s29_claimed_' if flow.hit('3v3_daily_s29_claimed_top') else 's29_' if flow.hit('3v3_daily_s29_top') else ''
        objectives=S29_OBJECTIVES if profile else OBJECTIVES
        pages=S29_CLAIMED_PAGE_OBJECTIVES if profile=='s29_claimed_' else S29_PAGE_OBJECTIVES if profile else PAGE_OBJECTIVES
        rows=read_page('top');go_to('bottom');bottom=read_page('bottom');flow.pause()
        if read_page('bottom')!=bottom:
            raise FlowStopped('3v3每日任务底部两次读取不一致，未确认完整检查。')
        for ident,value in bottom.items():
            if ident in rows and rows[ident]!=value:
                raise FlowStopped('3v3每日任务上下页重复目标进度不一致，未合并。')
            rows[ident]=value
        if set(rows)!=set(objectives):raise FlowStopped('3v3每日任务缺少完整四项目标。')
        return rows
    rows=inspect()
    if profile=='s29_' and rows['participate']['claimed'] is False:
        go_to('top')
        # Dispatch only the proved free row once, then require its full reward
        # and the independently reread, sorted claimed row.
        if not callable(getattr(flow.journal,'record_diagnostic',None)):
            raise FlowStopped('3v3领取结果无法保存，未领取。')
        if getattr(flow,'_three_v_three_participation_claim_attempted',False):
            raise FlowStopped('3v3参加任务已尝试领取，未重复点击。')
        claim=dict(name='玩法_3v3_daily_participate',kind='daily_claim_attempt',
                   id='participate',acknowledged=False,claimed=False)
        flow.evidence.append(claim)
        def reserve():flow._three_v_three_participation_claim_attempted=True
        flow.act('3v3_daily_s29_top_participate_claimable',priority_guard=(safe,'safe'),reserve=reserve)
        claim['acknowledged']=True
        flow.pause();flow.capture()
        claim['result_diagnostic']=flow.journal.record_diagnostic(flow.image)
        from .three_v_three_daily_rewards import confirm_participation_reward
        reward=confirm_participation_reward(flow)
        before=rows;rows=inspect()
        if rows['participate']['claimed'] is not True or any(rows[k]!=before[k] for k in rows if k!='participate'):
            raise FlowStopped('3v3领取后未确认相同任务已领取，未重复操作。')
        claim.update(claimed=True,receipt=reward['receipt'])
    act('close')
    flow.wait('3v3_daily_lobby', 8)
    # Inspection evidence is not a receipt, victory, claimed reward or a
    # completed daily. Missing data or an unproved close emits no success.
    evidence = dict(name='玩法_3v3_daily_objectives', success=True, kind='objective_check',
                    phase=phase, objectives=[rows[ident] for ident in objectives])
    flow.evidence.append(evidence)
    return evidence


def read_narrow_rewards(flow, phase='before'):
    """Inspect the three recorded slots; gold icons do not prove claimability."""
    if phase not in ('before', 'after'):
        raise ValueError('未知狭路奖励检查阶段')
    diagnostic = getattr(flow.journal, 'record_diagnostic', None)
    if not callable(diagnostic):
        raise FlowStopped('狭路奖励检查需要保存实际画面，未打开任务面板。')

    def safe(lobby=False):
        guards = ('pve_navigation_guard', 'narrow_daily_detail')
        if lobby:
            # The lobby's title and task label remain visible behind a panel.
            guards += ('narrow_daily_title',)
        for name in guards:
            detail = flow.recognize('玩法_'+name, flow.image)
            if type(getattr(detail, 'hit', None)) is not bool:
                raise FlowStopped('狭路奖励检查的安全识别结果缺失，未操作。')
            if detail.hit:
                raise FlowStopped('狭路奖励检查出现弹窗或宝箱详情，未操作。')
        return 'safe'

    def act(target):
        return flow.act('narrow_daily_'+target,
                        priority_guard=(lambda:safe(lobby=target=='open'), 'safe'))

    def read_panel():
        flow.capture(); safe()
        full_three = flow.hit('narrow_daily_panel')
        if not full_three:
            flow.require('narrow_daily_panel_frame')
        expected = ('赛季开启时每日5:00刷新一个宝箱至多可以积累3个',
                    '宝箱获得胜利可以解锁一个宝箱奖励')
        for index, rule in enumerate(expected, 1):
            observed = re.sub(r'[\s，,。.]', '', flow.text('narrow_daily_rule_'+str(index)))
            if observed.replace('：', ':') != rule:
                raise FlowStopped('狭路宝箱规则与已观察页面不符，未推断领取状态。')
        slots = []
        for slot in ('left', 'middle', 'right'):
            icon = 'narrow_daily_'+slot+'_icon'
            dark_icon = 'narrow_daily_'+slot+'_dark_icon'
            if full_three or flow.hit(icon):
                flow.require(icon)
                if not full_three and flow.hit(dark_icon):
                    raise FlowStopped('狭路宝箱同槽同时命中亮色与暗色图案：'+slot)
                if len(getattr(flow.details[icon], 'filtered_results', None) or []) != 1:
                    raise FlowStopped('狭路宝箱同槽图案缺失或歧义：'+slot)
                if flow.text('narrow_daily_'+slot+'_quantity').strip() != '1':
                    raise FlowStopped('狭路宝箱数量与已观察的单槽图案不符：'+slot)
                slots.append(dict(id=slot, presence='observed', quantity=1,
                    claimability='unknown', unlock_state='unknown', claimed='unknown'))
            else:
                if flow.hit('narrow_daily_'+slot+'_quantity'):
                    raise FlowStopped('狭路宝箱槽位存在数量但缺少亮色图标，未推断为空槽：'+slot)
                if not flow.hit(dark_icon):
                    raise FlowStopped('狭路宝箱槽位缺少暗色空箱正面证明，未推断状态：'+slot)
                slots.append(dict(id=slot, presence='absent', quantity=0,
                    claimability='unknown', unlock_state='unknown', claimed='unknown'))
        return slots

    flow.capture(); safe(lobby=True); flow.require('narrow_daily_lobby')
    # A passing lobby can briefly lose its full text to falling leaves. Only
    # a zero-ACK target miss retries; every act recaptures all original guards
    # and entry proofs. Six seconds limits retry admission, not action time.
    retry_until = flow.now() + 6
    for attempt in range(3):
        try:
            act('open')
            break
        except MissingPreActionProof:
            flow.session.ready()
            if attempt == 2 or flow.now() >= retry_until: raise
            flow.pause()
            flow.session.ready()
            if flow.now() >= retry_until: raise
    flow.wait(('narrow_daily_panel', 'narrow_daily_panel_frame'), 8)
    slots = read_panel()
    flow.pause()
    if read_panel() != slots:
        raise FlowStopped('狭路宝箱两帧读取不一致，未确认检查。')
    visible_count = sum(1 for item in slots if item['presence'] == 'observed')
    evidence = dict(name='玩法_narrow_daily_objectives', kind='objective_check', success=False,
        inspection_complete=False, phase=phase, completed_runs=flow.completed,
        rule=dict(daily_refill=1, max_stored=3, wins_per_unlock=1, refresh_time='05:00'),
        visible_slot_count=visible_count, slots=slots,
        claimable_count='unknown', claimed_count='unknown', unlocked_count='unknown')
    flow.evidence.append(evidence)
    # Save exactly the second judged frame before closing. This never creates a
    # reward receipt or makes an unknown slot claimable; failed close retains it.
    saved = diagnostic(flow.image)
    flow.evidence.append({**saved, 'name':'狭路日箱观察画面', 'kind':'diagnostic', 'success':False,
                          'phase':phase, 'completed_runs':flow.completed})
    act('close' if visible_count == 3 else 'close_frame'); flow.wait('narrow_daily_lobby', 8); safe(lobby=True)
    evidence.update(success=True, inspection_complete=True)
    return evidence
