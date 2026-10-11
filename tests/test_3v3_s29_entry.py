"""Actual S29 daily entry; incomplete labels cannot authorize navigation."""
import pytest
from test_duel_daily_objectives import native, base_native
from test_gameplay_visuals import frame, in_native_context


@pytest.mark.parametrize('file', ['oct02_r123_3v3_s29.png', 'oct02_r125_3v3_open_miss.png'])
def test_actual_s29_entry_retains_the_full_title_and_daily_label(native, file):
    image = frame(file)
    def check(reco):
        for name in ('lobby_title', 'entry_label', 'lobby', 'open'):
            result = reco('玩法_3v3_daily_' + name, image)
            print(name, result.hit, result.raw_detail)
            assert result.hit, name
    in_native_context(native, image, check)


@pytest.mark.parametrize('roi', [(95,8,220,70), (850,74,85,25)])
def test_s29_missing_complete_identity_cannot_open_daily(native, roi):
    image = frame('oct02_r123_3v3_s29.png')
    x,y,w,h = roi
    image[y:y+h,x:x+w] = 0  # Explicit synthetic absent proof on actual S29 art.
    assert not in_native_context(native, image,
        lambda reco: reco('玩法_3v3_daily_open', image).hit)


@pytest.mark.parametrize('x', [850, 869, 888, 907])
def test_partial_daily_word_cannot_authorize_entry(native, x):
    image = frame('oct02_r125_3v3_open_miss.png')
    image[77:101, x:x+18] = 0
    assert not in_native_context(native, image,
        lambda reco: reco('玩法_3v3_daily_open', image).hit)
