"""Task catalog single source of truth with explicit upstream entry binding."""
import json
from pathlib import Path

from .gameplay import catalog_options

IDS = ['launch', 'patrol', 'arena', 'rice', 'house', 'village', 'shop',
       'summon', 'bounty', 'narrow', '3v3', 'rewards', 'close']

# Explicit id -> upstream daily.json entry map (never rely on positional zip order).
UPSTREAM_ENTRIES = {
    'launch': '启动游戏entry',
    'patrol': '通灵巡逻entry',
    'arena': '竞技场entry',
    'rice': '领取饭团entry',
    'house': '小屋修炼entry',
    'village': '忍村试炼entry',
    'shop': '每日商店entry',
    'summon': '免费召唤entry',
    'bounty': '每日悬赏entry',
    'narrow': '决胜狭路entry',
    '3v3': '3v3entry',
    'rewards': '领取奖励entry',
    'close': '关闭游戏entry',
}

LOCAL_TASKS = (
    ('mail', '领取邮件', '领取邮件entry'),
    ('rank', '忍阶奖励', '忍阶任务entry'),
    ('family_blessing', '家族祈福（每日首次免费）', '家族免费祈福entry'),
    ('battle_pass', '战令免费奖励', '领取战令entry'),
    ('patrol_rewards', '领取已完成巡逻奖励', '通灵巡逻entry'),
    ('quiz', '老板娘问答', '老板娘问答entry'),
    ('house_training', '小屋继续修炼', '预算修炼entry'),
    ('treasure', '藏宝图', '藏宝图试炼entry'),
    ('weekly_summon', '召令悬赏（S）', '周常召令entry'),
    ('weekly_summon_ssplus', '召令悬赏（SS+）', '周常SS召令entry'),
    ('weekly_prepare', '家族备战副本', '周常备战entry'),
    ('weekly_abyss', '家族深渊挑战', '周常深渊entry'),
)

SUPPORTED = {'weekly_summon', 'weekly_summon_ssplus', 'weekly_prepare', 'weekly_abyss', 'arena', '3v3', 'narrow', 'house_training', 'village', 'patrol', 'launch', 'quiz', 'rice', 'house', 'summon', 'rewards', 'mail', 'rank', 'battle_pass', 'patrol_rewards', 'bounty', 'treasure', 'shop', 'family_blessing'}

EMULATOR_SCOPE = {
    'rice': '已实测领取及无奖励重复检查，均返回主页。',
    'house': '已实测领奖及已领后重复检查；取消继续修炼仅记录帧验证。',
    'summon': '已实测免费炼化、白银首次免费及领取后重复检查。',
    'mail': '已实测进入、一键领取与重复返回；没有本次领奖确认。',
    'rank': '已实测每周道具、日常领奖及无奖励重复检查返回。',
    'battle_pass': '已实测每日试炼领取及无奖励重复检查返回。',
    'patrol_rewards': '已实测两次2小时巡逻到期领奖并返回主页，也已检查无奖励时返回。',
    'shop': '已实测九折2700忍币购买D级悬赏奖册，保存奖励、确认原卡位售罄并自动返回主页；保守预留3000额度。',
    'rewards': '已在全部ADB断开时检查邮件、忍阶、战令并返回；本次无新领奖确认。',
    'treasure': 'MuMu 实测扫描集会所两端 6 个入口后未识别到藏宝图入口并返回主页；仅验证有限入口检查，公开队伍战斗尚未实测。',
}

REASONS = {
    'launch': '仅处理当前已登录官服账号、普通登录和已知签到上排；下排及活动签到暂不支持，未知弹窗停止。',
    'quiz': '离线题库精确匹配老板娘问答；未知或歧义题目停止，不猜题。',
    'family_blessing': '仅当前明确显示0/5和每日首次免费时祈福一次；已实测首次免费祈福、领取20家族币、核对1/5并完整自动返回主页，其他次数或付费均不点击。',
    'patrol': '可选忍村2小时、忍之谷4小时或竹叶寨8小时，最多开始1次，消耗2/4/8特制兵粮丸；预算默认0。已实测两次2小时派遣及到期领奖，4/8小时尚未实测。',
    'arena': '实验性有界基础跑酷，不保证胜利或高分。已实测普通饭团每局消耗1个并进入战斗，完整控制和结算仍待验证；开始前排除高级饭团和全部额外增益。',
    'village': '仅当前已解锁且已选关卡，可选最多扫荡1或2次，每次5饭团；预算默认0。已实测一次消费及独立奖励恢复，两次连续扫荡尚未实测。',
    'house_training': '当前忍者最多开始或继续修炼1次，消耗5饭团；预算默认0。已实际消耗并开始计时，首确认由人工完成，新版完整自动确认链仍待设备验证。',
    'shop': '购买默认关闭。可选神秘商店D级悬赏奖册一包（3000或九折2700忍币，预留3000），或风锤/雷锤固定3个一包（6000忍币）；所有商品共享每日最多一次，详情价格必须与卡片一致。锤子购买尚待设备验证。',
    'bounty': '默认只读检查次数；实验模式只加入公开队伍并使用有界基础战斗，不邀请、不保证胜利。',
    'treasure': '默认只做集会所入口有限检查；实验模式只加入别人公开地图，不邀请、不买局内卡片、不保证胜利。',
    'narrow': '实验性公开匹配与有界基础战斗；活动窗口以当前页面为准，勾玉接力停止，不保证胜利。',
    '3v3': '实验性公开匹配；新手支持樱之谷、暗之狱、鸦之巢、雾隐湖、炎之窟；困难支持樱之谷、炎之窟、鸦之巢、雾隐湖。未知地图停止，此范围不代表完整地图池。有界基础战斗不保证胜利。',
    'weekly_summon': '实验性加入公开 S 召令；当前可见每日恢复奖励次数上限7，运行只读取页面次数；不创建召令、不邀请、不保证胜利。',
    'weekly_summon_ssplus': '实验性加入公开 SS+ 召令；当前可见每周奖励次数上限1、周日05:00恢复，运行只读取页面次数；不创建召令、不邀请、不保证胜利。',
    'weekly_prepare': '实验性家族备战副本；仅明确0价格且已识别的首位忍者可每局最多免费接力1次，禁用付费接力；基础动作不保证通关或领完周奖励。',
    'weekly_abyss': '实验性家族深渊公开队伍；开放时段以当前页面为准，不把窗口关闭记为完成。',
    'close': '请自行退出游戏。',
}


def load_catalog(root):
    root = Path(root)
    source = json.loads((root / 'daily.json').read_text('utf-8'))
    raw_tasks = source.get('task', [])
    if not isinstance(raw_tasks, list):
        raise ValueError('上游 daily.json 的 task 字段必须是列表')
    by_entry = {}
    for row in raw_tasks:
        if isinstance(row, dict) and isinstance(row.get('entry'), str):
            entry = row['entry']
            if entry in by_entry:
                raise ValueError('上游 daily.json 存在重复入口：' + entry)
            by_entry[entry] = row

    result = []
    for id_ in IDS:
        expected_entry = UPSTREAM_ENTRIES[id_]
        upstream = by_entry.get(expected_entry)
        if upstream is None:
            raise ValueError(f'上游 daily.json 缺少预期入口：{id_} -> {expected_entry}')
        result.append(_item(id_, upstream['name'], upstream['entry'], True, upstream.get('option', [])))
        if id_ == 'patrol':
            result[-1].update(name='派通灵兽巡逻', entry='预算巡逻entry')
        if id_ == '3v3':
            result[-1]['name'] = '3v3（新手 / 困难四图）'
        if id_ == 'village':
            result[-1].update(name='忍村扫荡', entry='预算扫荡entry')
        if id_ == 'shop':
            result[-1].update(name='神秘商店普通商品', entry='玩法_shopentry')
        if id_ == 'house':
            result[-1]['name'] = '小屋修炼（仅领取已完成奖励）'
            result[-1]['reason'] = '本项目仅领取已完成修炼奖励；如需开始或继续，请另选“小屋继续修炼”并设置饭团上限。'
    for id_, name, entry in LOCAL_TASKS:
        result.append(_item(id_, name, entry, False, []))
        if id_ == 'family_blessing':
            result[-1].update(daily=True, experimental=True, imported=False)
        if id_ in {'weekly_summon', 'weekly_summon_ssplus', 'weekly_prepare', 'weekly_abyss'}:
            result[-1]['experimental'] = True
    return result


def _item(id_, name, entry, daily, upstream_options):
    return dict(
        id=id_, name=name, entry=entry, daily=daily, supported=id_ in SUPPORTED,
        reason=REASONS.get(id_, '仅领取免费奖励；尚未完成手机验证。'),
        imported=True, requires_budget=id_ in {'house_training', 'village', 'patrol', 'arena', 'shop'},
        emulator_verified=id_ in EMULATOR_SCOPE, phone_verified=False,
        verification_scope=EMULATOR_SCOPE.get(id_, ''),
        upstream_options=upstream_options,
        experimental=id_ in {'arena', '3v3', 'narrow', 'shop'},
        options=(
            catalog_options(id_) if catalog_options(id_) else
            {'忍币召唤白银武库': ['No']} if id_ == 'summon' else
            {'巡逻路线': ['忍村（2小时）', '忍之谷（4小时）', '竹叶寨（8小时）']} if id_ == 'patrol' else
            {'最多扫荡次数': ['2', '1']} if id_ == 'village' else
            {'购买方式': ['不购买', 'D级悬赏奖册 ×1（3000忍币）', '风锤 ×3（6000忍币）', '雷锤 ×3（6000忍币）'],
             '最多购买件数': ['1']} if id_ == 'shop' else {}
        ),
    )
