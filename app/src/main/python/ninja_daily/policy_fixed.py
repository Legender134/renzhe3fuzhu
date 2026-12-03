"""Pure stdlib shared data for fixed upstream policy overrides (zero runtime imports).

Imported by both ``ninja_daily.policy`` (at Android/Python runtime) and
``scripts/gameplay_graphs.py`` (at build/curation time without AST scraping).
"""

DENIED = (
    '使用钥匙召唤', '花费忍币召唤', '给特定好友送饭团', '全部回赠', '赠送包子图片',
    '赠送好友饭团下滑', '确定继续修炼', '点击开始巡逻', '选择额外食物', '选择炭烧牛排',
    '选择肥美羊腿', '选择牛奶', '点击试炼勾玉', '点击一些返回按钮',
    '每日商店entry', '忍币商店识别并点击max', '悬赏商店点击购买确定',
    '神秘商店剩余次数满足', '神秘商店识别到刷新物品列表',
    '神秘商店点击确定刷新', '神秘商店购买确定',
)

FIXED = {
    # Unknown dialogs must never be acknowledged by generic affirmative OCR.
    'back': {'timeout': 15000, 'max_hit': 12, 'on_error': [],
             'next': ['[JumpBack]收起悬赏邀请', '[JumpBack]处理叉叉弹窗', '点击左上角退出',
                      '[JumpBack]关闭地区聊天', '主页面检测_back']},
    # Slow negative invitation/popup checks can age this routing frame beyond
    # the gesture deadline. Route only; Maa captures again for the next list.
    # The existing second node re-recognizes the exit instead of reusing its box.
    '点击左上角退出': {'action': {'type': 'DoNothing'}, 'post_wait_freezes': {'time': 0},
                 'post_delay': 0, 'next': ['再次点击左上角退出', 'back'], 'on_error': []},
    '再次点击左上角退出': {'next': ['back'], 'max_hit': 12, 'on_error': []},
    '免费召唤不使用钥匙召唤': {'enabled': True},
    '忍币召唤结束标志': {'enabled': True},
    '确定': {'next': ['check好友页面', '[JumpBack]点击空白退出收取饭团页面']},
    '全部收取': {'on_error': ['check好友页面', '[JumpBack]点击空白退出收取饭团页面']},
    '检测收取饭团红点': {'next': ['全部收取']},
    '识别收取饭团': {'next': ['检测收取饭团红点', '没有收取饭团红点'], 'on_error': []},
    '没有收取饭团红点': {'recognition': {'type': 'And', 'param': {
        'all_of': ['check好友页面', '识别收取饭团'], 'box_index': 0}}},
    # Weekly -> daily is a one-way page transition. JumpBack would revisit the
    # weekly router during animation, then wait for a button that has vanished.
    '确认在主页面则点击忍阶_忍阶任务': {'next': ['点击下一忍阶_忍阶任务', '忍阶任务页面']},
    '点击下一忍阶_忍阶任务': {'next': ['领取每周随机道具', '没有每周随机道具'], 'on_error': []},
    '每周随机道具确定': {'next': ['没有每周随机道具']},
    '没有每周随机道具': {'recognition': {'type': 'OCR', 'param': {
        'roi': [1005, 623, 251, 90], 'expected': ['下一忍阶']}}, 'action': {'type': 'Click'},
        'next': ['忍阶任务页面']},
    '识别战令': {'next': ['战令有红点', '战令没红点'], 'on_error': []},
    '战令没红点': {'recognition': {'type': 'And', 'param': {
        'all_of': ['识别战令', '领取战令回到了主页面'], 'box_index': 0}}},
    '没有好友红点': {'next': ['领取饭团回到了主页面', '[JumpBack]back']},
    '饭团点击返回': {'next': ['领取饭团回到了主页面', '[JumpBack]back']},
    '确定碎片': {'next': ['小屋取消继续修炼', '小屋返回']},
    '小屋修炼entry': {'next': ['小屋取消继续修炼', '[JumpBack]小屋修炼入口', '小屋修炼任务出错']},
    # Only this observed house dialog may expose a cancel action. Both text
    # checks run on one frame, and the returned box belongs to the left cancel.
    '小屋取消继续修炼': {
        'recognition': {'type': 'And', 'param': {'all_of': ['小屋继续修炼提示', '小屋继续修炼取消字样'], 'box_index': 1}},
        'action': {'type': 'Click', 'param': {'target': [467, 526, 4, 4]}},
        'post_delay': 750, 'next': ['小屋返回'],
    },
    '小屋继续修炼提示': {'recognition': {'type': 'OCR', 'param': {
        'roi': [420, 330, 440, 85], 'expected': ['^是否消耗5饭团继续进行修炼[?？]?$'], 'threshold': 0.8}}},
    '小屋继续修炼取消字样': {'recognition': {'type': 'OCR', 'param': {
        'roi': [420, 495, 110, 70], 'expected': ['^取消$'], 'threshold': 0.8}}},
    '收起悬赏邀请': {
        'recognition': {'type': 'And', 'param': {'all_of': [
            '悬赏邀请标题', '悬赏邀请来自好友', '悬赏邀请白色收起标签', '悬赏邀请黑色上箭头'], 'box_index': 2}},
        'action': {'type': 'Click'},
    },
    '悬赏邀请标题': {'recognition': {'type': 'OCR', 'param': {
        'roi': [480, 185, 300, 55], 'expected': ['^(?:[AB]级每日悬赏|S级召令悬赏)$'], 'threshold': 0.8}}},
    '悬赏邀请来自好友': {'recognition': {'type': 'OCR', 'param': {
        'roi': [60, 200, 170, 45], 'expected': ['^来自好友$'], 'threshold': 0.8}}},
    '悬赏邀请白色收起标签': {'recognition': {'type': 'ColorMatch', 'param': {
        'roi': [1125, 145, 115, 35], 'lower': [[235, 235, 235]], 'upper': [[255, 255, 255]], 'count': 1800, 'connected': True}}},
    '悬赏邀请黑色上箭头': {'recognition': {'type': 'ColorMatch', 'param': {
        'roi': [1160, 155, 45, 22], 'lower': [[0, 0, 0]], 'upper': [[70, 70, 70]], 'count': 90, 'connected': True}}},
    '试炼进度满了': {'next': ['再次检查战令页面']},
    '通灵巡逻任务': {'next': ['直接去巡逻']},
    '直接去巡逻': {'timeout': 3000, 'next': ['点击通灵兽'], 'on_error': []},
    '点击通灵兽': {'recognition': {'type': 'And', 'param': {'all_of': ['预算_enter_spirit']}}},
    '通灵兽巡逻页面': {'next': ['领取巡逻奖励', '还在巡逻', '忍阶巡逻完成退出']},
    '退出巡逻页面再次运行': {'next': ['通灵巡逻完成回到主页面']},
    '领取奖励entry': {'next': ['[JumpBack]领取奖励_领取邮件', '[JumpBack]领取奖励_忍阶任务',
                            '[JumpBack]领取奖励_领取战令', '领取奖励结束']},
}
