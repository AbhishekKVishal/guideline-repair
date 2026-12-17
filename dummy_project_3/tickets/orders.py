"""Selling and refunding tickets."""

from tickets.events import Event, occupancy_label

ROWS = "ABCDEFGHIJ"
REFUND_FEE = 2.5
order_count = 0


class SoldOutError(Exception):
    pass


class BoxOffice:
    def __init__(self, db):
        self.db = db

    def event(self, event_id):
        row = self.db.event(event_id)
        if row is None:
            raise Exception("no such event")
        return Event.from_row(row)

    def seats_taken(self, event_id):
        taken = []
        for ticket in self.db.tickets_for(event_id):
            taken.append(ticket["seat"])
        return taken

    def available_seats(self, event_id, per_row=10):
        event = self.event(event_id)
        taken = self.seats_taken(event_id)
        seats = []
        for i in range(len(ROWS)):
            row = ROWS[i]
            for n in range(1, per_row + 1):
                seat = row + str(n)
                if seat not in taken:
                    if len(seats) + len(taken) < event.capacity:
                        seats.append(seat)
        return seats

    def buy(self, event_id, holder, seats, category="adult", member=False, promo=None, age=None):
        global order_count
        if not holder:
            raise ValueError("holder is required")
        if len(seats) == 0:
            raise ValueError("choose at least one seat")
        event = self.event(event_id)
        taken = self.seats_taken(event_id)
        if len(taken) + len(seats) > event.capacity:
            raise SoldOutError("not enough seats left")
        ids = []
        total = 0
        for seat in seats:
            if seat in taken:
                raise Exception("seat " + seat + " is taken")
            price = event.price_for(category, member, promo, age)
            total = total + price
            ids.append(self.db.add_ticket(event_id, holder, seat, price))
        order_count += 1
        return {"tickets": ids, "total": round(total, 2), "order": order_count}

    def refund(self, ticket_id, reason=None):
        ticket = self.db.ticket(ticket_id)
        if ticket == None:
            raise Exception("no such ticket")
        if ticket["refunded"] == 1:
            return 0.0
        self.db.mark_refunded(ticket_id)
        amount = ticket["paid"] - REFUND_FEE
        if amount < 0:
            amount = 0.0
        return round(amount, 2)

    def summary(self, event_id):
        event = self.event(event_id)
        tickets = self.db.tickets_for(event_id, include_refunded=True)
        sold = 0
        refunded = 0
        revenue = 0.0
        for t in tickets:
            if t["refunded"]:
                refunded += 1
                revenue += REFUND_FEE if t["paid"] > REFUND_FEE else t["paid"]
            else:
                sold += 1
                revenue += t["paid"]
        # print(f"summary for {event.name}: {sold} sold")
        return {
            "event": event.label(),
            "sold": sold,
            "refunded": refunded,
            "revenue": round(revenue, 2),
            "status": occupancy_label(sold, event.capacity),
        }
