"""Fixed first-free blessing and its recorded family-coin reward proofs."""


def family_blessing_graphs():
    graph={};prefix='玩法_family_blessing_'
    def add(name,reco):
        graph[prefix+name]=dict(recognition=reco,action={'type':'DoNothing'},next=[],on_error=[],timeout=1000,pre_delay=0,post_delay=0)
    def ocr(name,roi,text):add(name,{'type':'OCR','param':{'roi':roi,'expected':[text],'threshold':.8}})
    def both(name,*names,box=0):add(name,{'type':'And','param':{'all_of':[prefix+n for n in names],'box_index':box}})
    ocr('title',[100,5,270,90],r'^家族祈福$')
    ocr('count',[210,580,230,36],r'^今日已祈福次数[:：][0-5]/5$')
    both('panel','title','count')
    # The reward overlay darkens the full unchanged family-title ROI. Direct
    # recognition retains all four required characters without partial boxes.
    add('reward_family_title',{'type':'OCR','param':{'roi':[100,5,270,90],
        'expected':[r'^家族祈福$'],'threshold':.8,'only_rec':True}})
    ocr('count_one',[210,580,230,36],r'^今日已祈福次数[:：]1/5$')
    ocr('reward_title',[550,85,190,65],r'^恭喜获得$')
    ocr('reward_currency',[220,420,120,48],r'^家族币$')
    add('reward_amount',{'type':'OCR','param':{'roi':[270,350,65,45],
        'expected':[r'^[xX×]?\s*[1-9]\d{0,5}$'],'threshold':.8,'only_rec':True}})
    ocr('reward_confirm_text',[590,620,110,50],r'^确定$')
    both('reward','reward_family_title','count_one','reward_title','reward_currency','reward_amount','reward_confirm_text',box=5)
    both('reward_confirm','reward')
    # Seasonal double-drop layout observed on 2026-09-26. Keep the normal
    # layout separate so an amount cannot be paired with another slot's name.
    ocr('event_currency',[450,415,135,50],r'^家族币$')
    add('event_amount',{'type':'OCR','param':{'roi':[510,348,75,43],
        'expected':[r'^[xX×]?\s*[1-9]\d{0,5}$'],'threshold':.8,'only_rec':True}})
    ocr('event_extra',[675,415,175,50],r'^冰瑚团灵气$')
    both('event_reward','reward_family_title','count_one','reward_title',
         'event_currency','event_amount','event_extra','reward_confirm_text',box=6)
    both('event_confirm','event_reward')
    ocr('button',[260,622,95,42],r'^祈福$')
    ocr('free',[240,661,155,31],r'^每日首次免费$')
    add('wheel',{'type':'TemplateMatch','param':{'roi':[240,405,245,150],
        'template':['家族祈福转盘.png'],'threshold':.85}})
    add('back_icon',{'type':'TemplateMatch','param':{'roi':[0,0,125,100],
        'template':['返回按钮.png'],'threshold':.85}})
    both('back','panel','back_icon',box=1)
    ocr('player_info',[140,66,120,50],r'^个人信息$')
    ocr('player_outfit',[345,65,75,45],r'^搭配$')
    add('player_blue',{'type':'ColorMatch','param':{'roi':[200,180,700,350],
        'lower':[[50,65,95]],'upper':[[105,125,165]],'count':200000,'connected':False}})
    # Reject non-blue pages before OCR; retain the original player-info box.
    both('player_overlay','player_blue','player_info','player_outfit',box=1)
    graph['家族免费祈福entry']=dict(recognition={'type':'DirectHit'},
        action={'type':'Custom','param':{'custom_action':'FamilyBlessingFlow','custom_action_param':{'task':'family_blessing'}}},
        next=['家族免费祈福返回主页'],on_error=[],max_hit=1,pre_delay=0,post_delay=0)
    graph['家族免费祈福返回主页']=dict(recognition={'type':'And','param':{'all_of':['玩法_home']}},
        action={'type':'StopTask'},next=[],on_error=[])
    return {'家族免费祈福':graph}
