import json
import re
import time
from .policy import guard_overrides
from .visual_flow import LocalStepTimeout

class GuardedContext:
    def __init__(self,context,session): self._context=context; self._session=session
    def override_pipeline(self,value):
        self._session.ready()
        allowed={prefix+suffix for prefix in ('领取邮件','忍阶任务','领取战令') for suffix in ('任务出错','入口')}
        for name,fields in value.items():
            if re.fullmatch(r'count_[0-9]{16}',name) and set(fields)=={'recognition'}: continue
            if name in allowed and fields=={'enabled':False}: continue
            raise ValueError('回调只能添加只读计数识别或关闭指定节点')
        return self._context.override_pipeline(guard_overrides(value))
    def run_recognition(self,entry,image,pipeline_override=None):
        self._session.ready()
        if pipeline_override is None:
            result=self._context.run_recognition(entry,image)
            if getattr(self._session.ready,'_local_deadline',False):
                self._session.ready()
            return result
        if entry!='离线问答孤立问号OCR':
            raise TypeError('回调只能覆盖离线问答孤立问号的识别区域')
        value=pipeline_override
        for key in (entry,'recognition','param','roi'):
            if not isinstance(value,dict) or set(value)!={key}:
                raise ValueError('孤立问号复核只能覆盖本节点recognition.param.roi')
            value=value[key]
        if (not isinstance(value,(list,tuple)) or len(value)!=4
                or any(type(v) is not int for v in value)):
            raise ValueError('孤立问号区域必须为四个整数')
        x,y,w,h=value
        if not (x>=400 and y>=80 and 0<w<=40 and 0<h<=50 and x+w<=1240 and y+h<=300):
            raise ValueError('孤立问号区域超出题目或完整尾字尺寸上限')
        result=self._context.run_recognition(entry,image,
            {entry:{'recognition':{'param':{'roi':[x,y,w,h]}}}})
        if getattr(self._session.ready,'_local_deadline',False):
            self._session.ready()
        return result
    def __getattr__(self,name):
        # Only the retained Count callback accesses task_detail through argv.
        raise AttributeError('Callback context operation is not permitted: '+name)

class _GuardedResource:
    def __init__(self,inner,session,deadline):
        self._inner=inner; self._session=session; self._deadline=deadline
    def _check_mem(self):
        session=self._session
        if session is not None:
            blocked=getattr(session,'_gesture_blocked',None)
            if blocked is not None and blocked.is_set():
                raise InterruptedError(getattr(session,'_cancellation_reason','用户停止'))
            stop_ev=getattr(session,'stop_event',None)
            if stop_ev is not None and stop_ev.is_set():
                raise InterruptedError('用户停止')
            is_undrained=getattr(session,'_is_undrained',None)
            if callable(is_undrained) and is_undrained():
                raise RuntimeError('引擎未及时停止，请重启应用后再运行')
    def _check(self):
        self._check_mem()
        if self._deadline is not None:
            expired=time.monotonic()>=self._deadline
            self._check_mem()
            if expired:
                raise TimeoutError('运行时间预算已到，已停止。')
    def register_custom_recognition(self,name,obj):
        self._check()
        return self._inner.register_custom_recognition(name,obj)
    def register_custom_action(self,name,obj):
        self._check()
        return self._inner.register_custom_action(name,obj)
    def __getattr__(self,name): return getattr(self._inner,name)

def register_callbacks(resource,session,root=None,ledger=None,journal=None,deadline=None):
    from maa.custom_action import CustomAction
    from maa.custom_recognition import CustomRecognition
    from mr3a_registry import Registry
    from . import upstream_callbacks
    upstream_callbacks.Count.reset_count()
    resource=_GuardedResource(resource,session,deadline)

    class Action(CustomAction):
        def __init__(self,wrapped,sess): super().__init__(); self.wrapped=wrapped; self._session=sess
        def run(self,context,argv):
            sess=self._session
            try:
                sess.ready()
                result=self.wrapped.run(GuardedContext(context,sess),argv)
                sess.ready()
                return result
            except Exception as exc:
                sess.failure=str(exc); return CustomAction.RunResult(success=False)

    class Recognition(CustomRecognition):
        def __init__(self,wrapped,sess): super().__init__(); self.wrapped=wrapped; self._session=sess
        def analyze(self,context,argv):
            sess=self._session
            try:
                sess.ready()
                result=self.wrapped.analyze(GuardedContext(context,sess),argv)
                sess.ready()
                return result
            except LocalStepTimeout:
                return None
            except Exception as exc:
                sess.failure=str(exc); return None

    class DisableNode(CustomAction):
        def run(self,context,argv):
            try:
                params=json.loads(argv.custom_action_param)
                name=params['node_name']
                # The curated graphs only disable their own retry/error nodes.
                allowed={prefix+suffix for prefix in ('领取邮件','忍阶任务','领取战令')
                         for suffix in ('任务出错','入口')}
                if name not in allowed: return CustomAction.RunResult(success=False)
                ok=context.override_pipeline({name:{'enabled':False}})
                return CustomAction.RunResult(success=ok)
            except Exception: return CustomAction.RunResult(success=False)

    retained=[]
    for name in ('Count',):
        instance=Recognition(Registry.recognitions[name](),session); retained.append(instance)
        if not resource.register_custom_recognition(name,instance): raise RuntimeError('注册识别失败：'+name)
    from pathlib import Path
    from .quiz import make_recognition
    quiz=Recognition(make_recognition(root or Path(__file__).resolve().parents[2]/'assets/mr3a'),session)
    retained.append(quiz)
    if not resource.register_custom_recognition('OfflineQuizAnswer',quiz): raise RuntimeError('注册离线问答识别失败')
    class NarrowBloodCutIn(CustomRecognition):
        def __init__(self,base_root): super().__init__(); self.matcher=None; self._root=base_root
        def analyze(self,context,argv):
            params=json.loads(argv.custom_recognition_param)
            if type(params) is not dict or params:
                raise ValueError('狭路血影识别不接受外部参数')
            if self.matcher is None:
                from .blood_cut_in import BloodCutIn
                base=Path(self._root) if self._root is not None else Path(__file__).resolve().parents[2]/'assets/mr3a'
                self.matcher=BloodCutIn(base/'resource')
            try:result=self.matcher.match(argv.image)
            except Exception as exc:
                raise RuntimeError('狭路血影识别失败：'+type(exc).__name__+': '+str(exc)) from exc
            if result is None:return None
            # This box proves a transient animation, never a gesture target.
            return CustomRecognition.AnalyzeResult(box=result.box,detail={'score':result.score})
    blood=Recognition(NarrowBloodCutIn(root),session);retained.append(blood)
    if not resource.register_custom_recognition('NarrowBloodCutIn',blood):
        raise RuntimeError('注册狭路血影识别失败')
    class NarrowDepletedRightBar(CustomRecognition):
        def analyze(self,context,argv):
            params=json.loads(argv.custom_recognition_param)
            if type(params) is not dict or params:
                raise ValueError('狭路血条识别不接受外部参数')
            from .narrow_health_bar import depleted_right_bar
            if not depleted_right_bar(argv.image):return None
            # Metadata only: every control still needs the full current HUD.
            return CustomRecognition.AnalyzeResult(box=(1266,5,10,49),detail={'shape':'depleted'})
    bar=Recognition(NarrowDepletedRightBar(),session);retained.append(bar)
    if not resource.register_custom_recognition('NarrowDepletedRightBar',bar):
        raise RuntimeError('注册狭路血条识别失败')
    class ShopNoSoldout(CustomRecognition):
        xs=(20,258,496,733)

        @staticmethod
        def inside(box,roi):
            if box is None or len(box)!=4: raise ValueError('商店OCR坐标缺失')
            if any(type(value) is not int for value in box):
                raise ValueError('商店OCR坐标格式异常')
            x,y,w,h=(int(value) for value in box)
            if x<0 or y<0 or w<=0 or h<=0 or x+w>1280 or y+h>720:
                raise ValueError('商店OCR坐标超界')
            rx,ry,rw,rh=roi; cx=x+w/2; cy=y+h/2
            if not (rx<=cx<=rx+rw and ry<=cy<=ry+rh): return False
            if not (rx<=x and ry<=y and x+w<=rx+rw and y+h<=ry+rh):
                raise ValueError('商店OCR跨越标题或次数区域')
            return True

        def analyze(self,context,argv):
            if argv.image is None: raise ValueError('商店可购买状态截图为空')
            params=json.loads(argv.custom_recognition_param)
            valid=set(params)=={'slot'} or (set(params)=={'slot','sku'} and params['sku'] in ('shop_wind_hammer','shop_thunder_hammer'))
            if not valid or type(params['slot']) is not int or not 0<=params['slot']<8:
                raise ValueError('商店售罄冲突参数无效')
            product={'shop_wind_hammer':'风锤','shop_thunder_hammer':'雷锤'}.get(params.get('sku'),'D级悬赏奖册')
            detail=context.run_recognition('玩法_shop_availability_scan',argv.image)
            if detail is None or not detail.hit: raise RuntimeError('商店八格状态OCR未执行')
            from maa.define import OCRResult
            from math import isfinite
            values=getattr(detail,'all_results',None)
            if values is None: values=getattr(detail,'filtered_results',None)
            if not isinstance(values,(list,tuple)) or not values:
                raise ValueError('商店八格OCR结果缺失')
            titles=[[] for _ in range(8)]; counts=[[] for _ in range(8)]
            discount_seen=False;discount_slots=set()
            for value in values:
                if not isinstance(value,OCRResult) or not isinstance(value.text,str):
                    raise ValueError('商店OCR结果格式异常')
                text=re.sub(r'\s+','',value.text)
                if text=='9折':
                    if product in ('风锤','雷锤'):
                        # The observed eight-card wind page has two separate
                        # discounts on other cards. Each must occupy a unique
                        # fixed badge corner; product/count scans remain exact.
                        cells=[slot for slot in range(8) if self.inside(value.box,
                            (self.xs[slot%4]-5,(112 if slot<4 else 382)-3,55,47))]
                        if (len(cells)!=1 or cells[0] in discount_slots or not isfinite(value.score)
                                or not .8<=value.score<=1):
                            raise ValueError('风锤商店九折角标位置、数量或置信度异常')
                        discount_slots.add(cells[0]);continue
                    selected=params['slot'];x=self.xs[selected%4];y=112 if selected<4 else 382
                    # The recorded badge is separate from the selected title.
                    # Never ignore another title, arbitrary sale text or a badge
                    # which crosses into the product/count region.
                    if (discount_seen or not self.inside(value.box,(x-5,y-3,55,47))
                            or not isfinite(value.score) or not .8<=value.score<=1):
                        raise ValueError('商店九折角标位置、数量或置信度异常')
                    discount_seen=True
                    continue
                matches=[]
                for slot in range(8):
                    x=self.xs[slot%4]; y=112 if slot<4 else 382
                    if self.inside(value.box,(x,y,225,43)): matches.append(titles[slot])
                    if self.inside(value.box,(x+20,y+34,195,55)): matches.append(counts[slot])
                # The broad native scan also sees icons/prices between rows;
                # only the fixed title/count regions contribute authority.
                if not matches:
                    if text==product or text.startswith('剩余次数'):
                        raise ValueError('商店标题或次数无法映射到卡位')
                    continue
                if (len(matches)!=1 or not text or not isfinite(value.score)
                        or not .8<=value.score<=1):
                    raise ValueError('商店标题或次数OCR低置信或歧义')
                matches[0].append(text)
            parsed=[]
            for slot in range(8):
                if len(titles[slot])!=1 or len(counts[slot])!=1:
                    raise ValueError('商店八格标题或次数OCR缺失/歧义')
                match=re.fullmatch(r'剩余次数[:：]?(\d+)/(\d+)',counts[slot][0])
                if not match: raise ValueError('商店八格次数OCR格式异常')
                if not 0<=int(match.group(1))<=int(match.group(2)) or int(match.group(2))<1:
                    raise ValueError('商店八格次数OCR数值异常')
                parsed.append((titles[slot][0],int(match.group(1)),int(match.group(2))))
            books=[slot for slot,row in enumerate(parsed) if row[0]==product]
            selected=params['slot']
            if books!=[selected] or parsed[selected][1:]!=(1,1): return None
            return CustomRecognition.AnalyzeResult(
                box=(0,0,1280,720),detail={'slot':selected,'soldout_matches':0})
    available=Recognition(ShopNoSoldout(),session); retained.append(available)
    if not resource.register_custom_recognition('ShopNoSoldout',available):
        raise RuntimeError('注册商店售罄冲突识别失败')
    for name,wrapped in [('ResetCount',Registry.actions['ResetCount']()),('DisableNode',DisableNode())]:
        instance=Action(wrapped,session); retained.append(instance)
        if not resource.register_custom_action(name,instance): raise RuntimeError('注册动作失败：'+name)
    from .budget import BudgetLedger, TASK_COSTS
    from .resource_actions import ResourceFlow
    from .evidence import classify
    ledger=ledger if ledger is not None else BudgetLedger({})
    class BudgetedResourceFlow(CustomAction):
        def __init__(self,sess,lg,jrn):
            super().__init__(); self.used=False
            self._session=sess; self._ledger=lg; self._journal=jrn
        def run(self,context,argv):
            sess=self._session; lg=self._ledger; jrn=self._journal
            flow=None
            try:
                params=json.loads(argv.custom_action_param)
                task=params.get('task')
                recovery=params.get('recovery_only',False)
                valid=set(params)=={'task'} or (set(params)=={'task','recovery_only'} and task=='village' and recovery is True)
                if not valid or task not in TASK_COSTS or self.used:
                    raise ValueError('无效或重复的预算流程')
                self.used=True
                sess.ready()
                def claim(id_):
                    source='小屋修炼entry' if id_=='house_training' else '通灵巡逻entry'
                    detail=context.run_task(source,guard_overrides({}))
                    nodes=[] if detail is None else [dict(name=n.name,success=n.completed and (n.action is None or n.action.success)) for n in detail.nodes]
                    result=classify('house' if id_=='house_training' else 'patrol_rewards',nodes,detail is not None and detail.status.succeeded,sess.stopped())
                    if result['state']!='completed': raise RuntimeError('免费领取分支缺少已有领奖证明，已停止。')
                flow=ResourceFlow(sess,lg,GuardedContext(context,sess).run_recognition,journal=jrn)
                sess.resource_result=flow.run(task,claim,recovery_only=True) if recovery else flow.run(task,claim)
                return CustomAction.RunResult(success=True)
            except Exception as exc:
                sess.failure=str(exc); sess.block_gestures(str(exc))
                if flow is not None:
                    evidence=list(flow.evidence)
                    sess.gameplay_failure=dict(task=task,evidence=evidence)
                    save=getattr(jrn,'record_diagnostic',None)
                    if flow.image is not None and callable(save):
                        try:evidence.append({**save(flow.image),'name':'预算_last_frame',
                                             'success':False,'kind':'diagnostic'})
                        except Exception:pass  # Preserve the original failure and reservation.
                return CustomAction.RunResult(success=False)
    instance=BudgetedResourceFlow(session,ledger,journal); retained.append(instance)
    if not resource.register_custom_action('BudgetedResourceFlow',instance): raise RuntimeError('注册预算动作失败')
    from .daily_trials import DailyTrialFlow
    class TrialAction(CustomAction):
        def __init__(self,sess,jrn): super().__init__(); self.used=False; self._session=sess; self._journal=jrn
        def run(self,context,argv):
            sess=self._session; jrn=self._journal
            try:
                if self.used: raise ValueError('日常试炼禁止原生自动重入')
                self.used=True; params=json.loads(argv.custom_action_param); task=params.pop('task')
                flow=DailyTrialFlow(sess,GuardedContext(context,sess).run_recognition,journal=jrn)
                if task=='bounty':
                    sess.resource_result=flow.run_bounty(params)
                elif task=='treasure':
                    if params: raise ValueError('藏宝图试运行参数无效')
                    sess.resource_result=flow.run_treasure()
                else:
                    raise ValueError('未知日常试炼任务：'+str(task))
                return CustomAction.RunResult(success=True)
            except Exception as exc:
                sess.failure=str(exc); sess.block_gestures(str(exc)); return CustomAction.RunResult(success=False)
    instance=TrialAction(session,journal); retained.append(instance)
    if not resource.register_custom_action('DailyTrialFlow',instance): raise RuntimeError('注册日常试炼动作失败')
    from .duel_modes import GameplayFlow
    class ArenaPreviousRewardAction(CustomAction):
        def __init__(self,sess,jrn): super().__init__(); self.used=False; self._session=sess; self._journal=jrn
        def run(self,context,argv):
            sess=self._session; jrn=self._journal
            try:
                if self.used:raise ValueError('竞技场遗留竞技币禁止自动重入')
                self.used=True
                flow=GameplayFlow(sess,GuardedContext(context,sess).run_recognition,journal=jrn)
                flow.capture();flow.require('arena_previous_coins')
                flow._arena_menu_call(lambda:flow.capture())
                flow.require('arena')
                return CustomAction.RunResult(success=True)
            except LocalStepTimeout:
                return CustomAction.RunResult(success=False)
            except Exception as exc:
                sess.failure=str(exc);sess.block_gestures(str(exc))
                return CustomAction.RunResult(success=False)
    instance=ArenaPreviousRewardAction(session,journal);retained.append(instance)
    if not resource.register_custom_action('ArenaPreviousReward',instance):raise RuntimeError('注册竞技场遗留竞技币动作失败')
    from .gameplay import validate_callback_plan
    class GameplayAction(CustomAction):
        def __init__(self,sess,lg,jrn):
            super().__init__(); self.used=False
            self._session=sess; self._ledger=lg; self._journal=jrn
        def run(self,context,argv):
            sess=self._session; lg=self._ledger; jrn=self._journal
            flow=None
            try:
                if self.used: raise ValueError('玩法禁止原生自动重入')
                self.used=True
                params=validate_callback_plan(json.loads(argv.custom_action_param))
                from .pve_modes import PveFlow
                flow_type=GameplayFlow if params['task'] in ('arena','3v3','narrow') else PveFlow
                flow=flow_type(sess,GuardedContext(context,sess).run_recognition,ledger=lg,journal=jrn)
                sess.resource_result=flow.run(params)
                return CustomAction.RunResult(success=True)
            except Exception as exc:
                sess.failure=str(exc); sess.block_gestures(str(exc))
                if flow is not None:
                    evidence=flow.result('failed',str(exc))['evidence']
                    sess.gameplay_failure=dict(task=params['task'],evidence=evidence)
                    save=getattr(jrn,'record_diagnostic',None)
                    if flow.image is not None and callable(save):
                        try:
                            evidence.append({**save(flow.image),'name':'玩法_last_frame',
                                             'success':False,'kind':'diagnostic'})
                        except Exception:
                            pass  # Reporting cannot replace the original failure.
                return CustomAction.RunResult(success=False)
    instance=GameplayAction(session,ledger,journal); retained.append(instance)
    if not resource.register_custom_action('GameplayFlow',instance): raise RuntimeError('注册玩法动作失败')
    from .quiz_navigation import QuizNavigation
    class QuizNavigationAction(CustomAction):
        def __init__(self,sess,jrn): super().__init__(); self._session=sess; self.navigation=QuizNavigation(sess,jrn)
        def run(self,context,argv):
            sess=self._session
            try:
                self.navigation.run(json.loads(argv.custom_action_param),
                    GuardedContext(context,sess).run_recognition)
                return CustomAction.RunResult(success=True)
            except Exception as exc:
                sess.failure=str(exc);sess.block_gestures(str(exc))
                sess.gameplay_failure=dict(task='quiz',evidence=self.navigation.evidence)
                return CustomAction.RunResult(success=False)
    instance=QuizNavigationAction(session,journal);retained.append(instance)
    if not resource.register_custom_action('QuizNavigation',instance):raise RuntimeError('注册问答导航动作失败')
    from .quiz_weekly import QuizWeeklyFlow
    class QuizWeeklyAction(CustomAction):
        def __init__(self,sess,jrn): super().__init__(); self.used=False; self._session=sess; self._journal=jrn
        def run(self,context,argv):
            sess=self._session; jrn=self._journal
            flow=None
            try:
                if self.used or json.loads(argv.custom_action_param)!={'task':'quiz'}:
                    raise ValueError('问答累计奖励参数无效或禁止自动重入')
                self.used=True
                flow=QuizWeeklyFlow(sess,GuardedContext(context,sess).run_recognition,journal=jrn)
                sess.quiz_weekly_result=flow.run()
                return CustomAction.RunResult(success=True)
            except Exception as exc:
                sess.failure=str(exc);sess.block_gestures(str(exc))
                if flow is not None:
                    evidence=flow.result('failed',str(exc))['evidence']
                    sess.gameplay_failure=dict(task='quiz',evidence=evidence)
                    save=getattr(jrn,'record_diagnostic',None)
                    if flow.image is not None and callable(save):
                        try:evidence.append({**save(flow.image),'name':'问答累计最后画面','success':False,'kind':'diagnostic'})
                        except Exception:pass
                return CustomAction.RunResult(success=False)
    instance=QuizWeeklyAction(session,journal);retained.append(instance)
    if not resource.register_custom_action('QuizWeeklyFlow',instance):raise RuntimeError('注册问答累计奖励动作失败')
    from .family_blessing import FamilyBlessingFlow
    class FamilyBlessingAction(CustomAction):
        def __init__(self,sess,jrn): super().__init__(); self.used=False; self._session=sess; self._journal=jrn
        def run(self,context,argv):
            sess=self._session; jrn=self._journal
            flow=None
            try:
                if self.used:raise ValueError('家族首次免费祈福禁止自动重入')
                self.used=True
                if json.loads(argv.custom_action_param)!={'task':'family_blessing'}:
                    raise ValueError('家族首次免费祈福参数无效')
                flow=FamilyBlessingFlow(sess,GuardedContext(context,sess).run_recognition,journal=jrn)
                sess.family_blessing_result=flow.run()
                return CustomAction.RunResult(success=True)
            except Exception as exc:
                sess.failure=str(exc);sess.block_gestures(str(exc))
                if flow is not None:
                    evidence=flow.result('failed',str(exc))['evidence']
                    sess.gameplay_failure=dict(task='family_blessing',evidence=evidence)
                    save=getattr(jrn,'record_diagnostic',None)
                    has_last=any(e.get('kind')=='diagnostic' and e.get('name')=='家族祈福最后画面' for e in evidence)
                    if flow.image is not None and callable(save) and not has_last:
                        try:evidence.append({**save(flow.image),'name':'家族祈福最后画面','success':False,'kind':'diagnostic'})
                        except Exception:pass
                return CustomAction.RunResult(success=False)
    instance=FamilyBlessingAction(session,journal);retained.append(instance)
    if not resource.register_custom_action('FamilyBlessingFlow',instance):raise RuntimeError('注册家族首次免费祈福动作失败')
    from .shop import ShopFlow
    class ShopAction(CustomAction):
        def __init__(self,sess,lg,jrn):
            super().__init__(); self.used=False
            self._session=sess; self._ledger=lg; self._journal=jrn
        def run(self,context,argv):
            sess=self._session; lg=self._ledger; jrn=self._journal
            try:
                params=json.loads(argv.custom_action_param)
                expected={'task':'shop','sku':'shop_d_book','currency':'coins','price':3000,'quantity':1}
                if params != expected or self.used:
                    raise ValueError('商店回调参数无效或已经尝试')
                if jrn is None:
                    raise ValueError('商店购买必须使用可持久化的每日日志')
                self.used=True
                flow=ShopFlow(sess,GuardedContext(context,sess).run_recognition,
                              ledger=lg,journal=jrn)
                sess.resource_result=flow.run()
                return CustomAction.RunResult(success=True)
            except Exception as exc:
                sess.failure=str(exc); sess.block_gestures(str(exc))
                return CustomAction.RunResult(success=False)
    instance=ShopAction(session,ledger,journal); retained.append(instance)
    if not resource.register_custom_action('ShopFlow',instance): raise RuntimeError('注册商店动作失败')
    from .shop_wind import WindHammerShopFlow
    class WindHammerShopAction(CustomAction):
        def __init__(self,sess,lg,jrn):
            super().__init__(); self.used=False
            self._session=sess; self._ledger=lg; self._journal=jrn
        def run(self,context,argv):
            sess=self._session; lg=self._ledger; jrn=self._journal
            try:
                params=json.loads(argv.custom_action_param)
                sku=params.get('sku') if isinstance(params,dict) else None
                if (sku not in ('shop_wind_hammer','shop_thunder_hammer') or
                        params!={'task':'shop','sku':sku,'currency':'coins','price':6000,'quantity':3} or self.used):
                    raise ValueError('风锤回调参数无效或已经尝试')
                self.used=True
                flow=WindHammerShopFlow(sess,GuardedContext(context,sess).run_recognition,
                    ledger=lg,journal=jrn,sku=sku)
                sess.resource_result=flow.run()
                return CustomAction.RunResult(success=True)
            except Exception as exc:
                sess.failure=str(exc);sess.block_gestures(str(exc))
                return CustomAction.RunResult(success=False)
    instance=WindHammerShopAction(session,ledger,journal);retained.append(instance)
    if not resource.register_custom_action('WindHammerShopFlow',instance):raise RuntimeError('注册风锤商品动作失败')
    return retained
