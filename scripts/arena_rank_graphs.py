"""Recognition-only Arena ranking reward states."""


def arena_rank_graphs():
    graph = {}
    prefix = '玩法_arena_rank_'

    def add(name, recognition):
        graph[prefix + name] = dict(recognition=recognition, action={'type': 'DoNothing'},
            next=[], on_error=[], timeout=1000, pre_delay=0, post_delay=0)

    def ocr(name, roi, expected, only_rec=False):
        param = {'roi': roi, 'expected': [expected], 'threshold': .8}
        if only_rec:
            param['only_rec'] = True
        add(name, {'type': 'OCR', 'param': param})

    def both(name, *parts, box=0):
        add(name, {'type': 'And', 'param': {
            'all_of': [prefix + part for part in parts], 'box_index': box}})

    def template(name, roi, asset):
        add(name, {'type': 'TemplateMatch', 'param': {
            'roi': roi, 'template': [asset], 'threshold': .94}})

    # The three overlapping dialog scans use the same model and threshold.
    # Scan their enclosing rectangle once; every original stop phrase remains.
    ocr('dialog_guard', [280, 130, 900, 565],
        r'^(?:继续游戏|回到游戏|重新开始|退出游戏|暂停|提示|温馨提示|网络异常|连接中断|购买|确认购买|是否复活|立即复活|复活|继续接力|接力|免费接力|勾玉接力|复活倒计时.*|物品过期|以下物品已过期)$')
    graph[prefix+'dialog_guard']['recognition']['param']['model']='pve_navigation'

    # Duplicate the already verified three neutral Arena anchors so this
    # component has a closed graph and cannot authorize from a row alone.
    template('arena_quiz', [1038, 68, 110, 33], 'local-arena-quiz-label.png')
    ocr('arena_shop', [1168, 68, 99, 33], r'^竞技商店$')
    template('challenge_title', [897, 123, 174, 47], 'local-arena-challenge-title.png')
    graph[prefix + 'challenge_title']['recognition']['param']['template'].append(
        'local-arena-challenge-title-reward.png')
    both('page', 'arena_quiz', 'arena_shop', 'challenge_title')
    # The ranking panel covers the challenge title; the two exposed Arena
    # anchors are bound to the complete ranking-specific modal below.
    both('modal_source', 'arena_quiz', 'arena_shop')

    ocr('label', [164, 423, 165, 40], r'^当前排名奖励$')
    ocr('claim_text', [718, 423, 156, 40], r'^现在点击领取[!！]$')
    both('claimable', 'page', 'label', 'claim_text', box=2)

    ocr('cooldown_amount', [498, 418, 145, 50], r'^[xX×][1-9]\d{0,8}$')
    graph[prefix+'cooldown_amount']['recognition']['param']['model']='pve_navigation'
    ocr('cooldown_timer', [719, 427, 123, 36], r'^\d{2}小时[0-5]\d[分秒]$')
    both('cooldown', 'page', 'label', 'cooldown_amount', 'cooldown_timer')

    # The Oct8 rank-48 row sits between the two earlier fixed layouts.
    # Bind its fields to this row only; never mix positions to open a reward.
    ocr('label_middle', [164, 496, 165, 40], r'^当前排名奖励$')
    ocr('claim_text_middle', [718, 496, 156, 40], r'^现在点击领取[!！]$')
    both('claimable_middle', 'page', 'label_middle', 'claim_text_middle', box=2)
    ocr('cooldown_amount_middle', [498, 491, 145, 50], r'^[xX×][1-9]\d{0,8}$')
    graph[prefix+'cooldown_amount_middle']['recognition']['param']['model']='pve_navigation'
    ocr('cooldown_timer_middle', [719, 500, 123, 36], r'^\d{2}小时[0-5]\d[分秒]$')
    both('cooldown_middle', 'page', 'label_middle', 'cooldown_amount_middle', 'cooldown_timer_middle')

    # The player's reward row can be pinned below the scrolled rank list.
    # Keep each complete observed layout separate so fields cannot cross rows.
    ocr('label_scrolled', [164, 578, 165, 40], r'^当前排名奖励$')
    ocr('claim_text_scrolled', [718, 578, 156, 40], r'^现在点击领取[!！]$')
    both('claimable_scrolled', 'page', 'label_scrolled', 'claim_text_scrolled', box=2)
    ocr('cooldown_amount_scrolled', [498, 573, 145, 50], r'^[xX×][1-9]\d{0,8}$')
    ocr('cooldown_timer_scrolled', [719, 582, 123, 36], r'^\d{2}小时[0-5]\d[分秒]$')
    both('cooldown_scrolled', 'page', 'label_scrolled', 'cooldown_amount_scrolled', 'cooldown_timer_scrolled')

    ocr('modal_title', [660, 84, 145, 47], r'^排名奖励$')
    ocr('modal_rank', [319, 171, 195, 42], r'^第[1-9]\d{0,5}名排名奖励[!！]$')
    ocr('modal_weekday', [961, 174, 43, 26], r'^(?:今天|周[一二三四五六日天])$', only_rec=True)
    ocr('modal_row_amount', [670, 169, 139, 51], r'^[xX×][1-9]\d{0,8}$')
    for index in (1,2):
        offset=75*index
        ocr('modal_rank_'+str(index),[319,171+offset,195,42],r'^第[1-9]\d{0,5}名排名奖励[!！]$',True)
        ocr('modal_weekday_'+str(index),[961,174+offset,43,26],r'^周[一二三四五六日天]$',True)
        ocr('modal_row_amount_'+str(index),[670,169+offset,139,51],r'^[xX×][1-9]\d{0,8}$',True)
    ocr('modal_total_text', [528, 551, 77, 56], r'^领取$')
    ocr('modal_total_amount', [683, 550, 123, 66], r'^[xX×][1-9]\d{0,8}$')
    both('modal', 'modal_source', 'modal_title', 'modal_rank', 'modal_weekday',
         'modal_row_amount', 'modal_total_text', 'modal_total_amount', box=6)

    both('reward_source', 'page')
    ocr('reward_title', [552, 87, 166, 50], r'^恭喜获得$')
    ocr('reward_name', [590, 421, 104, 40], r'^竞技币$')
    ocr('reward_amount', [590, 348, 116, 40], r'^[xX×][1-9]\d{0,8}$')
    ocr('confirm', [601, 626, 78, 43], r'^确定$')
    both('reward', 'reward_source', 'reward_title', 'reward_name', 'reward_amount', 'confirm', box=4)
    # These fixed crops each contain one complete line; skip text detection.
    for name in ('arena_shop','label','label_middle','label_scrolled','claim_text','claim_text_middle','claim_text_scrolled',
                 'cooldown_amount','cooldown_amount_middle','cooldown_amount_scrolled','cooldown_timer','cooldown_timer_middle','cooldown_timer_scrolled',
                 'modal_title','modal_rank','modal_row_amount','modal_total_text','modal_total_amount',
                 'reward_title','reward_name','reward_amount','confirm'):
        graph[prefix+name]['recognition']['param']['only_rec']=True
    return {'竞技场排名奖励': graph}
