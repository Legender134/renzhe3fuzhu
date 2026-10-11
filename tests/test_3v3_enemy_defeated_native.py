"""Observed victory reason remains paired with its full title and button."""
from pathlib import Path
import cv2
import numpy as np
import pytest
from test_narrow_result_visuals import native, base_native, graph
from test_gameplay_visuals import in_native_context

ROOT = Path(__file__).resolve().parents[1]

def actual(label):
    path = ROOT / '.local/expanded-gameplay-20260907' / ('oct04_r178_' + label + '.png')
    assert path.exists(), 'mandatory actual enemy-defeated frame missing'
    image = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), 1)
    return cv2.resize(image, (1280, 720), interpolation=cv2.INTER_AREA)

@pytest.mark.parametrize('label', ['enemy_defeated', 'enemy_defeated_dim'])
def test_full_enemy_defeated_victory_is_exclusive(native, label):
    image = actual(label)
    def check(reco):
        assert reco('玩法_3v3_result_victory_notice', image).hit
        assert reco('玩法_3v3_result_notice', image).hit
        for name in ('result_defeat_notice', 'result_progress', 'result_personal', 'settlement', 'hud', 'decision_wait'):
            assert not reco('玩法_3v3_' + name, image).hit, name
    in_native_context(native, image, check)

@pytest.mark.parametrize('label', ['enemy_defeated', 'enemy_defeated_dim'])
def test_enemy_defeated_still_requires_every_identity(native, graph, label):
    image = actual(label)
    def check(reco):
        for part in graph['玩法_3v3_result_victory_notice']['recognition']['param']['all_of']:
            x,y,w,h = graph[part]['recognition']['param']['roi']
            masked = image.copy(); masked[y:y+h,x:x+w] = 0
            assert not reco('玩法_3v3_result_notice', masked).hit, part
        for x,y,w,h,a,b in ((550,285,190,95,550,180), (510,380,260,65,510,470)):
            moved = image.copy(); moved[y:y+h,x:x+w] = 0
            moved[b:b+h,a:a+w] = image[y:y+h,x:x+w]
            assert not reco('玩法_3v3_result_notice', moved).hit
        title_only = np.zeros_like(image)
        title_only[285:380,550:740] = image[285:380,550:740]
        assert not reco('玩法_3v3_result_notice', title_only).hit
    in_native_context(native, image, check)

def test_enemy_defeated_reason_cannot_be_paired_with_defeat_title(native):
    image = actual('enemy_defeated')
    # Recorded defeat title and reason from the previous native fixture.
    path = ROOT / '.local/expanded-gameplay-20260907/oct04_r178_defeat_notice.png'
    assert path.exists(), 'mandatory actual defeat notice missing'
    defeat = cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), 1)
    defeat = cv2.resize(defeat, (1280, 720), interpolation=cv2.INTER_AREA)
    def check(reco):
        assert reco('玩法_3v3_result_defeat_notice', defeat).hit
        for roi in ((550,285,190,95), (510,380,260,65)):
            x,y,w,h = roi
            mixed = image.copy(); mixed[y:y+h,x:x+w] = defeat[y:y+h,x:x+w]
            assert not reco('玩法_3v3_result_notice', mixed).hit
        blank = np.zeros_like(image)
        assert not reco('玩法_3v3_result_notice', blank).hit
    in_native_context(native, image, check)
