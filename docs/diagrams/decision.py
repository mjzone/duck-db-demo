"""The "which one should I use" flowchart."""
from draw import BLUE, Canvas, GREEN, GREY, LINE, MUTED, ORANGE, PURPLE

S = "architecture-service/"


def question(c, y, title, sub):
    c.box(30, y, 400, 84, GREY)
    c.text(230, y + 36, title, 18, weight=700, anchor="middle")
    c.text(230, y + 62, sub, 15, MUTED, anchor="middle")


def answer(c, y, color, icon, title, sub):
    c.box(560, y - 4, 410, 92, color)
    c.icon(578, y + 18, S + icon, 48)
    c.text(642, y + 36, title, 18, weight=700)
    c.text(642, y + 62, sub, 15, MUTED)


def main():
    c = Canvas(1000, 658, top=74)
    rows = [
        ("Is all the data in one Aurora?", "and is there room outside peak hours", BLUE, "AmazonAurora",
         "Plain SQL in Aurora", "nothing new to run or learn"),
        ("Is it live rows plus S3 history?", "asked from an app that speaks Postgres", BLUE, "AmazonAurora",
         "aurora_analytics", "DuckDB inside the database"),
        ("Does it fit on one machine?", "counting only what's left after the filters", PURPLE, "AWSFargate",
         "DuckDB on Fargate", "a scheduled container"),
    ]
    y = 100
    for i, (q, qs, color, icon, a, sub) in enumerate(rows):
        question(c, y, q, qs)
        answer(c, y, color, icon, a, sub)
        c.arrow([(430, y + 42), (558, y + 42)], GREEN, label="yes", at=(494, y + 32))
        c.arrow([(230, y + 84), (230, y + 146)], LINE, label="no", at=(230, y + 118))
        y += 148
    c.box(30, y, 400, 92, ORANGE)
    c.icon(48, y + 22, S + "AWSGlue", 48)
    c.text(112, y + 40, "Glue with Spark", 18, weight=700)
    c.text(112, y + 66, "now ten workers have work to do", 15, MUTED)
    c.save("06-which-one")


if __name__ == "__main__":
    main()
