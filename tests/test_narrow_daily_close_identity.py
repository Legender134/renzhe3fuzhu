"""Full two-frame read remains required before fresh modal-only X dismissal."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS
import pytest
from ninja_daily.visual_flow import GuardedVisualFlow, FlowStopped, StalePreAction

ROOT = Path(__file__).resolve().parents[1]
PREFIX = '玩法_narrow_daily_'
IDENTITY = ('title', 'close_x', 'left_icon', 'middle_icon', 'right_icon')
CONTENT = ('rule_1', 'rule_2', 'left_quantity', 'middle_quantity', 'right_quantity')
RULES = ('赛季开启时每日5:00刷新一个宝箱，至多可以积累3个',
         '宝箱，获得胜利可以解锁一个宝箱奖励。')


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


GRAPH = load(ROOT/'scripts/duel_daily_graphs.py', 'close_identity_graph').narrow_daily_nodes()
from ninja_daily.daily_objectives import read_narrow_rewards as read


class Session:
    def __init__(self):
        self.clock = 0.; self.deadline = 99.; self.scene = 'lobby'; self.phase = 'read'
        self.frames = []; self.calls = []; self.recognitions = []; self.panel_reads = 0
        self.read_missing = None; self.read_missing_at = 2; self.fresh_missing = set()
        self.fresh_guard = {}; self.fresh_page = None; self.fresh_texts = {}
        self.read_texts = {}; self.post_panel = False; self.age = 0.
        self.fail_ack = False; self.blocked = False

    def ready(self, gesture=False):
        if self.blocked or self.clock >= self.deadline: raise RuntimeError('deadline or blocked')

    def capture(self):
        self.ready()
        leaves = set(IDENTITY + CONTENT) if self.scene == 'panel' else {'entry_label', 'lobby'}
        texts = dict(rule_1=RULES[0], rule_2=RULES[1], title='奖励',
                     left_quantity='1', middle_quantity='1', right_quantity='1')
        if self.scene == 'panel' and self.phase == 'read':
            self.panel_reads += 1
            if self.read_missing and self.panel_reads == self.read_missing_at:
                leaves.discard(self.read_missing)
            texts.update(self.read_texts)
        if self.scene == 'panel' and self.phase == 'close':
            leaves -= self.fresh_missing; texts.update(self.fresh_texts)
            if self.fresh_page == 'lobby': leaves = {'entry_label', 'lobby'}
            elif self.fresh_page == '3v3': leaves = set()
            elif self.fresh_page == 'quiz': leaves = {'title', 'close_x'}
        frame = NS(seq=len(self.frames), phase=self.phase, scene=self.scene,
                   leaves=leaves, texts=texts)
        self.frames.append(frame)
        return frame

    def pause(self): self.clock += .4

    def block_gestures(self, reason): self.blocked = True

    def click(self, x, y):
        self.ready(True); self.calls.append((self.scene, x, y, self.frames[-1].seq))
        if self.fail_ack and self.scene == 'panel': return False
        if self.scene == 'lobby':
            assert 865 <= x <= 930 and 65 <= y <= 100
            self.scene = 'panel'
        else:
            assert 965 <= x <= 1059 and 57 <= y <= 151
            if not self.post_panel: self.scene = 'lobby'
        return True

    def recognize(self, name, frame):
        key = name.removeprefix(PREFIX)
        self.recognitions.append((frame.seq, name))
        fresh = frame.scene == 'panel' and frame.phase == 'close'
        if fresh and name in self.fresh_guard: return self.fresh_guard[name]
        if name == '玩法_pve_navigation_guard':
            return NS(hit=False, box=None)
        if name == PREFIX+'detail':
            return NS(hit=False, box=None)
        if name == PREFIX+'lobby':
            return NS(hit='lobby' in frame.leaves, box=(80,20,150,30))
        if name == '玩法_loading': return NS(hit=False,box=None)
        node = GRAPH[name]['recognition']
        if fresh and key == 'close': self.clock += self.age
        if node['type'] == 'And':
            results=[]
            for part in node['param']['all_of']:
                result=self.recognize(part,frame)
                if type(getattr(result,'hit',None)) is not bool or not result.hit:
                    return result
                results.append(result)
            return results[node['param']['box_index']]
        if key not in frame.leaves: return NS(hit=False,box=None)
        box=tuple(node['param']['roi'])
        return NS(hit=True,box=box,filtered_results=[NS(text=frame.texts.get(key,key))])


def setup():
    s=Session();j=NS(diagnostics=[],receipts=[])
    def diagnostic(frame):
        j.diagnostics.append(frame); s.phase='close'
        return dict(path='diagnostic.png',sha256='a'*64)
    j.record_diagnostic=diagnostic
    f=GuardedVisualFlow(s,s.recognize,journal=j,pause=s.pause,now=lambda:s.clock)
    f.completed=0
    return s,f,j


def assert_no_close(s,f,j):
    assert len(s.calls)==1 and s.calls[0][0]=='lobby'
    assert not j.receipts and not any(e.get('inspection_complete') for e in f.evidence)


def test_close_identity_is_separate_from_full_read_and_uses_original_x_box():
    assert GRAPH[PREFIX+'panel']['recognition']['param']['all_of']==[
        PREFIX+n for n in ('title','rule_1','rule_2','close_x','left_icon',
        'left_quantity','middle_icon','middle_quantity','right_icon','right_quantity')]
    assert GRAPH[PREFIX+'close_identity']['recognition']['param']==dict(
        all_of=[PREFIX+p for p in IDENTITY],box_index=0)
    assert GRAPH[PREFIX+'close']['recognition']['param']==dict(
        all_of=[PREFIX+'close_identity',PREFIX+'close_x'],box_index=1)
    assert GRAPH[PREFIX+'title']['recognition']==dict(type='OCR',param=dict(
        roi=[595,108,115,45],expected=['^奖励$'],threshold=.8))
    assert GRAPH[PREFIX+'detail']['recognition']==dict(type='OCR',param=dict(
        roi=[675,175,165,42],expected=['^决胜宝箱$'],threshold=.8))


@pytest.mark.parametrize('missing',IDENTITY+CONTENT)
@pytest.mark.parametrize('read_frame',[2,3])
def test_either_full_read_missing_any_component_cannot_reach_close(missing,read_frame):
    s,f,j=setup();s.read_missing=missing;s.read_missing_at=read_frame
    with pytest.raises(FlowStopped):read(f)
    assert_no_close(s,f,j);assert not j.diagnostics


@pytest.mark.parametrize('missing',IDENTITY)
def test_each_identity_missing_only_on_new_close_frame_emits_zero_close(missing):
    s,f,j=setup();s.fresh_missing={missing}
    with pytest.raises(FlowStopped):read(f)
    assert_no_close(s,f,j);assert len(j.diagnostics)==1


@pytest.mark.parametrize('missing',CONTENT)
def test_full_read_keeps_content_but_fresh_close_does_not_read_content_again(missing):
    s,f,j=setup();s.fresh_missing={missing};result=read(f)
    assert len(s.calls)==2 and result['inspection_complete'] and not j.receipts
    saved=j.diagnostics[0];close_frame=s.frames[s.calls[-1][3]]
    assert saved.seq < close_frame.seq and saved.scene==close_frame.scene=='panel'
    close_names={n for seq,n in s.recognitions if seq==close_frame.seq}
    assert not {PREFIX+n for n in CONTENT}&close_names
    assert {PREFIX+n for n in IDENTITY}.issubset(close_names)
    assert {'玩法_pve_navigation_guard',PREFIX+'detail'}.issubset(close_names)
    assert result['claimable_count']==result['claimed_count']==result['unlocked_count']=='unknown'


@pytest.mark.parametrize('key,text',[('rule_1',RULES[0].replace('3个','4个')),
    ('rule_2',RULES[1].replace('胜利','失败')),('left_quantity','2'),
    ('middle_quantity','10'),('right_quantity','100')])
def test_changed_rules_numbers_in_full_read_still_prevent_close(key,text):
    s,f,j=setup();s.read_texts[key]=text
    with pytest.raises(FlowStopped):read(f)
    assert_no_close(s,f,j)


@pytest.mark.parametrize('page',['lobby','3v3','quiz'])
def test_wrong_fresh_page_does_not_borrow_previous_panel_proof(page):
    s,f,j=setup();s.fresh_page=page
    with pytest.raises(FlowStopped):read(f)
    assert_no_close(s,f,j)


@pytest.mark.parametrize('guard',['玩法_pve_navigation_guard',PREFIX+'detail'])
@pytest.mark.parametrize('result',[None,NS(hit=None),NS(hit=1),NS(hit=True,box=None),
    NS(hit=True,box=(-1,0,20,20))])
def test_raw_guard_unknown_or_hit_coexisting_with_all_identity_prevents_close(guard,result):
    s,f,j=setup();s.fresh_guard[guard]=result
    with pytest.raises(FlowStopped):read(f)
    assert_no_close(s,f,j)


@pytest.mark.parametrize('condition',['stale','deadline','ack','post'])
def test_original_gates_and_poststate_control_inspection_success(condition):
    s,f,j=setup()
    if condition=='stale':s.age=1.701
    elif condition=='deadline':s.deadline=.9;s.age=.2
    elif condition=='ack':s.fail_ack=True
    else:s.post_panel=True
    with pytest.raises((FlowStopped,RuntimeError)):read(f)
    assert not any(e.get('inspection_complete') for e in f.evidence) and not j.receipts
    if condition in ('stale','deadline'):assert_no_close(s,f,j)
    else:assert len(s.calls)==2
