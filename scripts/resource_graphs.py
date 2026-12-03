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
    def color(name,roi,lower,upper,count): add(name,{'type':'ColorMatch','param':{
        'roi':roi,'lower':[lower],'upper':[upper],'count':count,'connected':True}})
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
    ocr('training_clock',[266,677,117,30],r'^(?:\d+小时)?(?:\d+分)?\d+秒$|^\d+小时\d+分$')
    nodes['预算_training_clock']['recognition']['param']['only_rec']=True
    both('house_active','house_page','training_clock')
    ocr('training_panel_text',[961,578,183,44],r'^修炼完成后可获得$')
    ocr('training_start_text',[1065,638,131,49],r'^开始修炼$')
    template('training_rice',[988,630,68,67],'local-training-rice.png')
    ocr('training_cost',[1035,669,27,27],r'^5$')
    both('house_start_open','house_page','training_panel_text','training_rice','training_cost','training_start_text',target=4)
    ocr('training_first_title',[595,263,90,40],r'^提示$')
    ocr('training_first_prompt',[420,330,440,85],r'^是否消耗5饭团进行修炼[?？]?$')
    ocr('training_first_confirm',[700,488,220,80],r'^确定$')
    both('house_start','training_first_title','training_first_prompt','house_page','training_first_confirm',target=3)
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
    both('village_exhausted_legacy','village_page','sweep_exhausted_label','sweep_exhausted_digit')
    # Exhausting today's second sweep shortens the cards and moves the count.
    ocr('sweep_exhausted_current_digit',[1226,514,25,30],r'^0$')
    nodes['预算_sweep_exhausted_current_digit']['recognition']['param'].update(only_rec=True,model='pve_navigation')
    ocr('sweep_exhausted_current_label',[1075,509,181,38],r'^剩余挑战次数[:：]\s*0?$')
    # The outlined 挑 is read as 桃 by this model on the observed clear page.
    ocr('sweep_exhausted_today',[1000,632,262,46],r'^今日[挑桃]战次数已用完$')
    nodes['预算_sweep_exhausted_today']['recognition']['param'].update(only_rec=True,model='pve_navigation')
    both('village_exhausted_current','village_page','sweep_exhausted_current_label',
         'sweep_exhausted_current_digit','sweep_exhausted_today')
    add('village_exhausted',{'type':'Or','param':{'any_of':[
        '预算_village_exhausted_current','预算_village_exhausted_legacy']}})
    both('village_sweep','village_page','sweep_enabled','sweep_rice','sweep_cost','sweep_remaining','sweep_text',target=5)
    ocr('spirit_legacy_label',[10,152,301,450],r'^通灵兽$')
    nodes['预算_spirit_legacy_label']['recognition']['param']['model']='pve_navigation'
    # Current home outlined lettering is missed by text detection. Recognize
    # the observed label crop directly; retain the existing variable layout.
    ocr('spirit_current_label',[108,300,76,24],r'^通灵兽$')
    nodes['预算_spirit_current_label']['recognition']['param'].update(model='pve_navigation',only_rec=True)
    # While dispatched, the same home label is replaced by its countdown.
    ocr('spirit_current_timer',[109,298,77,22],r'^(?:\d{2}小时[0-5]\d分|[0-5]?\d分[0-5]?\d秒)$')
    nodes['预算_spirit_current_timer']['recognition']['param'].update(model='pve_navigation',only_rec=True)
    add('spirit_icon',{'type':'Or','param':{'any_of':['预算_spirit_current_label','预算_spirit_current_timer','预算_spirit_legacy_label']}})
    both('enter_spirit','home','spirit_icon',target=1)
    add('spirit_page',visual('通灵巡逻','通灵兽巡逻页面'))
    ocr('patrol_button',[906,633,267,80],r'^巡逻$')
    both('enter_patrol','spirit_page','patrol_button',target=1)
    ocr('patrol_claim_text',[874,619,339,95],r'^领取巡逻奖励$')
    both('patrol_finished','spirit_page','patrol_claim_text',target=1)
    ocr('patrol_title',[100,10,245,80],r'^通灵兽巡逻$')
    ocr('patrol_start_text',[1034,626,171,56],r'^开始巡逻$')
    routes={
        '2h':dict(name='忍村',mode='普通巡逻',hours=2,cost=2,
                  route_roi=[0,135,190,100],mode_y=150,mode_h=100,cost_y=185,food_y=171,border_y=126),
        '4h':dict(name='忍之谷',mode='普通巡逻',hours=4,cost=4,
                  route_roi=[0,265,210,120],mode_y=285,mode_h=115,cost_y=316,food_y=302,border_y=257),
        '8h':dict(name='竹叶寨',mode='夜间巡逻',hours=8,cost=8,
                  route_roi=[0,395,220,125],mode_y=440,mode_h=95,cost_y=447,food_y=433,border_y=388),
    }
    for suffix,route in routes.items():
        ocr('patrol_route_'+suffix,route['route_roi'],r'^'+route['name']+r'$')
        ocr('patrol_mode_'+suffix,[330,route['mode_y'],150,route['mode_h']],r'^'+route['mode']+r'[:：]?$')
        ocr('patrol_hours_'+suffix,[475,route['mode_y'],110,route['mode_h']],r'^'+str(route['hours'])+r'小时$')
        both('patrol_detail_'+suffix,'patrol_title','patrol_route_'+suffix,
             'patrol_mode_'+suffix,'patrol_hours_'+suffix)
        # Selecting a row is non-consuming. It is followed by a fresh-frame
        # compound start predicate before any reservation or start gesture.
        both('select_patrol_'+suffix,'patrol_title','patrol_route_'+suffix,
             'patrol_hours_'+suffix,target=1)
        y=route['cost_y']; food_y=route['food_y']
        ocr('patrol_cost_label_'+suffix,[938,y-1,78,55],r'^消耗[:：]?$')
        ocr('patrol_cost_'+suffix,[1070,y,53,49],r'^[xX×]'+str(route['cost'])+r'$')
        template('patrol_rations_'+suffix,[1018,y+5,51,38],'local-patrol-rations.png')
        template('patrol_no_food_'+suffix,[1161,food_y,91,90],'local-patrol-no-food.png',.97)
        if suffix=='2h':
            template('patrol_selected_'+suffix,[2,143,163,20],'local-patrol-selected.png',.97)
        else:
            color('patrol_selected_'+suffix,[0,route['border_y'],1280,5],[235,235,235],[255,255,255],900)
        both('patrol_start_'+suffix,'patrol_detail_'+suffix,'patrol_cost_label_'+suffix,
             'patrol_cost_'+suffix,'patrol_rations_'+suffix,'patrol_no_food_'+suffix,
             'patrol_selected_'+suffix,'patrol_start_text',target=6)
    # Keep the original default recognizer names for old tests and callers.
    both('patrol_detail','patrol_title','patrol_route_2h','patrol_mode_2h','patrol_hours_2h')
    both('select_patrol','patrol_title','patrol_route_2h','patrol_mode_2h','patrol_hours_2h',target=1)
    both('patrol_start','patrol_detail_2h','patrol_cost_label_2h','patrol_cost_2h',
         'patrol_rations_2h','patrol_no_food_2h','patrol_selected_2h','patrol_start_text',target=6)
    # No generic affirmative fallback: these candidates intentionally reject ordinary
    # dialogs. Positive post-spend screenshots are still required for validation.
    ocr('patrol_active_text',[0,0,1280,720],r'^巡逻中$')
    ocr('patrol_clock',[0,0,1280,720],r'^(?:剩余时间[:：]?)?\d+小时\d+分(?:\d+秒)?$|^(?:剩余时间[:：]?)?\d+分\d+秒$')
    both('patrol_active_legacy','spirit_page','patrol_active_text','patrol_clock')
    # Actual 2026-09-08 dispatch returns to the spirit page with a two-line
    # countdown and Cancel, not the old "巡逻中" text. Cancel is read-only proof.
    ocr('patrol_remaining',[877,641,150,40],
        r'^(?:[1-8]小时\s*[0-5]?\d分|(?:[1-5]\d|[1-9])分[0-5]?\d秒)$')
    # Read the whole timer: detector segments could accept only the "59分" tail.
    nodes['预算_patrol_remaining']['recognition']['param']['only_rec']=True
    ocr('patrol_ends_after',[877,677,135,28],r'^后巡逻结束$')
    ocr('patrol_cancel_text',[1120,650,105,42],r'^取消$')
    both('patrol_active_countdown','spirit_page','patrol_remaining','patrol_ends_after','patrol_cancel_text')
    add('patrol_active',{'type':'Or','param':{'any_of':[
        '预算_patrol_active_countdown','预算_patrol_active_legacy']}})
    # Two observed stage-50 sweep reward combinations only; a generic
    # congratulations dialog cannot prove other random drops or their amounts.
    ocr('village_reward_level',[1100,209,130,49],r'^第50关$')
    ocr('village_reward_title',[552,85,182,58],r'^恭喜获得$')
    for name,x,amount in [('thunder',342,1),('wind',587,2),('water',832,1)]:
        text={'thunder':'雷纹石','wind':'风纹石','water':'水纹石'}[name]
        ocr('village_reward_'+name,[x,419,116,42],'^'+text+'$')
        ocr('village_reward_'+name+'_count',[x+74,348,50,40],r'^[xX×]'+str(amount)+'$')
        nodes['预算_village_reward_'+name+'_count']['recognition']['param'].update(only_rec=True,model='pve_navigation')
    ocr('village_reward_confirm',[546,617,194,51],r'^确定$')
    both('village_receipt_three','trial_title','village_reward_level','village_reward_title',
         'village_reward_thunder','village_reward_thunder_count',
         'village_reward_wind','village_reward_wind_count',
         'village_reward_water','village_reward_water_count','village_reward_confirm',target=9)
    for name,x,amount in [('water',465,3),('wind',710,1)]:
        text={'wind':'风纹石','water':'水纹石'}[name]
        ocr('village_reward_two_'+name,[x,419,116,42],'^'+text+'$')
        ocr('village_reward_two_'+name+'_count',[x+74,348,50,40],r'^[xX×]'+str(amount)+'$')
        nodes['预算_village_reward_two_'+name+'_count']['recognition']['param'].update(only_rec=True,model='pve_navigation')
    both('village_receipt_two','trial_title','village_reward_level','village_reward_title',
         'village_reward_two_water','village_reward_two_water_count',
         'village_reward_two_wind','village_reward_two_wind_count','village_reward_confirm',target=7)
    # Stage 50 awards four runestones. Names vary randomly; retain the two
    # recorded layouts while proving all visible names and a total of four.
    variable=[]
    for size,positions,quantities in [(3,(342,587,832),((1,2,1),(1,1,2),(2,1,1))),
                                     (2,(465,710),((3,1),(2,2),(1,3)))]:
        key='village_random_'+str(size)
        labels=[]
        for slot,x in enumerate(positions):
            label=key+'_name_'+str(slot);labels.append(label)
            ocr(label,[x,419,116,42],r'^(?:风|火|水|雷)纹石$')
            nodes['预算_'+label]['recognition']['param'].update(model='pve_navigation',only_rec=True)
            for amount in range(1,4):
                name=key+'_count_'+str(slot)+'_'+str(amount)
                ocr(name,[x+74,348,50,40],r'^[xX×]'+str(amount)+'$')
                nodes['预算_'+name]['recognition']['param'].update(only_rec=True,model='pve_navigation')
                if size==3 and slot==1 and amount==1:
                    # The October reward's whole x1 crop is below .8 in the
                    # fast model. Keep that proof and try the default model on
                    # the same full crop, retaining multiplier and all digits.
                    legacy=nodes.pop('预算_'+name)
                    nodes['预算_'+name+'_fast']=legacy
                    ocr(name+'_default',[x+74,348,50,40],r'^[xX×]1$')
                    nodes['预算_'+name+'_default']['recognition']['param']['only_rec']=True
                    add(name,{'type':'Or','param':{'any_of':[
                        '预算_'+name+'_fast','预算_'+name+'_default']}})
        counts=[]
        for values in quantities:
            name=key+'_sum_'+''.join(map(str,values));counts.append('预算_'+name)
            both(name,*(key+'_count_'+str(slot)+'_'+str(amount) for slot,amount in enumerate(values)))
        add(key+'_four',{'type':'Or','param':{'any_of':counts}})
        # Reject the wrong layout with cheap tight crops before the shared
        # page OCR; all proofs still belong to the same captured frame.
        both(key,*labels,key+'_four','trial_title','village_reward_level',
             'village_reward_title','village_reward_confirm',target=4+size)
        variable.append('预算_'+key)
    # Observed stage-50 reward: water, wind, fire and thunder, one each.
    # Every item and full multiplier crop remains an independent same-frame proof.
    four=[]
    for slot,(x,label) in enumerate(zip((220,465,710,955),('水纹石','风纹石','火纹石','雷纹石'))):
        name='village_four_name_'+str(slot);count='village_four_count_'+str(slot)
        ocr(name,[x,419,116,42],'^'+label+'$')
        nodes['预算_'+name]['recognition']['param'].update(model='pve_navigation',only_rec=True)
        ocr(count,[x+74,348,50,40],r'^[xX×]1$')
        # The observed wind x1 is .754 in the fast model and .852 in default.
        nodes['预算_'+count]['recognition']['param'].update(model='' if slot==1 else 'pve_navigation',only_rec=True)
        four.extend((name,count))
    both('village_receipt_four',*four,'trial_title','village_reward_level',
         'village_reward_title','village_reward_confirm',target=11)
    add('village_four_outer_present',{'type':'Or','param':{'any_of':[
        '预算_village_four_name_0','预算_village_four_name_3']}})
    add('village_receipt',{'type':'Or','param':{'any_of':[
        '预算_village_receipt_four',*variable,'预算_village_receipt_three','预算_village_receipt_two']}})
    ocr('village_reward_remaining_one',[1199,585,23,28],r'^1$')
    nodes['预算_village_reward_remaining_one']['recognition']['param']['only_rec']=True
    both('village_after_reward_one','village_page','village_reward_level',
         'sweep_remaining_label','village_reward_remaining_one')
    both('village_after_reward_exhausted','village_page','village_reward_level','village_exhausted')
    add('village_after_reward',{'type':'Or','param':{'any_of':[
        '预算_village_after_reward_one','预算_village_after_reward_exhausted']}})
    # Generalized cross-account village stage & reward readers (stages 1..999).
    # Keep all original stage-50 predicates untouched above; runtime verifies
    # pre-sweep stage consistency and structured runestone items on the same frame.
    ocr('village_stage_any',[1100,209,130,49],r'^第[1-9]\d{0,2}关$')
    both('village_after_reward_any_one','village_page','village_stage_any',
         'sweep_remaining_label','village_reward_remaining_one')
    both('village_after_reward_any_exhausted','village_page','village_stage_any','village_exhausted')
    add('village_after_reward_any',{'type':'Or','param':{'any_of':[
        '预算_village_after_reward_any_one','预算_village_after_reward_any_exhausted']}})
    both('village_reward_generic_frame','trial_title','village_stage_any',
         'village_reward_title','village_reward_confirm',target=3)
    for size,positions in ((1,(587,)),(2,(465,710)),(3,(342,587,832)),(4,(220,465,710,955))):
        for slot,x in enumerate(positions):
            n_key=f'village_any_{size}_name_{slot}'
            c_key=f'village_any_{size}_count_{slot}'
            ocr(n_key,[x,419,116,42],r'^(?:风|火|水|雷)纹石$')
            nodes['预算_'+n_key]['recognition']['param'].update(model='pve_navigation',only_rec=True)
            ocr(c_key,[x+74,348,50,40],r'^[xX×][1-9]\d?$')
            nodes['预算_'+c_key]['recognition']['param'].update(only_rec=True)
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
    add('refresh_cooldown_text',ocr([1135,145,80,55],r'^0[0-5]秒$'))
    both('refresh_cooldown','bounty_lobby','refresh_cooldown_text',box=1)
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
    add('bounty_parent_title',ocr([60,0,244,105],r'^悬赏[令合]$'))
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
