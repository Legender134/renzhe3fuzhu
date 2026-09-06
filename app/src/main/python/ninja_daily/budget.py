"""Run-wide authorization reservations, never claimed as game deductions."""
from copy import deepcopy
import threading

RESOURCES = ('rice', 'buns', 'coins', 'patrol_rations')
TASK_COSTS = {'house_training': ('rice', 5, 1), 'village': ('rice', 5, 2),
              'patrol': ('patrol_rations', 2, 1)}
RESOURCE_NAMES = {'rice': '饭团', 'buns': '包子', 'coins': '忍币', 'patrol_rations': '特制兵粮丸'}


def validate_limits(value, exact=False):
    if not isinstance(value, dict) or set(value)-set(RESOURCES):
        raise ValueError('未知预算资源或预算不是对象')
    if exact and set(value) != set(RESOURCES): raise ValueError('预算记录资源不完整')
    if any(type(v) is not int or not 0 <= v <= 1000000 for v in value.values()):
        raise ValueError('预算必须为0到1000000的整数')
    return {key:value.get(key,0) for key in RESOURCES}


class BudgetLedger:
    def __init__(self, limits, reserve_callback=None):
        self._limits = validate_limits(limits)
        self._reserved = dict.fromkeys(RESOURCES,0)
        self._actions = []
        self._reserve_callback = reserve_callback
        self._lock = threading.Lock()

    def _check(self, task, resource, amount):
        if task not in TASK_COSTS or (resource, amount) != TASK_COSTS[task][:2] or type(amount) is not int:
            raise ValueError('不支持的资源消费或费用')
        if sum(x['task']==task for x in self._actions) >= TASK_COSTS[task][2]:
            raise ValueError('已达到本项消费尝试次数上限')
        if self._limits[resource]-self._reserved[resource] < amount:
            raise ValueError(RESOURCE_NAMES[resource]+'剩余预算不足，已跳过；尚未发出消费手势。')

    def available(self, task):
        with self._lock:
            self._check(task, *TASK_COSTS[task][:2])

    def reserve(self, task, resource, amount):
        with self._lock:
            self._check(task, resource, amount)
            if self._reserve_callback:
                self._reserve_callback(task, resource, amount)
            self._reserved[resource] += amount
            self._actions.append(dict(task=task,resource=resource,amount=amount))

    def snapshot(self):
        with self._lock:
            return dict(limits=deepcopy(self._limits),reserved=deepcopy(self._reserved),
                        remaining={k:self._limits[k]-self._reserved[k] for k in RESOURCES},
                        actions=deepcopy(self._actions))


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
    check = BudgetLedger(limits)
    for action in actions:
        if not isinstance(action,dict) or set(action)!= {'task','resource','amount'} or action['task'] not in request['tasks']:
            raise ValueError('预算动作记录无效')
        check.reserve(action['task'],action['resource'],action['amount'])
    if check.snapshot() != value: raise ValueError('预算动作与余额不一致')
    return remaining
