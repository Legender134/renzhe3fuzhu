"""Closed user options and trusted callback plans for bounded gameplay."""
from copy import deepcopy


MAX_RUNS = ("1", "2", "3")
SUMMON_S_MAX_RUNS = (*MAX_RUNS, "4", "5", "6", "7")
ARENA_MAX_RUNS = (*MAX_RUNS, "5", "10")
PREPARE_MAX_RUNS = (*MAX_RUNS, "10", "30")
WAIT_SECONDS = ("60", "30", "120")
THREE_V_THREE_WAIT_SECONDS = (*WAIT_SECONDS, "180", "300")
THREE_V_THREE_MAPS = ("樱之谷", "暗之狱", "鸦之巢", "雾隐湖", "炎之窟")
BEGINNER_3V3_MAPS = THREE_V_THREE_MAPS
# S29 official rotation replaces difficult 暗之狱 with 炎之窟. Beginner
# 炎之窟 is independently observed on this account; no other tiers are enabled.
DIFFICULT_3V3_MAPS = ("樱之谷", "炎之窟", "鸦之巢", "雾隐湖")

_OPTIONS = {
    "arena": {"任务目标": ["完成配置局数", "推进周常挑战"],
              "最多完成局数": list(ARENA_MAX_RUNS)},
    "3v3": {"难度": ["新手", "困难四图"],
             "最多完成局数": list(MAX_RUNS), "匹配等待秒数": list(THREE_V_THREE_WAIT_SECONDS)},
    "narrow": {"最多完成局数": list(MAX_RUNS), "匹配等待秒数": list(WAIT_SECONDS)},
    "treasure": {
        "执行方式": ["只检查入口", "加入公开队伍（实验）"],
        "最多完成局数": list(MAX_RUNS),
        "等待队伍秒数": list(WAIT_SECONDS),
    },
    "bounty": {
        "执行方式": ["只检查次数", "公开队伍试运行", "加入公开队伍（实验）"],
        "最多完成局数": ["1", "2", "3", "4"],
        "等待队伍秒数": list(WAIT_SECONDS),
    },
    "weekly_summon": {
        "召令等级": ["S"],
        "最多完成局数": list(SUMMON_S_MAX_RUNS),
        "等待队伍秒数": list(WAIT_SECONDS),
    },
    "weekly_summon_ssplus": {"召令等级": ["SS+"], "最多完成局数": list(MAX_RUNS), "等待队伍秒数": list(WAIT_SECONDS)},
    "weekly_prepare": {"最多完成局数": list(PREPARE_MAX_RUNS)},
    "weekly_abyss": {"最多完成局数": list(MAX_RUNS), "等待队伍秒数": list(WAIT_SECONDS)},
}


def catalog_options(task):
    return deepcopy(_OPTIONS.get(task, {}))


def resolve_gameplay(task, options):
    if task not in _OPTIONS:
        raise ValueError("未知玩法")
    allowed = _OPTIONS[task]
    if not isinstance(options, dict) or set(options) - set(allowed):
        raise ValueError("未知玩法选项")
    for name, value in options.items():
        if value not in allowed[name]:
            raise ValueError("不支持的玩法选项")

    max_runs = int(options.get("最多完成局数", "1"))
    if task == "arena":
        mode = "objective_progress" if options.get("任务目标") == "推进周常挑战" else "bounded_basic"
        return {"mode": mode, "max_runs": max_runs}
    if task == "weekly_prepare":
        return {"mode": "bounded_basic", "max_runs": max_runs}

    wait_name = "匹配等待秒数" if task in ("3v3", "narrow") else "等待队伍秒数"
    result = {"mode": "public", "max_runs": max_runs,
              "room_wait_seconds": int(options.get(wait_name, "60"))}
    if task == "3v3":
        selected = options.get("难度", "新手")
        result.update(mode="beginner_public" if selected == "新手" else "difficult_public",
                      maps=list(BEGINNER_3V3_MAPS if selected == "新手" else DIFFICULT_3V3_MAPS))
    elif task == "treasure":
        result["mode"] = "readonly" if options.get("执行方式", "只检查入口") == "只检查入口" else "public"
    elif task == "bounty":
        selected=options.get("执行方式", "只检查次数")
        result["mode"] = {"只检查次数":"readonly", "公开队伍试运行":"public",
                          "加入公开队伍（实验）":"public_general"}[selected]
    elif task in ("weekly_summon", "weekly_summon_ssplus"):
        result["grade"] = "S" if task == "weekly_summon" else "SS+"
    return result


def validate_callback_plan(value):
    if not isinstance(value, dict) or not isinstance(value.get("task"), str):
        raise ValueError("玩法回调参数无效")
    task = value["task"]
    params = {key: deepcopy(item) for key, item in value.items() if key != "task"}
    if task not in _OPTIONS:
        raise ValueError("玩法回调参数无效")

    keys = {"mode", "max_runs"}
    if task not in ("arena", "weekly_prepare"):
        keys.add("room_wait_seconds")
    if task == "3v3": keys.add("maps")
    if task in ("weekly_summon", "weekly_summon_ssplus"): keys.add("grade")
    modes = {
        "arena": {"bounded_basic", "objective_progress"}, "weekly_prepare": {"bounded_basic"},
        "3v3": {"beginner_public", "difficult_public"}, "treasure": {"readonly", "public"},
        "bounty": {"readonly", "public", "public_general"}, "narrow": {"public"},
        "weekly_summon": {"public"}, "weekly_summon_ssplus": {"public"}, "weekly_abyss": {"public"},
    }
    valid = (set(params) == keys and params.get("mode") in modes[task] and
             type(params.get("max_runs")) is int and
             params["max_runs"] in tuple(int(value) for value in _OPTIONS[task]["最多完成局数"]))
    if "room_wait_seconds" in keys:
        waits = THREE_V_THREE_WAIT_SECONDS if task == "3v3" else WAIT_SECONDS
        valid = (valid and type(params.get("room_wait_seconds")) is int and
                 params["room_wait_seconds"] in tuple(int(value) for value in waits))
    if task == "3v3":
        expected_maps = BEGINNER_3V3_MAPS if params.get("mode") == "beginner_public" else DIFFICULT_3V3_MAPS
        valid = valid and params.get("maps") == list(expected_maps)
    if task in ("weekly_summon", "weekly_summon_ssplus"):
        valid = valid and params.get("grade") == ("S" if task == "weekly_summon" else "SS+")
    if not valid:
        raise ValueError("玩法回调参数无效")
    return {"task": task, **params}
