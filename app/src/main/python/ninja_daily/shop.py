"""Parameterized unified shop flow for D bounty pack and fixed Wind/Thunder hammer packs."""
from dataclasses import dataclass
from .visual_flow import FlowStopped, GuardedVisualFlow, StalePreAction


@dataclass(frozen=True)
class ShopProductSpec:
    sku: str
    product: str
    prefix: str
    reserved_ceiling: int
    quantity: int
    dialog_node: str
    purchase_node: str
    reward_node: str
    reward_close_node: str
    nav_guard: str
    purchase_guard: str | None = None
    allowed_prices: tuple[str, ...] | None = None
    check_plan_exact: bool = False
    check_pre_soldout: bool = False
    strict_wait_guard: bool = False
    reward_wait_seconds: int = 6

    def card_node(self, slot: int) -> str:
        return f"{self.prefix}_card_{slot}"

    def open_node(self, slot: int) -> str:
        return f"{self.prefix}_open_{slot}"

    def soldout_node(self, slot: int) -> str:
        return f"{self.prefix}_soldout_{slot}"

    def price_node(self, slot: int) -> str:
        return f"{self.prefix}_price_{slot}"


D_BOOK_SPEC = ShopProductSpec(
    sku="shop_d_book",
    product="D级悬赏奖册",
    prefix="shop",
    reserved_ceiling=3000,
    quantity=1,
    dialog_node="shop_d_dialog",
    purchase_node="shop_purchase",
    reward_node="shop_reward",
    reward_close_node="shop_reward_close",
    nav_guard="pve_navigation_guard",
    purchase_guard=None,
    allowed_prices=("3000", "2700"),
    check_plan_exact=False,
    check_pre_soldout=True,
    strict_wait_guard=False,
    reward_wait_seconds=6,
)

WIND_HAMMER_SPEC = ShopProductSpec(
    sku="shop_wind_hammer",
    product="风锤",
    prefix="shop_wind",
    reserved_ceiling=6000,
    quantity=3,
    dialog_node="shop_wind_dialog",
    purchase_node="shop_wind_purchase",
    reward_node="shop_wind_reward",
    reward_close_node="shop_wind_reward_close",
    nav_guard="shop_wind_navigation_guard",
    purchase_guard="shop_wind_purchase_guard",
    allowed_prices=None,
    check_plan_exact=True,
    check_pre_soldout=False,
    strict_wait_guard=True,
    reward_wait_seconds=8,
)

THUNDER_HAMMER_SPEC = ShopProductSpec(
    sku="shop_thunder_hammer",
    product="雷锤",
    prefix="shop_thunder",
    reserved_ceiling=6000,
    quantity=3,
    dialog_node="shop_thunder_dialog",
    purchase_node="shop_thunder_purchase",
    reward_node="shop_thunder_reward",
    reward_close_node="shop_thunder_reward_close",
    nav_guard="shop_thunder_navigation_guard",
    purchase_guard="shop_thunder_purchase_guard",
    allowed_prices=None,
    check_plan_exact=True,
    check_pre_soldout=False,
    strict_wait_guard=True,
    reward_wait_seconds=8,
)

SHOP_SPECS = {
    D_BOOK_SPEC.sku: D_BOOK_SPEC,
    WIND_HAMMER_SPEC.sku: WIND_HAMMER_SPEC,
    THUNDER_HAMMER_SPEC.sku: THUNDER_HAMMER_SPEC,
}


class UnifiedShopFlow:
    """Shared guarded mystery-shop state machine supporting original/discount & StalePreAction retry."""

    def __init__(self, session, recognize, *, ledger, journal, spec: ShopProductSpec, pause=None):
        self.spec = spec
        self.sku = spec.sku
        self.product = spec.product
        self.ledger = ledger
        self.flow = GuardedVisualFlow(session, recognize, journal=journal, pause=pause)
        self.started = False
        self.pending = False
        self.slot = None

    def _result(self, state, reason, *, continuation_blocked=False):
        out = dict(state=state, reason=reason, evidence=self.flow.evidence)
        if continuation_blocked:
            out["continuation_blocked"] = True
        return out

    def _guard_hit(self, name=None):
        guard = name or self.spec.nav_guard
        self.flow.box(guard)
        return self.flow.details[guard].hit is True

    def _safe(self, *, purchase=False, back=False):
        guard = (self.spec.purchase_guard if (purchase and self.spec.purchase_guard) else self.spec.nav_guard)
        if self._guard_hit(guard):
            raise FlowStopped("商店返回时出现弹窗或邀请，未操作。" if back else "商店出现弹窗或邀请，未操作。")
        return "safe"

    def _safe_back(self):
        return self._safe(back=True)

    def _confirm_home(self):
        self._wait_page("shop_home")
        if self._guard_hit(self.spec.nav_guard):
            raise FlowStopped("商店返回主页时存在弹窗或邀请遮罩，未继续。")

    def _act_with_stale_retry(self, target_node, *, evidence_name=None, authorizers=(), priority_guard=None,
                              reserve=None, text_guard=None):
        # Only StalePreAction proves no reservation or gesture was dispatched.
        # Retry from a fresh capture at most twice; never replay an uncertain purchase ACK.
        for attempt in range(3):
            try:
                return self.flow.act(
                    target_node,
                    authorizers=authorizers,
                    priority_guard=priority_guard,
                    reserve=reserve,
                    text_guard=text_guard,
                )
            except StalePreAction:
                self.flow.evidence.append(dict(
                    name=evidence_name or target_node,
                    kind="shop_stale_preaction",
                    success=False,
                    epoch=self.flow.frame_epoch,
                    attempt=attempt + 1,
                    age_ms=round((self.flow.now() - self.flow.captured_at) * 1000, 1),
                    recognition_ms=dict(self.flow.frame_timings),
                ))
                if attempt == 2:
                    raise
                self.flow.pause()

    def _stable(self, *names, guarded=False):
        for _ in range(2):
            self.flow.capture()
            if guarded:
                self._safe()
            if any(not self.flow.hit(name) for name in names):
                return False
            self.flow.pause()
        return True

    def _slots(self, stem):
        prefix = self.spec.prefix
        return [slot for slot in range(8) if self.flow.hit(f"{prefix}_{stem}_{slot}")]

    def _wait_page(self, name, seconds=6, allowed=()):
        # Acknowledged navigation can precede the rendered page. Waiting never
        # authorizes input; every action captures and re-proves its full page anew.
        end = self.flow.now() + seconds
        if self.spec.strict_wait_guard:
            unknown_end = None
            purchase_ctx = name in (self.spec.dialog_node, self.spec.reward_node)
            for _ in range(int(seconds / 0.35) + 2):
                self.flow.capture()
                self._safe(purchase=purchase_ctx)
                found = self.flow.hit(name)
                if self.flow.now() >= end or (unknown_end is not None and self.flow.now() >= unknown_end):
                    break
                if found:
                    return self.flow.image
                if not any(self.flow.hit(n) for n in (*allowed, "loading")) and unknown_end is None:
                    unknown_end = min(end, self.flow.now() + 2)
                self.flow.pause()
            raise FlowStopped("商店页面等待超时，未继续操作：" + name)
        for _ in range(16):
            self.flow.capture()
            found = self.flow.hit(name)
            if self.flow.now() >= end:
                raise FlowStopped("商店页面等待超时，未继续操作：" + name)
            if found:
                return self.flow.image
            self.flow.pause()
        raise FlowStopped("商店页面等待达到上限，未继续操作：" + name)

    def run(self):
        spec = self.spec
        if self.started:
            raise FlowStopped(
                f"{spec.product}购买流程禁止重入。" if spec.check_plan_exact else "商店流程已尝试，禁止再次进入或购买。"
            )
        self.started = True
        if self.flow.journal is None:
            raise FlowStopped(
                "商品奖励无法持久化，未购买。" if spec.check_plan_exact else "商店购买必须使用可持久化的每日日志。"
            )
        if spec.check_plan_exact and self.ledger.task_plan("shop") != ("coins", spec.reserved_ceiling, 1, spec.sku, None):
            raise FlowStopped(f"{spec.product}商品与手机资源计划不一致。")

        # Reject zero run/day budget and prior same-day authorization before any
        # shop navigation. The durable Journal check is the ledger callback.
        self.ledger.available("shop")
        nav_pg = (lambda: self._safe(purchase=False), "safe") if spec.strict_wait_guard else None
        purchase_pg = (lambda: self._safe(purchase=True), "safe") if spec.strict_wait_guard else None
        back_pg = nav_pg if spec.strict_wait_guard else (self._safe_back, "safe")

        try:
            self._wait_page("shop_enter")
            self._act_with_stale_retry("shop_enter", priority_guard=nav_pg)
            self._wait_page("shop_page")
            self._act_with_stale_retry("shop_mystery_tab", priority_guard=nav_pg)
            self._wait_page("shop_mystery_page")
            if spec.strict_wait_guard:
                self._safe()

            cards = self._slots("card")
            if spec.check_pre_soldout:
                soldouts = self._slots("soldout")
                if len(soldouts) == 1 and not cards:
                    soldout = soldouts[0]
                    soldout_node = spec.soldout_node(soldout)
                    if not self._stable("shop_mystery_page", soldout_node):
                        raise FlowStopped(f"{spec.product}售罄状态不稳定，未购买。")
                    self._act_with_stale_retry("shop_back", authorizers=(soldout_node,), priority_guard=back_pg)
                    self._confirm_home()
                    return self._result("checked_unverified", f"{spec.product}今日已售罄，本次未购买或预留预算。")
                if soldouts:
                    raise FlowStopped(f"{spec.product}可购买与售罄识别冲突，未打开商品或购买。")
                if not cards:
                    if not self._stable("shop_mystery_page"):
                        raise FlowStopped("未找到商品后商店页面不稳定，未继续操作。")
                    self._act_with_stale_retry("shop_back", priority_guard=back_pg)
                    self._confirm_home()
                    return self._result(
                        "checked_unverified",
                        f"八个卡位未得到{spec.product}精确匹配，未购买或预留预算，已返回主页。",
                    )
                if len(cards) != 1:
                    raise FlowStopped(f"八个卡位未得到唯一的{spec.product}精确匹配，未购买。")
            else:
                if len(cards) != 1:
                    self._act_with_stale_retry("shop_back", priority_guard=nav_pg)
                    self._wait_page("shop_home")
                    return self._result(
                        "checked_unverified",
                        f"未识别唯一{spec.reserved_ceiling}忍币{spec.product}固定{spec.quantity}个商品，未购买。",
                    )

            self.slot = cards[0]
            price = None
            open_text_guard = None
            purchase_text_guard = None
            if spec.allowed_prices is not None:
                price = self.flow.text(spec.price_node(self.slot))
                if price not in spec.allowed_prices:
                    raise FlowStopped("D级奖册价格不在已验证的原价或九折价内，未购买。")
                open_text_guard = (spec.price_node(self.slot), price)
                purchase_text_guard = ("shop_dialog_price", price)

            self._act_with_stale_retry(
                spec.open_node(self.slot),
                priority_guard=nav_pg,
                text_guard=open_text_guard,
            )
            self._wait_page(spec.dialog_node)

            def reserve():
                if self.pending:
                    raise FlowStopped("购买已经尝试，未重发。")
                self.ledger.reserve("shop", "coins", spec.reserved_ceiling)
                self.pending = True
                if spec.allowed_prices is not None:
                    self.flow.evidence.append(dict(
                        name=f"玩法_{spec.purchase_node}",
                        success=True,
                        kind="authorization_reservation",
                        displayed_price=int(price),
                        reserved_ceiling=spec.reserved_ceiling,
                    ))
                else:
                    self.flow.evidence.append(dict(
                        name=f"{spec.product}购买预留",
                        kind="authorization_reservation",
                        success=True,
                        sku=spec.sku,
                        quantity=spec.quantity,
                        reserved_ceiling=spec.reserved_ceiling,
                    ))

            self._act_with_stale_retry(
                spec.purchase_node,
                priority_guard=purchase_pg,
                reserve=reserve,
                text_guard=purchase_text_guard,
            )

            if spec.strict_wait_guard:
                self._wait_page(spec.reward_node, spec.reward_wait_seconds, allowed=(spec.dialog_node,))
                receipt = self.flow.save("shop", spec.reward_node, "reward")
                self._act_with_stale_retry(spec.reward_close_node, priority_guard=nav_pg)
                self._wait_page("shop_mystery_page", allowed=(spec.reward_node,))
                soldout_node = spec.soldout_node(self.slot)
                for _ in range(2):
                    self.flow.capture()
                    self._safe()
                    self.flow.require(soldout_node)
                    self.flow.pause()
                self._act_with_stale_retry("shop_back", authorizers=(soldout_node,), priority_guard=nav_pg)
                self._wait_page("shop_home")
                self.flow.evidence.append(dict(
                    name=f"{spec.product}固定包已购买",
                    kind="purchase_confirmation",
                    success=True,
                    sku=spec.sku,
                    quantity=spec.quantity,
                    coins=spec.reserved_ceiling,
                    slot=self.slot,
                    receipt=receipt,
                ))
                return self._result("completed", f"{spec.product}{spec.quantity}个奖励已持久化、原卡位售罄已确认并返回主页。")

            try:
                self._wait_page(spec.reward_node, spec.reward_wait_seconds)
            except FlowStopped as exc:
                return self._result(
                    "checked_unverified",
                    "购买动作已发出但缺少实际奖励回执；预算预留保留且不会自动重试：" + str(exc),
                    continuation_blocked=True,
                )

            try:
                self.flow.save("shop", spec.reward_node, label="reward")
            except Exception as exc:
                return self._result(
                    "checked_unverified",
                    "奖励已出现但回执无法持久化，未关闭页面；预算预留保留：" + str(exc),
                    continuation_blocked=True,
                )

            self._act_with_stale_retry(spec.reward_close_node)
            soldout_node = spec.soldout_node(self.slot)
            if not self._stable("shop_mystery_page", soldout_node):
                return self._result(
                    "checked_unverified",
                    "奖励回执已保存，但未稳定确认同一卡位售罄；预算预留保留且不会自动重试。",
                    continuation_blocked=True,
                )

            self._act_with_stale_retry("shop_back", authorizers=(soldout_node,), priority_guard=back_pg)
            self._confirm_home()
            self.pending = False
            self.flow.evidence.append(dict(
                name=f"玩法_{soldout_node}",
                success=True,
                kind="purchase_confirmation",
            ))
            return self._result(
                "completed",
                f"实际奖励回执已持久化，并稳定确认原{spec.product}卡位售罄后返回主页。",
            )
        except FlowStopped as exc:
            if spec.strict_wait_guard and self.pending:
                return self._result("checked_unverified", str(exc) + "；已发购买手势不自动重试。", continuation_blocked=True)
            return self._result("checked_unverified", str(exc), continuation_blocked=True)


class ShopFlow(UnifiedShopFlow):
    """D bounty pack mystery-shop flow (3000 original or 2700 10%-off, 3000 ceiling)."""

    def __init__(self, session, recognize, *, ledger, journal, pause=None, spec: ShopProductSpec = D_BOOK_SPEC):
        super().__init__(session, recognize, ledger=ledger, journal=journal, spec=spec, pause=pause)
