"""Policy applied after options and again to every callback Context mutation."""
from copy import deepcopy
from .catalog import load_catalog

DENIED = ('使用钥匙召唤', '花费忍币召唤', '给特定好友送饭团', '全部回赠', '赠送包子图片',
          '赠送好友饭团下滑', '确定继续修炼', '点击开始巡逻', '选择额外食物', '选择炭烧牛排',
          '选择肥美羊腿', '选择牛奶', '点击试炼勾玉', '点击一些返回按钮')
FIXED = {
    # Unknown dialogs must never be acknowledged by generic affirmative OCR.
    'back': {'next':['[JumpBack]处理叉叉弹窗','点击左上角退出',
                     '[JumpBack]关闭地区聊天','主页面检测_back']},
    '点击左上角退出': {'next':['再次点击左上角退出','主页面检测_back','back']},
    '再次点击左上角退出': {'next':['主页面检测_back','back']},
    '免费召唤不使用钥匙召唤': {'enabled':True},
    '忍币召唤结束标志': {'enabled':True},
    '确定': {'next':['check好友页面', '[JumpBack]点击空白退出收取饭团页面']},
    '全部收取': {'on_error':['check好友页面','[JumpBack]点击空白退出收取饭团页面']},
    '检测收取饭团红点': {'next':['全部收取']},
    '确定碎片': {'next':['小屋返回']},
    '试炼进度满了': {'next':['再次检查战令页面']},
    '通灵巡逻任务': {'next':['直接去巡逻']},
    '通灵兽巡逻页面': {'next':['领取巡逻奖励','还在巡逻','忍阶巡逻完成退出']},
    '退出巡逻页面再次运行': {'next':['通灵巡逻完成回到主页面']},
    '领取奖励entry': {'next':['[JumpBack]领取奖励_领取邮件','[JumpBack]领取奖励_忍阶任务',
                            '[JumpBack]领取奖励_领取战令','领取奖励结束']},
}

def guard_overrides(value):
    result = deepcopy(value)
    for name, fields in FIXED.items():
        result.setdefault(name, {}).update(deepcopy(fields))
    for name in DENIED:
        result.setdefault(name, {}).update(enabled=False)
    return result

def validate_request(request):
    if not isinstance(request, dict) or set(request) - {'tasks','options','budgets','viewport'}:
        raise ValueError('未知请求字段')
    tasks = request.get('tasks')
    if not isinstance(tasks,list) or not tasks or len(tasks)>17 or len(set(tasks)) != len(tasks):
        raise ValueError('任务列表必须非空、唯一且最多17项')
    if any(not isinstance(x,str) for x in tasks): raise ValueError('任务ID必须为字符串')
    for name in ('options','budgets'):
        if not isinstance(request.get(name,{}),dict): raise ValueError(name+'必须是对象')
    if set(request.get('options',{}))-set(tasks): raise ValueError('选项只允许属于已选择任务')
    budgets=request.get('budgets',{})
    if set(budgets)-{'rice','buns','coins'}: raise ValueError('未知预算资源')
    if any(type(v) is not int or v<0 or v>1000000 for v in budgets.values()): raise ValueError('预算必须为非负整数')
    viewport=request.get('viewport')
    if viewport is not None and (not isinstance(viewport,list) or len(viewport)!=4 or any(type(x) is not int for x in viewport)):
        raise ValueError('视口必须为四个整数')
    return deepcopy(request)

def prepare_task(root, task_id, options, budgets):
    item=next((x for x in load_catalog(root) if x['id']==task_id),None)
    if item is None: raise ValueError('未知任务：'+task_id)
    if not isinstance(options,dict) or set(options)-set(item['options']): raise ValueError('未知或不允许的任务选项')
    for k,v in options.items():
        if v not in item['options'][k]: raise ValueError('禁止开启资源消费')
    item['overrides']=guard_overrides({})
    item['state']='ready' if item['supported'] else 'blocked'
    if task_id in {'patrol','village','shop'} and budgets.get({'patrol':'rice','village':'buns','shop':'coins'}[task_id],0)==0:
        item['state']='skipped'; item['reason']='资源预算为0；未执行消费路径。'
    return item
