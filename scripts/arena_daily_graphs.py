"""Recognition-only Arena three-row daily panel and observed aggregate reward."""


def arena_daily_graphs():
    graph = {}
    prefix = '玩法_arena_daily_'

    def add(name, recognition):
        graph[prefix + name] = dict(recognition=recognition, action={'type': 'DoNothing'},
            next=[], on_error=[], timeout=1000, pre_delay=0, post_delay=0)

    def ocr(name, roi, expected):
        add(name, {'type': 'OCR', 'param': {'roi': roi, 'expected': [expected], 'threshold': .8}})

    def both(name, *parts, box=0):
        add(name, {'type': 'And', 'param': {'all_of': [prefix + part for part in parts], 'box_index': box}})

    def color(name, roi, lo, hi, count):
        add(name, {'type': 'ColorMatch', 'param': {'roi': roi, 'lower': [lo], 'upper': [hi],
                                                   'count': count, 'connected': False}})

    def template(name, roi, asset):
        add(name, {'type': 'TemplateMatch', 'param': {'roi': roi, 'template': [asset], 'threshold': .94}})

    ocr('dialog_guard', [280,130,900,565],
        r'^(?:继续游戏|回到游戏|重新开始|退出游戏|暂停|提示|温馨提示|网络异常|连接中断|购买|确认购买|是否复活|立即复活|复活|继续接力|接力|免费接力|勾玉接力|复活倒计时.*|物品过期|以下物品已过期)$')
    graph[prefix+'dialog_guard']['recognition']['param']['model']='pve_navigation'

    template('arena_quiz', [1038, 68, 110, 33], 'local-arena-quiz-label.png')
    ocr('arena_shop', [1168, 68, 99, 33], r'^竞技商店$')
    template('title', [897, 123, 174, 47], 'local-arena-challenge-title.png')
    graph[prefix + 'title']['recognition']['param']['template'].append('local-arena-challenge-title-reward.png')
    graph[prefix + 'title']['recognition']['param']['template'].append('local-arena-challenge-title-reverse-reward.png')
    graph[prefix + 'title']['recognition']['param']['template'].append('local-arena-challenge-title-hammer-star.png')
    both('page', 'arena_quiz', 'arena_shop', 'title')
    # Recorded October reset page has no challenge rows yet. Its complete
    # announcement and existing classic entry permit one bounded first run,
    # never a fabricated challenge observation or a reward claim.
    ocr('first_run_notice', [440, 354, 404, 66], r'^你的忍王之旅即将开始$')
    ocr('first_run_description', [302, 430, 705, 62],
        r'^50名玩家共同参加小组赛[，,]\s*赢取荣誉和奖励[!！]$')
    graph[prefix+'first_run_description']['recognition']['param']['only_rec']=True
    ocr('first_run_classic_mode', [710, 615, 100, 50], r'^模式$')
    color('first_run_classic_green', [505, 590, 325, 80],
          [120,175,0], [255,255,180], 7000)
    both('first_run_classic', 'first_run_classic_mode', 'first_run_classic_green')
    both('first_run_page', 'arena_quiz', 'arena_shop', 'first_run_notice',
         'first_run_description', 'first_run_classic', box=4)
    rows = (
        ('coins', 0, '金币收集', r'^拾取\s*[1-9]\d{0,5}\s*个\s*忍币$'),
        ('weapon', 92, '武器大师', r'^释放\s*[1-9]\d{0,5}\s*次\s*武器技能$'),
        ('boss', 185, '击杀BOSS', r'^消灭\s*[1-9]\d{0,5}\s*个\s*BOSS$'),
        ('monsters', 185, '击杀怪物', r'^消灭\s*[1-9]\d{0,5}\s*只\s*怪物$'),
        ('ninjutsu', 0, '忍术达人', r'^释放\s*[1-9]\d{0,5}\s*次\s*忍术$'),
        ('score', 92, '勤学苦练', r'^累计得分达到\s*[1-9]\d{0,4}\s*万$'),
    )
    for ident, offset, title, goal in rows:
        ocr(ident + '_title', [906, 180 + offset, 132, 28], '^' + title + '$')
        ocr(ident + '_goal', [902, 212 + offset, 190, 26], goal)
        ocr(ident + '_value', [962, 237 + offset, 123, 25], r'^\d{1,6}\s*/\s*\d{1,6}$')
        # A visible gold circular arrow proves an active row, never a target.
        color(ident + '_active', [1103, 180 + offset, 38, 36],
              [150, 140, 70], [255, 255, 190], 170)
        ocr(ident + '_stamp_text', [1133, 203 + offset, 117, 59], r'^已完成$')
        color(ident + '_stamp_red', [1137, 211 + offset, 108, 41],
              [130, 20, 20], [255, 130, 130], 600)
        both(ident + '_terminal', ident + '_stamp_red', ident + '_stamp_text', box=1)

    # Observed tier16 has a bright competitive-coin star and x500 or x550 reward,
    # without the earlier reroll arrow. The parser gates this identity to16.
    template('weapon_tier16_icon', [1170, 274, 58, 61], 'local-arena-weapon-tier16-star.png')
    ocr('weapon_tier16_amount', [1170, 336, 72, 23], r'^[xX×]\s*(?:500|550)$')
    color('weapon_tier16_bright', [1153, 274, 14, 77], [170, 195, 215], [205, 232, 250], 1000)
    both('weapon_tier16_active', 'weapon_tier16_icon', 'weapon_tier16_amount', 'weapon_tier16_bright')
    # Observed score3500 reward occupies the identical middle-row star slot.
    # Its exact x550 quantity and enabled background cannot be borrowed by
    # another score target; the reader gates this proof to35000000.
    ocr('score_tier3500_amount', [1170,336,72,23], r'^[xX×]\s*550$')
    both('score_tier3500_active', 'weapon_tier16_icon',
         'score_tier3500_amount', 'weapon_tier16_bright')
    # Observed score 12103130/20000000 has the same enabled star slot,
    # but exactly x500. The reader gates this proof to target20000000.
    ocr('score_tier2000_amount', [1170,336,72,23], r'^[xX×]\s*500$')
    both('score_tier2000_active', 'weapon_tier16_icon',
         'score_tier2000_amount', 'weapon_tier16_bright')

    # The observed 1500-monster tier also has no reroll arrow. All three
    # positive reward proofs are required; the parser limits them to1500.
    template('monsters_tier1500_icon', [1170, 366, 58, 61], 'local-arena-monsters-tier1500-coin.png')
    ocr('monsters_tier1500_amount', [1166, 429, 80, 22], r'^[xX×]\s*11000$')
    graph[prefix + 'monsters_tier1500_amount']['recognition']['param']['only_rec'] = True
    color('monsters_tier1500_bright', [1153, 366, 14, 77], [170, 195, 215], [205, 232, 250], 1000)
    both('monsters_tier1500_active', 'monsters_tier1500_icon', 'monsters_tier1500_amount', 'monsters_tier1500_bright')
    # Actual BOSS 3/4 shares this coin icon and enabled strip, with x10000.
    # The parser independently requires the exact BOSS title and target4.
    ocr('boss_tier4_amount', [1166, 429, 80, 22], r'^[xX×]\s*10000$')
    both('boss_tier4_active', 'monsters_tier1500_icon', 'boss_tier4_amount', 'monsters_tier1500_bright')
    # Observed BOSS 4/6 retains the original enabled coin slot, x12500.
    # A different denominator cannot borrow this target6 proof.
    ocr('boss_tier6_amount', [1166, 429, 80, 22], r'^[xX×]\s*12500$')
    both('boss_tier6_active', 'monsters_tier1500_icon', 'boss_tier6_amount', 'monsters_tier1500_bright')
    # Reward rays cover the enabled strip on the observed 1500/1500 row.
    # Like the first-row x29 claimable proof, require the exact quantity
    # and full bar tail. The reader separately requires the complete row
    # identity and exact 1500/1500; the glowing icon changes its geometry.
    color('monsters_tier1500_full_bar', [1080,425,42,15],
          [210,160,0], [255,230,100], 400)
    both('monsters_tier1500_claimable', 'monsters_tier1500_amount', 'monsters_tier1500_full_bar')
    # Actual 4/4 reward rays cover the old enabled strip. Keep its exact
    # coin icon and x10000 quantity, plus the original full-bar tail.
    both('boss_tier4_claimable', 'monsters_tier1500_icon',
         'boss_tier4_amount', 'monsters_tier1500_full_bar')

    # Observed second coin tier has no reroll arrow. Its enabled reward has
    # an exact x29 amount and a bright, unobscured background beside the icon.
    ocr('coins_tier2500_amount', [1170, 244, 72, 23], r'^[xX×]\s*29$')
    color('coins_tier2500_bright', [1153, 182, 14, 77],
          [170, 195, 215], [205, 232, 250], 1000)
    both('coins_tier2500_active', 'coins_tier2500_amount', 'coins_tier2500_bright')
    # Actual October 1312/2000 row: no reroll arrow, x27 and the same
    # unobscured enabled strip. The parser gates this proof to2000 only.
    ocr('coins_tier2000_amount', [1170, 244, 72, 23], r'^[xX×]\s*27$')
    both('coins_tier2000_active', 'coins_tier2000_amount', 'coins_tier2500_bright')
    # Actual 2793/4000 row retains the enabled strip and exact x42 reward.
    # This is the in-progress identity; full progress has a separate proof.
    ocr('coins_tier4000_amount', [1170, 244, 72, 23], r'^[xX×]\s*42$')
    both('coins_tier4000_active', 'coins_tier4000_amount', 'coins_tier2500_bright')
    # Claimable x29 emits rays over the enabled-background strip. A full
    # gold bar tail plus its exact reward is an independent observed proof.
    color('coins_tier2500_full_bar', [1080, 240, 42, 15],
          [210, 160, 0], [255, 230, 100], 400)
    both('coins_tier2500_claimable','coins_tier2500_amount','coins_tier2500_full_bar')
    # Observed 2000/2000 x27 rays obscure the enabled strip too. Retain
    # the same full bar tail; the reader separately requires exact 2000/2000.
    both('coins_tier2000_claimable','coins_tier2000_amount','coins_tier2500_full_bar')
    # Actual 4000/4000 x42 reward rays cover the enabled strip. Reuse the
    # exact amount and original full-bar tail, gated to4000/4000 by the reader.
    both('coins_tier4000_claimable','coins_tier4000_amount','coins_tier2500_full_bar')
    # The observed Android normalized capture detects the tiny x27 glyph
    # below .8. Recognize only this fixed glyph, still with the default model
    # and .8; the complete row and original full bar remain separate proofs.
    ocr('coins_tier2000_amount_focused', [1178,243,38,22], r'^[xX×]\s*27$')
    graph[prefix+'coins_tier2000_amount_focused']['recognition']['param']['only_rec']=True
    both('coins_tier2000_claimable_focused','coins_tier2000_amount_focused','coins_tier2500_full_bar')
    # The observed 8-use ninjutsu tier occupies the same first-row x29
    # hammer slot and loses its reroll arrow. Reuse its complete amount and
    # enabled/full-bar proofs; the reader independently requires ninjutsu/8.
    both('ninjutsu_tier8_active', 'coins_tier2500_amount', 'coins_tier2500_bright')
    both('ninjutsu_tier8_claimable_original', 'coins_tier2500_amount', 'coins_tier2500_full_bar')
    # The observed reward-ray frame clips detected x29 below .8 confidence.
    # A fixed-area read preserves the same exact text and .8 threshold.
    # Keep the original proof for frames where the fixed read is weaker.
    ocr('ninjutsu_tier8_amount_fixed', [1170,244,72,23], r'^[xX×]\s*29$')
    graph[prefix+'ninjutsu_tier8_amount_fixed']['recognition']['param']['only_rec'] = True
    both('ninjutsu_tier8_claimable_fixed', 'ninjutsu_tier8_amount_fixed', 'coins_tier2500_full_bar')
    add('ninjutsu_tier8_claimable', {'type':'Or','param':{'any_of':[
        prefix+'ninjutsu_tier8_claimable_original',prefix+'ninjutsu_tier8_claimable_fixed']}})
    # The next observed tier keeps the same enabled reward background, x44.
    ocr('coins_tier4500_amount', [1170, 244, 72, 23], r'^[xX×]\s*44$')
    graph[prefix+'coins_tier4500_amount']['recognition']['param']['only_rec']=True
    both('coins_tier4500_active', 'coins_tier4500_amount', 'coins_tier2500_bright')
    both('coins_tier4500_claimable', 'coins_tier4500_amount', 'coins_tier2500_full_bar')
    # Actual October post-claim row: 12 ninjutsu uses and x44 hammers.
    # Reuse the same complete first-row reward proofs, gated to12 by reader.
    both('ninjutsu_tier12_active', 'coins_tier4500_amount', 'coins_tier2500_bright')
    both('ninjutsu_tier12_claimable', 'coins_tier4500_amount', 'coins_tier2500_full_bar')
    # Actual next monster row has the existing coin icon and exact x13500.
    ocr('monsters_tier2500_amount', [1166,429,80,22], r'^[xX×]\s*13500$')
    graph[prefix+'monsters_tier2500_amount']['recognition']['param']['only_rec']=True
    both('monsters_tier2500_active', 'monsters_tier1500_icon',
         'monsters_tier2500_amount', 'monsters_tier1500_bright')
    both('monsters_tier2500_claimable', 'monsters_tier2500_amount', 'monsters_tier1500_full_bar')

    graph[prefix + 'coins_value']['recognition']['param']['only_rec'] = True
    # The October panel expresses its goal in ten-thousands, but the progress
    # bar contains full integers. Read the entire same line, never truncate it.
    for ident in ('ninjutsu', 'score'):
        for part in ('title', 'goal', 'value'):
            graph[prefix + ident + '_' + part]['recognition']['param']['only_rec'] = True
    graph[prefix+'ninjutsu_goal']['recognition']['param']['only_rec'] = False
    graph[prefix+'ninjutsu_value']['recognition']['param']['roi'] = [996,237,43,25]
    graph[prefix+'score_goal']['recognition']['param']['roi'] = [900,302,235,27]
    graph[prefix+'score_value']['recognition']['param'].update(
        # Exclude the rounded bar end, which OCR read as a leading C on the
        # recorded 18582441/20000000 frame. Keep the entire exact fraction.
        roi=[927,329,185,26], expected=[r'^\d{1,9}\s*/\s*\d{1,9}$'])
    # Half-filled bars can split the white fraction during detection. Retain
    # the original detector first; this complete-field alternative is used
    # only on a strict miss, never to repair ambiguous or invalid OCR text.
    add('weapon_value_whole', {'type': 'OCR', 'param': dict(
        graph[prefix + 'weapon_value']['recognition']['param'], only_rec=True, model='pve_navigation')})
    graph[prefix + 'boss_value']['recognition']['param'].update(roi=[996, 421, 43, 22], only_rec=True)
    graph[prefix + 'boss_goal']['recognition']['param']['roi'] = [900, 394, 193, 29]
    graph[prefix + 'boss_title']['recognition']['param'].update(roi=[911, 366, 90, 26], only_rec=True)
    graph[prefix + 'monsters_title']['recognition']['param'].update(roi=[911,366,90,26],only_rec=True)
    graph[prefix + 'monsters_goal']['recognition']['param'].update(roi=[900,394,193,29])
    graph[prefix + 'monsters_value']['recognition']['param'].update(roi=[962,421,123,25],only_rec=True)
    # Each of these existing crops contains one complete horizontal text line.
    # Keep the slanted completion stamps on detection: their crops also contain
    # a separate reward quantity, so direct whole-crop recognition is unsound.
    for name in ('arena_shop', 'coins_title', 'weapon_title', 'weapon_goal'):
        graph[prefix + name]['recognition']['param']['only_rec'] = True

    # Targets stay OCR boxes. The flow supplies the complete same-frame rows
    # or source/items and four stop guards; these graph nodes never click.
    ocr('claim', [1122, 132, 112, 30], r'^一键领取$')
    # The full three-row identity belongs to the immediately preceding claim
    # and the post-confirmation reads. Reward rays can hide row lettering;
    # these three independent neutral Arena anchors prove the current source.
    both('reward_source', 'page')
    ocr('reward_title', [552, 87, 166, 50], r'^恭喜获得$')
    ocr('reward_coins_name', [485, 423, 66, 38], r'^忍币$')
    ocr('reward_hammer_name', [727, 423, 72, 38], r'^铁锤$')
    ocr('reward_coins_quantity', [455, 352, 125, 38], r'^[xX×]?[1-9]\d{0,8}$')
    ocr('reward_hammer_quantity', [758, 352, 65, 38], r'^[xX×]?[1-9]\d{0,8}$')
    # Actual ninjutsu + monster claim places hammer left and coins right.
    ocr('reward_reverse_hammer_name', [485,423,66,38], r'^铁锤$')
    ocr('reward_reverse_coins_name', [727,423,72,38], r'^忍币$')
    ocr('reward_reverse_hammer_quantity', [515,352,65,38], r'^[xX×]?[1-9]\d{0,8}$')
    ocr('reward_reverse_coins_quantity', [711,352,113,38], r'^[xX×]?[1-9]\d{0,8}$')
    for ident in ('hammer','coins'):
        graph[prefix+'reward_reverse_'+ident+'_quantity']['recognition']['param']['only_rec']=True
    # Observed ninjutsu + score reward: hammer left, competitive coins right.
    ocr('reward_hammer_star_name', [705,423,120,38], r'^竞技币$')
    ocr('reward_hammer_star_quantity', [711,352,113,38], r'^[xX×]?[1-9]\d{0,8}$')
    graph[prefix+'reward_hammer_star_quantity']['recognition']['param']['only_rec']=True
    # Layout evidence comes from an actual ranking reward. It is counted as a
    # challenge reward only after the flow's own persisted challenge claim,
    # full current source and verified before/after objective change.
    ocr('reward_single_name', [590, 421, 104, 40], r'^(?:竞技币|铁锤|忍币)$')
    ocr('reward_single_quantity', [598, 352, 104, 38], r'^[xX×]?[1-9]\d{0,8}$')
    graph[prefix+'reward_single_quantity']['recognition']['param']['only_rec']=True
    # Actual aggregated three-row reward: hammer, coins, competitive coins.
    for ident,x,name in (('triple_hammer',330,'铁锤'),('triple_coins',574,'忍币'),
                         ('triple_star',817,'竞技币')):
        ocr('reward_'+ident+'_name',[x,421,134,40],'^'+name+'$')
        ocr('reward_'+ident+'_quantity',[x+38,351,96,39],r'^[xX×]?[1-9]\d{0,8}$')
        graph[prefix+'reward_'+ident+'_quantity']['recognition']['param']['only_rec']=True
    graph[prefix+'reward_triple_coins_quantity']['recognition']['param']['roi']=[596,351,112,39]
    ocr('confirm', [601, 626, 78, 43], r'^确定$')
    both('reward_double', 'reward_source', 'reward_title', 'reward_coins_name', 'reward_coins_quantity',
         'reward_hammer_name', 'reward_hammer_quantity', 'confirm')
    both('reward_reverse', 'reward_source', 'reward_title', 'reward_reverse_hammer_name',
         'reward_reverse_hammer_quantity', 'reward_reverse_coins_name', 'reward_reverse_coins_quantity', 'confirm')
    both('reward_hammer_star', 'reward_source', 'reward_title', 'reward_reverse_hammer_name',
         'reward_reverse_hammer_quantity', 'reward_hammer_star_name', 'reward_hammer_star_quantity', 'confirm')
    both('reward_coins_star', 'reward_source', 'reward_title', 'reward_coins_name',
         'reward_coins_quantity', 'reward_hammer_star_name', 'reward_hammer_star_quantity', 'confirm')
    both('reward_single', 'reward_source', 'reward_title', 'reward_single_name', 'reward_single_quantity', 'confirm')
    both('reward_triple','reward_source','reward_title','reward_triple_hammer_name',
         'reward_triple_hammer_quantity','reward_triple_coins_name','reward_triple_coins_quantity',
         'reward_triple_star_name','reward_triple_star_quantity','confirm')
    add('reward', {'type': 'Or', 'param': {'any_of': [prefix + 'reward_double', prefix + 'reward_single',prefix+'reward_triple',prefix+'reward_reverse',prefix+'reward_hammer_star',prefix+'reward_coins_star']}})
    # Closed claim-only OCR clones. Original observations, dangerous dialogs,
    # all targets and BOSS title retain their original models and regions.
    from copy import deepcopy
    for field in ('coins_title', 'coins_value', 'score_title', 'score_value',
                  'boss_value', 'claim'):
        clone = deepcopy(graph[prefix + field])
        assert clone['recognition']['type'] == 'OCR'
        assert not clone['recognition']['param'].get('model')
        clone['recognition']['param']['model'] = 'pve_navigation'
        graph[prefix + 'claim_fast_' + field] = clone
    # Slot-indexed generic row readers supporting any 3-row permutation & target tier.
    for slot_idx, offset in enumerate((0, 92, 185)):
        slot = f'slot{slot_idx}_'
        ocr(slot + 'title', [902, 180 + offset, 145, 28],
            r'^(?:金币收集|武器大师|击杀BOSS|击杀怪物|忍术达人|勤学苦练)$')
        graph[prefix + slot + 'title']['recognition']['param']['only_rec'] = True
        ocr(slot + 'goal', [900, 210 + offset, 235, 29],
            r'^(?:拾取\s*[1-9]\d{0,5}\s*个\s*忍币|释放\s*[1-9]\d{0,5}\s*次\s*武器技能|消灭\s*[1-9]\d{0,5}\s*个\s*BOSS|消灭\s*[1-9]\d{0,5}\s*只\s*怪物|释放\s*[1-9]\d{0,5}\s*次\s*忍术|累计得分达到\s*[1-9]\d{0,4}\s*万)$')
        ocr(slot + 'value', [927, 237 + offset, 185, 26], r'^\d{1,9}\s*/\s*\d{1,9}$')
        graph[prefix + slot + 'value']['recognition']['param']['only_rec'] = True
        color(slot + 'active_arrow', [1103, 180 + offset, 38, 36],
              [150, 140, 70], [255, 255, 190], 170)
        color(slot + 'active_bright', [1153, 182 + offset, 14, 77],
              [170, 195, 215], [205, 232, 250], 1000)
        color(slot + 'full_bar', [1080, 240 + offset, 42, 15],
              [210, 160, 0], [255, 230, 100], 400)
        ocr(slot + 'reward_amount', [1166, 244 + offset, 80, 23], r'^[xX×]\s*[1-9]\d{0,5}$')
        graph[prefix + slot + 'reward_amount']['recognition']['param']['only_rec'] = True
        both(slot + 'active_tier', slot + 'reward_amount', slot + 'active_bright')
        both(slot + 'claimable_tier', slot + 'reward_amount', slot + 'full_bar')
        ocr(slot + 'stamp_text', [1133, 203 + offset, 117, 59], r'^已完成$')
        color(slot + 'stamp_red', [1137, 211 + offset, 108, 41],
              [130, 20, 20], [255, 130, 130], 600)
        both(slot + 'terminal', slot + 'stamp_red', slot + 'stamp_text', box=1)
    return {'竞技场挑战目标': graph}
