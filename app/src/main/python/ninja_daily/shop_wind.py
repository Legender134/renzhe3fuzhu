"""Fixed Wind or Thunder three-hammer packet adapter backed by UnifiedShopFlow."""
from .shop import THUNDER_HAMMER_SPEC, WIND_HAMMER_SPEC, UnifiedShopFlow
from .visual_flow import FlowStopped


class WindHammerShopFlow(UnifiedShopFlow):
    """Backward-compatible Wind/Thunder hammer packet facade over UnifiedShopFlow."""

    def __init__(self, session, recognize, *, ledger, journal, pause=None, sku="shop_wind_hammer"):
        if sku not in ("shop_wind_hammer", "shop_thunder_hammer"):
            raise FlowStopped("锤子商品不在已观察的固定商品内。")
        spec = WIND_HAMMER_SPEC if sku == "shop_wind_hammer" else THUNDER_HAMMER_SPEC
        super().__init__(session, recognize, ledger=ledger, journal=journal, spec=spec, pause=pause)
        self.f = self.flow

    @property
    def used(self):
        return self.started

    @used.setter
    def used(self, value):
        self.started = bool(value)

    @property
    def attempted(self):
        return self.pending

    @attempted.setter
    def attempted(self, value):
        self.pending = bool(value)

    def node(self, name):
        return name.replace("shop_wind_", "shop_thunder_") if self.sku == "shop_thunder_hammer" else name

    def hit(self, name):
        return self.flow.hit(self.node(name))

    def safe(self, *, purchase=False):
        return self._safe(purchase=purchase)

    def act(self, name, **kwargs):
        return self._act_with_stale_retry(
            self.node(name),
            evidence_name=name,
            priority_guard=(lambda: self.safe(purchase=name == "shop_wind_purchase"), "safe"),
            **kwargs,
        )

    def result(self, state, reason, *, continuation_blocked=False):
        return self._result(state, reason, continuation_blocked=continuation_blocked)

    def wait(self, name, seconds=6, allowed=()):
        mapped_allowed = tuple(self.node(item) for item in allowed)
        return self._wait_page(self.node(name), seconds=seconds, allowed=mapped_allowed)
