"""Real Maa rank navigation replay; account frames remain private and optional."""
import os
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NATIVE = os.environ.get('MAA_NATIVE_DIR')
FRAMES = Path(os.environ.get('NINJA_RANK_FRAMES', str(ROOT / '.local/resume-daily-20260906')))
pytestmark = pytest.mark.skipif(not NATIVE, reason='MAA_NATIVE_DIR required')


def replay(tmp_path, lingering_frames=0, unknown_after_next=False):
    import cv2
    import numpy as np
    from ninja_daily.policy import prepare_task
    from ninja_daily.runtime import Engine

    images = {}
    for name, filename in [('home', 'game-ready.png'), ('weekly', 'rank-weekly-ready.png'), ('daily', 'rank-daily.png')]:
        path = FRAMES / filename
        if not path.exists(): pytest.skip('private rank frames not shipped')
        images[name] = cv2.resize(cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), 1), (1280, 720))
    images['unknown'] = np.zeros_like(images['daily'])

    class Bridge:
        def __init__(self):
            self.page = 'home'
            self.remaining = lingering_frames
            self.pending = False
            self.taps = []
            self.unexpected = []

        def isReady(self): return True
        def isStopped(self): return False
        def isGameForeground(self): return True
        def releaseCapture(self): pass

        def capture(self):
            if self.pending:
                if self.remaining:
                    self.remaining -= 1
                else:
                    self.page = 'unknown' if unknown_after_next else 'daily'
                    self.pending = False
            return cv2.imencode('.png', images[self.page])[1].tobytes()

        def tap(self, x, y):
            self.taps.append((self.page, x, y))
            if self.page == 'home' and 25 <= x < 95 and 30 <= y < 110:
                self.page = 'weekly'
            elif self.page == 'weekly' and not self.pending and 1050 <= x < 1250 and 645 <= y < 715:
                self.pending = True
            elif self.page == 'daily' and 20 <= x < 115 and 5 <= y < 90:
                self.page = 'home'
            else:
                self.unexpected.append((self.page, x, y))
                return False
            return True

        def swipe(self, *args):
            self.unexpected.append(('swipe', *args))
            return False

    bridge = Bridge()
    engine = Engine(ROOT / 'app/src/main/assets/mr3a', NATIVE, bridge, None,
                    log_dir=tmp_path / 'logs', deadline=time.monotonic() + 25)
    result = engine.execute(prepare_task(ROOT / 'app/src/main/assets/mr3a', 'rank', {}, {}))
    return result, bridge


@pytest.mark.parametrize('lingering_frames', [0, 3])
def test_rank_without_rewards_returns_home_after_next_page_transition(tmp_path, lingering_frames):
    # A weekly-page JumpBack must not trap the task after the button disappears.
    result, bridge = replay(tmp_path, lingering_frames)
    assert result['state'] == 'checked_unverified', result
    assert bridge.page == 'home'
    assert [page for page, _, _ in bridge.taps] == ['home', 'weekly', 'daily']
    assert bridge.unexpected == []


def test_unknown_page_after_next_rank_never_uses_old_button_coordinates(tmp_path):
    result, bridge = replay(tmp_path, unknown_after_next=True)
    assert result['state'] in ('failed', 'stopped'), result
    assert [page for page, _, _ in bridge.taps] == ['home', 'weekly']
    assert bridge.unexpected == []
