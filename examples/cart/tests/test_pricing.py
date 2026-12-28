from pricing import item_total


def test_empty_free_cart():
    assert item_total(0, 0) == 0


def test_integer_cents():
    assert isinstance(item_total(150, 2), int)
