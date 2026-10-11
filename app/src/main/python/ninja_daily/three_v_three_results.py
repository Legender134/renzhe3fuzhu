"""Bounded 3v3 result acknowledgments; only the final score is a receipt."""
from .visual_flow import FlowStopped


def safe(flow):
    for name in ('pve_navigation_pause_dialog', 'pve_navigation_unknown_dialog',
                 'pve_navigation_friend_overlay', 'pve_fast_death',
                 'narrow_fast_revive', 'pve_fast_card_shop', 'narrow_fast_relay_selector'):
        flow.box(name)
        if flow.details[name].hit is True:
            raise FlowStopped('3v3结果与弹窗或战斗画面冲突，未继续。')
    return 'safe'


def advance(flow, end, *, battle_seen, navigation_only=False):
    if not battle_seen:
        raise FlowStopped('3v3结果前缺少本局战斗HUD证明，未计完成。')
    flow.battle_active = False
    original = getattr(flow.session, 'deadline', None)
    deadline = min(end, flow.now() + 45, original if original is not None else end)
    transition_end = min(deadline, flow.now() + 15)
    unknown_end = None
    attempted = set()
    last_rank = -1
    steps = ('notice', 'progress', 'personal')
    evidence = dict(name='玩法_3v3_result_steps', kind='postbattle_steps',
                    acknowledged=[], settlement_confirmed=False)
    flow.evidence.append(evidence)

    def ready():
        flow.session.ready()
        if flow.now() >= min(deadline, transition_end):
            raise FlowStopped('3v3结果过渡达到时限，未重复点击。')

    def current():
        ready()
        flow.capture()
        safe(flow)
        if flow.hit('3v3_settlement'):
            state = 'final'
        else:
            states = [s for s in steps if flow.hit('3v3_result_' + s)]
            if len(states) > 1:
                raise FlowStopped('3v3结果页面存在歧义，未继续。')
            state = states[0] if states else 'unknown'
        ready()
        return state

    for _ in range(130):
        state = current()
        if state == 'final':
            if current() != 'final':
                raise FlowStopped('3v3最终结算新截图已变化，未保存。')
            if navigation_only:
                # A stopped earlier match retains its failed result. Recovery
                # may leave the proved final page, never count a new match or
                # manufacture a settlement receipt for this invocation.
                evidence.update(kind='navigation', new_battle=False,
                                final_observed=True)
                return len(evidence['acknowledged'])
            if not callable(getattr(flow.journal, 'record_receipt', None)):
                raise FlowStopped('3v3结算无法持久化，保留页面。')
            ready()
            receipt = flow.journal.record_receipt('3v3', flow.image, 'settlement')
            flow.evidence.append(dict(name='玩法_3v3_settlement', kind='settlement',
                                      success=True, receipt=receipt))
            evidence['settlement_confirmed'] = True
            return len(evidence['acknowledged'])
        if state in steps:
            rank = steps.index(state)
            if rank < last_rank:
                raise FlowStopped('3v3结果退回旧页面，未重复点击。')
            last_rank = rank
            if state not in attempted:
                attempted.add(state)
                def guard():
                    safe(flow)
                    ready()
                    return 'safe'
                flow.session.deadline = min(deadline, transition_end)
                try:
                    if not flow.act('3v3_' + state + '_continue', priority_guard=(guard, 'safe')):
                        raise FlowStopped('3v3结果新截图未授权继续。')
                finally:
                    flow.session.deadline = original
                evidence['acknowledged'].append(state)
                transition_end = min(deadline, flow.now() + 15)
                unknown_end = None
        else:
            # Recorded score animation has no button for several seconds.
            # Observe inside one fixed transition window, without any input.
            unknown_end = unknown_end or transition_end
            if flow.now() >= unknown_end:
                raise FlowStopped('3v3结果动画后仍未知，未继续。')
        flow.pause()
    raise FlowStopped('3v3结果达到只读轮询上限。')


def finish(flow):
    if not flow.act('3v3_dismiss', priority_guard=(lambda: safe(flow), 'safe')):
        raise FlowStopped('3v3结算确认未获授权。')
    flow.wait('3v3_lobby', 15)
