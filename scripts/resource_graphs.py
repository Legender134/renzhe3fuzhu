"""Closed resource entry graphs and read-only predicates.

Navigation visuals derive from pinned MR3A. Additional small neutral UI templates
and exact cost ROIs derive from inspected controller frames; local-ui-origin.json.
Receipt predicates are conservative candidates, not device-validated receipts.
"""
import json
from copy import deepcopy


def resource_graphs(source):
    pipeline=source/'assets/resource/pipeline'
    def visual(file,name):
        return deepcopy(json.loads((pipeline/(file+'.json')).read_text('utf-8'))[name]['recognition'])
    nodes={}
    def add(name,reco):
        nodes['预算_'+name]=dict(recognition=reco,action={'type':'DoNothing'},next=[],on_error=[],timeout=1000,pre_delay=0,post_delay=0)
    def ocr(name,roi,text): add(name,{'type':'OCR','param':{'roi':roi,'expected':[text],'threshold':.8}})
    def template(name,roi,file,threshold=.94): add(name,{'type':'TemplateMatch','param':{'roi':roi,'template':[file],'threshold':[threshold]}})
    def both(name,*parts,target=0): add(name,{'type':'And','param':{'all_of':['预算_'+p for p in parts],'box_index':target}})
    for task,name in [('house_training','预算修炼entry'),('village','预算扫荡entry'),('patrol','预算巡逻entry')]:
        nodes[name]=dict(action={'type':'Custom','param':{'custom_action':'BudgetedResourceFlow','custom_action_param':{'task':task}}},
                         next=[],on_error=[],timeout=1000,pre_delay=0,post_delay=0)
    add('home',visual('小屋修炼','小屋修炼回到主页面'))
    add('back_icon',visual('小屋修炼','小屋返回'))
    add('house_icon',visual('小屋修炼','识别忍者小屋'))
    both('enter_house','home','house_icon',target=1)
    ocr('house_book',[1031,3,245,133],r'^小屋图鉴$')
    ocr('house_shop',[1031,3,245,133],r'^小屋商店$')
    both('house_page','house_book','house_shop')
    ocr('training_idle_text',[265,665,125,40],r'^忍者修炼$')
    both('training_idle','house_page','training_idle_text',target=1)
    add('training_finished_icon',visual('小屋修炼',' 修炼完成'))
    both('training_finished','house_page','training_finished_icon',target=1)
    ocr('training_clock',[15,528,503,190],r'^(?:\d+小时)?(?:\d+分)?\d+秒$|^\d+小时\d+分$')
    both('house_active','house_page','training_clock')
    ocr('training_panel_text',[961,578,183,44],r'^修炼完成后可获得$')
    ocr('training_start_text',[1065,638,131,49],r'^开始修炼$')
    template('training_rice',[988,630,68,67],'local-training-rice.png')
    ocr('training_cost',[1035,669,27,27],r'^5$')
    both('house_start','house_page','training_panel_text','training_rice','training_cost','training_start_text',target=4)
    ocr('training_prompt',[420,330,440,85],r'^是否消耗5饭团继续进行修炼[?？]?$')
    ocr('training_confirm',[865,488,226,80],r'^确定$')
    both('house_continue','house_page','training_prompt','training_confirm',target=2)
    add('hall_icon',visual('忍村试炼','忍村试炼点击集会所'))
    both('enter_hall','home','hall_icon',target=1)
    add('hall_page',visual('忍村试炼','忍村试炼集会所主页'))
    add('trial_tile',visual('忍村试炼','点击忍村试炼'))
    both('enter_village','hall_page','trial_tile',target=1)
    ocr('trial_title',[95,10,260,95],r'^忍村试炼$')
    ocr('trial_list',[20,630,185,67],r'^关卡列表$')
    both('village_page','trial_title','trial_list')
    ocr('sweep_text',[827,630,87,44],r'^扫荡$')
    template('sweep_rice',[909,621,50,51],'local-sweep-rice.png')
    ocr('sweep_cost',[950,638,22,28],r'^5$')
    nodes['预算_sweep_cost']['recognition']['param']['only_rec']=True
    # Yellow enabled button is the inspected signal for current unlocked stage.
    template('sweep_enabled',[809,625,46,47],'local-sweep-enabled.png')
    ocr('sweep_remaining_label',[1050,581,165,40],r'^剩余挑战次数[:：]$')
    ocr('sweep_remaining_digit',[1199,585,23,28],r'^[12]$')
    nodes['预算_sweep_remaining_digit']['recognition']['param']['only_rec']=True
    both('sweep_remaining','sweep_remaining_label','sweep_remaining_digit')
    ocr('sweep_exhausted_digit',[1199,585,23,28],r'^0$')
    nodes['预算_sweep_exhausted_digit']['recognition']['param']['only_rec']=True
    ocr('sweep_exhausted_label',[1050,581,165,40],r'^剩余挑战次数[:：]\s*0?$')
    both('village_exhausted','village_page','sweep_exhausted_label','sweep_exhausted_digit')
    both('village_sweep','village_page','sweep_enabled','sweep_rice','sweep_cost','sweep_remaining','sweep_text',target=5)
    ocr('spirit_icon',[10,152,301,450],r'^通灵兽$')
    both('enter_spirit','home','spirit_icon',target=1)
    add('spirit_page',visual('通灵巡逻','通灵兽巡逻页面'))
    ocr('patrol_button',[906,633,267,80],r'^巡逻$')
    both('enter_patrol','spirit_page','patrol_button',target=1)
    ocr('patrol_claim_text',[874,619,339,95],r'^领取巡逻奖励$')
    both('patrol_finished','spirit_page','patrol_claim_text',target=1)
    ocr('patrol_title',[100,10,245,80],r'^通灵兽巡逻$')
    ocr('patrol_route',[0,160,160,70],r'^忍村$')
    ocr('patrol_hours',[340,184,240,57],r'^普通巡逻[:：·.]?\s*2小时$')
    ocr('patrol_cost_label',[938,186,78,55],r'^消耗[:：]?$')
    ocr('patrol_cost',[1070,187,53,49],r'^[xX×]2$')
    template('patrol_rations',[1018,192,51,38],'local-patrol-rations.png')
    template('patrol_no_food',[1161,171,91,90],'local-patrol-no-food.png',.97)
    template('patrol_selected',[2,143,163,20],'local-patrol-selected.png',.97)
    ocr('patrol_start_text',[1034,626,171,56],r'^开始巡逻$')
    both('patrol_detail','patrol_title','patrol_route','patrol_hours')
    # Route selection itself is safe; cost/food/selected state checked anew at start.
    both('select_patrol','patrol_title','patrol_route','patrol_hours',target=1)
    both('patrol_start','patrol_detail','patrol_cost_label','patrol_cost','patrol_rations','patrol_no_food','patrol_selected','patrol_start_text',target=6)
    # No generic affirmative fallback: these candidates intentionally reject ordinary
    # dialogs. Positive post-spend screenshots are still required for validation.
    ocr('patrol_active_text',[0,0,1280,720],r'^巡逻中$')
    ocr('patrol_clock',[0,0,1280,720],r'^(?:剩余时间[:：]?)?\d+小时\d+分(?:\d+秒)?$|^(?:剩余时间[:：]?)?\d+分\d+秒$')
    both('patrol_active','spirit_page','patrol_active_text','patrol_clock')
    ocr('sweep_reward_title',[0,0,1280,720],r'^(?:扫荡完成|扫荡奖励)$')
    ocr('sweep_reward_confirm',[438,523,439,193],r'^确定$')
    both('village_receipt','sweep_reward_title','sweep_reward_confirm',target=1)
    for name,page in [('house_back','house_page'),('village_back','village_page'),('hall_back','hall_page'),('spirit_back','spirit_page')]:
        both(name,page,'back_icon',target=1)
    return {'预算资源':nodes, '日常试炼':daily_trial_nodes(source)}


def daily_trial_nodes(source):
    """Only predicates consumed by the guarded Python trial callback."""
    def node(reco=None,action=None):
        value=dict(next=[],on_error=[],timeout=1000,pre_delay=0,post_delay=0)
        if reco: value['recognition']=reco
        if action: value['action']=action
        return value
    def ocr(roi,text,threshold=.8): return {'type':'OCR','param':{'roi':roi,'expected':[text],'threshold':threshold}}
    def add(name,reco): nodes['日常试炼_'+name]=node(reco,{'type':'DoNothing'})
    def both(name,*parts,box=0): add(name,{'type':'And','param':{'all_of':['日常试炼_'+p for p in parts],'box_index':box}})
    nodes={
        '悬赏试炼entry':node(action={'type':'Custom','param':{'custom_action':'DailyTrialFlow','custom_action_param':{
            'task':'bounty','mode':'readonly','max_runs':1,'room_wait_seconds':60}}}),
        '藏宝图试炼entry':node(action={'type':'Custom','param':{'custom_action':'DailyTrialFlow','custom_action_param':{'task':'treasure'}}}),
    }
    daily=json.loads((source/'assets/resource/pipeline/每日悬赏.json').read_text('utf-8'))
    home=deepcopy(json.loads((source/'assets/resource/pipeline/启动游戏.json').read_text('utf-8'))['启动游戏到了主页面']['recognition'])
    home['param']['roi']=[0,380,160,120]
    add('home',home)
    add('home_actor',ocr([0,600,180,120],r'^忍者$'))
    gathering_visual=deepcopy(daily['每日悬赏进入集会所']['recognition'])
    gathering_visual['param']['roi']=[700,540,260,150]
    add('home_gathering_visual',gathering_visual)
    add('home_gathering_target',{'type':'DirectHit','param':{'roi':[825,590,150,100]}})
    add('home_gathering',{'type':'And','param':{'all_of':['日常试炼_home','日常试炼_home_gathering_visual','日常试炼_home_gathering_target'],'box_index':2}})
    add('back',deepcopy(daily['每日悬赏返回悬赏令']['recognition']))
    add('gathering_bounty',deepcopy(daily['每日悬赏点击悬赏令页面']['recognition']))
    add('daily_card',deepcopy(daily['点击每日悬赏']['recognition']))
    add('bounty_lobby',ocr([70,0,300,105],r'^每日悬[赏賞]$'))
    # End before the adjacent acquisition plus; its arc can OCR as a trailing （.
    for count in range(5): add('remaining_%d'%count,ocr([85,145,230,60],r'^今日奖励剩余次数[:：]%d$'%count))
    add('actor_name',ocr([790,90,160,95],r'^卫鲤$'))
    add('actor_level',ocr([900,90,240,75],r'^(?:Lv|Ly|V)[.]?120/120$'))
    add('actor_style',ocr([900,130,220,65],r'^流派[·.]?[剑创]心$'))
    both('actor_weili_jianxin','actor_name','actor_level','actor_style')
    add('room_not_ready',ocr([930,610,340,100],r'^准备$'))
    add('room_prepared',ocr([930,610,340,100],r'^取消准备$'))
    both('prepare','room_not_ready')
    both('cancel_prepare','room_prepared')
    add('boss_name',ocr([240,10,280,125],r'^刀疤蝠$'))
    add('boss_level',ocr([240,10,280,125],r'^[Ll][Vv][.]?80$',.8))
    both('boss_A_80','boss_name','boss_level')
    add('first_A_name',ocr([160,205,190,150],r'^刀疤蝠$'))
    add('first_A_plus',{'type':'ColorMatch','param':{'roi':[350,250,105,115],'lower':[[235,145,55]],'upper':[[255,205,105]],'count':900,'connected':True}})
    add('known_A_row',{'type':'And','param':{'all_of':['日常试炼_bounty_lobby','日常试炼_first_A_name','日常试炼_first_A_plus'],'box_index':2}})
    add('join_A',{'type':'And','param':{'all_of':['日常试炼_known_A_row','日常试炼_first_A_plus'],'box_index':1}})
    add('empty_lobby',ocr([250,250,780,180],r'^当前没有队伍，请尝试刷新$'))
    add('refresh',ocr([1060,115,205,90],r'^刷新$'))
    add('join_expired_card',ocr([350,275,110,65],r'^已失效$'))
    add('join_expired_toast',ocr([450,225,380,65],r'^加入失败，队伍已经开始战斗$'))
    add('join_expired',{'type':'Or','param':{'any_of':['日常试炼_join_expired_card','日常试炼_join_expired_toast']}})
    add('hud_level',ocr([365,0,530,115],r'^Lv[.]?80$'))
    add('hud_timer',ocr([365,0,530,115],r'^\s*(?:240|2[0-3]\d|1?\d?\d)[:：]\d$'))
    add('hud_health',{'type':'ColorMatch','param':{'roi':[10,70,650,95],
        'lower':[[120,25,25],[25,80,120],[25,110,25]],'upper':[[255,130,130],[130,220,255],[150,255,150]],
        'count':180,'connected':False}})
    both('boss_hud_A_80','hud_level','hud_timer','hud_health')
    add('ultimate_ready',{'type':'ColorMatch','param':{'roi':[35,285,105,115],
        'lower':[[160,90,0],[185,185,185]],'upper':[[255,220,120],[255,255,255]],'count':180,'connected':False}})
    both('battle_hud_ready','boss_hud_A_80','ultimate_ready')
    add('battle_intro',ocr([0,0,1280,720],r'^A级每日悬赏$'))
    add('battle_running_no_boss',ocr([0,0,1280,720],r'^(?:准备出发|战斗开始)$'))
    add('cut_in_fire',{'type':'ColorMatch','param':{'roi':[0,160,560,520],
        'lower':[[220,150,0]],'upper':[[255,255,130]],'count':5000,'connected':False}})
    add('cut_in_ink',{'type':'ColorMatch','param':{'roi':[500,420,650,280],
        'lower':[[225,225,225]],'upper':[[255,255,255]],'count':2500,'connected':False}})
    both('ultimate_cut_in','cut_in_fire','cut_in_ink')
    add('receipt_title',ocr([470,115,335,65],r'^恭喜获得$'))
    add('receipt_close',ocr([440,600,390,75],r'^点击空白处关闭$'))
    both('reward_receipt','receipt_title','receipt_close')
    add('receipt_blank',{'type':'DirectHit','param':{'roi':[0,610,420,100]}})
    both('receipt_dismiss','reward_receipt','receipt_blank',box=1)
    add('ranking_title',ocr([570,45,290,75],r'^A级每日悬赏$'))
    add('ranking_confirm_left',ocr([585,645,70,65],r'^确$'))
    add('ranking_confirm_right',ocr([645,645,70,65],r'^定$'))
    both('ranking_confirm','ranking_confirm_left','ranking_confirm_right')
    both('ranking_A','ranking_title','ranking_confirm')
    both('ranking_button','ranking_A','ranking_confirm',box=1)
    add('bounty_parent_title',ocr([75,0,320,100],r'^悬赏[令合]$'))
    both('bounty_parent','bounty_parent_title','daily_card')
    add('gathering',ocr([95,0,265,95],r'^集会所$'))
    headings=[('left_one',r'^海音长鸣$',[220,100,320,150]),('left_two',r'^四象探秘$',[580,100,320,150]),
              ('left_three',r'^悬赏令$',[940,100,320,150]),('right_one',r'^创意工坊$',[250,100,320,150]),
              ('right_two',r'^忍村试炼$',[615,100,320,150]),('right_three',r'^讨伐鬼族$',[965,100,315,150])]
    for name,text,roi in headings:
        add(name,ocr(roi,text))
    both('left_endpoint','gathering','left_one','left_two','left_three')
    both('right_endpoint','gathering','right_one','right_two','right_three')
    add('treasure_entry',ocr([0,80,1280,560],r'^藏宝图$'))
    add('friend_overlay',ocr([35,175,235,100],r'^来自好友$'))
    add('invite_title',ocr([480,170,340,100],r'^(?:[AB]级每日悬赏|讨伐鬼族)$'))
    add('invite_white',{'type':'ColorMatch','param':{'roi':[1125,145,115,35],'lower':[[235,235,235]],'upper':[[255,255,255]],'count':1800,'connected':True}})
    add('invite_arrow',{'type':'ColorMatch','param':{'roi':[1160,155,45,22],'lower':[[0,0,0]],'upper':[[70,70,70]],'count':90,'connected':True}})
    both('known_invite','friend_overlay','invite_title','invite_white','invite_arrow')
    add('invite_collapse',{'type':'And','param':{'all_of':['日常试炼_known_invite','日常试炼_invite_white'],'box_index':1}})
    return nodes
