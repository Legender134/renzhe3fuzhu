"""Recorded S29 battle and result pages; every node is recognition only."""


def result_nodes():
    graph = {}

    def add(name, kind, param):
        graph['玩法_3v3_' + name] = dict(
            recognition=dict(type=kind, param=param), action=dict(type='DoNothing'),
            next=[], on_error=[], timeout=1000, pre_delay=0, post_delay=0)

    def text(name, roi, expected):
        add(name, 'OCR', dict(roi=roi, expected=[expected], threshold=.8,
                             model='pve_navigation', only_rec=True))

    def all_(name, *parts, box=0):
        add(name, 'And', dict(all_of=['玩法_3v3_' + part for part in parts], box_index=box))

    # The loss notice is shared artwork, but it authorizes 3v3 navigation only
    # within an already observed 3v3 battle, never from a cold startup.
    text('notice_title', [550,285,190,95], r'^失败$')
    text('notice_reason', [510,380,260,65], r'^(?:敌方率先通关|我方全员阵亡)[.。…]*$')
    text('notice_button', [510,670,260,43], r'^点击任意位置继续$')
    all_('result_defeat_notice', 'notice_title', 'notice_reason', 'notice_button', box=2)
    text('victory_notice_title', [550,285,190,95], r'^胜利$')
    text('victory_notice_reason', [510,380,260,65], r'^(?:我方率先通关|敌方全员阵亡)[!！]$')
    all_('result_victory_notice', 'victory_notice_title', 'victory_notice_reason', 'notice_button', box=2)
    add('result_notice', 'Or', dict(any_of=[
        '玩法_3v3_result_defeat_notice', '玩法_3v3_result_victory_notice']))
    all_('notice_continue', 'result_notice')

    text('result_title', [530,15,230,140], r'^(?:失败|胜利)$')
    text('continue_text', [1090,581,83,41], r'^继续$')
    add('continue_gold', 'ColorMatch', dict(roi=[1050,584,38,30],
        lower=[[235,160,30]], upper=[[255,225,130]], count=850, connected=False))
    text('progress_start', [57,344,148,49], r'^出[发発]点$')
    # The stylized 発 is read as 癸 by the small model on the actual frame.
    graph['玩法_3v3_progress_start']['recognition']['param']['model'] = ''
    percent = r'^(?:100(?:[.]0+)?|[0-9]{1,2}(?:[.][0-9]+)?)%$'
    text('progress_blue', [1150,240,125,60], percent)
    # The percentage follows the blue track endpoint. Preserve the original
    # fixed endpoint and detect the complete percentage in its bounded row.
    graph['玩法_3v3_progress_blue_fixed'] = graph.pop('玩法_3v3_progress_blue')
    text('progress_blue_track', [200,240,1075,60], percent)
    graph['玩法_3v3_progress_blue_track']['recognition']['param']['only_rec'] = False
    add('progress_blue', 'Or', dict(any_of=[
        '玩法_3v3_progress_blue_fixed', '玩法_3v3_progress_blue_track']))
    text('progress_red', [1150,423,125,47], percent)
    graph['玩法_3v3_progress_red_ocr'] = graph.pop('玩法_3v3_progress_red')
    # The observed stylized glyph has no valid percentage OCR result. Its
    # complete artwork proves this page only; do not infer a numeric value.
    add('progress_red_observed', 'TemplateMatch', dict(roi=[1172,426,101,34],
        template=['local-3v3-progress-red-current.png'], threshold=.95, green_mask=False))
    add('progress_red_enemy_defeated', 'TemplateMatch', dict(roi=[888,422,112,40],
        template=['local-3v3-progress-red-enemy-defeated.png'], threshold=.95, green_mask=False))
    add('progress_red', 'Or', dict(any_of=[
        '玩法_3v3_progress_red_ocr', '玩法_3v3_progress_red_observed',
        '玩法_3v3_progress_red_enemy_defeated']))
    all_('result_progress', 'continue_text', 'continue_gold', 'result_title',
         'progress_start', 'progress_blue', 'progress_red')
    all_('progress_continue', 'result_progress')

    text('personal_rating', [523,352,230,48], r'^表现评分[:：]\s*[0-9]+(?:[.][0-9]+)?$')
    text('personal_progress', [437,422,170,32], r'^战场进度[:：]\s*[0-9]+(?:[.][0-9]+)?%$')
    text('personal_coins', [688,422,162,32], r'^获得金鱼币[:：]\s*[0-9]+$')
    text('personal_damage', [565,458,132,30], r'^总伤害量[:：]\s*[0-9]+(?:[.][0-9]+)?[万亿]?$')
    all_('result_personal', 'continue_text', 'continue_gold', 'result_title',
         'personal_rating', 'personal_progress', 'personal_coins', 'personal_damage')
    all_('personal_continue', 'result_personal')
    return graph


def combat_nodes():
    graph = {}
    def add(name, kind, **param):
        graph['玩法_3v3_'+name] = dict(recognition=dict(type=kind,param=param),
            action=dict(type='DoNothing'),next=[],on_error=[],timeout=1000,pre_delay=0,post_delay=0)
    def all_(name,*parts,box=0):
        add(name,'And',all_of=['玩法_'+p for p in parts],box_index=box)
    def text(name,roi,expected):
        add(name,'OCR',roi=roi,expected=[expected],threshold=.8,model='pve_navigation',only_rec=True)
    def color(name,roi,lower,upper,count):
        add(name,'ColorMatch',roi=roi,lower=[lower],upper=[upper],count=count,connected=False)

    # After the acknowledged Complete button, this observed panel stays up
    # until the decision countdown ends. It authorizes read-only entry waiting,
    # never a gesture, replayed preparation or a current battle receipt.
    text('decision_timer', [589,49,104,33], r'^决策时间$')
    text('decision_info', [596,107,99,42], r'^战场信息$')
    text('decision_cards', [738,107,154,42], r'^队友卡牌$')
    text('decision_recommend', [893,107,169,42], r'^推荐搭配$')
    text('decision_map', [814,146,100,40], r'^(?:樱之谷|暗之狱|鸦之巢|雾隐湖|炎之窟)$')
    text('decision_difficulty', [915,146,90,40], r'^(?:新手|困难)$')
    all_('decision_wait', *('3v3_decision_'+part for part in
        ('timer','info','cards','recommend','map','difficulty')))
    # This full fixed rule is metadata on the initial decision page. The
    # battle scope can distinguish its one OCR hit from a revival dialog;
    # the broad revival detector itself remains unchanged.
    text('decision_no_relay_effect', [759,195,332,40],
         r'^独行[：:]\s*接力禁止[，,]\s*BOSS血量降低8%$')

    # This mode has no pause bars. Keep its fish counter and progress track
    # separate from arena/family HUDs, and require both full movement icons.
    add('fish_icon','TemplateMatch',roi=[1050,0,65,66],
        template=['local-3v3-goldfish-counter.png'],threshold=.9)
    text('fish_amount',[1110,7,80,37],r'^[0-9]{1,6}$')
    color('runner_track',[700,59,72,6],[210,210,210],[255,255,255],240)
    all_('runner_hud','3v3_fish_icon','3v3_fish_amount','3v3_runner_track','slide_icon','jump_white')
    all_('boss_hud','3v3_fish_icon','3v3_fish_amount','boss_hud')
    add('hud','Or',any_of=['玩法_3v3_runner_hud','玩法_3v3_boss_hud'])
    all_('jump_ready','3v3_hud','jump_white',box=1)
    all_('flip_ready','3v3_boss_hud','flip_icon',box=1)

    # The game automatically opens this progress overview after this player
    # dies. It is a read-only wait surface, never a completed battle receipt.
    text('spectator_loading_text',[442,331,400,60],r'^正在获取战场数据$')
    color('spectator_loading_dark',[1090,130,70,70],[0,0,0],[35,35,35],4800)
    all_('spectator_loading','3v3_spectator_loading_text','3v3_spectator_loading_dark')
    text('spectator_return',[592,649,99,36],r'^返回$')
    text('spectator_start',[185,301,55,34],r'^起点$')
    percent=r'^(?:100(?:[.]0+)?|[0-9]{1,2}(?:[.][0-9]+)?)%$'
    text('spectator_blue',[1123,267,140,43],percent)
    text('spectator_red',[1123,330,140,43],percent)
    color('spectator_blue_bar',[244,295,38,21],[30,95,150],[65,155,230],740)
    color('spectator_red_bar',[244,325,38,21],[230,25,25],[255,95,95],740)
    all_('spectator','3v3_spectator_return','3v3_spectator_start',
         '3v3_spectator_blue','3v3_spectator_red','3v3_spectator_blue_bar','3v3_spectator_red_bar')
    return graph
