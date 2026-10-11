"""Actual HOME and old loot frames; capture and readiness remain fake."""
import hashlib
import time
from pathlib import Path
import pytest
from ninja_daily import arena_result_recovery as recovery
from test_arena_ration_home_resume import fixture
from test_arena_classic_ration_recovery import FILES as OLD_FILES
from test_narrow_result_visuals import native, base_native, graph
from test_gameplay_visuals import frame, in_native_context

ROOT = Path(__file__).resolve().parents[1]
HOME = 'r210_bounty_final_0912_00.png'
FIXTURES = {HOME: 'bbccf9f7c216914237e82a253fec2fa018f89788a7023aa5038ea03331334d79', **OLD_FILES}


def actual(name):
    path = ROOT/'.local/expanded-gameplay-20260907'/name
    assert path.exists(), 'mandatory r211 frame missing: ' + name
    if name in FIXTURES:assert hashlib.sha256(path.read_bytes()).hexdigest() == FIXTURES[name]
    return frame(name)


def test_actual_home_has_original_complete_context_without_any_result_or_danger(native):
    image = actual(HOME)
    def check(reco):
        assert reco('玩法_home', image).hit
        for name in ('arena_result_classic_ration1_chest', 'arena_result_best_pair_chest',
            'arena_result_rank', 'arena_result_score', 'arena_result_classic_score',
            'pve_navigation_pause_dialog', 'pve_navigation_unknown_dialog', 'pve_navigation_friend_overlay',
            'pve_fast_death', 'narrow_fast_revive', 'pve_fast_card_shop', 'narrow_fast_relay_selector'):
            assert reco('玩法_' + name, image).hit is False, name
    in_native_context(native, image, check)


@pytest.mark.parametrize('name', [*OLD_FILES, 'r195_arena_stopped_actual_0322_00.png',
    'expanded_arena_fix9_paused.png', 'expanded_fix10_arena_exit_dialog.png'])
def test_actual_old_result_and_guard_pages_cannot_prove_home(native, name):
    image = actual(name)
    in_native_context(native, image, lambda reco: assert_miss(reco, image))


def assert_miss(reco, image):assert reco('玩法_home', image).hit is False


def test_each_original_home_leaf_is_still_required(native):
    image = actual(HOME)
    def leaves(name):
        node = native.resource.get_node_data(name)['recognition']
        if node['type'] == 'And':
            return [leaf for child in node['param']['all_of'] for leaf in leaves(child)]
        if node['type'] == 'DirectHit':return []  # A fixed target has no image predicate.
        return [(name, node['param']['roi'])]
    def check(reco):
        required = leaves('玩法_home'); assert required
        for name, roi in required:
            masked = image.copy(); x, y, w, h = roi; masked[y:y+h, x:x+w] = 0
            assert reco('玩法_home', masked).hit is False, name
    in_native_context(native, image, check)


def test_actual_home_fake_capture_recovers_navigation_only_and_keeps_exact_old_marker(native, tmp_path):
    s, f, r, source, prior = fixture(tmp_path)
    name = next(iter(OLD_FILES)); raw = (ROOT/'.local/expanded-gameplay-20260907'/name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == OLD_FILES[name]
    diagnostic = next(e for e in source['results'][0]['evidence'] if e.get('kind') == 'diagnostic')
    (tmp_path/diagnostic['path']).write_bytes(raw); diagnostic['sha256'] = hashlib.sha256(raw).hexdigest()
    path = tmp_path/recovery.RATION_FILE; before = path.read_bytes(); calls = list(s.calls)
    image = actual(HOME); captures = []; s.capture = lambda: (captures.append(True) or image.copy())
    f.now = time.monotonic; s.deadline = time.monotonic() + 60
    original_deadline = s.deadline
    def check(reco):
        f.recognize = reco
        recovery.recover(f, True)
        assert len(captures) == 2 and s.calls == calls and len(r) == 1
        assert path.read_bytes() == before and recovery.has_pending(f, True)
        assert f.evidence[-1]['prior_reward_verified'] is False
        assert f.evidence[-1]['pending_marker_retained'] is True and s.deadline == original_deadline
    in_native_context(native, image, check)
