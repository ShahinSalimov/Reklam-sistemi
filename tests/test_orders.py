from datetime import date

import pytest

from app.orders import clean, report

DAY = date(2026, 3, 15)


def test_report_counts_only_this_month_income():
    orders = [clean({"title": "a", "price": 100, "paid": True}, today=DAY),
              clean({"title": "b", "price": 50, "paid": True}, today=date(2026, 2, 1)),
              clean({"title": "c", "price": "30", "status": "hazir"}, today=DAY)]
    assert report(orders, DAY) == {"income": 100, "unpaid": 30, "pending": 2, "ready": 1}


def test_paid_date_kept_on_later_edit_and_cleared_when_unpaid():
    o = clean({"title": "a", "paid": True}, today=DAY)
    assert clean({"status": "hazir"}, o, today=date(2026, 5, 1))["paid_at"] == "2026-03-15"
    assert clean({"paid": False}, o)["paid_at"] == ""


@pytest.mark.parametrize("body", [{"title": " "}, {"title": "a", "price": -1}, {"title": "a", "price": "x"},
                                  {"title": "a", "deadline": "sabah"}, {"title": "a", "status": "?"}])
def test_bad_input_rejected(body):
    with pytest.raises(ValueError):
        clean(body)
