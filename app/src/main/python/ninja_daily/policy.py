"""Policy applied after options and again to every callback Context mutation."""
from copy import deepcopy
from .catalog import load_catalog
from .budget import BudgetLedger, TASK_COSTS, resolve_resource_plan, validate_limits
from .gameplay import resolve_gameplay
from .policy_fixed import DENIED, FIXED


def guard_overrides(value):
    result = deepcopy(value)
    for name, fields in FIXED.items():
        result.setdefault(name, {}).update(deepcopy(fields))
    for name in DENIED:
        result.setdefault(name, {}).update(enabled=False)
    return result


def validate_request(request):
    if not isinstance(request, dict) or set(request) - {'tasks', 'options', 'budgets', 'daily_budgets', 'viewport', 'time_limit_seconds', 'skip_completed', 'block_invitations'}:
        raise ValueError('未知请求字段')
    tasks = request.get('tasks')
    if not isinstance(tasks, list) or not tasks or len(tasks) > 32 or len(set(tasks)) != len(tasks):
        raise ValueError('任务列表必须非空、唯一且最多32项')
    if any(not isinstance(x, str) for x in tasks): raise ValueError('任务ID必须为字符串')
    for name in ('options', 'budgets', 'daily_budgets'):
        if not isinstance(request.get(name, {}), dict): raise ValueError(name + '必须是对象')
    if set(request.get('options', {})) - set(tasks): raise ValueError('选项只允许属于已选择任务')
    budgets = request.get('budgets', {})
    validate_limits(budgets)
    validate_limits(request.get('daily_budgets', {}))
    seconds = request.get('time_limit_seconds', 1200)
    if type(seconds) is not int or not 60 <= seconds <= 3600: raise ValueError('时间限制必须为60到3600秒整数')
    if type(request.get('skip_completed', False)) is not bool: raise ValueError('跳过已完成必须为布尔值')
    if type(request.get('block_invitations', False)) is not bool: raise ValueError('运行期间屏蔽邀请必须为布尔值')
    viewport = request.get('viewport')
    if viewport is not None and (not isinstance(viewport, list) or len(viewport) != 4 or any(type(x) is not int for x in viewport)):
        raise ValueError('视口必须为四个整数')
    return deepcopy(request)


def village_reward_recovery(item, reason):
    """Derive a no-spend callback from a failed village budget preflight."""
    if item['id'] != 'village': raise ValueError('只允许忍村奖励收尾')
    item.update(state='ready', reason=reason, recovery_only=True)
    item['overrides'][item['entry']] = {'action': {'type': 'Custom', 'param': {
        'custom_action': 'BudgetedResourceFlow',
        'custom_action_param': {'task': 'village', 'recovery_only': True}}}, 'next': [], 'on_error': []}


def prepare_task(root, task_id, options, budgets, resource_plan=None):
    item = next((x for x in load_catalog(root) if x['id'] == task_id), None)
    if item is None: raise ValueError('未知任务：' + task_id)
    if not isinstance(options, dict) or set(options) - set(item['options']): raise ValueError('未知或不允许的任务选项')
    for k, v in options.items():
        if v not in item['options'][k]: raise ValueError('禁止开启资源消费')
    item['overrides'] = guard_overrides({})
    if task_id in {'arena', '3v3', 'narrow', 'treasure', 'bounty', 'weekly_summon', 'weekly_summon_ssplus', 'weekly_prepare', 'weekly_abyss'}:
        item['gameplay'] = resolve_gameplay(task_id, options)
    if task_id == 'bounty' and item['gameplay']['mode'] in ('readonly', 'public'):
        item['entry'] = '悬赏试炼entry'
        item['trial'] = deepcopy(item['gameplay'])
        item['overrides']['悬赏试炼entry'] = {'action': {'type': 'Custom', 'param': {
            'custom_action': 'DailyTrialFlow', 'custom_action_param': {'task': 'bounty', **item['trial']}}}, 'next': [], 'on_error': []}
    if task_id in {'arena', '3v3', 'narrow', 'weekly_summon', 'weekly_summon_ssplus', 'weekly_prepare', 'weekly_abyss'} or (task_id == 'bounty' and item['gameplay']['mode'] == 'public_general') or (task_id == 'treasure' and item['gameplay']['mode'] == 'public'):
        item['entry'] = '玩法_' + task_id + 'entry'
        item['overrides'][item['entry']] = {'action': {'type': 'Custom', 'param': {
            'custom_action': 'GameplayFlow', 'custom_action_param': {'task': task_id, **item['gameplay']}}}, 'next': [], 'on_error': []}
    item['state'] = 'ready' if item['supported'] else 'blocked'
    arena_observation = task_id == 'arena' and item.get('gameplay', {}).get('mode') == 'objective_progress'
    if task_id in TASK_COSTS and item['state'] == 'ready' and not arena_observation:
        plan = resource_plan or resolve_resource_plan({task_id: options})
        ledger = BudgetLedger(budgets, plan=plan)
        try: ledger.available(task_id)
        except ValueError as exc:
            if task_id == 'village': village_reward_recovery(item, str(exc))
            else: item['state'] = 'skipped'; item['reason'] = str(exc)
    if task_id == 'shop' and options.get('购买方式', '不购买') == '不购买':
        item['state'] = 'skipped'; item['reason'] = '商店购买默认关闭，未授权商品。'
    elif task_id == 'shop' and options.get('购买方式') in ('风锤 ×3（6000忍币）', '雷锤 ×3（6000忍币）'):
        sku = 'shop_wind_hammer' if options['购买方式'] == '风锤 ×3（6000忍币）' else 'shop_thunder_hammer'
        item['overrides'][item['entry']] = {'action': {'type': 'Custom', 'param': {
            'custom_action': 'WindHammerShopFlow', 'custom_action_param': {
                'task': 'shop', 'sku': sku, 'currency': 'coins', 'price': 6000, 'quantity': 3}}}, 'next': [], 'on_error': []}
    return item
