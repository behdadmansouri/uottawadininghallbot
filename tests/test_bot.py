import datetime

import pytest

import bot


def test_menu_date_is_upcoming_day_in_both_dst_states():
    # cron 04:17 UTC: 23:17 EST (winter) and 00:17 EDT (summer)
    utc = datetime.timezone.utc
    assert bot.menu_date(datetime.datetime(2026, 12, 4, 4, 17, tzinfo=utc)) == datetime.date(2026, 12, 4)
    assert bot.menu_date(datetime.datetime(2026, 7, 4, 4, 17, tzinfo=utc)) == datetime.date(2026, 7, 4)


def test_overview_days_monday_gets_two_weeks_no_monthly():
    assert bot.overview_days(datetime.date(2026, 12, 8)) == []
    assert bot.overview_days(datetime.date(2027, 1, 1)) == []  # a Friday the 1st: nothing
    days = bot.overview_days(datetime.date(2026, 12, 7))  # Monday
    assert len(days) == 14 and days[-1] == datetime.date(2026, 12, 20)


def test_by_week_splits_on_monday():
    weeks = bot.by_week(bot.overview_days(datetime.date(2026, 12, 7)))
    assert [len(w) for w in weeks] == [7, 7]
    assert weeks[1][0] == datetime.date(2026, 12, 14)


def test_check_page_tells_closed_day_from_redesign():
    picker = '<input name="menu-date">'
    bot.check_page(picker, {}, datetime.date(2026, 12, 25))  # closed day: fine
    with pytest.raises(bot.PageChanged):
        bot.check_page("<html>new site</html>", {}, datetime.date(2026, 12, 4))
    with pytest.raises(bot.PageChanged):
        bot.check_page(picker + '<li class="product-name">x</li>', {}, datetime.date(2026, 12, 4))


def test_check_page_warns_on_renamed_station_and_new_tag(monkeypatch):
    monkeypatch.setattr(bot, "WARNINGS", [])
    menu = {"The Grill": {"lunch": [{"name": "x", "tags": ["vegan"]}]},
            "Smokehouse": {"lunch": [{"name": "y", "tags": ["keto"]}]}}
    bot.check_page('<input name="menu-date">', menu, datetime.date(2026, 12, 4))
    assert any("Smokehouse" in w for w in bot.WARNINGS)
    assert any("keto" in w for w in bot.WARNINGS)
    assert not any("Grill" in w for w in bot.WARNINGS)


def test_pack_respects_utf16_limit_and_keeps_closing_tags():
    quote = "<blockquote expandable>" + "\n".join(["🍖🍗🍔 Beef"] * 50) + "</blockquote>"
    msgs = bot.pack([quote, quote, quote], limit=400)
    assert all(bot.tg_len(m) <= 400 for m in msgs)
    assert all(m.count("<blockquote") == m.count("</blockquote>") for m in msgs)
