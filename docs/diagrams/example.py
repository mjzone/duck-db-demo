"""The report on four orders: what goes in, what each step adds up, and the line that comes out."""
from draw import BLUE, Canvas, GREEN, GREY, INK, LINE, MUTED, ORANGE

COLS = [(54, "Order"), (150, "Restaurant"), (330, "Status"), (480, "Amount"), (600, "Commission"), (760, "Dishes")]
ROWS = [
    ("1", "Noodle Bar", "delivered", "$20", "$4", "2 ramen"),
    ("2", "Noodle Bar", "delivered", "$30", "$6", "1 ramen, 2 gyoza"),
    ("3", "Pizza Place", "delivered", "$40", "$8", "3 margherita"),
    ("4", "Noodle Bar", "cancelled", "$15", "$3", "1 ramen"),
]
STEPS = [
    (30, BLUE, "Add up the sales", "$20 + $30 = $50", "commission $4 + $6 = $10"),
    (355, ORANGE, "Add up the refunds", "order 2 got $5 back", "order 2 is Noodle Bar's"),
    (680, GREEN, "Find the top dish", "2 + 1 = 3 ramen", "beats 2 gyoza"),
]


def main():
    c = Canvas(1000, 590)
    c.box(30, 20, 940, 226, GREY)
    for x, head in COLS:
        c.text(x, 52, head, 16, MUTED, 600)
    c.items.append(f'<line x1="46" y1="66" x2="954" y2="66" stroke="{LINE}" stroke-width="1.5"/>')
    for i, row in enumerate(ROWS):
        y = 98 + i * 42
        ours, dropped = row[1] == "Noodle Bar", row[2] == "cancelled"
        if ours and not dropped:
            c.items.append(f'<rect x="42" y="{y - 26}" width="916" height="38" rx="6" fill="#fff"/>')
        for (x, _), value in zip(COLS, row):
            c.text(x, y, value, 18, LINE if dropped or not ours else INK, 600 if ours and not dropped else 400)
        if dropped:
            c.items.append(f'<line x1="46" y1="{y - 6}" x2="954" y2="{y - 6}" stroke="{LINE}" stroke-width="2"/>')

    for x, color, title, a, b in STEPS:
        c.arrow([(x + 145, 246), (x + 145, 300)])
        c.box(x, 302, 290, 124, color)
        c.text(x + 20, 338, title, 19, weight=700)
        c.text(x + 20, 372, a, 18)
        c.text(x + 20, 402, b, 18)
        c.arrow([(x + 145, 426), (x + 145, 480)])

    c.box(30, 482, 940, 88, INK, fill="#fff")
    for x, label, value in [(54, "Restaurant", "Noodle Bar"), (220, "Orders", "2"), (320, "Sales", "$50"), (420, "Commission", "- $10"),
                            (560, "Refunds", "- $5"), (670, "Payout", "= $35"), (800, "Top dish", "ramen")]:
        c.text(x, 514, label, 16, MUTED, 600)
        c.text(x, 546, value, 20, weight=700)
    c.save("07-four-orders")


if __name__ == "__main__":
    main()
