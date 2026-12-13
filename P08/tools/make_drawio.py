"""Generates docs/diagrams.drawio (open it in app.diagrams.net). python tools/make_drawio.py"""
from xml.sax.saxutils import escape

BOX = "rounded=0;whiteSpace=wrap;html=1;fillColor=#dae8fc;strokeColor=#6c8ebf;"
ACT = "rounded=1;whiteSpace=wrap;html=1;fillColor=#d5e8d4;strokeColor=#82b366;"
DEC = "rhombus;whiteSpace=wrap;html=1;fillColor=#fff2cc;strokeColor=#d6b656;"
CTX = "rounded=1;whiteSpace=wrap;html=1;fillColor=#e1d5e7;strokeColor=#9673a6;arcSize=10;"
ACTOR = "shape=umlActor;verticalLabelPosition=bottom;verticalAlign=top;html=1;"
ELL = "ellipse;whiteSpace=wrap;html=1;fillColor=#fff2cc;strokeColor=#d6b656;"
LIFE = "shape=umlLifeline;perimeter=lifelinePerimeter;whiteSpace=wrap;html=1;container=0;"


class Page:
    def __init__(self, name):
        self.name, self.cells, self.n = name, [], 1

    def _id(self):
        self.n += 1
        return f"c{self.n}"

    def box(self, x, y, w, h, label, style=BOX):
        i = self._id()
        self.cells.append(f'<mxCell id="{i}" value="{escape(label)}" style="{style}" vertex="1" parent="1"><mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
        return i

    def edge(self, a, b, label="", style="endArrow=block;html=1;"):
        i = self._id()
        self.cells.append(f'<mxCell id="{i}" value="{escape(label)}" style="{style}" edge="1" parent="1" source="{a}" target="{b}"><mxGeometry relative="1" as="geometry"/></mxCell>')

    def msg(self, x1, x2, y, label, dashed=False):      # a sequence message between two lifelines at height y
        i = self._id()
        st = "endArrow=block;html=1;" + ("dashed=1;" if dashed else "")
        self.cells.append(f'<mxCell id="{i}" value="{escape(label)}" style="{st}" edge="1" parent="1"><mxGeometry relative="1" as="geometry"><mxPoint x="{x1}" y="{y}" as="sourcePoint"/><mxPoint x="{x2}" y="{y}" as="targetPoint"/></mxGeometry></mxCell>')

    def xml(self):
        return (f'<diagram name="{escape(self.name)}" id="{escape(self.name).replace(" ", "_")}"><mxGraphModel><root>'
                '<mxCell id="0"/><mxCell id="1" parent="0"/>' + "".join(self.cells) + "</root></mxGraphModel></diagram>")


def sequence(name, lifelines, messages):
    p, xs = Page(name), {}
    for k, l in enumerate(lifelines):
        x = 40 + k * 200
        xs[l] = x + 60
        p.box(x, 20, 120, 40, l, LIFE.replace("container=0;", "size=40;"))
        p.cells[-1] = p.cells[-1].replace('height="40"', 'height="420"')
    y = 110
    for a, b, text, *d in messages:
        p.msg(xs[a], xs[b], y, text, bool(d))
        y += 45
    return p


pages = []
# 1 Use cases
p = Page("Use cases")
g, r = p.box(40, 80, 40, 80, "Guest (website)", ACTOR), p.box(40, 280, 40, 80, "Receptionist", ACTOR)
cases = ["Search free rooms", "Book a room", "Cancel a booking", "View a booking"]
for k, c in enumerate(cases):
    u = p.box(300, 40 + k * 90, 180, 60, c, ELL)
    p.edge(g, u, "", "endArrow=none;html=1;")
    p.edge(r, u, "", "endArrow=none;html=1;")
pages.append(p)
# 2 Classes (P03)
p = Page("Classes")
bs = p.box(260, 40, 240, 120, "BookingService\n- store: ReservationStore\n- sender: EmailSender\n+ Search(checkIn, checkOut)\n+ Reserve(guest, room, nights)\n+ Cancel(id)\n+ Get(id)")
rs = p.box(40, 240, 220, 90, "ReservationStore\n- list of Reservation\n+ Add / Find / Overlaps")
es = p.box(520, 240, 200, 90, "EmailSender\n+ Send(confirmation)")
rv = p.box(40, 400, 220, 110, "Reservation\n id, guest, room\n checkIn, checkOut, status")
rm = p.box(300, 400, 200, 80, "Room\n id, kind")
p.edge(bs, rs, "uses"); p.edge(bs, es, "uses"); p.edge(rs, rv, "1..*"); p.edge(rv, rm, "room")
pages.append(p)
# 3, 4 sequences
pages.append(sequence("Sequence - book", ["Client", "BookingService", "Store", "Notifier"], [
    ("Client", "BookingService", "reserve(Maya, R7, 12-14)"),
    ("BookingService", "Store", "booked_rooms(12,14)"),
    ("Store", "BookingService", "{} (free)", 1),
    ("BookingService", "Store", "save(reservation)"),
    ("Store", "BookingService", "saved / OverlapRejected", 1),
    ("BookingService", "Notifier", "send(Confirmation)"),
    ("BookingService", "Client", "Accepted R101 / Unavailable", 1)]))
pages.append(sequence("Sequence - cancel", ["Client", "BookingService", "Store"], [
    ("Client", "BookingService", "cancel(R101)"),
    ("BookingService", "Store", "cancel(R101)"),
    ("Store", "BookingService", "true / false", 1),
    ("BookingService", "Client", "204 / 404", 1)]))
# 5 Activity
p = Page("Activity - book")
s = p.box(240, 20, 160, 40, "Request: book room", ACT)
v = p.box(240, 100, 160, 60, "Input valid?", DEC)
k = p.box(240, 200, 160, 60, "Idempotency-Key seen?", DEC)
f = p.box(240, 300, 160, 60, "Room free?", DEC)
sv = p.box(240, 400, 160, 40, "Save (database rule)", ACT)
ok = p.box(240, 480, 160, 40, "201 Accepted + note", ACT)
bad = p.box(500, 100, 140, 40, "400 Invalid", ACT)
rep = p.box(500, 200, 160, 40, "Return first answer (201 / 422)", ACT)
un = p.box(500, 300, 140, 40, "409 Unavailable", ACT)
p.edge(s, v); p.edge(v, bad, "no"); p.edge(v, k, "yes"); p.edge(k, rep, "yes"); p.edge(k, f, "no")
p.edge(f, un, "no"); p.edge(f, sv, "yes"); p.edge(sv, un, "overlap rejected"); p.edge(sv, ok, "saved")
pages.append(p)
# 6 Classes - after
p = Page("Classes - after")
bs = p.box(260, 40, 240, 100, "BookingService\n+ Search / Reserve / Cancel / Get")
rs = p.box(40, 220, 200, 60, "<<interface>>\nReservationStore")
nf = p.box(520, 220, 200, 60, "<<interface>>\nNotifier")
for k2, (x, t) in enumerate([(20, "InMemoryReservationStore"), (200, "PostgresReservationStore")]):
    i = p.box(x, 360, 170, 50, t); p.edge(i, rs, "", "endArrow=block;endFill=0;dashed=1;html=1;")
for k2, (x, t) in enumerate([(430, "EmailSender"), (600, "SmsSender")]):
    i = p.box(x, 360, 150, 50, t); p.edge(i, nf, "", "endArrow=block;endFill=0;dashed=1;html=1;")
p.edge(bs, rs, "depends on"); p.edge(bs, nf, "depends on")
pages.append(p)
# 7 Context map
p = Page("Context map")
rm = p.box(60, 60, 200, 80, "Rooms", CTX); rsv = p.box(340, 200, 220, 90, "Reservations", CTX)
py = p.box(60, 340, 200, 80, "Payments", CTX); nt = p.box(620, 340, 200, 80, "Notifications", CTX)
p.edge(rsv, rm, "asks: does room exist?")
p.edge(rsv, nt, "event: Confirmation (plain strings)")
p.edge(rsv, py, "saga: charge / refund")
pages.append(p)
# 8 Modules
p = Page("Modules")
m = [("rooms", 40), ("reservations", 260), ("payments", 480), ("notifications", 700)]
ids = {n: p.box(x, 160, 170, 120, f"{n}\n__init__ (contract)\ninternal.py", CTX) for n, x in m}
w = p.box(260, 20, 410, 50, "main.py (wiring) + api.py (HTTP) + saga.py", ACT)
for n in ids:
    p.edge(w, ids[n])
p.edge(ids["reservations"], ids["rooms"], "contract"); p.edge(ids["reservations"], ids["notifications"], "contract")
pages.append(p)

import sys

out = sys.argv[1] if len(sys.argv) > 1 else "docs/diagrams.drawio"
only = sys.argv[2].split(",") if len(sys.argv) > 2 else [p.name for p in pages]
with open(out, "w", encoding="utf-8") as f:
    f.write('<mxfile host="app.diagrams.net">' + "".join(p.xml() for p in pages if p.name in only) + "</mxfile>")
print("pages:", [p.name for p in pages if p.name in only])
