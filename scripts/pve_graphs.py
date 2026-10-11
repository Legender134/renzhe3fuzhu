"""Recognition-only public PVE closure; pinned MIT templates, no upstream actions."""
import json
from copy import deepcopy
from gameplay_graphs import gameplay_graphs

def pve_graphs(source):
    graph={}
    def add(n,r): graph['玩法_'+n]=dict(recognition=r,action={'type':'DoNothing'},next=[],on_error=[],timeout=1000,pre_delay=0,post_delay=0)
    def ocr(n,roi,text,only=False): add(n,{'type':'OCR','param':dict(roi=roi,expected=[text],threshold=.8,only_rec=only)})
    def both(n,*parts,box=0): add(n,{'type':'And','param':{'all_of':['玩法_'+x for x in parts],'box_index':box}})
    def either(n,*parts): add(n,{'type':'Or','param':{'any_of':['玩法_'+x for x in parts]}})
    def alias(n,up): add(n,{'type':'And','param':{'all_of':['日常试炼_'+up]}})
    def template(n,roi,*files): add(n,{'type':'TemplateMatch','param':{'roi':roi,'template':list(files),'green_mask':True,'threshold':.85}})
    def color(n,roi,lo,hi,count): add(n,{'type':'ColorMatch','param':{'roi':roi,'lower':[lo],'upper':[hi],'count':count,'connected':False}})
    def target(n,roi,*proof):
        add(n+'_box',{'type':'DirectHit','param':{'roi':roi}}); both(n,*proof,n+'_box',box=len(proof))
    for n in ('home_gathering','gathering','gathering_bounty','daily_card','bounty_parent','bounty_lobby','left_endpoint','right_endpoint'):
        alias(n,n)
    target('gathering_scan_left',[1030,350,25,25],'gathering'); target('gathering_scan_right',[230,350,25,25],'gathering')
    ocr('bounty_count_label',[85,145,200,55],r'^今日奖励剩余次数[:：]$')
    ocr('bounty_count',[85,145,230,60],r'^今日奖励剩余次数[:：][0-4]$')
    alias('pve_reward','reward_receipt'); alias('reward_dismiss','receipt_dismiss')
    for task in ('bounty','treasure','weekly_summon','weekly_summon_ssplus'): both(task+'_settlement','pve_reward')
    ocr('pve_revive',[280,180,900,515],r'^(?:是否复活|立即复活|复活|继续接力|接力|免费接力|勾玉接力|复活倒计时.*)$')
    # These four stop leaves keep the original crop/text/threshold.
    # The smaller pinned Chinese model avoids repeated v5 OCR overrunning the
    # action deadline on Android. PVE reuses them in combat; positive target,
    # death, relay selector and settlement proofs retain v5.
    navigation_sources=gameplay_graphs(source)['扩展玩法'] | graph
    navigation_guards=('friend_overlay','pause_dialog','unknown_dialog','pve_revive')
    for name in navigation_guards:
        recognition=deepcopy(navigation_sources['玩法_'+name]['recognition'])
        recognition['param']['model']='pve_navigation'
        add('pve_navigation_'+name,recognition)
    either('pve_navigation_guard',*('pve_navigation_'+n for n in navigation_guards),'relay_selector')
    ocr('room_prepare_text',[945,612,320,97],r'^准备$')
    ocr('room_prepared_text',[945,612,320,97],r'^取消准备$')
    ocr('room_deploy',[345,664,180,48],r'^战斗部署$')
    ocr('room_level',[345,70,170,55],r'^[Ll][Vv][.]?\d{1,3}$')
    ocr('room_boss',[345,27,210,55],r'^(?:刀疤蝠|血影|青炎剑|歼灭者\s*V\s*型|鬼头陀|焰纹黑龙)$')
    both('bounty_room','room_prepare_text','room_deploy','room_level','room_boss')
    both('bounty_prepared','room_prepared_text','room_deploy','room_level','room_boss')
    both('bounty_prepare','room_prepare_text')
    ocr('bounty_intro',[300,100,750,430],r'^[AB]级每日悬赏$')
    # First visible public tile: identity, grade and join glyph must coincide.
    alias('bounty_plus','first_A_plus')
    ocr('bounty_row_team',[355,210,92,35],r'^[12]/3$')
    for grade in ('A','B'):
        ocr('bounty_row_grade_'+grade,[99,190,72,65],'^'+grade+'$')
        ocr('bounty_room_grade_'+grade,[301,17,38,42],'^'+grade+'$')
        for boss in ('刀疤蝠','血影','青炎剑','歼灭者V型','鬼头陀','焰纹黑龙'):
            key='bounty_'+grade+'_'+boss
            ocr(key+'_name',[190,270,155,68],'^'+boss.replace('V',r'\s*V\s*')+'$')
            ocr(key+'_room_name',[345,27,220,55],'^'+boss.replace('V',r'\s*V\s*')+'$')
            both('bounty_row_'+key,'bounty_lobby','bounty_row_grade_'+grade,key+'_name','bounty_row_team','bounty_plus')
            both('bounty_join_'+key,'bounty_plus')
            both('bounty_room_'+key,'bounty_room_grade_'+grade,key+'_room_name')
    # Recorded bounty_join.png / lobby_ready.png show the next card 375 px
    # to the right; no unrecorded lower row or scrolling geometry is inferred.
    ocr('bounty_slot_1_team',[730,210,92,35],r'^[12]/3$')
    ocr('bounty_slot_1_expired_card',[725,275,110,65],r'^已失效$')
    ocr('bounty_full_toast',[450,225,380,65],r'^加入失败，队伍人数已满$')
    add('bounty_join_failed_toast',dict(type='Or',param=dict(
        any_of=['日常试炼_join_expired_toast','玩法_bounty_full_toast'])))
    either('bounty_slot_1_expired','bounty_slot_1_expired_card','bounty_join_failed_toast')
    add('bounty_slot_1_plus',{'type':'ColorMatch','param':{'roi':[725,250,105,115],
        'lower':[[235,145,55]],'upper':[[255,205,105]],'count':900,'connected':True}})
    for grade in ('A','B'):
        ocr('bounty_slot_1_grade_'+grade,[474,190,72,65],'^'+grade+'$')
        for boss in ('刀疤蝠','血影','青炎剑','歼灭者V型','鬼头陀','焰纹黑龙'):
            key='bounty_'+grade+'_'+boss
            ocr('bounty_slot_1_'+key+'_name',[565,270,155,68],'^'+boss.replace('V',r'\s*V\s*')+'$')
            both('bounty_row_slot_1_'+key,'bounty_lobby','bounty_slot_1_grade_'+grade,
                 'bounty_slot_1_'+key+'_name','bounty_slot_1_team','bounty_slot_1_plus')
            both('bounty_join_slot_1_'+key,'bounty_slot_1_plus')
    ocr('bounty_ranking_title',[550,50,350,80],r'^[AB]级每日悬赏$'); alias('ranking_confirm','ranking_confirm')
    both('bounty_ranking','bounty_ranking_title','ranking_confirm'); both('bounty_rank_dismiss','bounty_ranking','ranking_confirm',box=1)
    for n,up in [('empty','empty_lobby'),('cooldown','refresh_cooldown'),('refresh','refresh')]: alias('bounty_'+n,up)
    add('bounty_expired',dict(type='Or',param=dict(
        any_of=['日常试炼_join_expired','玩法_bounty_full_toast'])))
    ocr('bounty_closed',[300,200,700,340],r'^每日悬赏暂未开放$')

    add('summon_entry',deepcopy(json.loads((source/'assets/resource/pipeline/S_SS+.json').read_text('utf8'))['S_SS+点击召令悬赏']['recognition']))
    ocr('summon_title',[95,3,285,93],r'^召[令合冷]悬[赏賞]$')
    ocr('summon_owned',[1000,632,240,72],r'^我的召[令合]悬[赏賞]$')
    both('summon_lobby','summon_title','summon_owned')
    ocr('summon_empty_text',[360,320,560,85],r'^当前没有队伍，请尝试刷新$'); both('summon_empty','summon_lobby','summon_empty_text')
    ocr('summon_locked',[290,215,690,285],r'通过.*等级测试后开启')
    ocr('summon_join_available',[170,190,130,66],r'^(?:悬赏|【悬赏】)$')
    either('summon_available','summon_empty_text','summon_join_available'); both('summon_unlocked','summon_lobby','summon_available')
    for grade,x,cx in [('S',870,352),('SS+',970,503)]:
        # Native UI evidence: dark brown center selected, parchment center off.
        ocr('filter_label_'+grade,[x+27,151,52 if grade=='S' else 90,42],'^'+grade.replace('+',r'\+')+'$')
        graph['玩法_filter_label_'+grade]['recognition']['param']['threshold']=.78
        if grade=='S':
            graph['玩法_filter_label_S']['recognition']=dict(type='TemplateMatch',param=dict(
                roi=[897,151,52,42],template=['local-summon-filter-s-tight.png'],green_mask=False,threshold=.9))
        color('filter_dark_'+grade,[x,163,14,14],[60,20,0],[130,90,45],170)
        color('filter_light_'+grade,[x,163,14,14],[160,110,55],[255,225,180],165)
        both('filter_'+grade+'_on','summon_lobby','filter_label_'+grade,'filter_dark_'+grade)
        both('filter_'+grade+'_off','summon_lobby','filter_label_'+grade,'filter_light_'+grade)
        target('filter_'+grade,[x-3,157,22,22],'summon_lobby','filter_label_'+grade)
        ocr('summon_'+grade+'_value',[cx,154,20,35],r'^[0-7]$' if grade=='S' else r'^[01]$',True)
        graph['玩法_summon_'+grade+'_count']=deepcopy(graph['玩法_summon_'+grade+'_value'])
        ocr('summon_grade_'+grade,[90,188,85,60] if grade=='S' else [90,195,85,78],'^'+grade.replace('+',r'\+')+'$')
        ocr('summon_room_grade_'+grade,[260,5,100,100],'^'+grade.replace('+',r'\+')+'$')
        if grade=='S':
            graph['玩法_summon_room_grade_S']['recognition']['param']['model']='pve_navigation'
        both('summon_row_summon_'+grade,'summon_lobby','summon_grade_'+grade,'summon_public_size','summon_plus')
        if grade=='S':
            # Factor the original fresh S proofs; keep the full row and plus box.
            both('summon_join_summon_S','summon_row_summon_S','summon_available',
                 'filter_label_S','filter_dark_S','filter_label_SS+','filter_light_SS+','summon_plus',box=6)
        else:both('summon_join_summon_'+grade,'summon_plus')
        both('summon_room_summon_'+grade,'summon_room_grade_'+grade)
    ocr('summon_public_size',[398,202,50,40],r'^[1-4]/5$')
    color('summon_plus',[350,250,105,115],[235,145,55],[255,205,105],900)
    both('summon_room','room_prepare_text','room_deploy','room_level')
    both('summon_prepared','room_prepared_text','room_deploy','room_level')
    both('summon_prepare','room_prepare_text')
    ocr('summon_intro',[280,100,750,440],r'^(?:S|SS\+)级召令悬赏$')
    ocr('summon_refresh_text',[1065,140,160,60],r'^刷新$'); both('summon_refresh','summon_lobby','summon_refresh_text',box=1)
    # Refresh re-proves every eligibility/filter leaf once on the new frame.
    for grade,other in [('S','SS+'),('SS+','S')]:
        both('summon_refresh_'+grade,'summon_lobby','summon_available',
             'filter_label_'+grade,'filter_dark_'+grade,'filter_label_'+other,
             'filter_light_'+other,'summon_refresh_text',box=6)
    ocr('summon_cooldown',[1130,150,65,40],r'^(?:0[0-5]秒|[1-5]s)$')
    ocr('summon_full_toast',[450,225,380,65],r'^加入失败，队伍人数已满$')
    add('summon_expired',dict(type='Or',param=dict(
        any_of=['日常试炼_join_expired','玩法_summon_full_toast'])))
    ocr('summon_closed',[300,200,700,340],r'^召令悬赏暂未开放$')
    ocr('summon_rank_title',[400,35,530,100],r'^(?:S|SS\+)级(?:召令)?悬赏$')
    both('summon_ranking','summon_rank_title','ranking_confirm'); both('summon_rank_dismiss','summon_ranking','ranking_confirm',box=1)

    template('treasure_entry',[8,70,1259,580],'藏宝图.png','藏宝图1.png')
    ocr('treasure_main_title',[75,0,330,100],r'^藏宝图$')
    ocr('treasure_find_text',[1020,616,245,94],r'^寻找队伍$')
    both('treasure_main','treasure_main_title','treasure_find_text'); both('treasure_find','treasure_main','treasure_find_text',box=1)
    ocr('treasure_refresh_text',[870,615,166,92],r'^刷新$')
    ocr('treasure_cooldown',[870,615,166,92],r'^\d{1,2}[sS秒]$')
    either('treasure_list_control','treasure_refresh_text','treasure_cooldown'); both('treasure_lobby','treasure_main_title','treasure_list_control')
    both('treasure_refresh','treasure_lobby','treasure_refresh_text',box=1)
    ocr('treasure_empty',[300,210,690,350],r'^(?:当前没有队伍，请尝试刷新|暂无队伍)$')
    alias('treasure_expired','join_expired'); ocr('treasure_closed',[300,210,690,350],r'^(?:活动已结束|本期活动已结束)$')
    ocr('treasure_counts_text',[1022,616,242,93],r'^助力次数.*$')
    both('treasure_counts_toggle','treasure_lobby','treasure_counts_text',box=1)
    ocr('treasure_counts_panel',[1048,357,187,135],r'^(?:今日.*|.*品.*)$')
    for quality in ('凡品','珍品','绝品'):
        template('treasure_count_label_'+quality,[1046,347,187,301],'藏宝图次数'+quality[0]+'.png')
        add('treasure_'+quality+'_count',{'type':'OCR','param':{'roi':'玩法_treasure_count_label_'+quality,'roi_offset':[105,-10,22,23],'expected':[r'^[0-9]$'],'only_rec':True,'threshold':.85}})
        template('treasure_room_quality_'+quality,[77,14,87,72],'藏宝图'+quality+'.png')
        for area in ('云之国','海之国','神炎国','雷王山'):
            key='treasure_'+quality+'_'+area
            ocr(key+'_row_title',[220,124,390,84],'^'+quality+r'\s*'+area+'$')
            # Top-left public map only: row title and its adjacent join button.
            ocr(key+'_join',[315,240,150,65],r'^加入队伍$')
            both('treasure_row_'+key,'treasure_lobby',key+'_row_title',key+'_join')
            both('treasure_join_'+key,key+'_join')
            both('treasure_room_'+key,'treasure_room_quality_'+quality,'treasure_room_area_'+area)
    for area in ('云之国','海之国','神炎国','雷王山'): template('treasure_room_area_'+area,[159,14,147,72],'藏宝图'+area+'.png')
    ocr('treasure_room_title',[736,11,544,92],r'^队伍$')
    both('treasure_room','treasure_room_title','room_prepare_text'); both('treasure_prepare','room_prepare_text')
    both('treasure_prepared','treasure_room_title','room_prepared_text')
    ocr('treasure_intro',[300,100,700,450],r'^(?:藏宝图挑战|探索开始)$')
    ocr('treasure_rank_title',[400,20,570,100],r'^(?:藏宝图结算|藏宝图挑战)$')
    both('treasure_ranking','treasure_rank_title','ranking_confirm'); both('treasure_rank_dismiss','treasure_ranking','ranking_confirm',box=1)

    template('family_icon',[760,370,250,170],'家族.png'); both('home_family','home','family_icon',box=1)
    ocr('family_honor',[1130,677,150,43],r'^家族荣誉$')
    # Detection can drop the first glyph when a courtyard character overlaps
    # the label's left margin. Decode the full four-glyph label directly.
    ocr('family_dress',[1030,677,103,33],r'^家族换装$')
    graph['玩法_family_dress']['recognition']['param']['only_rec']=True
    both('family_home','family_honor','family_dress')
    target('family_right',[1160,345,30,50],'family_home')
    ocr('family_portal_title',[1070,160,175,100],r'^备战副本$'); ocr('family_portal_ready',[1080,200,175,60],r'^可挑战[!！]?$')
    both('family_adventure_labeled','family_home','family_portal_title','family_portal_ready')
    # The closed preparation week removes both floating labels. The fixed
    # portal pedestal remains; require it in this courtyard, never blue alone.
    template('family_portal_pillar',[950,480,65,140],'local-family-portal-pillar.png')
    graph['玩法_family_portal_pillar']['recognition']['param'].update(green_mask=False,threshold=.9)
    both('family_adventure_unlabeled','family_home','family_return','family_portal_pillar')
    either('family_adventure','family_adventure_labeled','family_adventure_unlabeled')
    target('family_portal',[1080,335,110,220],'family_adventure')
    template('family_return',[0,0,155,130],'家族返回按钮.png')
    ocr('family_welcome_text',[515,340,255,65],r'^欢迎加入$')
    color('family_welcome_black',[200,325,280,75],[0,0,0],[12,12,12],20500)
    both('family_welcome','family_welcome_text','family_welcome_black')
    target('family_welcome_close',[200,570,180,75],'family_welcome')
    color('family_intro_blue',[0,0,1200,300],[0,15,60],[100,170,255],90000)
    ocr('family_intro_reward',[0,485,1250,175],r'.*参与挑战.*领取.*丰富奖励.*')
    both('family_intro','family_intro_reward','family_intro_blue','family_intro_x')
    template('family_intro_x',[1175,182,90,83],'叉叉0.png','叉叉1.png','叉叉2.png'); both('family_intro_close','family_intro','family_intro_x',box=1)
    # Stable artistic heading is sometimes OCR'd as 深瀾冒险 during animation.
    # Keep its fixed-position pixel identity plus the separate cards label.
    template('family_main_title',[90,0,260,105],'local-family-main-title.png')
    graph['玩法_family_main_title']['recognition']['param']['threshold']=.9
    ocr('family_main_cards',[700,51,133,47],r'^深渊卡牌$'); both('family_main','family_main_title','family_main_cards')
    ocr('prepare_entry_text',[315,535,200,52],r'^备战副本$'); ocr('prepare_open_text',[350,566,155,35],r'^已开启$')
    both('prepare_entry','family_main','prepare_entry_text','prepare_open_text',box=1)
    ocr('prepare_closed_text',[310,566,210,35],r'^本周副本挑战结束$')
    both('prepare_closed','family_main','prepare_entry_text','prepare_closed_text')
    ocr('abyss_closed_text',[770,567,210,31],r'^(?:周五20[:：]00[—–－-]21[:：]00开启|本周深渊挑战已结束)$')
    both('abyss_closed','family_main','abyss_closed_text')
    ocr('abyss_open_text',[750,557,270,45],r'^(?:已开启|进行中)$'); both('abyss_open','family_main','abyss_open_text')
    ocr('abyss_entry_text',[790,529,150,40],r'^深渊挑战$'); both('abyss_entry','family_main','abyss_entry_text',box=1)
    ocr('prepare_lobby_title',[82,0,210,85],r'^备战副本$')
    ocr('prepare_progress_label',[160,420,260,42],r'^个人累计进度[:：]\d+$')
    ocr('prepare_progress_value',[328,425,100,30],r'^\d{1,6}$',True)
    ocr('prepare_progress',[155,418,280,48],r'^个人累计进度[:：]\d+$')
    ocr('prepare_challenge_text',[1028,415,122,57],r'^挑战$')
    both('prepare_lobby','prepare_lobby_title','prepare_progress','prepare_challenge_text')
    both('prepare_challenge','prepare_lobby','prepare_challenge_text',box=1)
    # Collapsing the loadout exposes the last 口 at x=625. Its reward dot
    # overlaps the top stroke, read as 日 in the recorded claimable state.
    ocr('prepare_rewards_text',[515,416,130,52],r'^奖励(?:入[口日])?[»〉》>]*$')
    both('prepare_rewards','prepare_lobby','prepare_rewards_text',box=1)
    ocr('prepare_loadout_expanded',[610,440,390,32],r'Lv[.]?\d+')
    target('prepare_loadout_collapse',[591,426,19,33],'prepare_lobby','prepare_loadout_expanded')
    levels=('拯救神木','逃离森林','消灭蝙蝠','收集金币','消灭河豚','收集礼带','切西瓜','守护春日')
    for level in levels:
        # The recorded current full title adds 祭. Keep the same internal
        # level and old complete title; neither prefixes nor extra suffixes fit.
        title=r'^(?:守护春日|守护春日祭)$' if level=='守护春日' else '^'+level+'$'
        ocr('prepare_title_'+level,[235,108,260,54],r'^收集礼[带帶]$' if level=='收集礼带' else title)
        # Any selected card rises by 38 pixels. Keep each title inside its own
        # column while covering both recorded positions, including re-entry.
        for slot,x in enumerate((236,604,976)):
            ocr('prepare_slot_'+str(slot)+'_'+level,[x,536,192,100],title)
    ocr('prepare_reward_panel_title',[572,192,158,43],r'^奖励信息$')
    template('prepare_reward_x',[938,160,86,82],'叉叉0.png','叉叉1.png','叉叉2.png','叉叉3.png','叉叉4.png','叉叉5.png')
    both('prepare_reward_panel','prepare_reward_panel_title','prepare_reward_x')
    both('prepare_reward_close','prepare_reward_panel','prepare_reward_x',box=1)
    for row,y in enumerate((290,421)):
        ocr('prepare_reward_fraction_'+str(row),[690,y,148,43],r'^\d{1,6}/\d{1,6}$',True)
        ocr('prepare_claim_text_'+str(row),[875,y,94,44],r'^领取(?:奖励)?$')
        both('prepare_claim_'+str(row),'prepare_reward_panel','prepare_claim_text_'+str(row),box=1)
        ocr('prepare_claimed_'+str(row),[866,y,117,44],r'^已领取$')
    both('prepare_all_claimed','prepare_reward_panel','prepare_claimed_0','prepare_claimed_1')
    ocr('prepare_reward_title',[535,75,230,75],r'^恭喜获得$')
    ocr('prepare_reward_coins',[0,330,1280,300],r'^家族币$')
    ocr('prepare_reward_confirm',[510,600,260,90],r'^确定$')
    both('prepare_reward','prepare_reward_title','prepare_reward_coins','prepare_reward_confirm')
    both('prepare_reward_dismiss','prepare_reward','prepare_reward_confirm',box=1)
    ocr('prepare_end_title',[465,145,345,105],r'^挑战[结結]束$')
    ocr('prepare_end_label',[485,278,130,40],r'^本局贡献$')
    ocr('prepare_contribution',[660,278,45,35],r'^\d{1,6}$',True)
    ocr('prepare_continue_text',[505,613,258,46],r'^点击任意位置继续$')
    both('weekly_prepare_settlement','prepare_end_title','prepare_end_label','prepare_continue_text')
    both('prepare_continue','weekly_prepare_settlement','prepare_continue_text',box=1)
    ocr('prepare_intro',[485,10,300,85],r'^(?:准备开始|挑战开始)$')

    ocr('abyss_lobby_title',[70,0,310,90],r'^深渊挑战$'); ocr('abyss_refresh_text',[0,568,270,151],r'^刷新队伍$')
    both('abyss_lobby','abyss_lobby_title','abyss_refresh_text'); both('abyss_refresh','abyss_lobby','abyss_refresh_text',box=1)
    ocr('abyss_ended_text',[750,480,305,52],r'^本周深渊挑战已结束$')
    both('abyss_ended','abyss_lobby','abyss_ended_text')
    template('abyss_join_icon',[196,556,1066,163],'深渊挑战加入队伍.png')
    both('abyss_row_public','abyss_lobby','abyss_join_icon'); both('abyss_join_public','abyss_row_public','abyss_join_icon',box=1)
    ocr('abyss_room_label',[825,595,149,124],r'^深渊卡?$')
    both('abyss_room','abyss_room_label','room_prepare_text'); both('abyss_room_public','abyss_room')
    both('abyss_prepare','abyss_room','room_prepare_text',box=1); both('abyss_prepared','abyss_room_label','room_prepared_text')
    ocr('abyss_empty',[300,220,600,200],r'^(?:暂无队伍|当前没有队伍，请尝试刷新)$')
    ocr('abyss_cooldown',[0,580,260,120],r'^刷新队伍[（(]?\d+[s秒][）)]?$'); alias('abyss_expired','join_expired')
    ocr('abyss_intro',[300,150,690,300],r'^深渊挑战开始$')
    both('abyss_cards_open','abyss_room_label')
    ocr('abyss_card_page',[175,405,950,45],r'深渊卡只能在周五深渊BOSS挑战使用.*每张卡只能使用一次',True)
    for slot in range(6):
        x=75+208*slot
        ocr('abyss_slot_'+str(slot)+'_empty',[x,194,100,50],r'^未选择$')
        ocr('abyss_slot_'+str(slot)+'_name',[x-45,285,180,50],r'^(?!未选择$)[\u4e00-\u9fff]{2,12}$')
        target('abyss_slot_'+str(slot),[x,194,100,50],'abyss_card_page','abyss_slot_'+str(slot)+'_empty')
    color('abyss_inventory_blank',[100,465,1050,190],[90,75,118],[115,100,145],195000)
    both('abyss_visible_cards_empty','abyss_card_page','abyss_inventory_blank',*('abyss_slot_'+str(i)+'_empty' for i in range(6)))
    # Candidate owned-card layout derives from the source's lower-card-text →
    # select → exact 装备 route. No acquire/购买 branch is present. Positive
    # owned-card samples are still required before claiming live coverage.
    ocr('abyss_owned_card_name',[25,500,220,95],r'^(?!购买$|领取$|未选择$)[\u4e00-\u9fff]{2,12}$')
    both('abyss_owned_cards','abyss_card_page','abyss_owned_card_name')
    both('abyss_owned_card','abyss_owned_card_name')
    ocr('abyss_equip_text',[785,470,275,170],r'^装备$'); both('abyss_equip','abyss_owned_cards','abyss_equip_text',box=1)
    template('abyss_cards_x',[1087,0,190,122],'叉叉0.png','叉叉1.png','叉叉2.png','叉叉3.png','叉叉4.png','叉叉5.png')
    both('abyss_cards_close','abyss_cards_x')
    ocr('abyss_result_title',[400,65,500,110],r'^深渊挑战结算$')
    ocr('abyss_result_score',[350,220,570,170],r'^本局(?:贡献|积分)[：:]?\d+$')
    ocr('abyss_result_button',[456,576,370,143],r'^(?:继续|确定)$')
    both('weekly_abyss_settlement','abyss_result_title','abyss_result_score','abyss_result_button')
    both('abyss_result_dismiss','weekly_abyss_settlement','abyss_result_button',box=1)
    # Preserve each state predicate separately. Repeated v5 state OCR exceeded
    # Android's action deadline even after the four stop checks were faster.
    combat_sources=navigation_sources | graph
    for name in ('death','card_shop','opponent_wait','prepare_intro','loading_text'):
        recognition=deepcopy(combat_sources['玩法_'+name]['recognition'])
        recognition['param']['model']='pve_navigation'
        add('pve_fast_'+name,recognition)
    either('pve_fast_loading','pve_fast_loading_text','loading_black','loading_bottom_text')
    # Recorded same-crop positives retain the full page/count/layout proof.
    # Keep v5 for progress and every level title: tiny detection splits the
    # forest title into separate glyphs on the dimmed reward panel.
    graph['玩法_prepare_loadout_expanded']['recognition']['param']['model']='pve_navigation'
    graph['玩法_prepare_lobby_title']['recognition']['param']['model']='pve_navigation'
    graph['玩法_prepare_challenge_text']['recognition']['param']['model']='pve_navigation'
    plans={'bounty':dict(mode='public_general',max_runs=1,room_wait_seconds=60),'treasure':dict(mode='public',max_runs=1,room_wait_seconds=60),
        'weekly_summon':dict(mode='public',max_runs=1,room_wait_seconds=60,grade='S'),
        'weekly_summon_ssplus':dict(mode='public',max_runs=1,room_wait_seconds=60,grade='SS+'),
        'weekly_prepare':dict(mode='bounded_basic',max_runs=1),'weekly_abyss':dict(mode='public',max_runs=1,room_wait_seconds=60)}
    for task,plan in plans.items(): graph['玩法_'+task+'entry']=dict(action={'type':'Custom','param':{'custom_action':'GameplayFlow','custom_action_param':dict(task=task,**plan)}},next=[],on_error=[],max_hit=1)
    return {'公共周常':graph}
