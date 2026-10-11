"""Observed red artwork is page identity only, never a guessed percentage."""
from pathlib import Path
import time
from types import SimpleNamespace
import cv2
import numpy as np
import pytest
from test_narrow_result_visuals import native, base_native, graph
from test_gameplay_visuals import in_native_context

ROOT = Path(__file__).resolve().parents[1]
PAGES = ('enemy_defeated', 'enemy_progress', 'enemy_personal', 'enemy_final')
NODES = ('result_notice', 'result_progress', 'result_personal', 'settlement')


def actual(index):
    path = ROOT / '.local/expanded-gameplay-20260907' / ('oct04_r178_' + PAGES[index] + '.png')
    assert path.exists(), 'mandatory actual enemy victory result missing'
    image = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), 1)
    return cv2.resize(image, (1280, 720), interpolation=cv2.INTER_AREA)


@pytest.mark.parametrize('index', range(4))
def test_enemy_victory_pages_are_complete_and_exclusive(native, index):
    image = actual(index)
    def check(reco):
        for i, name in enumerate(NODES):
            assert reco('玩法_3v3_' + name, image).hit == (i == index), name
        assert not reco('玩法_3v3_hud', image).hit
        assert not reco('玩法_3v3_decision_wait', image).hit
    in_native_context(native, image, check)


def test_enemy_red_artwork_requires_whole_glyph_in_original_roi(native):
    image = actual(1)
    def check(reco):
        assert not reco('玩法_3v3_progress_red_ocr', image).hit
        assert not reco('玩法_3v3_progress_red_observed', image).hit
        assert reco('玩法_3v3_progress_red_enemy_defeated', image).hit
        for roi in ((892,428,21,30), (914,428,25,30), (942,428,20,30), (965,428,29,30)):
            x,y,w,h = roi
            masked = image.copy(); masked[y:y+h,x:x+w] = 0
            assert not reco('玩法_3v3_progress_red_enemy_defeated', masked).hit, roi
            assert not reco('玩法_3v3_result_progress', masked).hit, roi
        moved = image.copy(); moved[422:462,888:1000] = 0
        moved[480:520,888:1000] = image[422:462,888:1000]
        assert not reco('玩法_3v3_result_progress', moved).hit
        alone = np.zeros_like(image); alone[422:462,888:1000] = image[422:462,888:1000]
        assert not reco('玩法_3v3_result_progress', alone).hit
    in_native_context(native, image, check)


def test_enemy_progress_requires_every_existing_page_identity(native, graph):
    image = actual(1)
    def check(reco):
        for part in graph['玩法_3v3_result_progress']['recognition']['param']['all_of']:
            leaves = graph[part]['recognition']['param'].get('any_of', [part])
            masked = image.copy()
            for leaf in leaves:
                x,y,w,h = graph[leaf]['recognition']['param']['roi']
                masked[y:y+h,x:x+w] = 0
            assert not reco('玩法_3v3_result_progress', masked).hit, part
    in_native_context(native, image, check)


def test_enemy_victory_sequence_keeps_final_only_receipt_and_fresh_buttons(native):
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.three_v_three_results import advance
    images = [actual(i) for i in range(4)]
    position = [0]; clicks = []; receipts = []
    session = SimpleNamespace(ready=lambda *a: None, deadline=time.monotonic()+60,
        capture=lambda: images[position[0]], block_gestures=lambda *a: None)
    def click(x,y):
        index = position[0]
        assert index < 3
        if index == 0: assert 510 <= x <= 770 and 670 <= y <= 713
        else: assert 1090 <= x <= 1173 and 581 <= y <= 622
        clicks.append(index); position[0] += 1
        return True
    session.click = click
    def receipt(task,image,label):
        assert task == '3v3' and label == 'settlement' and image is images[3]
        receipts.append(label)
        return {'label':label}
    def check(reco):
        flow = GameplayFlow(session,reco,journal=SimpleNamespace(record_receipt=receipt),pause=lambda:None)
        assert advance(flow,time.monotonic()+60,battle_seen=True) == 3
    in_native_context(native,images[0],check)
    assert clicks == [0,1,2] and receipts == ['settlement']
