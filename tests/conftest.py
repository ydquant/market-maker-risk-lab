import pytest

from mmrl.core import Fill, Instrument, Side
from mmrl.exchange import Exchange


@pytest.fixture
def exchange():
    return Exchange([Instrument("A")])


def fill(key="f", side=Side.BUY, size=1, price=100, **kwargs):
    return Fill(key, "o", "mm", "A", side, price, size, 0, True, **kwargs)
