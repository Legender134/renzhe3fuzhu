import json
from pathlib import Path

IDS = ['launch', 'patrol', 'arena', 'rice', 'house', 'village', 'shop',
       'summon', 'bounty', 'narrow', '3v3', 'rewards', 'close']
SUPPORTED = {'house_training', 'village', 'patrol', 'launch', 'quiz', 'rice', 'house', 'summon', 'rewards', 'mail', 'rank', 'battle_pass', 'patrol_rewards', 'bounty', 'treasure'}
EMULATOR_SCOPE = {
    'rice':'已实测领取及无奖励重复检查，均返回主页。',
    'house':'已实测领奖及已领后重复检查；取消继续修炼仅记录帧验证。',
    'summon':'已实测免费炼化、白银首次免费及领取后重复检查。',
    'mail':'已实测进入、一键领取与重复返回；没有本次领奖确认。',
    'rank':'已实测每周道具、日常领奖及无奖励重复检查返回。',
    'battle_pass':'已实测每日试炼领取及无奖励重复检查返回。',
    'patrol_rewards':'已实测无已完成巡逻时返回；实际巡逻领奖尚无样本。',
    'rewards':'已在全部ADB断开时检查邮件、忍阶、战令并返回；本次无新领奖确认。',
    'treasure':'MuMu 实测扫描集会所两端 6 个入口后未识别到藏宝图入口并返回主页；仅验证有限入口检查，不支持藏宝图战斗。',
}
REASONS = {
    'launch': '仅处理当前已登录官服账号、普通登录和已知签到上排；下排及活动签到暂不支持，未知弹窗停止。',
    'quiz': '离线题库精确匹配老板娘问答；未知或歧义题目停止，不猜题。',
    'patrol': '仅忍村/2小时路线，最多开始1次，消耗2特制兵粮丸，不加额外食物；预算默认0。实际消费尚未验证。',
    'arena': '暂不支持自动跑酷和复活；老板娘问答可单独运行。',
    'village': '仅当前已解锁且已选关卡，最多扫荡2次，每次5饭团；不解锁、不战斗，预算默认0。实际消费尚未验证。',
    'house_training': '当前忍者最多开始或继续修炼1次，消耗5饭团；预算默认0。实际消费尚未验证。',
    'shop': '暂不支持自动购买，请手动挑选物品。',
    'bounty': '默认只读检查次数；公开试运行仅限剑心·卫鲤、A刀疤蝠Lv80及每局一次50毫秒大招尝试。',
    'treasure': '只做集会所藏宝图入口有限检查并人工接管；不使用自有地图，战斗不支持。',
    'narrow': '暂不支持接力，存在消耗勾玉的风险。',
    '3v3': '暂不支持自动匹配和组队。',
    'close': '请自行退出游戏。',
}

def load_catalog(root):
    root = Path(root)
    source = json.loads((root / 'daily.json').read_text('utf-8'))
    result = []
    for id_, upstream in zip(IDS, source['task']):
        result.append(_item(id_, upstream['name'], upstream['entry'], True, upstream.get('option', [])))
        if id_=='patrol': result[-1].update(name='派通灵兽巡逻',entry='预算巡逻entry')
        if id_=='village': result[-1].update(name='忍村扫荡',entry='预算扫荡entry')
        if id_=='house':
            result[-1]['name']='小屋修炼（仅领取已完成奖励）'
            result[-1]['reason']='本项目仅领取已完成修炼奖励；如需开始或继续，请另选“小屋继续修炼”并设置饭团上限。'
    for id_, name, entry in [('mail','领取邮件','领取邮件entry'), ('rank','忍阶奖励','忍阶任务entry'),
                             ('battle_pass','战令免费奖励','领取战令entry'),
                             ('patrol_rewards','领取已完成巡逻奖励','通灵巡逻entry'),
                             ('quiz','老板娘问答','老板娘问答entry'),
                             ('house_training','小屋继续修炼','预算修炼entry'),
                             ('treasure','藏宝图入口检查','藏宝图试炼entry')]:
        result.append(_item(id_, name, entry, False, []))
    return result

def _item(id_, name, entry, daily, upstream_options):
    return dict(id=id_, name=name, entry=entry, daily=daily, supported=id_ in SUPPORTED,
                reason=REASONS.get(id_, '仅领取免费奖励；尚未完成手机验证。'),
                imported=True, requires_budget=id_ in {'house_training','village','patrol'}, emulator_verified=id_ in EMULATOR_SCOPE, phone_verified=False,
                verification_scope=EMULATOR_SCOPE.get(id_,''),
                upstream_options=upstream_options,
                options=({'忍币召唤白银武库':['No']} if id_ == 'summon' else
                         {'执行方式':['只检查次数','公开队伍试运行'],
                          '最多完成局数':['1','2','3','4'],
                          '等待队伍秒数':['60','30','120']} if id_=='bounty' else {}))
