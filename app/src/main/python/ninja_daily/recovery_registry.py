"""Priority-ordered recovery provider registry decoupling InvitationUI from domain flows."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from .visual_flow import FlowStopped


@dataclass(frozen=True)
class RecoveryProvider:
    """One self-contained pre-navigation recovery hook for leftover modals/pages."""

    name: str
    priority: int
    run: Callable[[Any, dict[str, Any]], bool]


class RecoveryRegistry:
    """Deterministic priority-ordered collection of RecoveryProvider entries."""

    def __init__(self, providers: tuple[RecoveryProvider, ...] = ()) -> None:
        self._providers: list[RecoveryProvider] = []
        for provider in providers:
            self.register(provider)

    def register(self, provider: RecoveryProvider) -> None:
        if any(existing.name == provider.name for existing in self._providers):
            raise ValueError(f"Duplicate recovery provider: {provider.name}")
        self._providers.append(provider)
        self._providers.sort(key=lambda item: (item.priority, item.name))

    def providers(self) -> tuple[RecoveryProvider, ...]:
        return tuple(self._providers)

    def run_all(self, flow, *, ui=None) -> list[str]:
        ctx: dict[str, Any] = {"ui": ui}
        executed: list[str] = []
        for provider in self._providers:
            if provider.run(flow, ctx):
                executed.append(provider.name)
        return executed


def _active_tasks(flow) -> list[str]:
    journal = getattr(flow, "journal", None)
    active = getattr(journal, "data", {}).get("active_run") or {}
    tasks = active.get("request", {}).get("tasks", [])
    return tasks if isinstance(tasks, list) else []


def _recover_3v3_result(f, ctx) -> bool:
    journal = getattr(f, "journal", None)
    if (
        journal is not None
        and "3v3" in _active_tasks(f)
        and any(f.hit(name) for name in ("3v3_result_notice", "3v3_result_progress", "3v3_result_personal", "3v3_settlement"))
    ):
        from .three_v_three_result_recovery import recover_navigation

        recover_navigation(f)
        f.capture()
        f.require("home")
        return True
    return False


def _recover_arena_daily(f, ctx) -> bool:
    journal = getattr(f, "journal", None)
    if journal is None or "arena" not in _active_tasks(f):
        return False
    if not (f.hit("arena_daily_reward_title") or f.hit("arena_daily_page")):
        return False
    from . import arena_daily, arena_rank

    if not arena_daily.has_pending(f):
        return False
    # The visible challenge modal owns this recovery. An older retained
    # battle-loot marker must not intercept its route.
    if arena_rank.has_pending(f):
        raise FlowStopped("竞技场同时有两种待确认奖励，未操作邀请设置。")
    f._arena_menu_call(lambda: arena_daily.claim(f))
    f.home("arena")
    f.capture()
    f.require("home")
    ctx["challenge_recovered"] = True
    return True


def _recover_arena_result_chest(f, ctx) -> bool:
    if "arena" not in _active_tasks(f) or ctx.get("challenge_recovered"):
        return False
    from . import arena_result_recovery

    ration = arena_result_recovery.has_pending(f, True) or f.hit("arena_result_classic_ration1_chest")
    if ration or arena_result_recovery.has_pending(f) or f.hit("arena_result_best_pair_chest"):
        # Existing failed-run loot only. The durable source and single-confirm
        # marker precede generic final navigation.
        if ration:
            arena_result_recovery.recover(f, classic_ration=True)
        else:
            arena_result_recovery.recover(f)
        f.home("arena")
        f.capture()
        f.require("home")
        return True
    return False


def _recover_arena_final_score(f, ctx) -> bool:
    ui = ctx.get("ui")
    if (
        f.hit("arena_result_score")
        or f.hit("arena_result_classic_score")
        or (ui is not None and callable(getattr(ui, "observe_arena_score", None)) and ui.observe_arena_score())
    ):
        # A complete final score can remain after a stopped return. Navigation
        # only: never create a receipt or count this as a new battle.
        from .combat import BattleFlow

        BattleFlow(f).finish_arena_result()
        f.home("arena")
        f.capture()
        f.require("home")
        f.evidence.append(dict(name="竞技场结算页恢复", kind="navigation", success=True, new_battle=False))
        return True
    return False


def _recover_quiz_weekly(f, ctx) -> bool:
    journal = getattr(f, "journal", None)
    if journal is not None and f.hit("quiz_weekly_reward") and "quiz" in _active_tasks(f):
        from .quiz_weekly import QuizWeeklyFlow

        recovery = QuizWeeklyFlow(f.session, f.recognize, pause=f.pause, now=f.now, journal=journal)
        try:
            recovery.run()
        finally:
            f.evidence.extend(recovery.evidence)
        f.capture()
        f.require("home")
        return True
    return False


def _recover_arena_rank(f, ctx) -> bool:
    journal = getattr(f, "journal", None)
    from . import arena_daily, arena_rank

    rank_recovery = f.hit("arena_rank_modal_title") or f.hit("arena_rank_reward")
    if not rank_recovery and journal is not None and f.hit("arena_rank_page"):
        if "arena" in _active_tasks(f):
            rank_recovery = arena_rank.has_pending(f)
    if not rank_recovery:
        return False
    # A ranking claim can stop before invitation restoration. Its durable marker
    # owns recovery; never infer or replay a claim merely because a modal remains.
    if not arena_rank.has_pending(f) or arena_daily.has_pending(f):
        raise FlowStopped("排名奖励缺少唯一待确认记录，未操作邀请设置。")
    f._arena_menu_call(lambda: arena_rank.claim(f))
    f.home("arena")
    f.capture()
    f.require("home")
    return True


def _recover_3v3_participation_reward(f, ctx) -> bool:
    if not f.hit("3v3_daily_participation_reward"):
        return False
    from .three_v_three_daily_rewards import confirm_participation_reward, reward_safe

    confirm_participation_reward(f, recovering=True)
    f.act("3v3_daily_close", priority_guard=(lambda: reward_safe(f), "safe"))
    f.wait("3v3_daily_lobby", 8)
    f.home("3v3")
    f.capture()
    f.require("home")
    return True


def _recover_village_reward(f, ctx) -> bool:
    if not f.hit("village_reward"):
        return False
    # A failed sweep can leave its reward ahead of invitation restoration.
    # Reuse the full guarded recovery (no new budget reservation or receipt).
    from .resource_actions import ResourceFlow

    recovery = ResourceFlow(f.session, None, f.recognize, pause=f.pause, journal=f.journal)
    try:
        recovery._recover_village_reward()
    finally:
        f.evidence.extend(recovery.evidence)
    f.capture()
    f.require("home")
    return True


def _recover_weekly_prepare_family(f, ctx) -> bool:
    if not (
        f.hit("weekly_prepare_settlement")
        or any(f.hit(n) for n in ("prepare_lobby", "family_main", "family_adventure", "family_home"))
    ):
        return False
    from .pve_modes import PveFlow

    recovery = PveFlow(f.session, f.recognize, pause=f.pause, now=f.now, journal=f.journal)
    try:
        recovery.capture()
        if recovery.hit("weekly_prepare_settlement"):
            recovery.recover_prepare_settlement()
        else:
            recovery.home()
    finally:
        f.evidence.extend(recovery.evidence)
    f.capture()
    f.require("home")
    return True


def _recover_3v3_solo_team(f, ctx) -> bool:
    if not f.hit("3v3_solo_team"):
        return False
    f.home("3v3")
    f.capture()
    f.require("home")
    return True


def _recover_3v3_idle_lobby(f, ctx) -> bool:
    if not f.hit("3v3_lobby"):
        return False
    from .daily_objectives import _season_reward_blocks_lobby

    if (
        f.hit("3v3_daily_lobby")
        and (f.hit("3v3_mode") or f.hit("3v3_daily_closed"))
        and not f.hit("3v3_return_team")
        and not _season_reward_blocks_lobby(f)
    ):
        f.home("3v3")
        f.capture()
        f.require("home")
        return True
    return False


def default_recovery_registry() -> RecoveryRegistry:
    """Build the default priority-ordered recovery registry for InvitationUI."""
    return RecoveryRegistry(
        (
            RecoveryProvider("3v3_result", 10, _recover_3v3_result),
            RecoveryProvider("arena_daily_pending", 20, _recover_arena_daily),
            RecoveryProvider("arena_result_chest", 30, _recover_arena_result_chest),
            RecoveryProvider("arena_final_score", 40, _recover_arena_final_score),
            RecoveryProvider("quiz_weekly_reward", 50, _recover_quiz_weekly),
            RecoveryProvider("arena_rank_pending", 60, _recover_arena_rank),
            RecoveryProvider("3v3_participation_reward", 70, _recover_3v3_participation_reward),
            RecoveryProvider("village_reward", 80, _recover_village_reward),
            RecoveryProvider("weekly_prepare_family", 90, _recover_weekly_prepare_family),
            RecoveryProvider("3v3_solo_team", 100, _recover_3v3_solo_team),
            RecoveryProvider("3v3_idle_lobby", 110, _recover_3v3_idle_lobby),
        )
    )
