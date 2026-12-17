"""Behaviour of the tickets package; these must keep passing after any fix.

Security-related tests check what callers rely on (a password logs in, a reset code works
once, a snapshot round-trips), not the exact algorithm or file format.
"""

import csv
from datetime import date

import pytest

from tickets.accounts import AccountError, Accounts
from tickets.events import Event, group_by_venue, occupancy_label, parse_day, upcoming
from tickets.orders import BoxOffice, SoldOutError
from tickets.reports import parse_xml, sales_rows, text_report, to_xml, write_csv
from tickets.storage import Database

JAZZ = "Jazz Night @ Blue Room on Sat 05 Dec 2026"
CHESS = "Chess Open @ Hall B on Tue 08 Dec 2026"


def setup_office():
    db = Database()
    jazz = db.add_event("Jazz Night", "Blue Room", "2026-12-05", 30, 40.0)
    chess = db.add_event("Chess Open", "Hall B", "2026-12-08", 4, 15.0)
    choir = db.add_event("Choir", "Blue Room", "2026-11-20", 50, 20.0)
    return db, BoxOffice(db), jazz, chess, choir


# storage


def test_events_are_stored_and_found():
    db, _, jazz, chess, choir = setup_office()
    assert (jazz, chess, choir) == (1, 2, 3)
    assert [event["name"] for event in db.find_events(venue="Blue Room")] == ["Choir", "Jazz Night"]
    assert [event["name"] for event in db.find_events(day="2026-12-08")] == ["Chess Open"]
    assert len(db.find_events()) == 3
    assert db.find_events(venue="Nowhere") == []
    assert db.event(chess) == {
        "id": 2,
        "name": "Chess Open",
        "venue": "Hall B",
        "day": "2026-12-08",
        "capacity": 4,
        "price": 15.0,
    }
    assert db.event(99) is None
    assert not db.is_admin("guess")


def test_snapshot_round_trip(tmp_path):
    db, office, jazz, _, _ = setup_office()
    office.buy(jazz, "Ada", ["A1", "A2"])
    path = tmp_path / "snapshot.bin"
    db.save_snapshot(str(path))
    copy = Database()
    assert copy.load_snapshot(str(path)) == (3, 2)
    assert copy.find_events() == db.find_events()
    assert copy.tickets_for(jazz) == db.tickets_for(jazz)


# events


def test_prices():
    _, office, jazz, chess, _ = setup_office()
    weekend = office.event(jazz)
    assert weekend.isWeekend() and not office.event(chess).isWeekend()
    assert weekend.price_for("adult") == 46.0
    assert weekend.price_for("child") == 23.0
    assert weekend.price_for("child", age=2) == 0.0
    assert weekend.price_for("senior") == 32.2
    assert weekend.price_for("student", member=True) == 28.98
    assert weekend.price_for("adult", member=True) == 41.4
    assert weekend.price_for("adult", member=True, promo="HALF") == 23.0
    assert weekend.price_for("adult", promo="TENOFF") == 36.0
    assert office.event(chess).price_for("adult", promo="TENOFF") == 5.0
    with pytest.raises(Exception, match="unknown category"):
        weekend.price_for("pet")
    with pytest.raises(ValueError):
        weekend.price_for("adult", promo="FREE")


def test_event_helpers():
    db, office, jazz, chess, choir = setup_office()
    assert office.event(jazz).label() == JAZZ
    assert parse_day("2026-12-05") == date(2026, 12, 5)
    with pytest.raises(Exception, match="bad date"):
        parse_day("05/12/2026")
    events = [Event.from_row(db.event(event_id)) for event_id in (jazz, chess, choir)]
    assert [event.name for event in upcoming(events, date(2026, 12, 1))] == [
        "Jazz Night",
        "Chess Open",
    ]
    assert [event.name for event in upcoming(events, date(2026, 11, 1), limit=1)] == ["Choir"]
    assert group_by_venue(events) == {"Blue Room": ["Jazz Night", "Choir"], "Hall B": ["Chess Open"]}
    assert [occupancy_label(sold, 10) for sold in (10, 6, 5, 0)] == [
        "sold out",
        "selling",
        "available",
        "available",
    ]
    assert occupancy_label(19, 20) == "almost full"


# orders


def test_buying_and_refunding():
    _, office, jazz, chess, _ = setup_office()
    assert office.available_seats(chess) == ["A1", "A2", "A3", "A4"]
    first = office.buy(jazz, "Ada", ["A1", "A2"], member=True)
    second = office.buy(chess, "Bo", ["A1"], category="student")
    assert first["tickets"] == [1, 2] and first["total"] == 82.8
    assert second["tickets"] == [3] and second["total"] == 10.5
    assert second["order"] == first["order"] + 1
    assert office.seats_taken(jazz) == ["A1", "A2"]
    with pytest.raises(Exception, match="taken"):
        office.buy(jazz, "Cy", ["A2"])
    with pytest.raises(ValueError):
        office.buy(jazz, "", ["B1"])
    with pytest.raises(ValueError):
        office.buy(jazz, "Cy", [])
    with pytest.raises(SoldOutError):
        office.buy(chess, "Cy", ["A2", "A3", "A4", "B1"])
    assert office.refund(1) == 38.9
    assert office.refund(1) == 0.0
    with pytest.raises(Exception, match="no such ticket"):
        office.refund(99)
    with pytest.raises(Exception, match="no such event"):
        office.event(99)


def test_summaries_and_reports(tmp_path):
    _, office, jazz, chess, _ = setup_office()
    office.buy(jazz, "Ada", ["A1", "A2"], member=True)
    office.buy(chess, "Bo", ["A1"], category="student")
    office.refund(1)
    office.buy(chess, "Cy", ["A2", "A3"])
    assert office.summary(jazz) == {
        "event": JAZZ,
        "sold": 1,
        "refunded": 1,
        "revenue": 43.9,
        "status": "available",
    }
    rows = sales_rows(office, [jazz, chess])
    assert rows == [[JAZZ, 1, 1, "43.90", "available"], [CHESS, 3, 0, "40.50", "selling"]]
    assert text_report(rows) == (
        f"{JAZZ}     1     1     43.90  available\n{CHESS}       3     0     40.50  selling\n"
    )
    assert parse_xml(to_xml(rows)) == rows
    path = write_csv(rows, str(tmp_path / "sales.csv"))
    with open(path, newline="", encoding="utf-8") as handle:
        written = list(csv.reader(handle))
    assert written[0] == ["event", "sold", "refunded", "revenue", "status"]
    assert written[2] == [CHESS, "3", "0", "40.50", "selling"]


# accounts


def test_accounts_login_sessions_and_resets():
    accounts = Accounts()
    assert accounts.register(" Ada@Example.com ", "lovelace1815", "Ada") == "ada@example.com"
    with pytest.raises(AccountError, match="already"):
        accounts.register("ada@example.com", "another1pass", "Ada")
    for weak in ("short1", "lettersonly", "1234567890"):
        with pytest.raises(AccountError, match="weak"):
            accounts.register("bo@example.com", weak, "Bo")
    with pytest.raises(AccountError, match="invalid"):
        accounts.register("not-an-email", "lovelace1815", "X")
    assert accounts.login("ada@example.com", "wrong-pass1") is None
    token = accounts.login("ADA@example.com", "lovelace1815", now=1000.0)
    assert token and accounts.user_for(token, now=1500.0) == "ada@example.com"
    assert accounts.user_for(token, now=1000.0 + 3601) is None
    assert accounts.user_for(token, now=1500.0) is None
    assert accounts.start_reset("nobody@example.com") is None
    code = accounts.start_reset("ada@example.com")
    assert len(code) == 6 and code.isdigit()
    assert not accounts.finish_reset("ada@example.com", "000000" if code != "000000" else "1", "x")
    assert accounts.finish_reset("ada@example.com", code, "babbage1791")
    assert not accounts.finish_reset("ada@example.com", code, "again1again")
    assert accounts.login("ada@example.com", "lovelace1815") is None
    assert accounts.login("ada@example.com", "babbage1791")
    assert set(accounts.smtp_settings()) == {"host", "port", "user", "password"}
