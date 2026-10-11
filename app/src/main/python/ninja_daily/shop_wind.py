"""Exactly one observed fixed Wind or Thunder three-hammer packet for 6000 coins."""
from .visual_flow import GuardedVisualFlow,FlowStopped,StalePreAction

class WindHammerShopFlow:
    def __init__(self,session,recognize,*,ledger,journal,pause=None,sku='shop_wind_hammer'):
        if sku not in ('shop_wind_hammer','shop_thunder_hammer'):
            raise FlowStopped('锤子商品不在已观察的固定商品内。')
        self.sku=sku;self.product='风锤' if sku=='shop_wind_hammer' else '雷锤'
        self.f=GuardedVisualFlow(session,recognize,journal=journal,pause=pause)
        self.ledger=ledger;self.used=False;self.attempted=False

    def node(self,name):
        return name.replace('shop_wind_','shop_thunder_') if self.sku=='shop_thunder_hammer' else name

    def hit(self,name):return self.f.hit(self.node(name))

    def safe(self,*,purchase=False):
        # The typed Wind dialog contains its own purchase button. This branch
        # is only used with the complete SKU/quantity/price/currency target.
        guard='shop_wind_purchase_guard' if purchase else 'shop_wind_navigation_guard'
        if self.hit(guard):raise FlowStopped('商店出现弹窗或邀请，未操作。')
        return 'safe'

    def act(self,name,**kwargs):
        # Only this exception proves no reservation or gesture was dispatched.
        # Retry from a new capture, never replay an uncertain purchase ACK.
        for attempt in range(3):
            try:return self.f.act(self.node(name),priority_guard=(lambda:self.safe(purchase=name=='shop_wind_purchase'),'safe'),**kwargs)
            except StalePreAction:
                self.f.evidence.append(dict(name=name,kind='shop_stale_preaction',
                    success=False,epoch=self.f.frame_epoch,attempt=attempt+1,
                    age_ms=round((self.f.now()-self.f.captured_at)*1000,1),
                    recognition_ms=dict(self.f.frame_timings)))
                if attempt==2:raise
                self.f.pause()

    def result(self,state,reason):return dict(state=state,reason=reason,evidence=self.f.evidence)

    def wait(self,name,seconds=6,allowed=()):
        # Acknowledged navigation can precede the rendered tab bar. Waiting
        # never authorizes input; act() always captures the complete page anew.
        end=self.f.now()+seconds;unknown_end=None
        for _ in range(int(seconds/.35)+2):
            self.f.capture()
            self.safe(purchase=name in ('shop_wind_dialog','shop_wind_reward'))
            found=self.hit(name)
            if self.f.now()>=end or (unknown_end is not None and self.f.now()>=unknown_end):break
            if found:return self.f.image
            if not any(self.hit(n) for n in (*allowed,'loading')) and unknown_end is None:
                unknown_end=min(end,self.f.now()+2)
            self.f.pause()
        raise FlowStopped('商店页面等待超时，未继续操作：'+name)

    def run(self):
        if self.used:raise FlowStopped(self.product+'购买流程禁止重入。')
        self.used=True
        if self.f.journal is None:raise FlowStopped('商品奖励无法持久化，未购买。')
        if self.ledger.task_plan('shop')!=('coins',6000,1,self.sku,None):
            raise FlowStopped(self.product+'商品与手机资源计划不一致。')
        self.ledger.available('shop')
        try:
            self.wait('shop_enter');self.act('shop_enter')
            self.wait('shop_page');self.act('shop_mystery_tab')
            self.wait('shop_mystery_page');self.safe()
            cards=[i for i in range(8) if self.hit('shop_wind_card_'+str(i))]
            if len(cards)!=1:
                self.act('shop_back');self.wait('shop_home')
                return self.result('checked_unverified','未识别唯一6000忍币'+self.product+'固定3个商品，未购买。')
            slot=cards[0]
            self.act('shop_wind_open_'+str(slot))
            self.wait('shop_wind_dialog')
            def reserve():
                if self.attempted:raise FlowStopped('购买已经尝试，未重发。')
                self.ledger.reserve('shop','coins',6000);self.attempted=True
                self.f.evidence.append(dict(name=self.product+'购买预留',kind='authorization_reservation',
                    success=True,sku=self.sku,quantity=3,reserved_ceiling=6000))
            self.act('shop_wind_purchase',reserve=reserve)
            self.wait('shop_wind_reward',8,allowed=('shop_wind_dialog',))
            receipt=self.f.save('shop',self.node('shop_wind_reward'),'reward')
            self.act('shop_wind_reward_close')
            self.wait('shop_mystery_page',allowed=('shop_wind_reward',))
            for _ in range(2):
                self.f.capture();self.safe();self.f.require(self.node('shop_wind_soldout_'+str(slot)));self.f.pause()
            self.act('shop_back',authorizers=(self.node('shop_wind_soldout_'+str(slot)),))
            self.wait('shop_home')
            self.f.evidence.append(dict(name=self.product+'固定包已购买',kind='purchase_confirmation',
                success=True,sku=self.sku,quantity=3,coins=6000,slot=slot,receipt=receipt))
            return self.result('completed',self.product+'3个奖励已持久化、原卡位售罄已确认并返回主页。')
        except FlowStopped as exc:
            return self.result('checked_unverified',str(exc)+'；已发购买手势不自动重试。' if self.attempted else str(exc))
