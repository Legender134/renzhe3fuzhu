"""Run-wide authorization reservations, never claimed as game deductions."""
from copy import deepcopy
import threading

from .gameplay import ARENA_MAX_RUNS, resolve_gameplay

RESOURCES = ('rice', 'buns', 'coins', 'patrol_rations')
_PATROL_ROUTES = {
    '忍村（2小时）': ('patrol_rations', 2, 1, 'patrol_start_2h', 'select_patrol_2h'),
    '忍之谷（4小时）': ('patrol_rations', 4, 1, 'patrol_start_4h', 'select_patrol_4h'),
    '竹叶寨（8小时）': ('patrol_rations', 8, 1, 'patrol_start_8h', 'select_patrol_8h'),
}
_DEFAULT_PLAN = {
    'house_training': ('rice', 5, 1, ('house_continue', 'house_start'), None),
    'village': ('rice', 5, 2, 'village_sweep', None),
    'patrol': _PATROL_ROUTES['忍村（2小时）'],
    'arena': ('rice', 1, 1, 'arena_start', 'select_ordinary_rice'),
}
_SHOP_PLAN = ('coins', 3000, 1, 'shop_d_book', None)
_WIND_SHOP_PLAN = ('coins', 6000, 1, 'shop_wind_hammer', None)
_THUNDER_SHOP_PLAN = ('coins', 6000, 1, 'shop_thunder_hammer', None)
# Compatibility for callers which only need the original default task costs.
TASK_COSTS = {task: spec[:3] for task, spec in {**_DEFAULT_PLAN, 'shop':_SHOP_PLAN}.items()}
RESOURCE_NAMES = {'rice': '饭团', 'buns': '包子', 'coins': '忍币', 'patrol_rations': '特制兵粮丸'}


def resolve_resource_plan(options):
    """Resolve only the closed phone options into trusted runtime settings."""
    if not isinstance(options, dict): raise ValueError('选项必须是对象')
    patrol = options.get('patrol', {})
    village = options.get('village', {})
    arena = options.get('arena', {})
    shop = options.get('shop', {})
    if not isinstance(patrol, dict) or set(patrol)-{'巡逻路线'}: raise ValueError('未知巡逻选项')
    if not isinstance(village, dict) or set(village)-{'最多扫荡次数'}: raise ValueError('未知扫荡选项')
    if not isinstance(shop, dict) or set(shop)-{'购买方式','最多购买件数'}: raise ValueError('未知商店选项')
    route = patrol.get('巡逻路线', '忍村（2小时）')
    if route not in _PATROL_ROUTES: raise ValueError('不支持的巡逻路线')
    sweeps = village.get('最多扫荡次数', '2')
    if sweeps not in ('1', '2'): raise ValueError('扫荡次数只能为1或2')
    result = dict(_DEFAULT_PLAN)
    result['patrol'] = _PATROL_ROUTES[route]
    result['village'] = ('rice', 5, int(sweeps), 'village_sweep', None)
    arena_plan=resolve_gameplay('arena',arena)
    result['arena'] = ('rice', 1, arena_plan['max_runs'], 'arena_start', 'select_ordinary_rice')
    purchase=shop.get('购买方式','不购买'); count=shop.get('最多购买件数','1')
    if purchase not in ('不购买','D级悬赏奖册 ×1（3000忍币）','风锤 ×3（6000忍币）','雷锤 ×3（6000忍币）') or count != '1':
        raise ValueError('不支持的商店选项')
    if purchase != '不购买':
        result['shop']=(_WIND_SHOP_PLAN if purchase=='风锤 ×3（6000忍币）' else
                        _THUNDER_SHOP_PLAN if purchase=='雷锤 ×3（6000忍币）' else _SHOP_PLAN)
    return result


def _validated_plan(plan):
    value = resolve_resource_plan({}) if plan is None else dict(plan)
    if set(value) not in (set(_DEFAULT_PLAN),set(_DEFAULT_PLAN)|{'shop'}): raise ValueError('资源计划不完整')
    allowed = {
        'house_training': {_DEFAULT_PLAN['house_training']},
        'village': {('rice', 5, cap, 'village_sweep', None) for cap in (1, 2)},
        'patrol': set(_PATROL_ROUTES.values()),
        'arena': {('rice', 1, int(cap), 'arena_start', 'select_ordinary_rice') for cap in ARENA_MAX_RUNS},
        'shop': {_SHOP_PLAN,_WIND_SHOP_PLAN,_THUNDER_SHOP_PLAN},
    }
    if any(not isinstance(spec, tuple) or spec not in allowed[task] for task, spec in value.items()):
        raise ValueError('不支持的资源计划')
    return value


def validate_limits(value, exact=False):
    if not isinstance(value, dict) or set(value)-set(RESOURCES):
        raise ValueError('未知预算资源或预算不是对象')
    if exact and set(value) != set(RESOURCES): raise ValueError('预算记录资源不完整')
    if any(type(v) is not int or not 0 <= v <= 1000000 for v in value.values()):
        raise ValueError('预算必须为0到1000000的整数')
    return {key:value.get(key,0) for key in RESOURCES}


class BudgetLedger:
    def __init__(self, limits, reserve_callback=None, plan=None):
        self._limits = validate_limits(limits)
        self._plan = _validated_plan(plan)
        self._reserved = dict.fromkeys(RESOURCES,0)
        self._actions = []
        self._reserve_callback = reserve_callback
        self._lock = threading.Lock()
        self._last_snapshot = self._build_snapshot_locked()

    def _build_snapshot_locked(self):
        return dict(limits=deepcopy(self._limits),reserved=deepcopy(self._reserved),
                    remaining={k:self._limits[k]-self._reserved[k] for k in RESOURCES},
                    actions=deepcopy(self._actions))

    def _check(self, task, resource, amount):
        if task not in self._plan or (resource, amount) != self._plan[task][:2] or type(amount) is not int:
            raise ValueError('不支持的资源消费或费用')
        if sum(x['task']==task for x in self._actions) >= self._plan[task][2]:
            raise ValueError('已达到本项消费尝试次数上限')
        if self._limits[resource]-self._reserved[resource] < amount:
            raise ValueError(RESOURCE_NAMES[resource]+'剩余预算不足，已跳过；尚未发出消费手势。')

    def available(self, task):
        with self._lock:
            if task not in self._plan: raise ValueError('不支持的资源消费或费用')
            self._check(task, *self._plan[task][:2])

    def task_plan(self, task):
        with self._lock:
            if task not in self._plan: raise ValueError('不支持的资源消费或费用')
            return self._plan[task]

    def reserve(self, task, resource, amount):
        with self._lock:
            self._check(task, resource, amount)
            if self._reserve_callback:
                self._reserve_callback(task, resource, amount)
            self._reserved[resource] += amount
            self._actions.append(dict(task=task,resource=resource,amount=amount))
            self._last_snapshot = self._build_snapshot_locked()

    def snapshot(self):
        with self._lock:
            return self._build_snapshot_locked()

    def try_snapshot(self):
        if self._lock.acquire(blocking=False):
            try:
                return self._build_snapshot_locked()
            finally:
                self._lock.release()
        return deepcopy(self._last_snapshot)


def retry_remaining(request, report):
    """Validate the complete reservation history before granting a smaller retry."""
    value = report.get('budget')
    if not isinstance(value,dict) or set(value) != {'limits','reserved','remaining','actions'}:
        raise ValueError('资源任务缺少完整预算报告，拒绝恢复原额度')
    limits, reserved, remaining = [validate_limits(value.get(k),exact=True) for k in ('limits','reserved','remaining')]
    if limits != validate_limits(request.get('budgets',{})):
        raise ValueError('预算报告与原请求上限不一致')
    if any(reserved[k]+remaining[k]!=limits[k] for k in RESOURCES):
        raise ValueError('预算余额不单调或预留记录不一致')
    actions = value['actions']
    if not isinstance(actions,list): raise ValueError('预算动作记录缺失')
    check = BudgetLedger(limits, plan=resolve_resource_plan(request.get('options',{})))
    for action in actions:
        if not isinstance(action,dict) or set(action)!= {'task','resource','amount'} or action['task'] not in request['tasks']:
            raise ValueError('预算动作记录无效')
        check.reserve(action['task'],action['resource'],action['amount'])
    if check.snapshot() != value: raise ValueError('预算动作与余额不一致')
    return remaining
