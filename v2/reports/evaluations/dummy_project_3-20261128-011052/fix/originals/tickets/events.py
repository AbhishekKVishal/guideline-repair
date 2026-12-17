"""Events and ticket prices."""

from datetime import datetime

CATEGORIES = ("adult", "child", "senior", "student")


class Event:
    def __init__(self, id, name, venue, day, capacity, price):
        self.id = id
        self.name = name
        self.venue = venue
        self.day = day
        self.capacity = capacity
        self.basePrice = price

    @classmethod
    def from_row(cls, row):
        return cls(
            row["id"], row["name"], row["venue"], parse_day(row["day"]), row["capacity"], row["price"]
        )

    def isWeekend(self):
        return self.day.weekday() >= 5

    def price_for(self, category, member=False, promo=None, age=None):
        if category not in CATEGORIES:
            raise Exception("unknown category " + category)
        price = self.basePrice
        if category == "child":
            if age is not None and age < 3:
                return 0.0
            price = price * 0.5
        elif category == "senior":
            price = price * 0.7
        elif category == "student":
            price = price * 0.7
        if self.isWeekend():
            price = price * 1.15
        if member:
            if promo is None:
                price = price * 0.9
        if promo is not None:
            if promo == "HALF":
                price = price * 0.5
            elif promo == "TENOFF":
                price = max(price - 10, 0)
            else:
                raise ValueError("unknown promo code")
        return round(price, 2)

    def label(self):
        return f"{self.name} @ {self.venue} on {self.day.strftime('%a %d %b %Y')}"


def parse_day(text):
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except Exception as e:
        raise Exception("bad date: " + text)


def upcoming(events, today, limit=10):
    result = []
    for e in sorted(events, key=lambda ev: (ev.day, ev.name)):
        if e.day >= today:
            if len(result) < limit:
                result.append(e)
    return result


def group_by_venue(events):
    groups = {}
    for event in events:
        if event.venue in groups.keys():
            groups[event.venue].append(event.name)
        else:
            groups[event.venue] = [event.name]
    return groups


def occupancy_label(sold, capacity):
    ratio = sold / capacity
    return (
        "sold out"
        if ratio >= 1
        else "almost full" if ratio > 0.9 else "selling" if ratio > 0.5 else "available"
    )
