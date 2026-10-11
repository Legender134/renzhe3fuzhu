"""A recorded discount cannot bypass SKU, price-change or reservation gates."""
from types import SimpleNamespace
import pytest
from test_shop_flow import frames,make_flow,recognize


def priced(price='2700',dialog_price=None,changed_open=None,changed_buy=None):
    data=frames(); value,session,ledger,events=make_flow(data)
    def recog(name,image):
        plain=name.removeprefix('玩法_')
        if plain=='shop_price_3':
            text=changed_open if changed_open and session.capture_counts.get(2,0)>1 else price
        elif plain=='shop_dialog_price':
            text=changed_buy if changed_buy and session.capture_counts.get(3,0)>1 else (dialog_price or price)
        else:return recognize(name,image)
        rows=[] if text=='missing' else [SimpleNamespace(text=t) for t in text.split('|')]
        return SimpleNamespace(hit=bool(rows),box=(500,620,100,50),filtered_results=rows)
    value.flow.recognize=recog
    return value,session,ledger,events


@pytest.mark.parametrize('price',['3000','2700'])
def test_known_pack_price_reserves_entire_ceiling_once_then_verifies_reward_and_soldout(price):
    value,session,ledger,events=priced(price)
    result=value.run()
    assert result['state']=='completed'
    assert ledger.snapshot()['reserved']['coins']==3000
    row=next(e for e in result['evidence'] if e['kind']=='authorization_reservation')
    assert row['displayed_price']==int(price) and row['reserved_ceiling']==3000
    assert [c[1] for c in session.calls]==[0,1,2,3,4,5]
    assert len([e for e in events if e[0]=='reserve'])==1


@pytest.mark.parametrize('price',['2999','0','3001','5000','2700|3000','missing'])
def test_unapproved_or_ambiguous_card_price_never_opens_or_reserves(price):
    value,session,ledger,events=priced(price)
    assert value.run()['state']=='checked_unverified'
    assert [c[1] for c in session.calls]==[0,1]
    assert not ledger.snapshot()['actions']


@pytest.mark.parametrize('change',[{'changed_open':'3000'},{'dialog_price':'3000'},{'changed_buy':'3000'}])
def test_price_changed_between_card_dialog_or_fresh_gesture_cannot_purchase(change):
    value,session,ledger,events=priced(**change)
    assert value.run()['state']=='checked_unverified'
    assert not any(c[1]==3 for c in session.calls)
    assert not ledger.snapshot()['actions']
