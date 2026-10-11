"""Build an explicit retry request from one completed run."""
from copy import deepcopy

from .policy import validate_request
from .budget import TASK_COSTS, retry_remaining


_REPORT_STATES = {
    'completed', 'checked_unverified', 'failed', 'stopped',
    'blocked', 'unsupported', 'skipped',
}


def _retry_budgets(request, report):
    if set(request['tasks']) & set(TASK_COSTS) or 'budget' in report:
        return retry_remaining(request,report)
    return deepcopy(request.get('budgets')) if 'budgets' in request else None


def retry_request(request, report):
    request = validate_request(request)
    if not isinstance(report, dict) or not isinstance(report.get('results'), list):
        raise ValueError('运行报告缺少结果列表')

    rows = report['results']
    by_id = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('id'), str):
            raise ValueError('运行报告包含无效任务结果')
        id_ = row['id']
        if id_ in by_id:
            raise ValueError('运行报告包含重复任务结果')
        state = row.get('state')
        if state not in _REPORT_STATES:
            raise ValueError('运行报告包含未知任务状态')
        marker = row.get('unstarted', False)
        if type(marker) is not bool or (marker and state != 'skipped'):
            raise ValueError('运行报告包含无效未开始标记')
        by_id[id_] = row

    if len(rows) != len(request['tasks']) or set(by_id) != set(request['tasks']):
        raise ValueError('运行报告与原请求任务不匹配')

    selected = [id_ for id_ in request['tasks']
                if by_id[id_]['state'] in ('failed', 'stopped') or by_id[id_].get('unstarted') is True]
    if not selected:
        return None

    budgets = _retry_budgets(request, report)
    actions=report.get('budget',{}).get('actions',[])
    if any(isinstance(action,dict) and action.get('task')=='shop' for action in actions):
        selected=[id_ for id_ in selected if id_!='shop']
    if not selected:
        return None

    result = {'tasks': selected}
    if 'options' in request:
        result['options'] = {id_: deepcopy(options) for id_, options in request['options'].items() if id_ in selected}
    if budgets is not None:
        result['budgets'] = budgets
    if 'viewport' in request:
        result['viewport'] = deepcopy(request['viewport'])
    for name in ('daily_budgets','time_limit_seconds','skip_completed','block_invitations'):
        if name in request: result[name]=deepcopy(request[name])
    return validate_request(result)
