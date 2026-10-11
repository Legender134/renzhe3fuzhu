"""Recognition-only shapes from recorded blue and red quiz chest states."""


def quiz_weekly_graphs():
    graph={};prefix='玩法_quiz_weekly_'
    def add(name,reco):
        graph[prefix+name]=dict(recognition=reco,action={'type':'DoNothing'},next=[],on_error=[],
                               timeout=1000,pre_delay=0,post_delay=0)
    def both(name,*parts,box=0):
        add(name,{'type':'And','param':{'all_of':[prefix+n for n in parts],'box_index':box}})
    def alias(name,node):add(name,{'type':'And','param':{'all_of':[node]}})
    def ocr(name,roi,expected,only_rec=False):
        add(name,{'type':'OCR','param':{'roi':roi,'expected':[expected],'threshold':.8,'only_rec':only_rec}})
    def color(name,roi,lo,hi,count):
        add(name,{'type':'ColorMatch','param':{'roi':roi,'lower':[lo],'upper':[hi],'count':count,'connected':False}})
    alias('page','离线问答页面');alias('completed','离线问答全部答完')
    alias('back_icon','离线问答返回图标');both('back','completed','back_icon',box=1)
    ocr('count_label',[459,667,175,38],r'^本周累计答对$',only_rec=True)
    ocr('count',[628,668,45,35],r'^\d{1,3}$')
    alias('reward_title','离线问答奖励标题');alias('confirm_text','离线问答确定字样')
    # The reward dims the completed sentence. This tighter crop retains the
    # entire already-completed phrase at the original confidence threshold;
    # it is an alternative only inside the complete quiz reward conjunction.
    ocr('reward_completed_text',[605,243,420,32],r'^.*题已经全部答完了，?$',only_rec=True)
    add('reward_completed_sentence',{'type':'Or','param':{'any_of':[
        '离线问答完成字样',prefix+'reward_completed_text']}})
    both('reward_completed','page','reward_completed_sentence')
    ocr('reward_currency',[580,420,130,48],r'^竞技币$')
    ocr('reward_amount',[618,352,90,36],r'^[xX×]?\s*[1-9]\d{0,5}$',only_rec=True)
    both('reward','reward_completed','reward_title','reward_currency','reward_amount','confirm_text')
    both('reward_confirm','reward','confirm_text',box=1)
    blue_lo=[0,90,110];blue_hi=[110,235,255]
    for slot,offset in enumerate((0,178)):
        # Closed front/ribbon and open upright lid/side are mutually exclusive
        # on the recorded first slot. Slot 1's open shape is a transfer pending
        # an actual device acknowledgement, not a second-slot recorded sample.
        color('closed_blue_'+str(slot),[803+offset,635,10,5],blue_lo,blue_hi,20)
        color('closed_gold_'+str(slot),[838+offset,613,10,15],[140,90,0],[255,240,110],25)
        both('closed_'+str(slot),'closed_blue_'+str(slot),'closed_gold_'+str(slot))
        color('open_lid_'+str(slot),[838+offset,613,10,15],blue_lo,blue_hi,110)
        color('open_side_'+str(slot),[850+offset,647,7,10],blue_lo,blue_hi,45)
        both('open_'+str(slot),'open_lid_'+str(slot),'open_side_'+str(slot))
        # Whole halo strip above the box survives the recorded rotation phases;
        # it excludes the box ribbon and the yellow progress bar below it.
        color('glow_'+str(slot),[795+offset,565,80,30],[215,155,60],[255,255,220],1000)
        add('target_'+str(slot),{'type':'DirectHit','param':{'roi':[822+offset,626,30,30]}})
        both('claim_'+str(slot),'closed_'+str(slot),'glow_'+str(slot),'target_'+str(slot),box=2)
    # Red slot 2 has actual closed/reward/open frames. A large red body alone
    # also matches the open box; the closed ribbon and upright open lid differ.
    red_lo=[150,20,5];red_hi=[255,120,80]
    color('closed_red_2',[1150,635,75,35],red_lo,red_hi,700)
    color('closed_gold_2',[1194,613,10,15],[170,90,0],[255,235,120],25)
    both('closed_2','closed_red_2','closed_gold_2')
    color('open_lid_2',[1194,613,10,15],red_lo,red_hi,110)
    color('open_side_2',[1206,647,7,10],red_lo,red_hi,55)
    both('open_2','open_lid_2','open_side_2')
    color('glow_top_2',[1125,565,120,45],[215,155,60],[255,255,220],2500)
    color('glow_side_2',[1215,580,55,80],[215,155,60],[255,255,220],1600)
    both('glow_2','glow_top_2','glow_side_2')
    add('target_2',{'type':'DirectHit','param':{'roi':[1180,635,22,22]}})
    both('claim_2','closed_2','glow_2','open_0','open_1','target_2',box=4)
    return graph
