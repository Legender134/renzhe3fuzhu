"""Recognition-only 3v3 daily panel from recorded top/bottom layouts."""


def duel_daily_graphs():
    graph = {}
    def add(name, recognition):
        graph['玩法_3v3_daily_'+name] = dict(recognition=recognition, action={'type':'DoNothing'},
            next=[], on_error=[], timeout=1000, pre_delay=0, post_delay=0)
    def ocr(name, roi, expected):
        add(name, {'type':'OCR','param':{'roi':roi,'expected':[expected],'threshold':.8}})
    def both(name, *parts, box=0):
        add(name, {'type':'And','param':{'all_of':['玩法_3v3_daily_'+p for p in parts],'box_index':box}})
    def target(name, roi):
        add(name+'_box', {'type':'DirectHit','param':{'roi':roi}})
        both(name, 'panel', name+'_box', box=1)

    ocr('lobby_title', [95,8,220,70], r'^3[Vv]3决斗场$')
    ocr('entry_label', [849,77,76,24], r'^每日任务$')
    # The S29 art causes the detector to split this complete four-character
    # line into 日任. Keep all four letters with their outline and the exact
    # phrase/confidence, excluding the animated art above and to the right.
    graph['玩法_3v3_daily_entry_label']['recognition']['param']['only_rec'] = True
    both('lobby', 'lobby_title', 'entry_label')
    both('open', 'lobby', 'entry_label', box=1)
    # Observed full-screen season notice: tapping its own text dismisses it.
    # Keep this independent from lobby buttons visible through the dim layer.
    ocr('season_notice_text', [370,305,545,50],
        r'^各位忍忍们[，,]?\s*距本赛季结束还有\s*(?:[1-9]|1\d|2[0-4])\s*小时$')
    add('season_notice_black', {'type':'ColorMatch','param':{
        'roi':[350,248,575,165],'lower':[[0,0,0]],'upper':[[25,25,25]],
        'count':70000,'connected':False}})
    both('season_notice', 'lobby_title', 'season_notice_text', 'season_notice_black', box=1)
    # Recorded S28 beginner reward. This is a free offer, not a shop or a
    # generic claim button; other tiers/seasons remain unproved.
    ocr('season_reward_title', [455,218,350,65], r'^S28\s*赛季奖励$')
    ocr('season_reward_rank', [587,295,130,35], r'^初心奖励$')
    ocr('season_reward_quantity', [651,411,43,38], r'^50$')
    ocr('season_reward_claim', [588,497,108,40], r'^领取$')
    for name in ('season_reward_title','season_reward_rank','season_reward_quantity','season_reward_claim'):
        graph['玩法_3v3_daily_'+name]['recognition']['param'].update(model='pve_navigation',only_rec=True)
    add('season_reward_jade', {'type':'ColorMatch','param':{
        'roi':[610,363,35,40],'lower':[[5,140,70]],'upper':[[130,255,220]],
        'count':500,'connected':False}})
    add('season_reward_button', {'type':'ColorMatch','param':{
        'roi':[555,503,30,30],'lower':[[215,160,30]],'upper':[[255,240,160]],
        'count':650,'connected':False}})
    add('season_reward_surface', {'type':'ColorMatch','param':{
        'roi':[15,210,380,300],'lower':[[0,0,0]],'upper':[[25,25,25]],
        'count':105000,'connected':False}})
    both('season_reward', 'lobby_title', 'season_reward_title', 'season_reward_rank',
         'season_reward_quantity', 'season_reward_jade', 'season_reward_button', 'season_reward_claim',
         'season_reward_surface', box=6)
    # Cross-season (S29+) generalized beginner/tier reward keeping all 8 independent proofs.
    ocr('season_reward_title_any', [455,218,350,65], r'^S(?:29|[3-9]\d|[1-9]\d{2})\s*赛季奖励$')
    ocr('season_reward_rank_any', [540,295,220,38], r'^(?:初心|新锐|精英|豪杰|宗师|影忍|极忍|无双)奖励$')
    ocr('season_reward_quantity_any', [635,411,80,38], r'^[1-9]\d{1,3}$')
    for name in ('season_reward_title_any','season_reward_rank_any','season_reward_quantity_any'):
        graph['玩法_3v3_daily_'+name]['recognition']['param'].update(model='pve_navigation',only_rec=True)
    both('season_reward_any', 'lobby_title', 'season_reward_title_any', 'season_reward_rank_any',
         'season_reward_quantity_any', 'season_reward_jade', 'season_reward_button', 'season_reward_claim',
         'season_reward_surface', box=6)
    ocr('season_reward_received', [530,75,230,75], r'^恭喜获得$')
    ocr('closed_text', [910,449,175,40], r'^下次开启时间$')
    graph['玩法_3v3_daily_closed_text']['recognition']['param']['only_rec'] = True
    both('closed', 'lobby', 'closed_text')
    ocr('title', [565,125,155,42], r'^每日任务$')
    ocr('footer', [535,585,220,38], r'^每日5[:：]00重置任务$')
    add('close_x', {'type':'TemplateMatch','param':{'roi':[1125,95,75,70],
        'template':['叉叉'+str(i)+'.png' for i in (0,1,2,4,5)],'green_mask':True,'threshold':.85}})
    both('panel', 'title', 'footer', 'close_x')
    both('close', 'panel', 'close_x', box=1)
    # The recorded panel moves only about 34 pixels before its bottom limit.
    # These strokes remain inside the list and never touch rewards or footer.
    target('scroll_down', [770,450,20,20])
    target('scroll_up', [770,250,20,20])

    rows = {'participate': (r'^参加3场3[Vv]3比赛$', 3),
            'win': (r'^获得1场3[Vv]3胜利$', 1),
            'goldfish': (r'^收集2000个金鱼币$', 2000),
            'boss': (r'^累计击杀1个BOSS$', 1)}
    for page, ids, label_y, value_y in [
        ('top', ('participate','win','goldfish'), 212, 190),
        ('bottom', ('win','goldfish','boss'), 289, 267),
    ]:
        for index, ident in enumerate(ids):
            label, total = rows[ident]
            ocr(page+'_'+ident+'_label', [535,label_y+110*index,235,38], label)
            ocr(page+'_'+ident+'_value', [1020,value_y+110*index,125,33], r'^\d{1,6}\s*/\s*'+str(total)+'$')
    both('top', 'panel', 'top_participate_label', 'top_participate_value')
    both('bottom', 'panel', 'bottom_boss_label', 'bottom_boss_value')
    graph.update(s29_daily_nodes(graph))
    graph.update(narrow_daily_nodes())
    return {'决斗每日目标':graph}


def s29_daily_nodes(existing):
    """Only the four exact objectives observed on the October S29 panel."""
    prefix = '玩法_3v3_daily_'
    graph = {}
    def add(name, recognition):
        graph[prefix+name] = dict(recognition=recognition, action={'type':'DoNothing'},
            next=[], on_error=[], timeout=1000, pre_delay=0, post_delay=0)
    def both(name, *parts):
        add(name, {'type':'And','param':{'all_of':[prefix+p for p in parts], 'box_index':0}})
    rows = {
        'participate': (r'^参加3场3[Vv]3比赛$', 3),
        'boss': (r'^3[Vv]3中累计击杀2个[Bb][Oo][Ss][Ss]$', 2),
        'goldfish': (r'^收集2000个金鱼币$', 2000),
        'damage': (r'^累计对BOSS造成10万伤害$', 100000),
    }
    for page, ids, label_y, value_y in [
        ('top', ('participate','boss','goldfish'), 212, 190),
        ('bottom', ('boss','goldfish','damage'), 289, 267),
    ]:
        parts = ['panel']
        for index, ident in enumerate(ids):
            label, total = rows[ident]
            for part, roi, expected in [
                ('label', [535,label_y+110*index,270,38], label),
                ('value', [1020,value_y+110*index,125,33], r'^\d{1,6}\s*/\s*'+str(total)+'$'),
            ]:
                name = 's29_'+page+'_'+ident+'_'+part
                add(name, {'type':'OCR','param':{'roi':roi, 'expected':[expected],
                    'threshold':.8, 'only_rec':True, 'model':'pve_navigation'}})
                parts.append(name)
        both('s29_'+page, *parts)
    # Keep the original third-row identity, adding the observed S29 bottom
    # signature for the same bounded scrolling and close routine.
    graph[prefix+'bottom_legacy'] = existing[prefix+'bottom']
    add('bottom', {'type':'Or','param':{'any_of':[prefix+'bottom_legacy', prefix+'s29_bottom']}})
    from three_v_three_daily_claim_graphs import claim_nodes
    graph.update(claim_nodes(graph, existing))
    return graph


def narrow_daily_nodes():
    """Present-only chest icons from the recorded three-slot rewards panel."""
    graph = {}
    prefix = '玩法_narrow_daily_'
    def add(name, recognition):
        graph[prefix+name] = dict(recognition=recognition, action={'type':'DoNothing'},
            next=[], on_error=[], timeout=1000, pre_delay=0, post_delay=0)
    def ocr(name, roi, expected):
        add(name, {'type':'OCR','param':{'roi':roi,'expected':[expected],'threshold':.8}})
    def both(name, *parts, box=0):
        add(name, {'type':'And','param':{'all_of':[prefix+p for p in parts],'box_index':box}})

    ocr('entry_label', [865,65,65,35], r'^任务$')
    add('lobby', {'type':'And','param':{'all_of':['玩法_narrow_lobby',prefix+'entry_label'],'box_index':0}})
    both('open', 'lobby', 'entry_label', box=1)
    ocr('title', [595,108,115,45], r'^奖励$')
    ocr('rule_1', [317,360,640,34], r'^赛季开启时每日5[:：]00刷新一个宝箱[，,]?至多可以积累3个$')
    ocr('rule_2', [317,394,485,34], r'^宝箱[，,]?获得胜利可以解锁一个宝箱奖励[。.]?$')
    ocr('detail', [675,175,165,42], r'^决胜宝箱$')
    add('close_x', {'type':'TemplateMatch','param':{'roi':[965,57,94,94],
        'template':['local-narrow-reward-close.png'],'threshold':.95}})
    for slot, x, quantity_x in [('left',407,486), ('middle',588,666), ('right',768,846)]:
        # The upstream image also occurs on unproved boxes and is used solely
        # as a visible-icon identity, never an eligible/claim/action predicate.
        add(slot+'_icon', {'type':'TemplateMatch','param':{'roi':[x,208,103,102],
            'template':['决胜狭路亮色宝箱.png'],'threshold':.85}})
        # The full icon binds the pictured x1 badge; the independent digit ROI
        # avoids the multiplication glyph depressing OCR confidence.
        ocr(slot+'_quantity', [quantity_x,273,15,25], r'^1$')
        # Positive dark-chest proof from pinned upstream MR3A so an unreadable
        # bright chest is never silently classified as an empty slot.
        add(slot+'_dark_icon', {'type':'TemplateMatch','param':{'roi':[x,208,103,102],
            'template':['决胜狭路暗色宝箱.png'],'threshold':.85}})
    both('panel', 'title', 'rule_1', 'rule_2', 'close_x',
         'left_icon', 'left_quantity', 'middle_icon', 'middle_quantity', 'right_icon', 'right_quantity')
    # Full rules and quantities belong to the two independent read_panel()
    # observations. Fresh X dismissal rechecks this modal and all flow guards;
    # it never claims a chest or infers new reward/quantity evidence.
    both('close_identity', 'title', 'close_x', 'left_icon', 'middle_icon', 'right_icon')
    both('close', 'close_identity', 'close_x', box=1)
    # Generalized narrow rewards modal anchors for 0..3 bright chests.
    both('panel_frame', 'title', 'rule_1', 'rule_2', 'close_x')
    both('close_frame', 'panel_frame', 'close_x', box=1)
    return graph
