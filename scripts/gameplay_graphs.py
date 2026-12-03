"""Local read-only visual definitions derived from pinned MR3A + current UI ROIs.
No upstream graph edges or controller callbacks are imported.
"""
import json
from copy import deepcopy


def gameplay_graphs(source):
    p=source/'assets/resource/pipeline'
    upstream={n:json.loads((p/(n+'.json')).read_text('utf8')) for n in ('竞技场','3v3','决胜狭路','启动游戏')}
    graph={}
    def add(name,reco,**extra):
        graph['玩法_'+name]=dict(recognition=reco,action={'type':'DoNothing'},next=[],on_error=[],timeout=1000,pre_delay=0,post_delay=0,**extra)
    def visual(name,group,node): add(name,deepcopy(upstream[group][node]['recognition']))
    def ocr(name,roi,text): add(name,{'type':'OCR','param':{'roi':roi,'expected':[text],'threshold':.8}})
    def color(name,roi,lo,hi,count): add(name,{'type':'ColorMatch','param':{'roi':roi,'lower':[lo],'upper':[hi],'count':count,'connected':False}})
    def all_(name,*parts,box=0): add(name,{'type':'And','param':{'all_of':['玩法_'+x for x in parts],'box_index':box}})
    def any_(name,*parts): add(name,{'type':'Or','param':{'any_of':['玩法_'+x for x in parts]}})
    def target(name,roi,*proof):
        add(name+'_box',{'type':'DirectHit','param':{'roi':roi}})
        all_(name,*proof,name+'_box',box=len(proof))
    def template(name,roi,*paths,threshold=.8): add(name,{'type':'TemplateMatch','param':{'roi':roi,'template':list(paths),'green_mask':True,'threshold':threshold}})

    # Menu-only clones retain the pinned invitation's four proofs and box.
    # Keep the original OCR model for both recorded invitation layouts.
    # Import stdlib-only shared policy data directly (no sys.path mutation or AST scraping).
    import importlib.util
    from pathlib import Path
    policy_fixed_path=Path(__file__).resolve().parents[1]/'app/src/main/python/ninja_daily/policy_fixed.py'
    spec=importlib.util.spec_from_file_location('_ninja_daily_policy_fixed',policy_fixed_path)
    if spec is None or spec.loader is None:
        raise RuntimeError('Unable to load shared policy_fixed module: '+str(policy_fixed_path))
    policy_fixed=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(policy_fixed)
    FIXED=policy_fixed.FIXED
    invite_parts=('标题','来自好友','白色收起标签','黑色上箭头')
    for index,part in enumerate(invite_parts):
        reco=deepcopy(FIXED['悬赏邀请'+part]['recognition'])
        add('arena_invite_part_'+str(index),reco)
    all_('arena_invite_collapse',*('arena_invite_part_'+str(i) for i in range(4)),box=2)

    visual('dnd_open_legacy','启动游戏','启动游戏点击主页设置')
    template('dnd_open_current',[1220,4,60,72],'local-settings-gear.png')
    any_('dnd_open','dnd_open_current','dnd_open_legacy')
    ocr('dnd_title',[588,61,100,43],r'^设置$')
    ocr('dnd_music',[121,143,70,33],r'^音乐$')
    all_('dnd_page','dnd_title','dnd_music')
    ocr('dnd_label',[643,122,230,350],r'^屏蔽所有组队邀请$')
    graph['玩法_dnd_label']['recognition']['param']['model']='pve_navigation'
    target('dnd_close',[1165,77,4,4],'dnd_page')

    visual('duel_icon','竞技场','点击决斗场_jjc')
    # The old 100x90 left crop missed a recorded clean HOME, while simply
    # widening that template also matched the HOME dimmed below monthly sign-in.
    # Reuse the proved left-HOME + gathering-hall context and require the
    # independent duel icon. Action nodes below still select their own box.
    add('home',{'type':'And','param':{'all_of':['日常试炼_home_gathering','玩法_duel_icon'],'box_index':0}})
    # HOME already includes the duel icon. Repeating it here and separately
    # in the caller needlessly ages the same pre-input frame.
    target('home_duel',[1124,624,2,2],'home')
    visual('duel','竞技场','进入了决斗场_jjc')
    visual('arena_entry','竞技场','点击竞技场')
    visual('arena','竞技场','回到了竞技场主页')
    visual('quiz_page','竞技场','老板娘问答页面')
    add('gathering_page',{'type':'And','param':{'all_of':['预算_hall_page'],'box_index':0}})
    add('village_reward',{'type':'And','param':{'all_of':['预算_village_receipt'],'box_index':0}})
    # Recorded weekly reset information panel; no resource or reward action.
    template('arena_previous_badge',[480,20,245,95],
        'local-arena-previous-platinum.png',threshold=.94)
    graph['玩法_arena_previous_badge']['recognition']['param']['green_mask']=False
    ocr('arena_previous_title',[218,60,125,42],r'^上次成绩$')
    ocr('arena_previous_confirm',[594,648,96,52],r'^确定$')
    all_('arena_previous_result','arena_previous_badge','arena_previous_title',
         'arena_previous_confirm',box=2)
    ocr('arena_trophy_title',[595,218,148,47],r'^奖杯结算$')
    ocr('arena_trophy_group',[548,412,94,39],r'^白金组$')
    ocr('arena_trophy_rank',[709,412,110,45],r'^第[1-9]\d{0,3}名$')
    ocr('arena_trophy_continue',[532,607,244,45],r'^点击任意位置继续$')
    template('arena_trophy_icon',[575,302,96,82],'local-arena-trophy-summary.png',threshold=.94)
    graph['玩法_arena_trophy_icon']['recognition']['param']['green_mask']=False
    all_('arena_trophy_summary','arena_trophy_title','arena_trophy_icon',
         'arena_trophy_group','arena_trophy_rank','arena_trophy_continue',box=4)
    ocr('arena_downgrade_title',[599,177,88,43],r'^降级$')
    ocr('arena_downgrade_group',[549,377,184,63],r'^[黄黃]金[组組]$')
    ocr('arena_downgrade_stage',[607,448,66,35],r'^高阶$')
    ocr('arena_downgrade_threshold',[485,490,312,37],r'^奖杯达到\s*1200\s*可晋级至该组别$')
    ocr('arena_downgrade_confirm',[600,598,90,50],r'^确定$')
    all_('arena_downgrade_summary','arena_downgrade_title','arena_downgrade_group',
         'arena_downgrade_stage','arena_downgrade_threshold','arena_downgrade_confirm',box=4)
    # The weekly reset can return already-earned coins after the information
    # pages. Keep this source distinct from a new battle or ranking claim.
    ocr('arena_previous_coins_title',[475,82,330,53],r'^上次未领取竞技币$')
    ocr('arena_previous_coins_name',[587,421,107,41],r'^竞技币$')
    ocr('arena_previous_coins_amount',[607,351,99,38],r'^[xX×][1-9]\d{0,7}$')
    graph['玩法_arena_previous_coins_amount']['recognition']['param']['only_rec']=True
    ocr('arena_previous_coins_confirm',[598,623,92,45],r'^确定$')
    template('arena_previous_coins_icon',[572,257,135,92],
             'local-arena-previous-coins.png',threshold=.94)
    graph['玩法_arena_previous_coins_icon']['recognition']['param']['green_mask']=False
    all_('arena_previous_coins','arena_previous_coins_title','arena_previous_coins_name',
         'arena_previous_coins_amount','arena_previous_coins_icon','arena_previous_coins_confirm',box=4)
    ocr('classic_small',[555,530,270,70],r'经典')
    ocr('classic_mode_text',[710,615,100,50],r'^模式$')
    color('classic_green',[505,590,325,80],[120,175,0],[255,255,180],7000)
    all_('classic_large','classic_mode_text','classic_green')
    # Recorded current lobby moves the active classic button to the right.
    # Both complete words and its green panel are required; keep old layouts.
    color('classic_right_green',[995,590,210,75],[120,175,0],[255,255,180],5000)
    ocr('classic_right_text',[990,584,148,85],r'^经典$')
    ocr('classic_right_mode',[1130,613,65,50],r'^模式$')
    # These observed single-word crops have fixed geometry. Detector boxes
    # jitter with the button shimmer and defeat two-frame/fresh-target equality.
    # Keep the exact words, confidence and green proof, with stable crop boxes.
    for name in ('classic_right_text','classic_right_mode'):
        graph['玩法_'+name]['recognition']['param']['only_rec']=True
    all_('classic_right','classic_right_green','classic_right_text','classic_right_mode',box=1)
    any_('arena_classic','classic_right','classic_large','classic_small')
    # Enlarged selected classic card is a second confirmation, same UI visual.
    all_('arena_classic_selected','arena','classic_large')
    template('back',[0,0,125,100],'返回按钮.png')
    ocr('arena_prep_title',[700,80,220,48],r'^备战道具$')
    ocr('arena_start_text',[870,590,265,80],r'^开始游戏$')
    all_('arena_prep','arena_prep_title','arena_start_text')
    # Ordinary triangular white rice: body + white tip + black nori at the base,
    # on the green start button. Premium exchange dialog cannot satisfy prep.
    color('rice_body',[786,613,75,50],[197,183,170],[255,248,239],800)
    color('rice_tip',[808,606,40,23],[220,225,228],[255,255,255],100)
    color('rice_nori',[820,635,34,26],[0,0,0],[72,75,78],380)
    color('start_green',[1095,607,40,38],[110,160,20],[225,255,130],900)
    all_('ordinary_rice','arena_prep','rice_body','rice_tip','rice_nori','start_green')
    ocr('plan_title',[540,250,225,48],r'^默认方案$')
    ocr('plan_question',[315,335,660,45],r'竞技场.*默认方案.*是否切换至该方案')
    all_('plan_dialog','plan_title','plan_question')
    ocr('plan_cancel_text',[385,440,100,52],r'^取消$')
    all_('plan_cancel','plan_dialog','plan_cancel_text',box=1)

    # Five current rows, with exactly two checkable extras. Middle and bottom
    # captures are identical after a second upward scroll: the last row is the
    # manually used/purchased revive doll, which is never tapped by this flow.
    clears=[]
    row_labels=[r'^随机祝福$',r'^开场冲刺[（(]经典[）)]$',r'^替身卷轴$',r'^通灵宝珠$',r'^复活人偶$']
    for layout,ys,indices in [('top',(135,235,337,439),(0,1,2,3)),('bottom',(160,262,364,466),(1,2,3,4))]:
        unchecked=[]
        for i,y in zip(indices,ys):
            key=layout+'_'+str(i)
            ocr('extra_row_'+key,[823,y,222,45],row_labels[i])
            color('extra_empty_'+key,[1057,y,25,30],[15,60,65],[45,110,130],725)
            if i in (1,2):
                color('extra_tick_'+key,[1057,y,25,30],[235,235,235],[255,255,255],70)
                all_('extra_selected_'+key,'extra_row_'+key,'extra_tick_'+key,box=1)
                clears.append('extra_selected_'+key)
            all_('extra_unchecked_'+key,'extra_row_'+key,'extra_empty_'+key)
            if i!=0: unchecked.append('extra_unchecked_'+key)
        all_('extras_'+layout+'_rows_clear',*unchecked)
    any_('extra_clear',*clears)
    all_('extras_top','arena_prep','extra_row_top_0')
    ocr('blessing_free',[1120,155,115,35],r'^本次免费$')
    all_('extras_top_clear','extras_top','blessing_free','extras_top_rows_clear')
    any_('extras_clear','extras_top_clear','extras_bottom_rows_clear')
    all_('extras_bottom','arena_prep','extra_row_bottom_4','extra_row_bottom_1')
    # Keep every source/row proof, but evaluate prep title/start only once per
    # fresh action. The full top and bottom layouts remain separate branches.
    all_('arena_scroll_top_clear','extra_row_top_0','blessing_free','extras_top_rows_clear')
    any_('arena_scroll_rows_clear','arena_scroll_top_clear','extras_bottom_rows_clear')
    all_('arena_start','arena_prep_title','arena_start_text','rice_body','rice_tip',
         'rice_nori','start_green','extras_bottom_rows_clear',box=1)
    target('arena_scroll',[970,440,35,35],'arena_prep','arena_scroll_rows_clear')
    target('arena_scroll_up',[970,170,35,35],'arena_prep')
    # Fixed preparation labels each contain one line. Reuse the same crops and
    # confidence without running text detection before every scroll/start.
    for name in ('arena_prep_title','arena_start_text','blessing_free',
                 *(n.removeprefix('玩法_') for n in graph if n.startswith('玩法_extra_row_')
                   and n!='玩法_extra_row_bottom_4')):
        graph['玩法_'+name]['recognition']['param']['only_rec']=True

    visual('3v3_entry','3v3','识别并点击3v3')
    # Both recorded duel layouts place the title in this closed panel. Avoid
    # Android's expensive full-frame masked match; unknown layouts fail closed.
    graph['玩法_3v3_entry']['recognition']['param']['roi']=[600,70,400,230]
    visual('3v3_lobby','3v3','进入了3v3页面')
    ocr('3v3_cooldown_reason',[1000,450,220,37],r'^由[于干]您放弃比赛$')
    ocr('3v3_cooldown_block',[974,482,270,37],r'^暂时无法进入3[Vv]3战斗$')
    ocr('3v3_cooldown_remaining',[990,518,264,37],r'^\d{1,2}分\d{1,2}秒\s*后可进入$')
    for name in ('3v3_cooldown_reason','3v3_cooldown_block','3v3_cooldown_remaining'):
        graph['玩法_'+name]['recognition']['param'].update(model='pve_navigation',only_rec=True)
    all_('3v3_cooldown','3v3_lobby','3v3_cooldown_reason','3v3_cooldown_block','3v3_cooldown_remaining')
    ocr('3v3_closed_text',[735,620,200,65],r'下次开启时间')
    any_('3v3_closed_page','duel','3v3_lobby'); all_('3v3_closed','3v3_closed_page','3v3_closed_text')
    ocr('3v3_mode',[575,380,700,190],r'^匹配模式$')
    ocr('3v3_return_team_text',[575,380,405,190],r'^返回队伍$')
    all_('3v3_return_team','3v3_lobby','3v3_return_team_text',box=1)
    visual('3v3_matching_page','3v3','匹配页面')
    ocr('3v3_team_captain',[100,578,65,38],r'^队长$')
    for slot,x in ((1,395),(2,659)):
        # Current empty seats have a complete question glyph over a dark head
        # and silhouette. A missing teammate alone is never a solo-room proof.
        ocr(f'3v3_empty_question_{slot}',[x,298,48,62],r'^[?？]$')
        # The current purple glyph is read reliably by the bundled mobile
        # model. Keep the complete crop, exact question mark and .8 threshold.
        graph[f'玩法_3v3_empty_question_{slot}']['recognition']['param'].update(only_rec=True,model='pve_navigation')
        color(f'3v3_empty_head_{slot}',[x-21,285,86,86],[0,0,0],[70,45,130],5000)
        color(f'3v3_empty_body_{slot}',[x-29,377,104,104],[0,0,0],[70,45,130],6500)
        all_(f'3v3_empty_slot_{slot}',f'3v3_empty_head_{slot}',f'3v3_empty_body_{slot}',f'3v3_empty_question_{slot}')
    # The actual Android OCR emitted U+5358 at .956; constrain that one glyph
    # in the complete solo label, without accepting a generic matching button.
    ocr('3v3_join_text',[550,645,220,70],r'^[单単]人匹配$')
    all_('3v3_solo_team','3v3_matching_page','3v3_team_captain','3v3_empty_slot_1',
         '3v3_empty_slot_2','3v3_join_text',box=4)
    ocr('3v3_current_selection',[290,612,100,40],r'^当前选择[：:]?$')
    ocr('3v3_selected_difficult_text',[390,612,100,40],r'^困难$')
    all_('3v3_selected_difficult','3v3_matching_page','3v3_current_selection','3v3_selected_difficult_text')
    ocr('3v3_selected_beginner_text',[390,612,100,40],r'^新手$')
    all_('3v3_selected_beginner','3v3_matching_page','3v3_current_selection','3v3_selected_beginner_text')
    # Current touch ripple makes OCR read 择 as 泽; page + blue button are
    # separately required, and this control only opens the difficulty selector.
    ocr('3v3_difficulty_open_text',[245,645,250,65],r'^难度选[择泽]$')
    color('3v3_difficulty_button_blue',[270,660,25,35],[45,135,210],[110,185,255],700)
    all_('3v3_difficulty_open','3v3_solo_team','3v3_current_selection','3v3_difficulty_button_blue','3v3_difficulty_open_text',box=3)
    ocr('3v3_difficulty_page',[545,45,230,40],r'^选择战场难度$')
    # The current selector's ordinary-font description identifies the stylized
    # first row without copying a private account screenshot into the payload.
    ocr('3v3_beginner_label',[555,105,210,45],r'^难度适中$')
    color('3v3_beginner_blue',[500,95,40,45],[120,150,230],[185,220,255],1400)
    color('3v3_beginner_empty',[829,108,26,26],[190,205,240],[230,245,255],640)
    all_('3v3_beginner_available','3v3_difficulty_page','3v3_beginner_label','3v3_beginner_blue','3v3_beginner_empty')
    target('3v3_beginner_select',[825,102,40,45],'3v3_beginner_available')
    color('3v3_beginner_tick',[829,108,26,26],[45,70,105],[100,130,165],120)
    all_('3v3_beginner_checked','3v3_difficulty_page','3v3_beginner_label','3v3_beginner_blue','3v3_beginner_tick')
    template('3v3_difficult_label',[390,350,110,85],'3v3困难.png')
    ocr('3v3_difficult_locked_text',[555,375,210,40],r'^当前段位无法选择$')
    all_('3v3_difficult_locked','3v3_difficulty_page','3v3_difficult_label','3v3_difficult_locked_text')
    # Available rows are positively blue; locked rows in the current sample
    # are grey. An absent lock alone never grants selection permission.
    color('3v3_difficult_blue',[500,365,40,55],[120,150,230],[185,220,255],1800)
    color('3v3_difficult_empty',[829,378,26,26],[190,205,240],[230,245,255],640)
    all_('3v3_difficult_available','3v3_difficulty_page','3v3_difficult_label','3v3_difficult_blue','3v3_difficult_empty')
    target('3v3_difficult_select',[825,372,40,45],'3v3_difficult_available')
    color('3v3_difficult_tick',[829,378,26,26],[45,70,105],[100,130,165],120)
    all_('3v3_difficult_checked','3v3_difficulty_page','3v3_difficult_label','3v3_difficult_blue','3v3_difficult_tick')
    ocr('3v3_difficulty_confirm_text',[585,635,115,45],r'^确定$')
    all_('3v3_difficulty_confirm','3v3_difficulty_page','3v3_difficulty_confirm_text',box=1)
    all_('3v3_join','3v3_solo_team')
    # Match confirmation is a separate six-player surface, not the solo room.
    # Keep its button bound to all three independent page proofs.
    ocr('3v3_ready_title',[572,78,138,40],r'^匹配成功$')
    ocr('3v3_ready_count',[611,464,59,29],r'^[0-6]\s*/\s*6$')
    ocr('3v3_prepare_text',[593,579,97,49],r'^准备$')
    for name in ('3v3_ready_title','3v3_ready_count','3v3_prepare_text'):
        graph['玩法_'+name]['recognition']['param'].update(model='pve_navigation',only_rec=True)
    # A recorded 2/6 frame is read as 216 by whole-line OCR. Keep the old
    # complete fraction and add independently proved digits plus its slash;
    # never reinterpret a missing separator as a valid player count.
    ocr('3v3_ready_count_left',[608,462,28,32],r'^[0-6]$')
    ocr('3v3_ready_count_total',[649,462,25,32],r'^6$')
    for name in ('3v3_ready_count_left','3v3_ready_count_total'):
        graph['玩法_'+name]['recognition']['param'].update(model='pve_navigation',only_rec=True)
    template('3v3_ready_count_slash',[630,462,22,32],
             'local-3v3-ready-count-slash.png',threshold=.95)
    graph['玩法_3v3_ready_count_slash']['recognition']['param']['green_mask']=False
    all_('3v3_ready_count_split','3v3_ready_count_left','3v3_ready_count_slash','3v3_ready_count_total')
    any_('3v3_ready_count_proof','3v3_ready_count','3v3_ready_count_split')
    color('3v3_prepare_gold',[523,583,57,39],[235,160,30],[255,215,110],1900)
    all_('3v3_confirmation','3v3_ready_title','3v3_ready_count_proof')
    all_('3v3_ready','3v3_ready_title','3v3_ready_count_proof','3v3_prepare_gold','3v3_prepare_text',box=3)
    all_('3v3_prepare','3v3_ready')
    visual('3v3_map_page','3v3','3v3进入准备页面')
    ocr('beginner',[800,140,219,60],r'新手')
    ocr('difficult',[800,140,219,60],r'困难')
    for name in ('樱之谷','暗之狱','鸦之巢','雾隐湖','炎之窟'): ocr('map_'+name,[800,140,219,60],name)
    ocr('3v3_finish',[1007,623,219,79],r'^完成$')
    ocr('3v3_queue_legacy',[460,510,470,200],r'(?:匹配中|正在匹配|取消匹配)')
    color('3v3_queue_red',[835,678,420,40],[170,0,0],[255,110,110],7500)
    # Native OCR emits the status and clock as separate complete boxes.
    ocr('3v3_queue_elapsed_text',[910,684,108,36],r'^匹配中$')
    ocr('3v3_queue_elapsed_time',[1018,684,100,36],r'^[0-9]{2}[:：][0-5][0-9]$')
    all_('3v3_queue_elapsed','3v3_queue_elapsed_text','3v3_queue_elapsed_time')
    # Once the estimate is shown, the selected difficulty and elapsed fields
    # move left. Prove this complete layout independently of the old ribbon.
    ocr('3v3_queue_estimate_elapsed_text',[795,684,114,36],r'^匹配中$')
    ocr('3v3_queue_estimate_elapsed_time',[910,684,92,36],r'^[0-9]{2}[:：][0-5][0-9]$')
    ocr('3v3_queue_estimate_label',[1098,660,104,29],r'^预计时间$')
    # Current ribbon cancellation needs its own local red tile and whole X.
    color('3v3_queue_cancel_red',[1208,665,62,50],[170,0,0],[255,110,110],2000)
    ocr('3v3_queue_cancel_x',[1219,674,32,32],r'^[Xx×]$')
    graph['玩法_3v3_queue_cancel_x']['recognition']['param']['only_rec']=True
    for difficulty,label in [('beginner','新手'),('difficult','困难')]:
        ocr('3v3_queue_selected_'+difficulty,[905,654,225,36],r'^已选难度[:：]\s*'+label+'$')
        all_('3v3_queue_current_'+difficulty,'3v3_queue_red','3v3_matching_page',
             '3v3_queue_selected_'+difficulty,'3v3_queue_elapsed')
        all_('3v3_queue_legacy_'+difficulty,'3v3_matching_page','3v3_selected_'+difficulty,'3v3_queue_legacy')
        ocr('3v3_queue_estimate_selected_'+difficulty,[790,654,240,36],r'^已选难度[:：]\s*'+label+'$')
        all_('3v3_queue_estimate_'+difficulty,'3v3_queue_red','3v3_matching_page',
             '3v3_queue_estimate_selected_'+difficulty,'3v3_queue_estimate_elapsed_text',
             '3v3_queue_estimate_elapsed_time','3v3_queue_estimate_label')
        all_('3v3_queue_cancel_estimate_'+difficulty,'3v3_queue_estimate_'+difficulty,
             '3v3_queue_cancel_red','3v3_queue_cancel_x',box=2)
        any_('3v3_queue_'+difficulty,'3v3_queue_current_'+difficulty,'3v3_queue_legacy_'+difficulty,'3v3_queue_estimate_'+difficulty)
    any_('3v3_queue','3v3_queue_beginner','3v3_queue_difficult')
    visual('3v3_intro','3v3','3v3进入战斗了0')
    template('3v3_settlement_red',[90,540,730,100],'红色点赞.png')
    template('3v3_settlement_blue',[90,540,730,100],'蓝色点赞.png')
    any_('3v3_scores','3v3_settlement_red','3v3_settlement_blue')
    ocr('3v3_confirm',[1064,638,178,78],r'^确定$')
    all_('3v3_settlement','3v3_scores','3v3_confirm')
    # Only this full dialog authorizes leaving a known settled or never-queued
    # solo room. The generic unknown-dialog recognizer never supplies its box.
    ocr('3v3_leave_team_title',[555,245,170,60],r'^提示$')
    ocr('3v3_leave_team_body',[350,300,580,75],r'^返回主界面会退出当前队伍$')
    ocr('3v3_leave_team_question',[470,340,340,65],r'^确定要退出吗[?？]?$')
    ocr('3v3_leave_team_cancel_text',[350,490,230,85],r'^取消$')
    ocr('3v3_leave_team_confirm_text',[700,490,230,85],r'^确定$')
    for part in ('title','body','question','cancel_text','confirm_text'):
        graph['玩法_3v3_leave_team_'+part]['recognition']['param']['model']='pve_navigation'
    all_('3v3_leave_team_transition','3v3_leave_team_title','3v3_leave_team_body','3v3_leave_team_question')
    all_('3v3_leave_team_dialog','3v3_leave_team_title','3v3_leave_team_body',
         '3v3_leave_team_question','3v3_leave_team_cancel_text','3v3_leave_team_confirm_text')
    all_('3v3_leave_team_confirm','3v3_leave_team_dialog','3v3_leave_team_confirm_text',box=1)

    visual('narrow_entry','决胜狭路','决胜狭路点击决胜狭路')
    visual('narrow_lobby','决胜狭路','决胜狭路进入了决胜狭路页面')
    ocr('narrow_closed_text',[995,594,282,123],r'活动开始时间')
    all_('narrow_closed','narrow_lobby','narrow_closed_text')
    ocr('narrow_talents',[995,549,280,164],r'^选择初始天赋$')
    ocr('talent_title',[490,125,285,55],r'^选择一个天赋$')
    ocr('talent_name',[210,345,240,50],r'.+')
    # Selection buttons on these cards are skill choices, with no buy/price UI.
    ocr('talent_free',[230,505,810,60],r'^选择$')
    ocr('talent_select',[230,505,195,60],r'^选择$')
    ocr('talent_middle',[535,505,200,60],r'^选择$')
    ocr('talent_right',[835,505,200,60],r'^选择$')
    for name in ('talent_title','talent_name','talent_free','talent_select','talent_middle','talent_right'):
        graph['玩法_'+name]['recognition']['param']['model']='pve_navigation'
    all_('talent_page','talent_title','talent_select','talent_middle','talent_right')
    ocr('talent_animation_lobby',[250,445,190,85],r'(?:决胜|积分)')
    color('talent_card_blue',[505,190,80,110],[0,25,60],[50,110,170],6000)
    all_('talent_animation','talent_middle','talent_card_blue','talent_animation_lobby')
    # Actual cleanup_2227_00.png: a mandatory, free four-card draft after
    # the owned victory result, distinct from the three initial-talent cards.
    ocr('narrow_won_talent_title',[245,108,725,55],r'^因您击败对手可以从以下天赋中进行选择$')
    ocr('narrow_won_talent_enemy_pool',[245,175,190,45],r'^对手天赋池$')
    ocr('narrow_won_talent_random_pool',[825,175,220,45],r'^随机天赋池$')
    ocr('narrow_won_talent_charge_name',[115,365,210,60],r'^紧急充能$')
    for index,x in enumerate((105,387,696,974)):
        ocr('narrow_won_talent_select_'+str(index),[x,525,185,60],r'^选择$')
    for name in ('title','enemy_pool','random_pool','charge_name',
                 'select_0','select_1','select_2','select_3'):
        graph['玩法_narrow_won_talent_'+name]['recognition']['param']['model']='pve_navigation'
    all_('narrow_won_talent_page','narrow_lobby','narrow_won_talent_title',
         'narrow_won_talent_enemy_pool','narrow_won_talent_random_pool',
         'narrow_won_talent_charge_name',*[f'narrow_won_talent_select_{i}' for i in range(4)])
    all_('narrow_won_talent_select','narrow_won_talent_page','narrow_won_talent_select_0',box=1)
    ocr('narrow_start',[1038,614,239,104],r'^开始挑战$')
    ocr('narrow_queue',[614,492,647,222],r'随机匹配中')
    ocr('queue_cancel',[400,520,800,195],r'^取消匹配$')
    visual('narrow_intro_legacy','决胜狭路','决胜狭路识别到进入战斗')
    ocr('opponent_wait',[395,552,492,167],r'等待对方结束中')
    ocr('narrow_result',[275,90,750,390],r'^(?:胜利|失败|战斗胜利|战斗失败|挑战成功|挑战失败)$')
    graph['玩法_narrow_result']['recognition']['param']['model']='pve_navigation'
    ocr('narrow_score',[220,160,870,340],r'(?:本局得分|本次得分|对手得分|本局积分)')
    ocr('narrow_confirm',[387,562,492,156],r'^(?:继续|确定|下一页)$')
    graph['玩法_narrow_confirm']['recognition']['param']['model']='pve_navigation'
    all_('narrow_legacy_settlement','narrow_confirm','narrow_result','narrow_score')
    # Recorded loss sequence: notice and progress are not final receipts.
    ocr('narrow_defeat_text',[550,285,190,100],r'^失败$')
    ocr('narrow_defeat_team',[510,380,260,65],r'^(?:我方全员阵亡|敌方率先通关)[.。…]*$')
    ocr('narrow_notice_text',[510,660,260,60],r'^点击任意位置继续$')
    color('narrow_defeat_black',[0,0,1280,150],[0,0,0],[8,8,8],190000)
    all_('narrow_defeat_notice','narrow_defeat_black','narrow_defeat_text','narrow_defeat_team','narrow_notice_text',box=3)
    ocr('narrow_victory_text',[550,285,190,100],r'^胜利$')
    ocr('narrow_victory_team',[510,380,260,65],r'^敌方全员阵亡[!！.。…]*$')
    # The recorded win has faint art in its upper margin (101882 of102400
    # pixels are black). Preserve the older loss proof without weakening it.
    color('narrow_victory_black',[0,0,1280,80],[0,0,0],[8,8,8],100000)
    all_('narrow_victory_notice','narrow_victory_black','narrow_victory_text','narrow_victory_team','narrow_notice_text',box=3)
    any_('narrow_result_notice','narrow_defeat_notice','narrow_victory_notice')
    all_('narrow_notice_continue','narrow_result_notice')
    ocr('narrow_progress_title',[460,65,380,120],r'^对战结束$')
    ocr('narrow_progress_start',[145,340,190,100],r'^出[发発]点$')
    percent=r'^(?:100(?:[.]0+)?|\d{1,2}(?:[.]\d{1,2})?)%$'
    ocr('narrow_progress_blue',[910,240,150,80],percent)
    ocr('narrow_progress_red',[915,455,150,70],percent)
    ocr('narrow_progress_text',[460,595,365,55],r'^点击任意空白区域继续$')
    graph['玩法_narrow_progress_text']['recognition']['param']['model']='pve_navigation'
    all_('narrow_progress_result','narrow_progress_text','narrow_progress_title','narrow_progress_start','narrow_progress_blue','narrow_progress_red')
    all_('narrow_progress_continue','narrow_progress_result')
    # Recorded third-loss round summary follows the already-saved score page.
    ocr('narrow_round_title',[440,115,420,115],r'^挑战结束$')
    ocr('narrow_round_wins',[530,275,180,45],r'^胜利场次[:：]?\s*0$')
    ocr('narrow_round_losses',[840,275,190,45],r'^失败场次[:：]?\s*3$')
    for name in ('narrow_round_wins','narrow_round_losses'):
        graph['玩法_'+name]['recognition']['param']['only_rec']=True
    ocr('narrow_round_talents',[530,365,170,50],r'^本轮天赋[:：]?$')
    ocr('narrow_round_next_text',[570,550,150,65],r'^下一步$')
    all_('narrow_round_end','narrow_round_title','narrow_round_wins','narrow_round_losses',
         'narrow_round_talents','narrow_round_next_text',box=4)
    all_('narrow_round_next','narrow_round_end')
    ocr('narrow_friendly_defeat',[510,265,135,115],r'^败$')
    ocr('narrow_enemy_victory',[690,375,140,110],r'^胜$')
    ocr('narrow_friendly_damage',[545,200,235,55],r'^造成伤害\s*\d{1,10}$')
    ocr('narrow_enemy_damage',[490,495,300,60],r'^造成伤害\s*\d{1,10}$')
    ocr('narrow_final_confirm',[585,600,125,60],r'^确定$')
    graph['玩法_narrow_final_confirm']['recognition']['param']['model']='pve_navigation'
    # Full result evidence is unchanged. Check the small button first so live
    # combat frames do not repeatedly run large result-text recognition.
    all_('narrow_defeat_settlement','narrow_final_confirm','narrow_friendly_defeat','narrow_enemy_victory','narrow_friendly_damage','narrow_enemy_damage')
    ocr('narrow_friendly_victory',[510,265,135,115],r'^胜$')
    ocr('narrow_enemy_defeat',[690,375,140,110],r'^败$')
    all_('narrow_victory_settlement','narrow_final_confirm','narrow_friendly_victory','narrow_enemy_defeat','narrow_friendly_damage','narrow_enemy_damage')
    any_('narrow_settlement','narrow_legacy_settlement','narrow_defeat_settlement','narrow_victory_settlement')
    ocr('arena_score',[180,60,1050,450],r'(?:本次得分|本局得分|最终得分|本次成绩)')
    graph['玩法_arena_score']['recognition']['param']['model']='pve_navigation'
    ocr('arena_distance',[100,120,1100,450],r'(?:奔跑距离|跑酷距离|历史最高|本次距离)')
    ocr('arena_confirm',[300,520,930,180],r'^确定$')
    all_('arena_legacy_settlement','arena_score','arena_distance','arena_confirm')
    all_('arena_legacy_dismiss','arena_legacy_settlement','arena_confirm',box=1)
    # Recorded arena postbattle pages. Distinct active button positions keep
    # an overlay's dimmed underlying score from being a terminal proof.
    color('arena_result_chest_yellow',[520,560,240,60],[220,170,40],[255,255,180],3000)
    color('arena_result_rank_yellow',[340,620,250,60],[220,170,40],[255,255,180],3000)
    color('arena_result_score_yellow',[895,625,280,65],[220,170,40],[255,255,180],3000)
    ocr('arena_result_best_title',[80,60,355,110],r'^本轮最佳[!！]*$')
    # The dimmed chest backdrop needs its complete title crop, not a detected
    # sub-box. Keep the score/ranking title node and confidence unchanged.
    ocr('arena_result_chest_best_title',[65,55,365,94],r'^本轮最佳[!！]*$')
    graph['玩法_arena_result_chest_best_title']['recognition']['param']['only_rec']=True
    ocr('arena_result_chest_title',[520,170,250,50],r'^本局获得宝箱$')
    color('arena_result_chest_frame_top',[0,148,1280,12],[220,170,90],[255,255,255],3000)
    color('arena_result_chest_frame_bottom',[0,578,1280,10],[220,170,90],[255,255,255],3000)
    # Loot names vary. Only this full free-chest source can use the finite
    # single-name/quantity grammar; a purchase or mixed item line cannot pass.
    chest_item_name=r'(?:(?!(?:×|x|X)|[0-9]|\s|　).){1,48}'
    chest_item_label=(r'^(?!.*(?:购买|消耗|支付|售价|价格|花费|兑换|充值))'+chest_item_name+
                      r'(?:\s|　)*(?:×|x|X)(?:\s|　)*[1-9][0-9]{0,5}$')
    ocr('arena_result_chest_item',[520,485,245,55],chest_item_label)
    graph['玩法_arena_result_chest_item']['recognition']['param']['only_rec']=True
    ocr('arena_result_chest_button',[490,531,317,128],r'^确定$')
    all_('arena_result_best_chest','arena_result_chest_yellow','arena_result_chest_best_title',
         'arena_result_chest_title','arena_result_chest_item','arena_result_chest_button',
         'arena_result_chest_frame_top','arena_result_chest_frame_bottom',box=4)
    # Observed Oct8: two separate labels. Do not widen the single-item grammar.
    ocr('arena_result_pair_hammer5',[410,485,185,55],r'^铁锤\s*[×xX]\s*5$')
    ocr('arena_result_pair_scroll1',[650,485,310,55],r'^忍法残卷\s*[×xX]\s*1$')
    for name in ('arena_result_pair_hammer5','arena_result_pair_scroll1'):
        graph['玩法_'+name]['recognition']['param']['only_rec']=True
    all_('arena_result_best_pair_chest','arena_result_chest_yellow','arena_result_chest_best_title',
         'arena_result_chest_title','arena_result_pair_hammer5','arena_result_pair_scroll1',
         'arena_result_chest_button','arena_result_chest_frame_top','arena_result_chest_frame_bottom',box=5)
    any_('arena_result_chest','arena_result_best_chest','arena_result_classic_chest','arena_result_best_pair_chest')
    all_('arena_result_chest_confirm','arena_result_chest')
    ocr('arena_result_rank_title',[540,40,220,60],r'^排名上升了[!！]*$')
    ocr('arena_result_rank_share',[800,625,100,65],r'^分享$')
    ocr('arena_result_rank_button',[341,590,262,113],r'^确定$')
    all_('arena_result_rank','arena_result_rank_yellow','arena_result_rank_title',
         'arena_result_rank_share','arena_result_rank_button',box=3)
    all_('arena_result_rank_confirm','arena_result_rank')
    # Account-independent recorded ranking animation: two separate blue cards
    # and white down arrows, foreground yellow up-arrow/card, full arena title.
    # This layout is read-only; it is never an acknowledgment target.
    color('arena_result_animation_blue_top',[820,215,45,90],[125,160,200],[225,240,255],2500)
    color('arena_result_animation_blue_lower',[820,325,45,70],[125,160,200],[225,240,255],2300)
    color('arena_result_animation_down_top',[418,215,90,90],[225,225,225],[255,255,255],1200)
    color('arena_result_animation_down_lower',[418,325,90,75],[225,225,225],[255,255,255],1000)
    color('arena_result_animation_up',[280,400,120,135],[210,170,0],[255,255,180],3500)
    color('arena_result_animation_yellow_edge',[880,430,35,90],[210,170,0],[255,255,200],1800)
    all_('arena_result_rank_animation','arena_result_animation_blue_top','arena_result_animation_blue_lower',
         'arena_result_animation_down_top','arena_result_animation_down_lower',
         'arena_result_animation_up','arena_result_animation_yellow_edge','arena_result_best_title',box=6)
    ocr('arena_result_total',[145,175,470,105],r'^[0-9]{1,12}$')
    ocr('arena_result_highest',[325,290,235,45],r'^最高分[:：]\s*[0-9]{1,12}$')
    ocr('arena_result_distance',[200,350,235,50],r'^距离(?:\s|　)*•?\s*[0-9]{1,8}(?:\s|　)*米$')
    ocr('arena_result_coins',[195,400,200,50],r'^忍币\s*[0-9]{1,8}$')
    for key in ('arena_result_total','arena_result_highest','arena_result_distance','arena_result_coins'):
        graph['玩法_'+key]['recognition']['param']['only_rec']=True
    ocr('arena_result_score_button',[858,584,358,127],r'^确定$')
    all_('arena_result_score','arena_result_score_yellow','arena_result_best_title','arena_result_total',
         'arena_result_highest','arena_result_distance','arena_result_coins','arena_result_score_button',box=6)
    all_('arena_result_score_dismiss','arena_result_score')
    # A run below the round record shows the mode title instead of 本轮最佳.
    # Every variable score/distance/currency field and the final button remain.
    ocr('arena_result_classic_title',[80,60,325,110],r'^经典模式$')
    ocr('arena_result_classic_chest_item',[520,485,245,55],chest_item_label)
    graph['玩法_arena_result_classic_chest_item']['recognition']['param']['only_rec']=True
    add('arena_result_classic_chest_mode',{'type':'TemplateMatch','param':dict(
        roi=[75,60,315,95],template=['local-arena-classic-chest-mode.png'],green_mask=False,threshold=.9)})
    all_('arena_result_classic_chest','arena_result_chest_yellow','arena_result_classic_chest_mode',
         'arena_result_chest_title','arena_result_classic_chest_item','arena_result_chest_button',
         'arena_result_chest_frame_top','arena_result_chest_frame_bottom',box=4)
    ocr('arena_result_classic_ration1_item',[520,485,245,55],r'^兵粮丸\s*[×xX]\s*1$')
    graph['玩法_arena_result_classic_ration1_item']['recognition']['param']['only_rec']=True
    all_('arena_result_classic_ration1_chest','arena_result_classic_chest',
         'arena_result_classic_ration1_item')
    # The complete arena chest shell can precede its item/button. This node
    # authorizes only a bounded wait; every confirmation re-proves all fields.
    all_('arena_result_best_chest_pending','arena_result_chest_frame_top','arena_result_chest_frame_bottom',
         'arena_result_chest_title','arena_result_chest_best_title')
    all_('arena_result_classic_chest_pending','arena_result_chest_frame_top','arena_result_chest_frame_bottom',
         'arena_result_chest_title','arena_result_classic_chest_mode')
    any_('arena_result_chest_pending','arena_result_best_chest_pending','arena_result_classic_chest_pending')
    all_('arena_result_classic_score','arena_result_score_yellow','arena_result_classic_title','arena_result_total',
         'arena_result_highest','arena_result_distance','arena_result_coins','arena_result_score_button',box=6)
    all_('arena_result_classic_dismiss','arena_result_classic_score')
    # The complete score-addition page permits only the existing result wait.
    ocr('arena_result_score_bonus',[195,285,335,55],r'^分数加成\s*[+＋]\s*[0-9]{1,12}$')
    graph['玩法_arena_result_score_bonus']['recognition']['param']['model']='pve_navigation'
    all_('arena_result_score_animation','arena_result_classic_title','arena_result_total',
         'arena_result_distance','arena_result_coins','arena_result_score_bonus',box=4)
    # The bonus line can disappear before the final button arrives. This
    # complete classic score card permits only the same bounded result wait.
    all_('arena_result_score_pending','arena_result_classic_title','arena_result_total',
         'arena_result_distance','arena_result_coins')
    any_('arena_settlement','arena_result_score','arena_result_classic_score','arena_legacy_settlement')
    any_('arena_dismiss','arena_result_score_dismiss','arena_result_classic_dismiss','arena_legacy_dismiss')
    # After the selector times out, the observed initial-ninja revival page
    # also expires naturally. This complete conjunction authorizes only waiting.
    color('arena_revive_green',[535,565,215,55],[120,175,0],[255,255,180],2500)
    ocr('arena_revive_title',[475,20,335,65],r'^复活初始忍[者煮]$')
    graph['玩法_arena_revive_title']['recognition']['param']['only_rec']=True
    ocr('arena_revive_countdown',[595,95,95,90],r'^[0-9]$')
    graph['玩法_arena_revive_countdown']['recognition']['param']['only_rec']=True
    ocr('arena_revive_button',[540,565,98,55],r'^复活$')
    ocr('arena_revive_skip',[580,680,120,40],r'^跳过$')
    # The animated digit is diagnostic only; the fixed wait deadline owns expiry.
    all_('arena_revive_wait','arena_revive_green','arena_revive_title',
         'arena_revive_button','arena_revive_skip')
    all_('3v3_dismiss','3v3_settlement','3v3_confirm',box=1)
    all_('narrow_legacy_dismiss','narrow_legacy_settlement','narrow_confirm',box=1)
    all_('narrow_defeat_dismiss','narrow_defeat_settlement')
    all_('narrow_victory_dismiss','narrow_victory_settlement')
    any_('narrow_dismiss','narrow_legacy_dismiss','narrow_defeat_dismiss','narrow_victory_dismiss')
    any_('settlement_dismiss','arena_dismiss','3v3_dismiss','narrow_dismiss')

    # Compound fast controls: template + two disjoint white shapes + pause bars.
    # No single white pixel or OCR 'score' can authorize a combat gesture.
    template('slide_icon',[110,550,175,125],'下滑.png',threshold=.72)
    color('jump_white',[1050,576,86,90],[235,235,235],[255,255,255],950)
    color('pause_dark',[1236,8,35,46],[0,0,0],[50,50,50],320)
    color('pause_border',[1234,7,40,48],[75,145,140],[255,255,255],130)
    all_('runner_hud','slide_icon','jump_white','pause_dark','pause_border')
    # The arena's pause bars sit 10 px left/up of the family layout. Require
    # both separate dark bars and their lit gap, plus the same two controls.
    color('arena_pause_left',[1226,6,12,35],[0,0,0],[50,50,50],180)
    color('arena_pause_right',[1243,6,12,35],[0,0,0],[50,50,50],180)
    color('arena_pause_gap',[1238,12,5,24],[55,85,55],[255,255,255],90)
    all_('arena_runner_hud','slide_icon','jump_white','arena_pause_left','arena_pause_right','arena_pause_gap')
    color('flip_stem',[184,596,12,38],[235,235,235],[255,255,255],300)
    color('flip_wings',[160,625,60,18],[235,235,235],[255,255,255],350)
    color('flip_tip',[181,643,15,13],[235,235,235],[255,255,255],80)
    all_('flip_icon','flip_stem','flip_wings','flip_tip')
    # Family pause strokes have green and purple forest backgrounds/glows.
    # Keep both dark bars, lit edges and the separate gap; the forest's edge
    # and gap have green below 75 even during a fully active runner HUD.
    for side,x in [('left',1242),('right',1258)]:
        color('family_pause_'+side,[x,16,9,31],[0,0,0],[50,50,50],185)
        color('family_pause_'+side+'_edge',[x,16,9,31],[45,45,60],[255,255,255],45)
    color('family_pause_gap',[1252,20,5,25],[45,45,60],[255,255,255],60)
    # The same down-arrow shape is a drop control while standing on a platform.
    any_('family_movement_icon','slide_icon','flip_icon')
    all_('family_runner_hud','family_movement_icon','jump_white','family_pause_left',
         'family_pause_left_edge','family_pause_right','family_pause_right_edge','family_pause_gap')
    target('drop',[176,585,60,60],'family_runner_hud','flip_icon')
    ocr('boss_level',[325,0,580,80],r'^Lv[.]?\s*\d+$')
    ocr('boss_timer',[550,0,190,70],r'^\d{1,3}[:：]\d$')
    color('boss_health',[430,65,360,40],[180,75,0],[255,190,100],1000)
    # A family platform shares the flip control but has no boss health bar.
    # Reject it before OCR; every original proof and the flip return box remain.
    all_('boss_hud','flip_icon','jump_white','boss_health','boss_level','boss_timer')
    any_('hud','runner_hud','family_runner_hud','arena_runner_hud','boss_hud')
    target('jump',[1070,589,50,60],'hud','jump_white')
    all_('slide','hud','slide_icon',box=1)
    target('flip',[176,585,60,60],'boss_hud','flip_icon')
    color('weapon_left_ready',[339,580,65,65],[100,120,155],[230,255,255],1200)
    color('weapon_right_ready',[870,580,65,65],[100,120,155],[230,255,255],1200)
    target('weapon_left',[345,592,45,45],'hud','weapon_left_ready')
    target('weapon_right',[878,592,45,45],'hud','weapon_right_ready')
    # The supported visual skill profiles are recognized icons, not assumptions
    # from the home roster. Unknown actors still use common movement/weapons.
    template('ultimate_blood',[15,260,140,150],'极刃血影大招.png')
    color('ultimate_weili_gold',[20,275,135,145],[220,140,0],[255,235,120],800)
    color('ultimate_weili_red',[35,300,95,90],[100,0,0],[255,95,85],500)
    color('ultimate_ready_ring',[20,275,135,145],[210,210,210],[255,255,255],200)
    all_('ultimate_weili_ready','ultimate_weili_gold','ultimate_weili_red','ultimate_ready_ring')
    any_('ultimate_profile','ultimate_blood','ultimate_weili_ready')
    target('ultimate',[50,300,60,60],'boss_hud','ultimate_profile')
    # Recorded narrow PvP has no pause icon. Its own bilateral score layout is
    # never added to the global HUD or another mode's control authorization.
    color('narrow_left_bar',[3,4,12,52],[0,100,170],[100,220,255],330)
    # The recorded MVP badge covers the upper blue identity strip. Require
    # both its text and the remaining lower strip for this specific variant.
    color('narrow_left_bar_short',[3,40,12,15],[0,100,170],[100,220,255],120)
    ocr('narrow_mvp_text',[16,8,52,29],r'^MVP$')
    graph['玩法_narrow_mvp_text']['recognition']['param'].update(model='pve_navigation',only_rec=True)
    all_('narrow_left_mvp','narrow_left_bar_short','narrow_mvp_text')
    # This recorded MVP layout exposes a horizontal 10x4 cyan strip instead
    # of the older tall remnant. Keep the old variant and prove this tiny
    # fixed strip almost entirely, together with the complete MVP text.
    color('narrow_left_bar_thin',[4,50,10,4],[0,100,170],[100,220,255],38)
    all_('narrow_left_mvp_thin','narrow_left_bar_thin','narrow_mvp_text')
    # The recorded current purple MVP badge can fully hide the cyan strip.
    # Require its entire fixed badge and the original exact MVP word; the
    # independent opposite bar, scores and controls remain mandatory.
    template('narrow_mvp_badge',[17,5,54,52],'local-narrow-mvp-full-badge.png',threshold=.95)
    graph['玩法_narrow_mvp_badge']['recognition']['param']['green_mask']=False
    all_('narrow_left_mvp_badge','narrow_mvp_badge','narrow_mvp_text')
    any_('narrow_left_identity','narrow_left_bar','narrow_left_mvp','narrow_left_mvp_thin','narrow_left_mvp_badge')
    color('narrow_right_bar',[1265,4,12,52],[130,0,0],[220,100,100],450)
    add('narrow_right_depleted',{'type':'Custom','param':dict(
        custom_recognition='NarrowDepletedRightBar',custom_recognition_param={})})
    any_('narrow_right_identity','narrow_right_bar','narrow_right_depleted')
    # Recorded boss-entry warning is read-only and specific to narrow's bars.
    color('narrow_warning_red',[170,100,1030,460],[150,0,0],[255,100,110],60000)
    add('narrow_warning_text',{'type':'OCR','param':dict(roi=[150,100,1070,350],
        expected=[r'^[Ww][Aa][RrEe][Nn][Ii][Nn][Gg][!！]{0,2}$'],threshold=.8,
        model='pve_navigation',only_rec=True)})
    all_('narrow_warning','narrow_left_identity','narrow_right_bar','narrow_warning_red','narrow_warning_text',box=3)
    any_('narrow_intro','narrow_intro_legacy','narrow_warning')
    ocr('narrow_left_score_full',[75,25,180,40],r'^\d{1,9}$')
    ocr('narrow_left_score_crop',[75,25,140,30],r'^\d{1,9}$')
    for name in ('narrow_left_score_full','narrow_left_score_crop'):
        graph['玩法_'+name]['recognition']['param']['model']='pve_navigation'
    any_('narrow_left_score','narrow_left_score_full','narrow_left_score_crop')
    ocr('narrow_right_score',[1090,25,115,40],r'^\d{1,9}$')
    # Whole-field rec preserves both the recorded single zero and six-digit
    # score; tiny detection alone splits the latter into an incomplete suffix.
    graph['玩法_narrow_right_score']['recognition']['param'].update(only_rec=True,model='pve_navigation')
    all_('narrow_scoreboard','narrow_left_identity','narrow_right_identity','narrow_left_score','narrow_right_score')
    any_('narrow_movement_icon','flip_icon','slide_icon')
    all_('narrow_runner_hud','narrow_scoreboard','narrow_movement_icon','jump_white')
    # The current health bar has a yellow delayed-damage segment beside green.
    color('narrow_boss_health',[450,65,330,14],[100,170,0],[255,255,70],1500)
    ocr('narrow_boss_level',[441,32,71,34],r'^Lv[.]?\s*\d+$')
    graph['玩法_narrow_boss_level']['recognition']['param'].update(model='pve_navigation',only_rec=True)
    all_('narrow_boss_hud','narrow_boss_health','narrow_runner_hud','flip_icon','narrow_boss_level','boss_timer',box=1)
    any_('narrow_hud','narrow_runner_hud','narrow_boss_hud')
    # A proved boss/score surface with hidden controls is read-only. Priority
    # reaches it only after all hazards/results and the complete HUD failed.
    all_('narrow_boss_effect_wait','narrow_scoreboard','narrow_boss_health',
         'narrow_boss_level','boss_timer','blood_red_candidate')
    # The opponent's observed status bubbles cover its score. They authorize
    # only a bounded read-only wait; controls still require the full scoreboard.
    color('narrow_weakness_ring_left',[1007,53,12,60],[220,220,220],[255,255,255],180)
    color('narrow_weakness_ring_bottom',[1065,151,67,12],[220,220,220],[255,255,255],100)
    ocr('narrow_weakness_text',[1050,111,104,35],r'^(虚弱|强体集兵)$')
    graph['玩法_narrow_weakness_text']['recognition']['param'].update(model='pve_navigation',only_rec=True)
    all_('narrow_weakness_notice','narrow_weakness_ring_left','narrow_weakness_ring_bottom',
         'narrow_weakness_text','narrow_left_identity','narrow_right_bar','narrow_left_score',
         'narrow_movement_icon','jump_white')
    target('narrow_jump',[1070,589,50,60],'narrow_hud','jump_white')
    target('narrow_drop',[176,585,60,60],'narrow_runner_hud','flip_icon')
    all_('narrow_slide','narrow_hud','slide_icon',box=1)
    target('narrow_flip',[176,585,60,60],'narrow_boss_hud','flip_icon')
    target('narrow_weapon_left',[345,592,45,45],'narrow_hud','weapon_left_ready')
    target('narrow_weapon_right',[878,592,45,45],'narrow_hud','weapon_right_ready')
    target('narrow_ultimate',[50,300,60,60],'narrow_boss_hud','ultimate_profile')
    # These leaves are reached only by BattleFlow's closed narrow scope after
    # full current-frame HUD (and boss, for flip/ultimate) authorization.
    for name,proof in [('jump','jump_white'),('drop','flip_icon'),('flip','flip_icon'),
                       ('weapon_left','weapon_left_ready'),('weapon_right','weapon_right_ready'),
                       ('ultimate','ultimate_profile')]:
        all_('narrow_'+name+'_ready',proof,'narrow_'+name+'_box',box=1)
    all_('narrow_slide_ready','slide_icon')
    # This recorded arena score/pause layout is private to BattleFlow('arena').
    # The surface alone is read-only: both complete control glyphs are required.
    color('arena_live_pause_left_edge',[1227,6,2,35],[45,45,45],[255,255,255],55)
    color('arena_live_pause_right_edge',[1255,6,2,35],[45,45,45],[255,255,255],60)
    color('arena_live_pause_gap',[1238,12,5,24],[45,45,45],[255,255,255],80)
    # Covers the complete observed five-, six- and seven-digit score. The
    # wider scene background produced nonnumeric prefixes on the 10695 frame.
    add('arena_live_score',{'type':'OCR','param':dict(roi=[1050,3,169,41],
        expected=[r'^\d{1,9}$'],threshold=.8,only_rec=True,model='pve_navigation')})
    all_('arena_surface','arena_pause_left','arena_pause_right',
         'arena_live_pause_left_edge','arena_live_pause_right_edge','arena_live_pause_gap','arena_live_score')
    all_('arena_white_full_hud','arena_surface','family_movement_icon','jump_white')
    # These neutral glyph templates also match the observed gray controls.
    # Keep all six arena surface proofs and both distant complete shapes;
    # neither a score/pause surface nor one glyph authorizes movement.
    template('arena_gray_jump_shape',[1035,565,115,115],'local-arena-jump-shape.png',threshold=.85)
    template('arena_gray_drop_shape',[145,580,95,95],'local-arena-drop-shape.png',threshold=.85)
    template('arena_gray_slide_shape',[110,550,175,125],'local-arena-slide-shape.png',threshold=.85)
    any_('arena_gray_movement_shape','arena_gray_drop_shape','arena_gray_slide_shape')
    all_('arena_gray_full_hud','arena_surface','arena_gray_jump_shape','arena_gray_movement_shape')
    any_('arena_live_hud','arena_white_full_hud','arena_gray_full_hud')
    # The recorded dim neutral pause gap is a separate complete surface.
    # Existing color bounds/counts remain unchanged; its own narrow range
    # needs 105/120 pixels plus the same bars, edges, score and distant glyphs.
    color('arena_neutral_pause_gap',[1238,12,5,24],[30,30,30],[145,145,145],105)
    all_('arena_neutral_surface','arena_pause_left','arena_pause_right',
         'arena_live_pause_left_edge','arena_live_pause_right_edge','arena_neutral_pause_gap','arena_live_score')
    all_('arena_neutral_white_hud','arena_neutral_surface','family_movement_icon','jump_white')
    all_('arena_neutral_gray_hud','arena_neutral_surface','arena_gray_jump_shape','arena_gray_movement_shape')
    any_('arena_neutral_hud','arena_neutral_white_hud','arena_neutral_gray_hud')
    # Ready weapons have a complete bright outer ring; countdown artwork is
    # bright inside too. Require four arcs, dark inner edges and an outer
    # contrast break, so a cooldown button on white scenery cannot qualify.
    for side,dx in [('left',0),('right',520)]:
        parts=[]
        for part,roi in [('top',[360,571,40,14]),('bottom',[360,670,40,14]),
                         ('left',[323,609,14,36]),('right',[423,609,14,36]),
                         ('inner_left',[339,615,6,24]),('inner_right',[414,615,6,24]),
                         ('outside_left',[312,615,6,24]),('outside_right',[442,615,6,24])]:
            name='arena_weapon_'+side+'_ring_'+part
            if part.startswith('inner'):lo,hi,count=[0,0,0],[95,95,95],70
            elif part.startswith('outside'):lo,hi,count=[0,0,0],[225,255,255],100
            else:lo,hi,count=[235,235,235],[255,255,255],100
            color(name,[roi[0]+dx,*roi[1:]],lo,hi,count)
            parts.append(name)
        all_('arena_weapon_'+side+'_ring',*parts)
    # Readiness does not include a generic HUD; the arena scope proves its own
    # same-frame HUD first, and additionally the boss HUD for flip/ultimate.
    any_('arena_jump_proof','jump_white','arena_gray_jump_shape')
    any_('arena_drop_proof','flip_icon','arena_gray_drop_shape')
    for name,roi,proof in [('jump',[1070,589,50,60],'arena_jump_proof'),
                          ('drop',[176,585,60,60],'arena_drop_proof'),
                          ('flip',[176,585,60,60],'flip_icon'),
                          ('weapon_left',[345,592,45,45],'arena_weapon_left_ring'),
                          ('weapon_right',[878,592,45,45],'arena_weapon_right_ring'),
                          ('ultimate',[50,300,60,60],'ultimate_profile')]:
        target('arena_'+name+'_ready',roi,proof)
    all_('arena_weapon_left_surface_ready','arena_surface','arena_weapon_left_ready',box=1)
    all_('arena_weapon_right_surface_ready','arena_surface','arena_weapon_right_ready',box=1)
    any_('arena_slide_ready','slide_icon','arena_gray_slide_shape')
    ocr('friend_overlay',[35,175,235,100],r'^来自好友$')
    ocr('death',[350,200,630,470],r'(?:角色死亡|挑战结束|继续接力|复活倒计时|是否复活|跳过)')
    # Preparation also contains 最大接力次数 and the 复活人偶 inventory row.
    # Noncombat waiting uses dialog labels; combat keeps its broader stop rule.
    ocr('navigation_revive',[280,180,900,515],r'^(?:是否复活|立即复活|复活|继续接力|接力|免费接力|勾玉接力|复活倒计时.*)$')
    ocr('revive',[280,180,900,515],r'(?:复活|接力)')
    narrow_revive=deepcopy(graph['玩法_revive']['recognition'])
    narrow_revive['param']['model']='pve_navigation'
    add('narrow_fast_revive',narrow_revive)
    # Current relay selector places both labels above the old revival crop.
    ocr('relay_title',[490,35,300,65],r'^选择忍者接力$')
    ocr('relay_remaining',[535,100,225,45],r'^本局还可接力\d+次$')
    all_('relay_selector','relay_title','relay_remaining')
    for name in ('relay_title','relay_remaining'):
        fast=deepcopy(graph['玩法_'+name]['recognition'])
        fast['param']['model']='pve_navigation'
        add('narrow_fast_'+name,fast)
    all_('narrow_fast_relay_selector','narrow_fast_relay_title','narrow_fast_relay_remaining')
    # Current family first slot only. Fix the jade outline/highlight and gap
    # before reading the entire number area; a centered multi-digit amount
    # shifts its jade left and cannot authorize a crop of its trailing zero.
    ocr('family_free_relay_remaining',[535,100,225,45],r'^本局还可接力1次$')
    ocr('family_free_relay_level',[387,382,111,45],r'^LV[.]120$')
    color('family_free_relay_jade_left',[408,447,3,8],[0,0,0],[70,70,70],12)
    color('family_free_relay_jade_eye',[418,447,7,6],[0,0,0],[70,70,70],20)
    color('family_free_relay_jade_right',[432,450,3,7],[0,0,0],[70,70,70],8)
    color('family_free_relay_jade_highlight',[414,443,5,4],[100,190,90],[190,255,190],10)
    color('family_free_relay_jade_tail',[421,460,5,5],[100,190,90],[190,255,190],18)
    color('family_free_relay_jade_gap',[435,440,5,30],[35,95,55],[90,185,140],148)
    color('family_free_relay_jade_no_prefix',[382,438,58,36],[0,0,0],[200,255,200],2086)
    all_('family_free_relay_currency','family_free_relay_jade_left','family_free_relay_jade_eye',
        'family_free_relay_jade_right','family_free_relay_jade_highlight',
        'family_free_relay_jade_tail','family_free_relay_jade_gap','family_free_relay_jade_no_prefix')
    color('family_free_relay_zero_left',[441,447,4,15],[195,195,195],[255,255,255],32)
    color('family_free_relay_zero_right',[454,447,4,15],[195,195,195],[255,255,255],42)
    add('family_free_relay_price',{'type':'OCR','param':{'roi':[440,440,90,30],
        'expected':[r'^0$'],'threshold':.8,'only_rec':True}})
    color('family_free_relay_hair',[416,304,48,35],[90,65,40],[195,165,140],700)
    color('family_free_relay_face',[421,347,49,34],[195,155,115],[255,245,215],160)
    color('family_free_relay_outline',[389,308,25,74],[0,0,0],[65,65,65],400)
    target('family_free_relay',[414,317,57,67],'relay_title','family_free_relay_remaining',
        'family_free_relay_hair','family_free_relay_face','family_free_relay_outline',
        'family_free_relay_level','family_free_relay_currency',
        'family_free_relay_zero_left','family_free_relay_zero_right','family_free_relay_price')
    ocr('pause_dialog',[350,130,600,530],r'^(?:继续游戏|回到游戏|重新开始|退出游戏|暂停)$')
    ocr('unknown_dialog',[330,160,670,440],r'^(?:提示|温馨提示|网络异常|连接中断|购买|确认购买)$')
    ocr('arena_menu_dialog_guard',[280,130,900,565],
        r'^(?:继续游戏|回到游戏|重新开始|退出游戏|暂停|提示|温馨提示|网络异常|连接中断|购买|确认购买|是否复活|立即复活|复活|继续接力|接力|免费接力|勾玉接力|复活倒计时.*|物品过期|以下物品已过期)$')
    graph['玩法_arena_menu_dialog_guard']['recognition']['param']['model']='pve_navigation'
    ocr('death_skip_text',[485,610,350,105],r'^跳过$'); all_('death_skip','death','death_skip_text',box=1)
    ocr('card_shop',[535,27,213,79],r'^卡片商店$')
    ocr('card_pass_text',[900,560,365,145],r'^(?:跳过|放弃购买)$'); all_('card_shop_pass','card_shop','card_pass_text',box=1)
    ocr('loading_text',[380,250,550,410],r'^(?:加载中[.。…]*|正在加载[.。…]*|准备出发|战斗开始)$')
    # Text-free loading observed on device: nearly black outside the helper's
    # top-center stop button and game's top-right spinner. Read-only wait only.
    color('loading_black_body',[0,110,1280,610],[0,0,0],[8,8,8],779000)
    color('loading_black_left',[0,0,480,110],[0,0,0],[8,8,8],52700)
    color('loading_black_right',[820,0,395,110],[0,0,0],[8,8,8],43350)
    all_('loading_black','loading_black_body','loading_black_left','loading_black_right')
    ocr('loading_bottom_text',[1120,665,160,55],r'^载入中$')
    any_('loading','loading_text','loading_black','loading_bottom_text')
    for name in ('loading_text','loading_bottom_text'):
        fast=deepcopy(graph['玩法_'+name]['recognition'])
        fast['param']['model']='pve_navigation'
        add('narrow_fast_'+name,fast)
    any_('narrow_fast_loading','loading_black','narrow_fast_loading_bottom_text','narrow_fast_loading_text')
    # Only a negative result is shared by Arena combat. Positive text still
    # goes through each original predicate and its existing state priority.
    # This rectangle contains every source OCR crop. Opponent waiting keeps
    # its independent crop: large-region OCR changed that label in replay.
    # Black loading and bottom-right loading text also stay separate.
    text_sources=('pause_dialog','unknown_dialog','death','revive','loading_text')
    expressions=[]
    for name in text_sources:
        expressions.extend(graph['玩法_'+name]['recognition']['param']['expected'])
    add('arena_battle_text_guard',{'type':'OCR','param':{'roi':[280,130,900,590],
        'expected':expressions,'threshold':.8,'model':'pve_navigation'}})
    any_('arena_loading_without_center_text','loading_black','narrow_fast_loading_bottom_text')
    # Supported blood-shadow cut-in; no arbitrary animation is a wait permission.
    add('cut_in_weili',{'type':'And','param':{'all_of':['日常试炼_cut_in_fire','日常试炼_cut_in_ink']}})
    # The two active blood-shadow icons contain large connected red strokes.
    # Cheap candidate rejection avoids two full-frame masked correlations on
    # every ordinary HUD; the original template still proves a positive hit.
    add('blood_red_candidate',{'type':'ColorMatch','param':{'roi':[0,0,1280,720],
        'lower':[[150,0,0]],'upper':[[255,110,100]],'count':700,'connected':True}})
    template('blood_active_icon',[0,0,1280,720],'极刃血影大招狂刃.png','极刃血影大招轮斩.png')
    all_('cut_in_blood','blood_red_candidate','blood_active_icon')
    any_('cut_in','cut_in_weili','cut_in_blood')
    add('narrow_blood_active',{'type':'Custom','param':{
        'custom_recognition':'NarrowBloodCutIn','custom_recognition_param':{}}})
    all_('narrow_cut_in_blood','blood_red_candidate','narrow_blood_active')
    any_('narrow_cut_in','cut_in_weili','narrow_cut_in_blood')
    from three_v_three_graphs import result_nodes, combat_nodes
    graph.update(result_nodes())
    graph.update(combat_nodes())
    for task,params in [('arena',dict(mode='bounded_basic',max_runs=1)),('3v3',dict(mode='beginner_public',max_runs=1,room_wait_seconds=60,maps=['樱之谷','暗之狱','鸦之巢','雾隐湖','炎之窟'])),('narrow',dict(mode='public',max_runs=1,room_wait_seconds=60))]:
        graph['玩法_'+task+'entry']=dict(action={'type':'Custom','param':{'custom_action':'GameplayFlow','custom_action_param':dict(task=task,**params)}},next=[],on_error=[],max_hit=1)
    return {'扩展玩法':graph}
