import json
from pathlib import Path

IDS = ['launch', 'patrol', 'arena', 'rice', 'house', 'village', 'shop',
       'summon', 'bounty', 'narrow', '3v3', 'rewards', 'close']
SUPPORTED = {'rice', 'house', 'summon', 'rewards', 'mail', 'rank', 'battle_pass', 'patrol_rewards'}
REASONS = {
    'launch': '请手动登录官服并进入主界面；上游启动含远程元数据和切服逻辑。',
    'patrol': '开始巡逻会消耗饭团及额外食物，数量识别与逐次预算尚未验证；可单独领取巡逻奖励。',
    'arena': '跑酷、复活和问答路径尚未完成移动端消费审核。',
    'village': '包子消耗与扫荡次数尚未完成逐次预算审核。',
    'shop': '商店购买路径尚未完成物品、单价及总预算审核。',
    'bounty': '悬赏钥匙、组队邀请及战斗回调暂不支持。',
    'narrow': '上游提示可能误点勾玉接力，禁止自动执行。',
    '3v3': '匹配和组队不在允许范围，固定延时战斗未验证。',
    'close': '上游关闭会修改邀请设置；请自行退出游戏。',
}

def load_catalog(root):
    root = Path(root)
    source = json.loads((root / 'daily.json').read_text('utf-8'))
    result = []
    for id_, upstream in zip(IDS, source['task']):
        result.append(_item(id_, upstream['name'], upstream['entry'], True, upstream.get('option', [])))
        if id_=='house':
            result[-1]['name']='小屋修炼（仅领取已完成奖励）'
            result[-1]['reason']='仅领取已完成修炼奖励；自动开始和继续修炼不可用。'
    for id_, name, entry in [('mail','领取邮件','领取邮件entry'), ('rank','忍阶奖励','忍阶任务entry'),
                             ('battle_pass','战令免费奖励','领取战令entry'),
                             ('patrol_rewards','领取已完成巡逻奖励','通灵巡逻entry')]:
        result.append(_item(id_, name, entry, False, []))
    return result

def _item(id_, name, entry, daily, upstream_options):
    return dict(id=id_, name=name, entry=entry, daily=daily, supported=id_ in SUPPORTED,
                reason=REASONS.get(id_, '仅领取免费奖励；尚未完成手机验证。'),
                imported=True, emulator_verified=False, phone_verified=False,
                upstream_options=upstream_options,
                options={'忍币召唤白银武库':['No']} if id_ == 'summon' else {})
