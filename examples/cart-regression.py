from pricing import item_total


def test_quantity():
    assert item_total(12, 3) == 36, "quantity total"
    assert item_total(12, 0) == 0, "zero quantity"
