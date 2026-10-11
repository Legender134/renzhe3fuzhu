"""One D bounty pack at a recorded price; reserve the full 3000 coin ceiling."""
from .visual_flow import FlowStopped, GuardedVisualFlow


class ShopFlow:
    def __init__(self, session, recognize, *, ledger, journal, pause=None):
        self.ledger = ledger
        self.flow = GuardedVisualFlow(session, recognize, journal=journal, pause=pause)
        self.started = False
        self.pending = False
        self.slot = None

    def _result(self, state, reason):
        return dict(state=state, reason=reason, evidence=self.flow.evidence)

    def _stable(self, *names):
        for _ in range(2):
            self.flow.capture()
            if any(not self.flow.hit(name) for name in names):
                return False
            self.flow.pause()
        return True

    def _slots(self, stem):
        return [slot for slot in range(8) if self.flow.hit(f"shop_{stem}_{slot}")]

    def _wait_page(self, name):
        # A successful free navigation gesture can precede the rendered page.
        # Wait read-only; every subsequent action still captures and re-proves.
        end = self.flow.now() + 6
        for _ in range(16):
            self.flow.capture()
            found = self.flow.hit(name)
            if self.flow.now() >= end:
                raise FlowStopped("商店页面等待超时，未继续操作：" + name)
            if found:
                return
            self.flow.pause()
        raise FlowStopped("商店页面等待达到上限，未继续操作：" + name)

    def run(self):
        if self.started:
            raise FlowStopped("商店流程已尝试，禁止再次进入或购买。")
        self.started = True
        if self.flow.journal is None:
            raise FlowStopped("商店购买必须使用可持久化的每日日志。")

        # Reject zero run/day budget and prior same-day authorization before any
        # shop navigation. The durable Journal check is the ledger callback.
        self.ledger.available("shop")
        try:
            self._wait_page("shop_enter")
            self.flow.act("shop_enter")
            self._wait_page("shop_page")
            self.flow.act("shop_mystery_tab")
            self._wait_page("shop_mystery_page")

            soldouts = self._slots("soldout")
            cards = self._slots("card")
            if len(soldouts) == 1 and not cards:
                soldout = soldouts[0]
                if not self._stable("shop_mystery_page", f"shop_soldout_{soldout}"):
                    raise FlowStopped("D级悬赏奖册售罄状态不稳定，未购买。")
                self.flow.act("shop_back", (f"shop_soldout_{soldout}",))
                self._wait_page("shop_home")
                return self._result("checked_unverified", "D级悬赏奖册今日已售罄，本次未购买或预留预算。")
            if soldouts:
                raise FlowStopped("D级悬赏奖册可购买与售罄识别冲突，未打开商品或购买。")
            if not cards:
                if not self._stable("shop_mystery_page"):
                    raise FlowStopped("未找到商品后商店页面不稳定，未继续操作。")
                def safe_back():
                    if self.flow.hit("pve_navigation_guard"):
                        raise FlowStopped("商店返回时出现弹窗或邀请，未操作。")
                    return "safe"
                self.flow.act("shop_back",priority_guard=(safe_back,"safe"))
                self._wait_page("shop_home")
                return self._result("checked_unverified",
                    "八个卡位未得到D级悬赏奖册精确匹配，未购买或预留预算，已返回主页。")
            if len(cards) != 1:
                raise FlowStopped("八个卡位未得到唯一的D级悬赏奖册精确匹配，未购买。")

            self.slot = cards[0]
            price = self.flow.text(f"shop_price_{self.slot}")
            if price not in ("3000", "2700"):
                raise FlowStopped("D级奖册价格不在已验证的原价或九折价内，未购买。")
            # The composite target re-proves the selected exact card and the
            # absence of all eight sold-out predicates on this fresh capture.
            self.flow.act(f"shop_open_{self.slot}",
                          text_guard=(f"shop_price_{self.slot}", price))
            self._wait_page("shop_d_dialog")

            def reserve():
                self.ledger.reserve("shop", "coins", 3000)
                self.pending = True
                self.flow.evidence.append(dict(
                    name="玩法_shop_purchase", success=True,
                    kind="authorization_reservation", displayed_price=int(price),
                    reserved_ceiling=3000))

            # This act captures again. The compound target itself proves title,
            # fixed single-pack contents, absent quantity controls, coin icon,
            # recorded exact price, and the purchase target on that fresh frame.
            # A discount leaves no reusable change in the reservation budget.
            # Both fresh card and final dialog must keep the observed price.
            self.flow.act("shop_purchase", reserve=reserve,
                          text_guard=("shop_dialog_price", price))

            try:
                self._wait_page("shop_reward")
            except FlowStopped as exc:
                return self._result(
                    "checked_unverified",
                    "购买动作已发出但缺少实际奖励回执；预算预留保留且不会自动重试：" + str(exc))

            try:
                self.flow.save("shop", "shop_reward", label="reward")
            except Exception as exc:
                return self._result(
                    "checked_unverified",
                    "奖励已出现但回执无法持久化，未关闭页面；预算预留保留：" + str(exc))

            # Persist the actual reward frame before the only reward dismissal.
            self.flow.act("shop_reward_close")
            if not self._stable("shop_mystery_page", f"shop_soldout_{self.slot}"):
                return self._result(
                    "checked_unverified",
                    "奖励回执已保存，但未稳定确认同一卡位售罄；预算预留保留且不会自动重试。")

            self.flow.act("shop_back", (f"shop_soldout_{self.slot}",))
            self._wait_page("shop_home")
            self.pending = False
            self.flow.evidence.append(dict(
                name=f"玩法_shop_soldout_{self.slot}", success=True,
                kind="purchase_confirmation"))
            return self._result(
                "completed",
                "实际奖励回执已持久化，并稳定确认原D级悬赏奖册卡位售罄后返回主页。")
        except FlowStopped as exc:
            return self._result("checked_unverified", str(exc))
