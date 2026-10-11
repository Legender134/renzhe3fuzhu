"""Mandatory actual victory frames; replay proves recognition, not game completion."""
from pathlib import Path
import time
from types import SimpleNamespace
import cv2
import numpy as np
import pytest
from test_narrow_result_visuals import native, base_native, graph
from test_gameplay_visuals import in_native_context

ROOT = Path(__file__).resolve().parents[1]
PAGES = ('notice', 'progress', 'personal', 'final')
NODES = ('result_notice', 'result_progress', 'result_personal', 'settlement')


def current(index):
    path = ROOT / '.local/expanded-gameplay-20260907' / ('oct04_r176_victory_' + PAGES[index] + '.png')
    assert path.exists(), 'mandatory actual victory frame missing'
    image = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), 1)
    return cv2.resize(image, (1280, 720), interpolation=cv2.INTER_AREA)


@pytest.mark.parametrize('index', range(4))
def test_actual_victory_pages_are_exclusive_and_not_hud(native, index):
    image = current(index)
    def check(reco):
        for i, name in enumerate(NODES):
            result = reco('玩法_3v3_' + name, image)
            assert result.hit == (i == index), (name, result.raw_detail)
        assert not reco('玩法_3v3_hud', image).hit
    in_native_context(native, image, check)


@pytest.mark.parametrize('index', range(3))
def test_each_complete_victory_identity_is_required(native, graph, index):
    image = current(index)
    target = '玩法_3v3_' + NODES[index]
    component = '玩法_3v3_result_victory_notice' if index == 0 else target
    def check(reco):
        assert reco(target, image).hit
        for part in graph[component]['recognition']['param']['all_of']:
            leaves = graph[part]['recognition']['param'].get('any_of', [part])
            masked = image.copy()
            for leaf in leaves:
                x, y, w, h = graph[leaf]['recognition']['param']['roi']
                masked[y:y+h, x:x+w] = 0
            assert not reco(target, masked).hit, part
    in_native_context(native, image, check)


def test_victory_title_requires_its_observed_reason_and_button(native):
    image = current(0)
    def check(reco):
        assert reco('玩法_3v3_result_victory_notice', image).hit
        assert not reco('玩法_3v3_result_defeat_notice', image).hit
        for source, destination in (([550,285,190,95], [550,180,190,95]),
                                     ([510,380,260,65], [510,470,260,65])):
            moved = image.copy()
            x,y,w,h = source; a,b,_,_ = destination
            glyph = moved[y:y+h,x:x+w].copy(); moved[y:y+h,x:x+w] = 0
            moved[b:b+h,a:a+w] = glyph
            assert not reco('玩法_3v3_result_notice', moved).hit
        blank = np.zeros_like(image)
        blank[285:380,550:740] = image[285:380,550:740]
        assert not reco('玩法_3v3_result_notice', blank).hit
    in_native_context(native, image, check)


def test_observed_red_artwork_has_no_numeric_ocr_and_still_requires_complete_page(native):
    image = current(1)
    def check(reco):
        assert not reco('玩法_3v3_progress_red_ocr', image).hit
        assert reco('玩法_3v3_progress_red_observed', image).hit
        assert reco('玩法_3v3_result_progress', image).hit
        blank = np.zeros_like(image)
        blank[423:470,1150:1275] = image[423:470,1150:1275]
        assert not reco('玩法_3v3_result_progress', blank).hit
        for region in ((1176,429,17,28), (1198,429,24,26), (1226,430,15,26), (1246,430,22,26)):
            x,y,w,h = region
            masked = image.copy(); masked[y:y+h,x:x+w] = 0
            assert not reco('玩法_3v3_progress_red_observed', masked).hit
        moved = image.copy(); moved[423:470,1150:1275] = 0
        moved[480:527,1150:1275] = image[423:470,1150:1275]
        assert not reco('玩法_3v3_result_progress', moved).hit
    in_native_context(native, image, check)


def test_actual_victory_sequence_keeps_fresh_buttons_and_final_only_receipt(native):
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.three_v_three_results import advance
    images = [current(i) for i in range(4)]
    position = [0]; clicks = []; receipts = []
    session = SimpleNamespace(ready=lambda *a: None, deadline=time.monotonic()+60,
        capture=lambda: images[position[0]], block_gestures=lambda *a: None)
    def click(x, y):
        index = position[0]
        assert index < 3
        if index == 0: assert 510 <= x <= 770 and 670 <= y <= 713
        else: assert 1090 <= x <= 1173 and 581 <= y <= 622
        clicks.append(index); position[0] += 1
        return True
    session.click = click
    def receipt(task, image, label):
        assert task == '3v3' and label == 'settlement' and image is images[3]
        receipts.append(label)
        return {'label': label}
    def check(reco):
        flow = GameplayFlow(session, reco, journal=SimpleNamespace(record_receipt=receipt), pause=lambda: None)
        assert advance(flow, time.monotonic()+60, battle_seen=True) == 3
    in_native_context(native, images[0], check)
    assert clicks == [0, 1, 2] and receipts == ['settlement']
