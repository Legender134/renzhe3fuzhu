"""Interruptible basic controls, never obstacle AI or a win assertion."""
from .visual_flow import FlowStopped, BlankCapture, MissingPreActionProof, StalePreAction

class BattleFlow:
    def __init__(self, flow):
        self.flow=flow;self._narrow_scoped=False;self._arena_weapon_scoped=False

    def hud(self,task):
        f=self.flow
        if task!='narrow':return f.hit('hud')
        if not self._narrow_scoped:return f.hit('narrow_hud')
        if 'hud' not in f.cache and f.hit('boss_hud'):
            # The entire narrow boss And contains the runner HUD. Retain its
            # current-frame proof for the primitive's identical HUD gate.
            f.cache['hud']=f.cache['boss_hud'];f.details['hud']=f.details['boss_hud']
        return f.hit('hud')

    def priority(self, task, intro=()):
        """Classify the current frame; reused immediately before every gesture."""
        f=self.flow
        f.battle_active=True
        def arena_guard(name):
            f.box(name)  # Strict boolean validation; dangers need no click box.
            return f.details[name].hit is True
        guard=arena_guard if task=='arena' else f.hit
        if any(guard(x) for x in ('pause_dialog','unknown_dialog','friend_overlay')): return 'blocked'
        if task=='arena':
            if f.hit('arena_result_chest'):return 'arena_chest'
            if f.hit('arena_result_chest_pending'):return 'arena_chest_pending'
            if f.hit('arena_result_rank'):return 'arena_rank'
            if f.hit('arena_result_rank_animation'):return 'arena_rank_animation'
        if task=='3v3':
            for name in ('notice','progress','personal'):
                if f.hit('3v3_result_'+name):return '3v3_result'
        if f.hit(task+'_settlement'):
            if task=='narrow' and (f.hit('narrow_defeat_settlement') or f.hit('narrow_victory_settlement')):
                self.narrow_result_safe();return 'narrow_final'
            return 'settlement'
        if guard('relay_selector'): return 'relay'
        if task=='arena' and (guard('death') or guard('revive')) and f.hit('arena_revive_wait'):
            return 'arena_revive_wait'  # Complete observed page: timeout only.
        if guard('death'): return 'death'
        if guard('revive'): return 'blocked'
        if guard('card_shop'): return 'shop'
        if task=='3v3' and f.hit('3v3_spectator_loading'):return '3v3_spectator_loading'
        if task=='3v3' and f.hit('3v3_spectator'):return '3v3_spectator'
        if task=='narrow':
            if f.hit('narrow_defeat_notice') or f.hit('narrow_victory_notice'):return 'narrow_notice'
            if f.hit('narrow_progress_result'):return 'narrow_progress'
            if f.hit('narrow_weakness_notice'):return 'transient'
        if any(f.hit(x) for x in ('opponent_wait',*intro,'loading','cut_in')): return 'transient'
        if self.hud(task):return 'combat'
        # Complete score/pause structure can survive a dimmed-control effect.
        # It authorizes only the existing bounded read-only transient wait.
        if task=='arena' and f.hit('arena_surface'):return 'arena_controls_wait'
        if task=='narrow' and f.hit('narrow_boss_effect_wait'):return 'transient'
        return 'unknown'

    def run(self, task, seconds=600, intro=(), map_name=None):
        f=self.flow;original=f.recognize
        if task=='narrow':
            names={ '玩法_'+name:'玩法_narrow_'+name for name in ('hud','boss_hud','cut_in') }
            names.update({'玩法_'+name:'玩法_pve_navigation_'+name
                          for name in ('friend_overlay','pause_dialog','unknown_dialog')})
            names.update({'玩法_'+name:'玩法_pve_fast_'+name
                          for name in ('death','card_shop','opponent_wait','loading')})
            names['玩法_revive']='玩法_narrow_fast_revive'
            names['玩法_relay_selector']='玩法_narrow_fast_relay_selector'
            names['玩法_loading']='玩法_narrow_fast_loading'
            shared_text={'玩法_'+name for name in
                         ('pause_dialog','unknown_dialog','death','revive','loading')}
            controls={'玩法_'+name:name for name in ('jump','drop','slide','flip','weapon_left','weapon_right','ultimate')}
            # A closed task scope: light OCR leaves retain every original crop
            # and regex, including broad revive. Results/spending/navigation stay
            # original. The saved bound method prevents recursion.
            def recognize(name,image):
                if (name in shared_text and f.battle_active and image is f.image and image is not None
                        and not f.frame_consumed and f.hit('hud')):
                    # Reuse only a strict negative scan inside this complete,
                    # current narrow HUD. A positive scan keeps each original
                    # stop predicate and its original state priority.
                    f.box('arena_battle_text_guard')
                    proof=f.details['arena_battle_text_guard']
                    if proof.hit is False:
                        if name=='玩法_loading':
                            return original('玩法_arena_loading_without_center_text',image)
                        return proof
                if name in controls:
                    if image is not f.image or f.image is None or f.frame_consumed or not f.battle_active:
                        raise FlowStopped('狭路控制缺少当前未消费战斗帧。')
                    if not self.hud('narrow'):raise FlowStopped('狭路控制缺少完整本局HUD。')
                    if controls[name] in ('flip','ultimate'):f.require('boss_hud')
                    return original('玩法_narrow_'+controls[name]+'_ready',image)
                return original(names.get(name,name),image)
            f.recognize=recognize
            f.cache={};f.details={};f.frame_consumed=True;self._narrow_scoped=True
        elif task=='arena':
            names={'玩法_hud':'玩法_arena_live_hud','玩法_cut_in':'玩法_narrow_cut_in'}
            names.update({'玩法_'+name:'玩法_pve_navigation_'+name
                          for name in ('friend_overlay','pause_dialog','unknown_dialog')})
            names.update({'玩法_'+name:'玩法_pve_fast_'+name
                          for name in ('death','card_shop','opponent_wait','loading')})
            names['玩法_revive']='玩法_narrow_fast_revive'
            shared_text={'玩法_'+name for name in
                         ('pause_dialog','unknown_dialog','death','revive','loading')}
            names['玩法_relay_selector']='玩法_narrow_fast_relay_selector'
            controls={'玩法_'+name:name for name in ('jump','drop','slide','flip','weapon_left','weapon_right','ultimate')}
            def recognize(name,image):
                if (name in shared_text and f.battle_active and image is f.image and image is not None
                        and not f.frame_consumed and f.hit('arena_surface')):
                    f.box('arena_battle_text_guard')  # Strict bool validation.
                    proof=f.details['arena_battle_text_guard']
                    if proof.hit is False:
                        if name=='玩法_loading':
                            return original('玩法_arena_loading_without_center_text',image)
                        return proof
                if name in controls:
                    if image is not f.image or f.image is None or f.frame_consumed or not f.battle_active:
                        raise FlowStopped('竞技场控制缺少当前未消费战斗帧。')
                    control=controls[name]
                    if self._arena_weapon_scoped and control in ('weapon_left','weapon_right'):
                        f.require('arena_surface')
                        return original('玩法_arena_'+control+'_surface_ready',image)
                    if not self.hud('arena'):raise FlowStopped('竞技场控制缺少完整本局HUD。')
                    if control=='flip':f.require('boss_hud')
                    return original('玩法_arena_'+control+'_ready',image)
                result=original(names.get(name,name),image)
                if (name in ('玩法_hud','玩法_arena_surface') and getattr(result,'hit',None) is False
                        and image is f.image and image is not None and not f.frame_consumed and f.battle_active):
                    # Only this observed Arena scope can use the complete
                    # neutral-gray alternative; every original branch stays first.
                    return original('玩法_arena_neutral_hud' if name=='玩法_hud' else
                                    '玩法_arena_neutral_surface',image)
                return result
            f.recognize=recognize
            f.cache={};f.details={};f.frame_consumed=True
        elif task=='3v3':
            # Use the same complete danger rules with the already shipped
            # lightweight model; no ROI, regex or confidence is relaxed.
            names={'玩法_'+n:'玩法_pve_navigation_'+n
                   for n in ('friend_overlay','pause_dialog','unknown_dialog')}
            names.update({'玩法_'+n:'玩法_pve_fast_'+n
                          for n in ('death','card_shop','opponent_wait','loading')})
            names.update({'玩法_revive':'玩法_narrow_fast_revive',
                          '玩法_relay_selector':'玩法_narrow_fast_relay_selector'})
            names.update({'玩法_hud':'玩法_3v3_hud','玩法_boss_hud':'玩法_3v3_boss_hud',
                          '玩法_cut_in':'玩法_narrow_cut_in','玩法_loading':'玩法_narrow_fast_loading'})
            shared_text={'玩法_'+name for name in ('pause_dialog','unknown_dialog','death','revive','loading')}
            def recognize(name,image):
                if (name in shared_text and f.battle_active and image is f.image and image is not None
                        and not f.frame_consumed and (f.hit('3v3_hud') or f.hit('3v3_spectator'))):
                    # The complete six-part spectator page is read-only. Its
                    # same-frame negative scan retains every original stop
                    # expression; controls still require the separate HUD.
                    f.box('arena_battle_text_guard')
                    proof=f.details['arena_battle_text_guard']
                    if proof.hit is False:
                        if name=='玩法_loading':return original('玩法_arena_loading_without_center_text',image)
                        return proof
                if name in ('玩法_jump','玩法_flip'):
                    if image is not f.image or f.image is None or f.frame_consumed or not f.battle_active:
                        raise FlowStopped('3v3控制缺少当前未消费战斗帧。')
                    f.require('hud')
                    if name=='玩法_flip':f.require('boss_hud')
                    return original(name.replace('玩法_','玩法_3v3_')+'_ready',image)
                return original(names.get(name,name),image)
            f.recognize=recognize
            f.cache={};f.details={};f.frame_consumed=True
        elif task=='weekly_prepare':
            # Same fixed full-frame blood templates and threshold as cut_in;
            # the existing existence matcher avoids expensive native NMS.
            shared_text={'玩法_'+name for name in ('pve_navigation_pause_dialog',
                'pve_navigation_unknown_dialog','pve_fast_death','pve_navigation_pve_revive')}
            def recognize(name,image):
                if (name in shared_text and f.battle_active and image is f.image and image is not None
                        and not f.frame_consumed and f.hit('hud')):
                    # This existing strict union contains all four original
                    # stop expressions/crops. Reuse only its negative result
                    # on this complete, active, unconsumed preparation HUD.
                    # Positive text retains each original predicate/priority;
                    # loading, relay, settlement and gestures stay original.
                    f.box('arena_battle_text_guard')
                    proof=f.details['arena_battle_text_guard']
                    if proof.hit is False:return proof
                return original('玩法_narrow_cut_in' if name=='玩法_cut_in' else name,image)
            f.recognize=recognize
            f.cache={};f.details={};f.frame_consumed=True
        try:return self._run(task,seconds,intro,map_name)
        finally:
            f.battle_active=False
            if task=='narrow':
                f.recognize=original;f.cache={};f.details={};f.frame_consumed=True;self._narrow_scoped=False
            elif task=='arena':
                f.recognize=original;f.cache={};f.details={};f.frame_consumed=True;self._arena_weapon_scoped=False
            elif task in ('3v3','weekly_prepare'):
                f.recognize=original;f.cache={};f.details={};f.frame_consumed=True

    def arena_result_safe(self,allow_relay=False):
        f=self.flow;hits={}
        for name in ('pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop','relay_selector'):
            f.box(name)
            hits[name]=f.details[name].hit is True
        if any(hits[n] for n in ('pause_dialog','unknown_dialog','friend_overlay','card_shop')):
            raise FlowStopped('竞技场结果与危险弹窗冲突，未继续。')
        if allow_relay and hits['relay_selector'] and f.hit('relay_selector'):
            # A complete selector can itself contain 跳过/接力. This exception
            # authorizes read-only waiting, never confirmation or a character.
            return 'relay'
        if allow_relay and (hits['death'] or hits['revive']) and f.hit('arena_revive_wait'):
            return 'relay'  # Share the original fixed timeout; never revive/skip.
        if any(hits[n] for n in ('death','revive','relay_selector')):
            raise FlowStopped('竞技场结果与死亡或接力冲突，未继续。')
        return 'safe'

    def _arena_results(self,end,battle_seen=False):
        if not battle_seen:raise FlowStopped('竞技场结果前缺少本局战斗HUD证明，未计完成。')
        f=self.flow;f.battle_active=False
        original_deadline=getattr(f.session,'deadline',None)
        deadline=min(end,f.now()+60,original_deadline if original_deadline is not None else end)
        step_end=min(deadline,f.now()+45);relay_end=None;unknown_end=None;chest_pending_end=None
        attempted=set();last_rank=-1
        evidence=dict(name='玩法_arena_result_steps',kind='postbattle_steps',attempted=[],acknowledged=[],
                      settlement_confirmed=False,outcome='unverified')
        f.evidence.append(evidence)
        def ready():
            f.session.ready()
            if f.now()>=min(deadline,step_end):raise FlowStopped('竞技场结果收尾达到有界时限。')
            if chest_pending_end is not None and f.now()>=chest_pending_end:
                raise FlowStopped('竞技场宝箱展开未在时限内完成，未发出动作。')
        def current():
            ready();f.capture();safe=self.arena_result_safe(allow_relay=True);ready()
            if safe=='relay':state='relay'
            elif f.hit('arena_result_chest'):state='chest'
            elif f.hit('arena_result_chest_pending'):state='chest_pending'
            elif f.hit('arena_result_rank'):state='rank'
            elif f.hit('arena_result_score'):state='final'
            elif f.hit('arena_result_classic_score'):state='classic'
            elif f.hit('arena_settlement'):state='legacy'
            elif f.hit('arena_result_rank_animation'):state='rank_animation'
            elif self.hud('arena'):raise FlowStopped('竞技场结果后重新出现战斗画面，未恢复控制。')
            elif f.hit('arena_result_score_animation') or f.hit('arena_result_score_pending'):state='score_animation'
            elif f.hit('loading'):state='loading'
            else:state='unknown'
            ready();return state
        def persist(label,name):
            if not callable(getattr(f.journal,'record_receipt',None)):
                raise FlowStopped('竞技场结果无法保存，保留画面。')
            ready();receipt=f.journal.record_receipt('arena',f.image,label)
            f.evidence.append(dict(name='玩法_'+name,kind=label,success=True,receipt=receipt))
        for _ in range(175):
            state=current()
            if state in ('final','classic','legacy'):
                if current()!=state:raise FlowStopped('竞技场终局得分新截图已变化，未保存结算。')
                chest_pending_end=None
                persist('settlement',{'final':'arena_result_score','classic':'arena_result_classic_score',
                                      'legacy':'arena_legacy_settlement'}[state])
                evidence.update(settlement_confirmed=True,outcome='settlement')
                return len(evidence['acknowledged'])
            if state=='chest_pending':
                if last_rank>0:raise FlowStopped('竞技场结果退回已结束宝箱步骤，未重复点击。')
                # One window for opening only. An acknowledged chest may fade
                # through this shell; it must not start another opening timer.
                if 'chest' not in attempted and chest_pending_end is None:
                    chest_pending_end=min(deadline,step_end,f.now()+8)
                unknown_end=None
            elif state in ('chest','rank'):
                rank=0 if state=='chest' else 2
                if rank<last_rank:raise FlowStopped('竞技场结果退回已结束步骤，未重复点击。')
                last_rank=rank
                if state not in attempted:
                    attempted.add(state)
                    evidence['attempted'].append(state)
                    if state=='chest':
                        if current()!='chest':raise FlowStopped('竞技场宝箱新截图已变化，未确认。')
                        # Both complete observations finished within the opening
                        # window. Subsequent confirmation/rank animation keeps
                        # the original per-step and whole-result deadlines.
                        chest_pending_end=None
                        persist('reward','arena_result_chest')
                    else:chest_pending_end=None
                    def guard():
                        self.arena_result_safe();ready();return 'safe'
                    f.session.deadline=min(deadline,step_end)
                    try:
                        if not f.act('arena_result_'+state+'_confirm',priority_guard=(guard,'safe')):
                            raise FlowStopped('竞技场结果未授权确认，未重试。')
                    finally:f.session.deadline=original_deadline
                    evidence['acknowledged'].append(state)
                    step_end=min(deadline,f.now()+45);unknown_end=None
            elif state=='score_animation':
                if last_rank>=0:raise FlowStopped('竞技场结果退回加分动画，未重新等待。')
                unknown_end=None
            elif state=='rank_animation':
                if last_rank>1:raise FlowStopped('竞技场已确认排名后退回动画，未重新等待。')
                last_rank=1;unknown_end=None;chest_pending_end=None
            elif state=='loading':
                unknown_end=None
            elif state=='relay':
                if last_rank>=0:raise FlowStopped('竞技场结果退回接力选择，未恢复控制。')
                relay_end=relay_end if relay_end is not None else min(deadline,f.now()+30)
                step_end=min(step_end,relay_end)
                if f.now()>=relay_end:raise FlowStopped('竞技场接力未在时限内自然结束，未发出动作。')
            elif state=='unknown':
                unknown_end=unknown_end if unknown_end is not None else min(step_end,f.now()+3)
                if f.now()>=unknown_end:raise FlowStopped('竞技场结果过渡后仍未知，未继续。')
            f.pause()
        raise FlowStopped('竞技场结果达到只读轮询上限。')

    def finish_arena_result(self):
        return self.arena_result_call(self._finish_arena_result)

    def arena_result_call(self,operation):
        """Keep the original complete result guards for one bounded operation."""
        f=self.flow;original=f.recognize
        names={'玩法_'+name:'玩法_pve_navigation_'+name
               for name in ('friend_overlay','pause_dialog','unknown_dialog')}
        names.update({'玩法_'+name:'玩法_pve_fast_'+name for name in ('death','card_shop')})
        names['玩法_revive']='玩法_narrow_fast_revive'
        # The run scope has ended. Reuse its complete danger OCR leaves only;
        # the final target and lobby still require ordinary fresh recognition.
        names['玩法_relay_selector']='玩法_narrow_fast_relay_selector'
        shared={'玩法_'+name for name in ('pause_dialog','unknown_dialog','death','revive')}
        def recognize(name,image):
            if (name in shared and image is f.image and image is not None
                    and not f.frame_consumed):
                # This existing union contains every source crop/expression.
                # Share only a strict negative on this immutable frame;
                # positive/ambiguous text keeps each full original predicate.
                f.box('arena_battle_text_guard')
                proof=f.details['arena_battle_text_guard']
                if proof.hit is False:return proof
            return original(names.get(name,name),image)
        f.recognize=recognize
        f.cache={};f.details={};f.frame_consumed=True
        try:return operation()
        finally:
            f.recognize=original;f.cache={};f.details={};f.frame_consumed=True

    def _finish_arena_result(self):
        f=self.flow;original_deadline=getattr(f.session,'deadline',None)
        end=min(f.now()+15,original_deadline if original_deadline is not None else float('inf'))
        def ready():
            f.session.ready()
            if f.now()>=end:raise FlowStopped('竞技场终局后返回大厅达到有界时限。')
        def guard():self.arena_result_safe();ready();return 'safe'
        f.session.deadline=end
        try:
            proof_end=min(end,f.now()+6)
            dispatch_reserved=False
            def before_dispatch():
                nonlocal dispatch_reserved
                ready()
                if f.now()>=proof_end:raise FlowStopped('竞技场终局确认前校验超时。')
                dispatch_reserved=True
            for attempt in range(3):
                try:
                    if not f.act('arena_dismiss',priority_guard=(guard,'safe'),reserve=before_dispatch):
                        raise FlowStopped('竞技场终局未确认，未继续。')
                    break
                except (StalePreAction,MissingPreActionProof):
                    # Only an unconsumed proof may be replaced. No receipt,
                    # resource reservation or final confirmation is replayed.
                    if dispatch_reserved or f.frame_consumed or attempt==2 or f.now()>=proof_end:raise
                    f.pause()
                    if f.now()>=proof_end:raise
        finally:f.session.deadline=original_deadline
        transition=dict(name='竞技场结算返回大厅',kind='navigation',success=False,
                        confirmation_acknowledged=True,score_wait_frames=0,loading_frames=0)
        f.evidence.append(transition)
        unknown_end=None
        for _ in range(45):
            ready();f.capture();guard()
            if f.hit('arena'):
                ready();transition['success']=True;return f.image
            # The acknowledged score can remain visible while the server
            # finishes this transition. Observe it without another click,
            # receipt or reservation; the original total deadline still wins.
            if f.hit('arena_settlement'):
                transition['score_wait_frames']+=1;unknown_end=None
            elif f.hit('loading'):
                transition['loading_frames']+=1;unknown_end=None
            else:
                unknown_end=unknown_end if unknown_end is not None else min(end,f.now()+3)
                if f.now()>=unknown_end:raise FlowStopped('竞技场终局后出现未知页面，未继续。')
            f.pause()
        raise FlowStopped('竞技场终局后返回大厅达到轮询上限。')

    def narrow_result_safe(self):
        for name in ('pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop','relay_selector'):
            # Reuse this frame's detail, but a detected danger never needs a
            # valid gesture box. box() also rejects missing/nonboolean results.
            self.flow.box(name)
            if self.flow.details[name].hit is True:
                raise FlowStopped('狭路结果与危险或接力画面冲突，未继续。')
        return 'safe'

    def dismiss_narrow_result(self):
        # This target entails the entire narrow result, not another mode's
        # confirmation. Ordinary act owns its fresh capture and time gates.
        return self.flow.act('narrow_dismiss',priority_guard=(self.narrow_result_safe,'safe'))

    def finish_narrow_result(self):
        # Only a freshly acknowledged score page can enter this extra round
        # summary step. It neither saves another receipt nor counts a battle.
        if not self.dismiss_narrow_result():raise FlowStopped('狭路比分页面未确认，未继续。')
        f=self.flow;original_deadline=getattr(f.session,'deadline',None)
        # act() retained the exact fresh score frame that authorized dismissal.
        # This extra free choice belongs only to that observed victory, never
        # to an unrelated lobby underlay or a new run on a stopped result.
        victory=f.hit('narrow_victory_settlement') and not f.hit('narrow_defeat_settlement')
        end=min(f.now()+15,original_deadline if original_deadline is not None else float('inf'))
        attempted=False;unknown_since=None;proof=None;talent_attempted=False;talent_proof=None
        def ready():
            f.session.ready()
            if f.now()>=end:raise FlowStopped('狭路比分后返回大厅达到有界时限。')
        def safe():
            self.narrow_result_safe();ready();return 'safe'
        for _ in range(45):
            ready();f.capture();safe()
            if f.hit('narrow_won_talent_page'):
                if not victory:raise FlowStopped('获胜天赋缺少本次已确认胜利比分，未选择。')
                unknown_since=None
                if not talent_attempted:
                    talent_attempted=True
                    talent_proof=dict(kind='free_victory_talent',title='紧急充能',
                                      attempted=True,acknowledged=False,returned_lobby=False)
                    f.evidence.append(talent_proof)
                    f.session.deadline=end
                    try:
                        if not f.act('narrow_won_talent_select',priority_guard=(safe,'safe')):
                            raise FlowStopped('获胜天赋新截图未授权选择，未重试。')
                        talent_proof['acknowledged']=True
                    finally:f.session.deadline=original_deadline
                f.pause();continue
            # The lobby stays visible behind the mandatory draft. A fading
            # card or an unrecognized card name cannot prove the overlay gone.
            if any(f.hit('narrow_won_talent_'+name) for name in
                   ('title','enemy_pool','random_pool')):
                f.pause();continue
            if f.hit('narrow_lobby'):
                ready()
                if proof is not None:proof['returned_lobby']=True
                if talent_proof is not None:talent_proof['returned_lobby']=True
                return f.image
            if f.hit('narrow_round_end'):
                ready();unknown_since=None
                if not attempted:
                    attempted=True
                    proof=dict(kind='round_end_transition',attempted=True,acknowledged=False,returned_lobby=False)
                    f.evidence.append(proof)
                    f.session.deadline=end
                    try:
                        if not f.act('narrow_round_next',priority_guard=(safe,'safe')):
                            raise FlowStopped('狭路轮终页未授权下一步。')
                        proof['acknowledged']=True
                    finally:f.session.deadline=original_deadline
            elif f.hit('loading'):
                ready();unknown_since=None
            else:
                ready();unknown_since=f.now() if unknown_since is None else unknown_since
                if f.now()-unknown_since>=3:raise FlowStopped('狭路比分后出现未知页面，未继续。')
            f.pause()
        raise FlowStopped('狭路比分后返回大厅达到轮询上限。')

    def _narrow_results(self,end,battle_seen=False):
        if not battle_seen:raise FlowStopped('狭路结果前缺少本局战斗HUD证明，未计完成。')
        f=self.flow;f.battle_active=False
        original_deadline=getattr(f.session,'deadline',None)
        deadline=min(end,f.now()+30,original_deadline if original_deadline is not None else end)
        transition_end=min(deadline,f.now()+15);unknown_end=None;attempted=set();last_rank=-1
        evidence=dict(name='玩法_narrow_result_steps',kind='postbattle_steps',
            acknowledged=[],outcome='unverified',settlement_confirmed=False)
        f.evidence.append(evidence)
        def ready():
            f.session.ready()
            if f.now()>=min(deadline,transition_end):raise FlowStopped('狭路结果过渡达到有界时限。')
        def current():
            ready();f.capture();self.narrow_result_safe();ready()
            defeat=f.hit('narrow_defeat_settlement');victory=f.hit('narrow_victory_settlement')
            if defeat and victory:raise FlowStopped('狭路最终胜负证明冲突，未保存结算。')
            if defeat or victory:state='final'
            elif f.hit('narrow_defeat_notice') or f.hit('narrow_victory_notice'):state='notice'
            elif f.hit('narrow_progress_result'):state='progress'
            elif self.hud('narrow'):raise FlowStopped('狭路结果后重新出现战斗画面，未恢复控制。')
            elif f.hit('loading') or f.hit('opponent_wait'):state='loading'
            else:state='unknown'
            ready();return state
        for _ in range(88):
            state=current()
            if state=='final':
                if current()!='final':raise FlowStopped('狭路最终结果新截图已变化，未保存结算。')
                if not callable(getattr(f.journal,'record_receipt',None)):
                    raise FlowStopped('狭路最终结果无法保存，保留画面。')
                ready()
                receipt=f.journal.record_receipt('narrow',f.image,'settlement')
                outcome='victory' if f.hit('narrow_victory_settlement') else 'defeat'
                f.evidence.append(dict(name='玩法_narrow_'+outcome+'_settlement',kind='settlement',success=True,
                                       outcome=outcome,receipt=receipt))
                evidence.update(outcome=outcome,settlement_confirmed=True)
                return len(evidence['acknowledged'])
            if state in ('notice','progress'):
                rank=0 if state=='notice' else 1
                if rank<last_rank:raise FlowStopped('狭路结果退回旧步骤，未重复点击。')
                last_rank=rank
                if state not in attempted:
                    attempted.add(state)
                    def guard():
                        self.narrow_result_safe();ready();return 'safe'
                    # The narrowed session deadline is only for this fresh
                    # dispatch, including the final ready(True) check.
                    f.session.deadline=min(deadline,transition_end)
                    try:
                        acted=f.act('narrow_'+state+'_continue',priority_guard=(guard,'safe'))
                        if not acted:raise FlowStopped('狭路结果新截图未授权继续，未重试。')
                    finally:f.session.deadline=original_deadline
                    evidence['acknowledged'].append(state)
                    transition_end=min(deadline,f.now()+15);unknown_end=None
            elif state=='unknown':
                unknown_end=unknown_end or min(transition_end,f.now()+3)
                if f.now()>=unknown_end:raise FlowStopped('狭路结果过渡后仍未知，未继续。')
            f.pause()
        raise FlowStopped('狭路结果达到只读轮询上限。')

    def _readonly_settlement(self,task,end,classify,attempts,stale_attempts,error,battle_seen=False):
        """Permanently suspend this run's controls; only a new result can return."""
        f=self.flow; started=f.now(); original_deadline=getattr(f.session,'deadline',None)
        arena_battle=task=='arena' and battle_seen
        deadline=min(end,original_deadline if original_deadline is not None else end)
        if not arena_battle:deadline=min(deadline,started+120)
        poll_seconds=max(0,deadline-started) if arena_battle else 120
        before=dict(attempts)
        evidence=dict(name='玩法_combat',kind='controls_suspended',
            reason=str(error),trigger=('consecutive_stale_frames' if stale_attempts>=3
                                       else 'stale_replan_window_expired'),stale_attempts=stale_attempts,
            acknowledged_actions_before=before,actions_after_suspend=0,
            started_at=started,deadline=deadline,settlement_confirmed=False,outcome='waiting')
        f.evidence.append(evidence)
        relay_end=None; unknown_end=None; transient_end=None; spectating=False
        def ready():
            f.session.ready()
            if f.now()>=deadline:raise FlowStopped('暂停控制后等待真实结算达到时限。')
        def current():
            ready();f.capture();state=classify();ready()
            # The original priority short-circuits at result/relay. Explicit
            # coexisting hazards cannot authorize this new receipt boundary.
            if state in ('settlement','relay') and task!='arena':
                hazards=('death','revive','card_shop')
                if state=='settlement':hazards+=('relay_selector',)
                if any(f.hit(name) for name in hazards):
                    raise FlowStopped('暂停控制后的结算或接力与危险证明冲突。')
                ready()
            return state
        f.session.deadline=deadline
        try:
            for _ in range(int(poll_seconds/.35)+1):
                state=current();now=f.now()
                if task=='arena' and state in ('arena_chest','arena_chest_pending','arena_rank',
                                               'arena_rank_animation','arena_revive_wait',
                                               'settlement','relay'):
                    acknowledgments=self._arena_results(deadline,battle_seen=battle_seen)
                    evidence.update(settlement_confirmed=True,outcome='settlement',postbattle_acknowledgments=acknowledgments)
                    return
                if task=='narrow' and state in ('narrow_notice','narrow_progress','narrow_final'):
                    acknowledgments=self._narrow_results(deadline,battle_seen=battle_seen)
                    evidence.update(settlement_confirmed=True,outcome='settlement',postbattle_acknowledgments=acknowledgments)
                    return
                if task=='3v3' and state in ('3v3_result','settlement'):
                    from .three_v_three_results import advance
                    acknowledgments=advance(f,deadline,battle_seen=battle_seen)
                    evidence.update(settlement_confirmed=True,outcome='settlement',postbattle_acknowledgments=acknowledgments)
                    return
                if state=='settlement':
                    # Keep the existing receipt format, with a second full
                    # current-frame classification and final deadline check.
                    if current()!='settlement':
                        raise FlowStopped('暂停控制后的结算新截图已变化，未保存回执。')
                    if f.journal is None:raise FlowStopped('结算无法持久化，保留页面供人工确认。')
                    ready()
                    receipt=f.journal.record_receipt(task,f.image,'settlement')
                    f.evidence.append(dict(name='玩法_'+task+'_settlement',success=True,
                        kind='settlement',receipt=receipt))
                    evidence.update(settlement_confirmed=True,outcome='settlement')
                    return
                if state in ('blocked','death','shop'):
                    raise FlowStopped('暂停控制后出现危险页面，未发出后续动作。')
                if task=='3v3' and (state in ('relay','3v3_spectator','3v3_spectator_loading') or relay_end is not None or spectating):
                    if not battle_seen:raise FlowStopped('3v3接力或观战之前缺少本局战斗证明。')
                    if relay_end is not None and now>=relay_end:
                        raise FlowStopped('3v3接力等待超时，未发出动作。')
                    if state=='relay' and not spectating:
                        if relay_end is None:
                            relay_end=min(deadline,now+30)
                            f.evidence.append(dict(name='玩法_3v3_relay',kind='readonly_wait',success=True,deadline=relay_end))
                        unknown_end=None
                    elif state=='3v3_spectator_loading':
                        relay_end=min(relay_end if relay_end is not None else deadline,now+15)
                        unknown_end=None
                    elif state=='3v3_spectator':
                        if not spectating:f.evidence.append(dict(name='玩法_3v3_spectator',kind='readonly_wait',success=True))
                        spectating=True;relay_end=None;unknown_end=None
                    elif state=='unknown':
                        # The observed overview slides in after relay expiry.
                        # This is read-only and cannot exceed the fixed relay
                        # window; later unknown spectator pages keep 3 seconds.
                        grace=8 if relay_end is not None and not spectating else 3
                        unknown_end=unknown_end or min(deadline,now+grace)
                        if now>=unknown_end:raise FlowStopped('3v3接力或观战后的未知画面超时。')
                    else:raise FlowStopped('3v3接力或观战页面变化，未恢复战斗操作。')
                    f.pause();continue
                if state=='relay':
                    if task!='weekly_prepare':raise FlowStopped('暂停控制后出现接力选择，已停止。')
                    relay_end=relay_end or min(deadline,now+30)
                if relay_end is not None:
                    if now>=relay_end or state not in ('relay','transient','unknown'):
                        raise FlowStopped('暂停控制后接力未在限定时间自行结算。')
                if state=='unknown':
                    unknown_end=unknown_end or min(deadline,now+3)
                    if now>=unknown_end:raise FlowStopped('暂停控制后未知画面超过短等待时限。')
                elif arena_battle and state=='arena_controls_wait':
                    # Gray controls are a continuing known battle, read-only
                    # until its original deadline; never resume gestures.
                    unknown_end=None
                    transient_end=None
                elif state in ('transient','arena_controls_wait'):
                    transient_end=transient_end or min(deadline,now+45)
                    if now>=transient_end:raise FlowStopped('暂停控制后过场等待超时。')
                elif state=='combat':
                    if arena_battle:unknown_end=None
                    transient_end=None
                elif state!='relay':
                    raise FlowStopped('暂停控制后无法分类当前画面。')
                f.pause()
            raise FlowStopped('暂停控制后达到只读轮询上限。')
        except Exception as stopped:
            evidence.update(outcome='stopped',stop_reason=str(stopped))
            raise
        finally:
            evidence['actions_after_suspend']=sum(attempts.values())-sum(before.values())
            evidence['ended_at']=f.now()
            f.session.deadline=original_deadline

    def _run(self, task, seconds=600, intro=(), map_name=None):
        f=self.flow; end=f.now()+seconds; transient_end=None; battle_seen=False
        entry_end=min(end,f.now()+15)
        three_v_three_entry_end=min(end,f.now()+75)
        spectating=False; three_v_three_relay_end=None
        attempts={}; last={}; step=0; phase='runner'; phases=[]; death_skips=0; shop_passes=0
        arena_weapon_streak=0; prepare_weapon_streak=0; arena_unknown_end=None; entry_blank_end=None
        controls=dict(name='玩法_combat',success=True,kind='basic_attempts',
            attempts=attempts,activated=False,map=map_name,phases=phases)
        controls_recorded=False
        stale_attempts=0; stale_end=None; stale_error=None
        reuse_frame=False; relay_end=None; relay_transition_end=None
        free_relay_attempted=False; free_relay_resume_end=None; free_relay_evidence=None
        def decision_rule_only():
            # Never suppress a dialog, death, shop or selector. Only the
            # single broad revival OCR hit inside the separately proved full
            # fixed rule may be metadata, before this match's battle is seen.
            if any(f.hit(name) for name in ('pause_dialog','unknown_dialog','friend_overlay',
                                          'death','card_shop','relay_selector')):
                return False
            if not f.hit('revive') or not f.hit('3v3_decision_no_relay_effect'):
                return False
            values=getattr(f.details['revive'],'filtered_results',None) or []
            if len(values)!=1:return False
            value=values[0];box=getattr(value,'box',None)
            if not getattr(value,'text','').startswith('接力禁止') or box is None or len(box)!=4:
                return False
            x,y,w,h=box
            return (all(type(v) is int for v in box) and w>0 and h>0
                    and x>=759 and y>=195 and x+w<=1091 and y+h<=235)
        def classify():
            state=self.priority(task,intro)  # Hazards and results remain first.
            if (state in ('unknown','blocked') and task=='3v3' and not battle_seen
                    and map_name in ('樱之谷','暗之狱','鸦之巢','雾隐湖','炎之窟')
                    and f.hit('3v3_decision_wait') and f.hit('map_'+map_name)
                    and (state=='unknown' or decision_rule_only())):
                # Only the map already proved by team_prepare may wait here.
                # The existing 75 s entry/session limits govern every frame;
                # no countdown, start gesture or battle proof is inferred.
                return 'transient'
            return state
        # Map-specific recognition is a scope gate at preparation, not a claim
        # that upstream fixed millisecond scripts avoid obstacles on this device.
        for _ in range(int(seconds/.35)+1):
            if not reuse_frame:
                frame_end=min(end,arena_unknown_end if arena_unknown_end is not None else end,
                              entry_blank_end if entry_blank_end is not None else end,
                              three_v_three_relay_end if three_v_three_relay_end is not None else end)
                if task=='3v3' and not battle_seen:
                    frame_end=min(frame_end,three_v_three_entry_end)
                if arena_unknown_end is not None or entry_blank_end is not None:
                    f.session.ready()
                    if f.now()>=frame_end:
                        raise FlowStopped('战斗页面未知，已停止后续动作。')
                if task in ('3v3','weekly_prepare') and not battle_seen:
                    # The acknowledged map entry can fade through black. Only
                    # wait here, inside both the entry and session deadlines;
                    # never classify a blank buffer or retry any start action.
                    original_deadline=getattr(f.session,'deadline',None)
                    limit=min(frame_end,entry_end,entry_blank_end if entry_blank_end is not None else end,
                        original_deadline if original_deadline is not None else end)
                    f.session.deadline=limit
                    try:
                        if f.now()>=limit:raise FlowStopped('入场空白画面等待超时：'+task)
                        try:f.capture()
                        except BlankCapture:
                            # Blank and text-free entry share the existing
                            # fixed entry window; a buffer retry never renews it.
                            if entry_blank_end is None:entry_blank_end=limit
                            if f.now()>=entry_blank_end:raise FlowStopped('入场空白画面等待超时：'+task)
                            f.pause();continue
                        f.session.ready()
                        if f.now()>=limit:raise FlowStopped('入场画面超过等待时限：'+task)
                        frame_end=min(frame_end,limit)
                    finally:f.session.deadline=original_deadline
                else:f.capture()
            reuse_frame=False; state=classify(); now=f.now()
            if now>=end: raise FlowStopped('单局战斗达到有界时长，未确认结算。')
            if now>=frame_end:
                raise FlowStopped('战斗页面未知，已停止后续动作。')
            if state not in ('unknown','combat'):entry_blank_end=None
            # A complete recovered state ends this interruption, but this
            # frame's limit still governs target recognition and dispatch.
            if state!='unknown':arena_unknown_end=None
            if task=='arena' and state in ('arena_chest','arena_chest_pending','arena_rank',
                                           'arena_rank_animation','arena_revive_wait',
                                           'settlement','relay'):
                self._arena_results(end,battle_seen=battle_seen)
                if not controls_recorded:f.evidence.append(controls)
                return
            if task=='narrow' and state in ('narrow_notice','narrow_progress','narrow_final'):
                self._narrow_results(end,battle_seen=battle_seen)
                if not controls_recorded:f.evidence.append(controls)
                return
            if task=='3v3' and state in ('3v3_result','settlement'):
                from .three_v_three_results import advance
                advance(f,end,battle_seen=battle_seen)
                if not controls_recorded:f.evidence.append(controls)
                return
            if task=='3v3' and (state in ('relay','3v3_spectator','3v3_spectator_loading') or three_v_three_relay_end is not None or spectating):
                if not battle_seen:raise FlowStopped('3v3接力或观战之前缺少本局战斗证明。')
                # The observed selector expires into spectator mode. Waiting
                # never selects a ninja, spends jade, or resumes controls.
                if state=='relay' and not spectating:
                    if three_v_three_relay_end is None:
                        three_v_three_relay_end=min(end,now+30)
                        f.evidence.append(dict(name='玩法_3v3_relay',kind='readonly_wait',success=True,
                                               deadline=three_v_three_relay_end))
                elif state=='3v3_spectator_loading':
                    three_v_three_relay_end=min(three_v_three_relay_end if three_v_three_relay_end is not None else end,now+15)
                elif state=='3v3_spectator':
                    if not spectating:
                        f.evidence.append(dict(name='玩法_3v3_spectator',kind='readonly_wait',success=True))
                    spectating=True;three_v_three_relay_end=None;arena_unknown_end=None
                elif state=='unknown':
                    grace=8 if three_v_three_relay_end is not None and not spectating else 3
                    arena_unknown_end=arena_unknown_end or min(end,now+grace)
                else:raise FlowStopped('3v3接力或观战等待页面变化，未恢复战斗操作。')
                f.pause();continue
            # A real settlement remains a receipt even if resumed HUD was not
            # captured. The recovery timer limits controls, not that receipt.
            if free_relay_resume_end is not None and state!='settlement':
                if now>=free_relay_resume_end:
                    raise FlowStopped('免费接力后未在限定时间重新确认本局战斗。')
                if state=='combat':
                    free_relay_resume_end=None
                    free_relay_evidence['resumed']=True
                elif state in ('relay','transient','unknown'):
                    f.pause(); continue
                else:
                    raise FlowStopped('免费接力后未重新确认安全的本局战斗，已停止。')
            if state=='settlement':
                if not battle_seen: raise FlowStopped('结算前缺少本局战斗证明。')
                f.save(task,task+'_settlement')
                if not controls_recorded: f.evidence.append(controls)
                return
            # Danger checks have priority even if stale controls remain visible.
            if state=='blocked':
                raise FlowStopped('战斗出现复活、接力、暂停或未知弹窗，已停止。')
            if relay_end is not None:
                if now>=relay_end or state not in ('relay','transient','unknown'):
                    raise FlowStopped('接力选择后未在限定时间确认结算，未发出动作。')
                if state=='unknown':
                    # The known selector fades before the result title arrives.
                    # A single short read-only grace never resumes controls.
                    relay_transition_end=relay_transition_end or min(relay_end,f.now()+3)
                    if f.now()>=relay_transition_end:
                        raise FlowStopped('接力退出动画后仍未确认结算，未发出动作。')
                    f.pause(); continue
            if state=='relay':
                if task!='weekly_prepare' or not battle_seen:
                    raise FlowStopped('出现接力选择，未发出动作。')
                # Only the recorded first family slot can authorize one free
                # attempt. A paid/unknown selector retains the read-only path.
                if relay_end is None and not free_relay_attempted and f.hit('family_free_relay'):
                    if any(f.hit(name) for name in ('death','card_shop')):
                        raise FlowStopped('免费接力与死亡或商店证明冲突，未发出动作。')
                    free_relay_attempted=True
                    free_relay_resume_end=min(end,now+8)
                    free_relay_evidence=dict(name='玩法_family_free_relay',kind='free_relay_attempt',
                        attempts=1,slot=0,acknowledged=False,resumed=False)
                    f.evidence.append(free_relay_evidence)
                    def before_relay():
                        state=classify()
                        if any(f.hit(name) for name in ('death','card_shop')):
                            raise FlowStopped('免费接力的新截图出现死亡或商店，未发出动作。')
                        if f.now()>=free_relay_resume_end:
                            raise FlowStopped('免费接力动作前达到单局或恢复时限。')
                        return state
                    # act() owns a separate new capture and all proof checks.
                    # Bound its final ready()/dispatch as well as classification;
                    # never change the original battle end or session deadline.
                    original_deadline=getattr(f.session,'deadline',None)
                    f.session.deadline=min(free_relay_resume_end,
                        original_deadline if original_deadline is not None else end)
                    try:
                        try:
                            acted=f.act('family_free_relay',('relay_selector',),
                                text_guard=('family_free_relay_price','0'),
                                priority_guard=(before_relay,'relay'))
                        except (MissingPreActionProof,StalePreAction) as error:
                            raise FlowStopped('免费接力的新截图证明不足或过期，未重试。') from error
                        if not acted: raise FlowStopped('免费接力页面已变化，未重试。')
                    finally:
                        f.session.deadline=original_deadline
                    free_relay_evidence['acknowledged']=True
                    continue
                # The known selector can expire to settlement without a click.
                relay_end=relay_end or min(end,now+30)
                if now>=relay_end: raise FlowStopped('等待接力选择自行结束超时，未发出动作。')
                f.pause(); continue
            if state=='death':
                if task in ('arena','narrow') and death_skips==0 and f.hit('death_skip'):
                    if f.act('death_skip',('death',),priority_guard=(classify,'death')): death_skips+=1
                    else: reuse_frame=True
                    continue
                raise FlowStopped('角色死亡，未确认结算；不复活或接力。')
            if state=='shop':
                if shop_passes<8 and f.hit('card_shop_pass'):
                    if f.act('card_shop_pass',('card_shop',),priority_guard=(classify,'shop')): shop_passes+=1
                    else: reuse_frame=True
                    continue
                raise FlowStopped('局内卡片商店没有已识别的不消费跳过路径。')
            if task=='arena' and battle_seen and state=='arena_controls_wait':
                transient_end=None
                target=None
                try:
                    self._arena_weapon_scoped=True
                    target=next((name for name in ('weapon_left','weapon_right')
                        if f.hit(name) and now-last.get(name,-100)>=3),None)
                    if target:
                        if stale_end is not None and f.now()>=stale_end:
                            if sum(attempts.values())>0:
                                return self._readonly_settlement(task,end,classify,attempts,
                                    stale_attempts,stale_error or StalePreAction('玩法截图已过期'),
                                    battle_seen=battle_seen)
                            raise FlowStopped('战斗截图重新判断已达到等待上限。')
                        def before_arena_weapon():
                            state=classify()
                            if f.now()>=frame_end:
                                raise FlowStopped('单局战斗达到有界时长，未发出动作。')
                            return state
                        acted=f._act_arena_weapon_frame(target,f.frame_epoch,before_arena_weapon,
                            hud_established=battle_seen,deadline=frame_end)
                    else:acted=False
                except MissingPreActionProof:
                    reuse_frame=True;continue
                except StalePreAction as error:
                    stale_attempts+=1;stale_error=error;stale_end=stale_end or min(end,f.now()+6)
                    if stale_attempts>=3 or f.now()>=stale_end:
                        if sum(attempts.values())>0:
                            return self._readonly_settlement(task,end,classify,attempts,
                                stale_attempts,error,battle_seen=battle_seen)
                        raise FlowStopped(str(error)) from error
                    f.pause();continue
                finally:self._arena_weapon_scoped=False
                if target and acted:
                    stale_attempts=0;stale_end=None;stale_error=None
                    arena_weapon_streak+=1
                    last[target]=f.now();attempts[target]=attempts.get(target,0)+1;step+=1
                    if not controls_recorded:
                        f.evidence.append(controls);controls_recorded=True
                elif target:reuse_frame=True
                else:f.pause()
                continue
            if state in ('transient','arena_controls_wait'):
                transient_end=transient_end or (three_v_three_entry_end if task=='3v3' and not battle_seen else min(end,now+45))
                if now>=transient_end: raise FlowStopped('过场或对手结束等待超时。')
                # A recognized loading screen may outlast the initial grace.
                # Allow the following text-free entry slide its own wait,
                # without extending the total or transient deadlines.
                if not battle_seen: entry_end=min(end,f.now()+15)
                f.pause(); continue
            if state!='combat':
                if task in ('arena','narrow','3v3') and battle_seen and state=='unknown':
                    # Recorded Arena scenery transitions briefly obscure the
                    # pause artwork; complete HUD recognition then takes more
                    # than the former 3 s window. Wait without input, once per
                    # interruption, retaining the battle/session deadlines.
                    if arena_unknown_end is None:arena_unknown_end=min(end,now+(6 if task=='arena' else 3))
                    f.pause();continue
                # The start gesture can first expose a text-free scene slide.
                # Only the initial entry waits; hazards above still stop first.
                if not battle_seen and f.now()<entry_end:
                    f.pause();continue
                raise FlowStopped('战斗页面未知，已停止后续动作。')
            transient_end=None; battle_seen=True
            phase_now='boss' if f.hit('boss_hud') else ('runner_after_boss' if 'boss' in phases else 'runner')
            if phase_now!=phase or not phases: phases.append(phase_now); phase=phase_now
            # One action per fresh frame. Skill targets themselves require a
            # recognizable ready icon; tapping is recorded only as an attempt.
            if task=='3v3':
                # The recorded 3v3 weapon/card centers differ from other modes.
                # Until their ready artwork is verified, only proved movement
                # is supported. Do not alternate blind platform drops.
                choices=tuple(sorted(('jump','flip'),key=lambda name:last.get(name,-100))) if phase=='boss' else ('jump',)
            elif phase=='boss':
                # Skills keep priority; among movements prefer the least recent
                # successful action so slower fresh frames cannot starve flip.
                movement=sorted(('jump','flip'),key=lambda name:last.get(name,-100))
                choices=('ultimate','weapon_left','weapon_right',*movement,'slide')
            else:
                if task=='arena':
                    # The down icon proves a control, not a safe landing or a
                    # low obstacle. Do not alternate blind drops in arena.
                    choices=('jump',)
                    # The recorded ready ninjutsu is also usable while running.
                    # Its complete icon and this frame's full HUD are required;
                    # the dim-control/surface-only branch still permits weapons only.
                    skills=('ultimate','weapon_left','weapon_right')
                    choices=(*choices,*skills) if arena_weapon_streak>=2 else (*skills,*choices)
                elif task=='weekly_prepare' and map_name in ('消灭蝙蝠','切西瓜'):
                    # These two proved objective maps need attacks while the
                    # runner HUD remains visible. Ready targets retain their
                    # complete HUD/icon proof and the existing cooldown. Give
                    # movement a turn after at most two acknowledged attacks.
                    if map_name=='消灭蝙蝠':
                        # A platform drop only proves the down control. On this
                        # observed map it sent the runner into the first gap
                        # while both weapons were still cooling down. Keep the
                        # full HUD/jump proof and give repeated jumps a chance.
                        moves=('jump',)
                    else:
                        movement=('jump','drop' if f.hit('drop') else 'slide')
                        moves=(movement[step%len(movement)],'jump','slide')
                    weapons=('weapon_left','weapon_right')
                    choices=(*moves,*weapons) if prepare_weapon_streak>=2 else (*weapons,*moves)
                else:
                    movement=('jump','drop' if f.hit('drop') else 'slide')
                    choices=(movement[step%len(movement)],'jump','slide')
            target=next((name for name in choices if f.hit(name) and now-last.get(name,-100)>=({'ultimate':12,'weapon_left':3,'weapon_right':3}.get(name,.65))),None)
            if target:
                if stale_end is not None and f.now()>=stale_end:
                    if task=='arena' and battle_seen and sum(attempts.values())>0:
                        return self._readonly_settlement(task,end,classify,attempts,
                            stale_attempts,stale_error or StalePreAction('玩法截图已过期'),
                            battle_seen=battle_seen)
                    raise FlowStopped('战斗截图重新判断已达到等待上限。')
                try:
                    def before_action():
                        state=classify()
                        if f.now()>=frame_end:raise FlowStopped('单局战斗达到有界时长，未发出动作。')
                        return state
                    acted=f._act_battle_frame(target,f.frame_epoch,before_action,swipe=target in ('slide','flip'),deadline=frame_end)
                except MissingPreActionProof:
                    # A platform/control can change on the action's new frame.
                    # No gesture was sent: reclassify it and choose again.
                    reuse_frame=True; continue
                except StalePreAction as error:
                    # Local analysis expired before reservation or gesture.
                    # Replan from a new frame; bridge/gesture failures still
                    # propagate, and repeated slow analysis stops boundedly.
                    stale_attempts+=1; stale_error=error; stale_end=stale_end or min(end,f.now()+6)
                    if stale_attempts>=3 or f.now()>=stale_end:
                        if battle_seen and sum(attempts.values())>0 and (task=='arena' or stale_attempts>=3):
                            return self._readonly_settlement(task,end,classify,attempts,stale_attempts,error,battle_seen=battle_seen)
                        raise FlowStopped(str(error)) from error
                    f.pause(); continue
                if acted:
                    entry_blank_end=None
                    stale_attempts=0; stale_end=None; stale_error=None
                    if task=='arena' and phase!='boss':
                        arena_weapon_streak=arena_weapon_streak+1 if target in ('ultimate','weapon_left','weapon_right') else 0
                    if task=='weekly_prepare' and phase!='boss':
                        prepare_weapon_streak=prepare_weapon_streak+1 if target in ('weapon_left','weapon_right') else 0
                    last[target]=f.now(); attempts[target]=attempts.get(target,0)+1; step+=1
                    if not controls_recorded:
                        f.evidence.append(controls); controls_recorded=True
                else: reuse_frame=True
            else: f.pause()
        raise FlowStopped('单局战斗达到轮询上限，未确认结算。')
