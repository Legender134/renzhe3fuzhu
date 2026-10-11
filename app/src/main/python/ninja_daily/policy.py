"""Policy applied after options and again to every callback Context mutation."""
from copy import deepcopy
from .catalog import load_catalog
from .budget import BudgetLedger, TASK_COSTS, resolve_resource_plan, validate_limits
from .gameplay import resolve_gameplay

DENIED = ('使用钥匙召唤', '花费忍币召唤', '给特定好友送饭团', '全部回赠', '赠送包子图片',
          '赠送好友饭团下滑', '确定继续修炼', '点击开始巡逻', '选择额外食物', '选择炭烧牛排',
          '选择肥美羊腿', '选择牛奶', '点击试炼勾玉', '点击一些返回按钮',
          '每日商店entry', '忍币商店识别并点击max', '悬赏商店点击购买确定',
          '神秘商店剩余次数满足', '神秘商店识别到刷新物品列表',
          '神秘商店点击确定刷新', '神秘商店购买确定')
FIXED = {
    # Unknown dialogs must never be acknowledged by generic affirmative OCR.
    'back': {'timeout':15000,'max_hit':12,'on_error':[],
            'next':['[JumpBack]收起悬赏邀请','[JumpBack]处理叉叉弹窗','点击左上角退出',
                     '[JumpBack]关闭地区聊天','主页面检测_back']},
    # Slow negative invitation/popup checks can age this routing frame beyond
    # the gesture deadline. Route only; Maa captures again for the next list.
    # The existing second node re-recognizes the exit instead of reusing its box.
    '点击左上角退出': {'action':{'type':'DoNothing'},'post_wait_freezes':{'time':0},
                      'post_delay':0,'next':['再次点击左上角退出','back'],'on_error':[]},
    '再次点击左上角退出': {'next':['back'],'max_hit':12,'on_error':[]},
    '免费召唤不使用钥匙召唤': {'enabled':True},
    '忍币召唤结束标志': {'enabled':True},
    '确定': {'next':['check好友页面', '[JumpBack]点击空白退出收取饭团页面']},
    '全部收取': {'on_error':['check好友页面','[JumpBack]点击空白退出收取饭团页面']},
    '检测收取饭团红点': {'next':['全部收取']},
    '识别收取饭团': {'next':['检测收取饭团红点','没有收取饭团红点'],'on_error':[]},
    '没有收取饭团红点': {'recognition':{'type':'And','param':{
        'all_of':['check好友页面','识别收取饭团'],'box_index':0}}},
    # Weekly -> daily is a one-way page transition. JumpBack would revisit the
    # weekly router during animation, then wait for a button that has vanished.
    '确认在主页面则点击忍阶_忍阶任务': {'next':['点击下一忍阶_忍阶任务','忍阶任务页面']},
    '点击下一忍阶_忍阶任务': {'next':['领取每周随机道具','没有每周随机道具'],'on_error':[]},
    '每周随机道具确定': {'next':['没有每周随机道具']},
    '没有每周随机道具': {'recognition':{'type':'OCR','param':{
        'roi':[1005,623,251,90],'expected':['下一忍阶']}},'action':{'type':'Click'},
        'next':['忍阶任务页面']},
    '识别战令': {'next':['战令有红点','战令没红点'],'on_error':[]},
    '战令没红点': {'recognition':{'type':'And','param':{
        'all_of':['识别战令','领取战令回到了主页面'],'box_index':0}}},
    '没有好友红点': {'next':['领取饭团回到了主页面','[JumpBack]back']},
    '饭团点击返回': {'next':['领取饭团回到了主页面','[JumpBack]back']},
    '确定碎片': {'next':['小屋取消继续修炼','小屋返回']},
    '小屋修炼entry': {'next':['小屋取消继续修炼','[JumpBack]小屋修炼入口','小屋修炼任务出错']},
    # Only this observed house dialog may expose a cancel action. Both text
    # checks run on one frame, and the returned box belongs to the left cancel.
    '小屋取消继续修炼': {
        'recognition':{'type':'And','param':{'all_of':['小屋继续修炼提示','小屋继续修炼取消字样'],'box_index':1}},
        'action':{'type':'Click','param':{'target':[467,526,4,4]}},
        'post_delay':750,'next':['小屋返回'],
    },
    '小屋继续修炼提示': {'recognition':{'type':'OCR','param':{
        'roi':[420,330,440,85],'expected':['^是否消耗5饭团继续进行修炼[?？]?$'],'threshold':0.8}}},
    '小屋继续修炼取消字样': {'recognition':{'type':'OCR','param':{
        'roi':[420,495,110,70],'expected':['^取消$'],'threshold':0.8}}},
    '收起悬赏邀请': {
        'recognition':{'type':'And','param':{'all_of':[
            '悬赏邀请标题','悬赏邀请来自好友','悬赏邀请白色收起标签','悬赏邀请黑色上箭头'], 'box_index':2}},
        'action':{'type':'Click'},
    },
    '悬赏邀请标题': {'recognition':{'type':'OCR','param':{
        'roi':[480,185,300,55],'expected':['^(?:[AB]级每日悬赏|S级召令悬赏)$'],'threshold':0.8}}},
    '悬赏邀请来自好友': {'recognition':{'type':'OCR','param':{
        'roi':[60,200,170,45],'expected':['^来自好友$'],'threshold':0.8}}},
    '悬赏邀请白色收起标签': {'recognition':{'type':'ColorMatch','param':{
        'roi':[1125,145,115,35],'lower':[[235,235,235]],'upper':[[255,255,255]],'count':1800,'connected':True}}},
    '悬赏邀请黑色上箭头': {'recognition':{'type':'ColorMatch','param':{
        'roi':[1160,155,45,22],'lower':[[0,0,0]],'upper':[[70,70,70]],'count':90,'connected':True}}},
    '试炼进度满了': {'next':['再次检查战令页面']},
    '通灵巡逻任务': {'next':['直接去巡逻']},
    '直接去巡逻': {'timeout':3000,'next':['点击通灵兽'],'on_error':[]},
    '点击通灵兽': {'recognition':{'type':'And','param':{'all_of':['预算_enter_spirit']}}},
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
    if not isinstance(request, dict) or set(request) - {'tasks','options','budgets','daily_budgets','viewport','time_limit_seconds','skip_completed','block_invitations'}:
        raise ValueError('未知请求字段')
    tasks = request.get('tasks')
    if not isinstance(tasks,list) or not tasks or len(tasks)>32 or len(set(tasks)) != len(tasks):
        raise ValueError('任务列表必须非空、唯一且最多32项')
    if any(not isinstance(x,str) for x in tasks): raise ValueError('任务ID必须为字符串')
    for name in ('options','budgets','daily_budgets'):
        if not isinstance(request.get(name,{}),dict): raise ValueError(name+'必须是对象')
    if set(request.get('options',{}))-set(tasks): raise ValueError('选项只允许属于已选择任务')
    budgets=request.get('budgets',{})
    validate_limits(budgets)
    validate_limits(request.get('daily_budgets',{}))
    seconds=request.get('time_limit_seconds',1200)
    if type(seconds) is not int or not 60 <= seconds <= 3600: raise ValueError('时间限制必须为60到3600秒整数')
    if type(request.get('skip_completed',False)) is not bool: raise ValueError('跳过已完成必须为布尔值')
    if type(request.get('block_invitations',False)) is not bool: raise ValueError('运行期间屏蔽邀请必须为布尔值')
    viewport=request.get('viewport')
    if viewport is not None and (not isinstance(viewport,list) or len(viewport)!=4 or any(type(x) is not int for x in viewport)):
        raise ValueError('视口必须为四个整数')
    return deepcopy(request)

def village_reward_recovery(item, reason):
    """Derive a no-spend callback from a failed village budget preflight."""
    if item['id']!='village': raise ValueError('只允许忍村奖励收尾')
    item.update(state='ready',reason=reason,recovery_only=True)
    item['overrides'][item['entry']]={'action':{'type':'Custom','param':{
        'custom_action':'BudgetedResourceFlow',
        'custom_action_param':{'task':'village','recovery_only':True}}},'next':[],'on_error':[]}


def prepare_task(root, task_id, options, budgets, resource_plan=None):
    item=next((x for x in load_catalog(root) if x['id']==task_id),None)
    if item is None: raise ValueError('未知任务：'+task_id)
    if not isinstance(options,dict) or set(options)-set(item['options']): raise ValueError('未知或不允许的任务选项')
    for k,v in options.items():
        if v not in item['options'][k]: raise ValueError('禁止开启资源消费')
    item['overrides']=guard_overrides({})
    if task_id in {'arena','3v3','narrow','treasure','bounty','weekly_summon','weekly_summon_ssplus','weekly_prepare','weekly_abyss'}:
        item['gameplay']=resolve_gameplay(task_id,options)
    if task_id=='bounty' and item['gameplay']['mode'] in ('readonly','public'):
        item['entry']='悬赏试炼entry'
        item['trial']=deepcopy(item['gameplay'])
        item['overrides']['悬赏试炼entry']={'action':{'type':'Custom','param':{
            'custom_action':'DailyTrialFlow','custom_action_param':{'task':'bounty',**item['trial']}}},'next':[],'on_error':[]}
    if task_id in {'arena','3v3','narrow','weekly_summon','weekly_summon_ssplus','weekly_prepare','weekly_abyss'} or (task_id=='bounty' and item['gameplay']['mode']=='public_general') or (task_id=='treasure' and item['gameplay']['mode']=='public'):
        item['entry']='玩法_'+task_id+'entry'
        item['overrides'][item['entry']]={'action':{'type':'Custom','param':{
            'custom_action':'GameplayFlow','custom_action_param':{'task':task_id,**item['gameplay']}}},'next':[],'on_error':[]}
    item['state']='ready' if item['supported'] else 'blocked'
    arena_observation = task_id=='arena' and item.get('gameplay',{}).get('mode')=='objective_progress'
    if task_id in TASK_COSTS and item['state']=='ready' and not arena_observation:
        plan=resource_plan or resolve_resource_plan({task_id:options})
        ledger=BudgetLedger(budgets,plan=plan)
        try: ledger.available(task_id)
        except ValueError as exc:
            if task_id=='village': village_reward_recovery(item,str(exc))
            else: item['state']='skipped'; item['reason']=str(exc)
    if task_id=='shop' and options.get('购买方式','不购买')=='不购买':
        item['state']='skipped'; item['reason']='商店购买默认关闭，未授权商品。'
    elif task_id=='shop' and options.get('购买方式') in ('风锤 ×3（6000忍币）','雷锤 ×3（6000忍币）'):
        sku='shop_wind_hammer' if options['购买方式']=='风锤 ×3（6000忍币）' else 'shop_thunder_hammer'
        item['overrides'][item['entry']]={'action':{'type':'Custom','param':{
            'custom_action':'WindHammerShopFlow','custom_action_param':{
                'task':'shop','sku':sku,'currency':'coins','price':6000,'quantity':3}}},'next':[],'on_error':[]}
    return item
