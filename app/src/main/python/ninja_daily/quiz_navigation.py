"""Re-prove each non-spending quiz entry on its own new guarded frame."""
from .duel_modes import GameplayFlow
from .visual_flow import FlowStopped


class QuizNavigation:
    def __init__(self,session,journal=None):
        self.session=session;self.journal=journal;self.attempted=set();self.evidence=[]

    def run(self,params,recognize,**flow_options):
        if (not isinstance(params,dict) or set(params)!={'target'}
                or params['target'] not in ('home_duel','arena_entry','quiz_entry')):
            raise ValueError('问答导航参数无效')
        target=params['target']
        if target in self.attempted:raise FlowStopped('问答入口动作已经尝试，未重复导航。')
        # Keep the established menu invitation model, ROI and confidence.
        # Other quiz recovery and answer nodes remain in their original order.
        def menu_reco(name,image):
            return recognize('玩法_pve_navigation_friend_overlay' if name=='玩法_friend_overlay' else name,image)
        flow=GameplayFlow(self.session,menu_reco,journal=self.journal,**flow_options)
        event=dict(name='问答新帧导航',kind='navigation',target=target,success=False)
        self.evidence.append(event)
        try:
            acted=flow._arena_action(target,('duel',) if target=='arena_entry' else (),
                                    reserve=lambda:self.attempted.add(target))
            if acted is not True:raise FlowStopped('问答入口状态改变，未继续。')
            event['success']=True
        except Exception:
            save=getattr(self.journal,'record_diagnostic',None)
            if flow.image is not None and callable(save):
                try:self.evidence.append({**save(flow.image),'name':'问答入口最后画面',
                                          'kind':'diagnostic','success':False})
                except Exception:pass
            raise
