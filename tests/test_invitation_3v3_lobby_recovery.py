"""Only a complete idle lobby may reuse the existing 3v3 return route."""
import pytest
from ninja_daily.invite_settings import InvitationUI
from ninja_daily.visual_flow import FlowStopped


class Flow:
    def __init__(self):
        self.page = 'lobby'
        self.nodes = {'3v3_lobby', '3v3_daily_lobby', '3v3_mode'}
        self.calls = []
    def capture(self): pass
    def hit(self, name):
        return name == 'home' if self.page == 'home' else name in self.nodes
    def require(self, name): assert name == 'home' and self.page == 'home'
    def home(self, task):
        if task != '3v3': raise FlowStopped('unknown menu, no action')
        self.calls.append('proved_3v3_return')
        self.page = 'home'
    def _preproof(self, action): self.calls.append('settings')
    def wait(self, *args, **kwargs): pass
    def _arena_menu_call(self, operation): return operation()


def test_idle_lobby_returns_before_invitation_settings():
    flow = Flow()
    ui = InvitationUI(flow)
    ui.enter()
    assert flow.calls == ['proved_3v3_return', 'settings'] and ui.opened


def test_complete_idle_solo_room_returns_before_invitation_settings():
    flow = Flow(); flow.nodes = {'3v3_matching_page', '3v3_solo_team'}
    InvitationUI(flow).enter()
    assert flow.calls == ['proved_3v3_return', 'settings']


def test_complete_closed_lobby_returns_before_invitation_settings():
    flow = Flow(); flow.nodes = {'3v3_lobby','3v3_daily_lobby','3v3_daily_closed'}
    InvitationUI(flow).enter()
    assert flow.calls == ['proved_3v3_return', 'settings']


@pytest.mark.parametrize('page', ['3v3_matching_page', '3v3_queue', '3v3_ready', '3v3_map_page'])
def test_room_header_or_pending_match_cannot_authorize_recovery(page):
    flow = Flow(); flow.nodes = {page}
    with pytest.raises(FlowStopped): InvitationUI(flow).enter()
    assert not flow.calls


@pytest.mark.parametrize('missing', ['3v3_daily_lobby', '3v3_mode'])
def test_incomplete_lobby_does_not_use_the_recovery_route(missing):
    flow = Flow(); flow.nodes.remove(missing)
    with pytest.raises(FlowStopped): InvitationUI(flow).enter()
    assert not flow.calls


@pytest.mark.parametrize('blocker', ['3v3_return_team', '3v3_daily_season_reward_surface',
                                   '3v3_daily_season_reward_received'])
def test_team_or_reward_overlay_does_not_return_or_open_settings(blocker):
    flow = Flow(); flow.nodes.add(blocker)
    with pytest.raises(FlowStopped): InvitationUI(flow).enter()
    assert not flow.calls
