"""The recorded S29 participation reward: two 35 rainbow-coin items."""
from .visual_flow import FlowStopped,StalePreAction


def reward_safe(flow):
    for name in ('arena_menu_dialog_guard','pve_navigation_friend_overlay','narrow_fast_relay_selector'):
        flow.box(name)
        if flow.details[name].hit is True:raise FlowStopped('3v3每日奖励与其它弹窗冲突。')
    return 'safe'


def confirm_participation_reward(flow,*,recovering=False):
    original=getattr(flow.session,'deadline',None)
    end=min(flow.now()+15,original if original is not None else float('inf'))
    flow.session.deadline=end
    evidence=dict(name='玩法_3v3_daily_participation_reward',kind='reward_recovery' if recovering else 'daily_reward',
                  currency='彩虹鱼币',amount=70,confirmed=False)
    flow.evidence.append(evidence)
    try:
        flow.capture();reward_safe(flow);flow.require('3v3_daily_participation_reward')
        if recovering:
            evidence['diagnostic']=flow.journal.record_diagnostic(flow.image)
        else:
            evidence['receipt']=flow.journal.record_receipt('3v3',flow.image,'reward')
        for attempt in range(3):
            try:
                if not flow.act('3v3_daily_participation_reward_confirm',priority_guard=(lambda:reward_safe(flow),'safe')):
                    raise FlowStopped('3v3每日奖励确认前页面已变化。')
                break
            except StalePreAction:
                if attempt==2:raise
        flow.wait('3v3_daily_panel',8,allowed=('3v3_daily_participation_reward',))
        reward_safe(flow)
        if flow.hit('3v3_daily_participation_reward_title'):
            raise FlowStopped('3v3每日奖励确认后弹窗仍在，未重复确认。')
        evidence['confirmed']=True
        return evidence
    finally:flow.session.deadline=original
