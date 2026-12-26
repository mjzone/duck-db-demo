"""The architecture diagrams: the test bed for the README, the other three for the blog post."""
from draw import BLUE, Canvas, GREEN, GREY, MUTED, ORANGE, PURPLE

S = "architecture-service/"
AURORA, GLUE, FARGATE, S3 = S + "AmazonAurora", S + "AWSGlue", S + "AWSFargate", S + "AmazonSimpleStorageService"


def courier():
    c = Canvas(1000, 362, top=88)
    c.box(30, 130, 190, 190, BLUE)
    c.icon(97, 150, AURORA)
    c.lines(125, 236, ["Aurora", "PostgreSQL"], 18, weight=600, anchor="middle")
    c.text(125, 292, "orders, items...", 15, MUTED, anchor="middle")
    c.box(330, 110, 350, 230, ORANGE)
    c.icon(350, 128, GLUE, 46)
    c.text(408, 158, "Glue job, 10 workers", 19, weight=700)
    c.box(350, 192, 90, 60, ORANGE, fill="#fff", r=8)
    c.lines(395, 217, ["1 plans", "9 work"], 16, anchor="middle")
    for i in range(9):
        c.box(456 + (i % 5) * 42, 192 + (i // 5) * 34, 34, 26, ORANGE, fill="#ffe3cb", r=5)
    c.text(350, 290, "look up, add up, write one file", 17)
    c.text(350, 318, "all ten workers billed until the end", 15, MUTED)
    c.box(790, 130, 180, 190, GREEN)
    c.icon(852, 150, S3)
    c.text(880, 236, "Amazon S3", 18, weight=600, anchor="middle")
    c.text(880, 264, "one CSV file", 15, MUTED, anchor="middle")
    c.arrow([(220, 225), (328, 225)], label="rows", at=(274, 212))
    c.arrow([(680, 225), (788, 225)], label="1 file", at=(734, 212))
    c.save("01-spark-as-courier")


def testbed():
    c = Canvas(1000, 752, top=68)
    # engines
    engines = [
        (30, BLUE, AURORA, "Inside Aurora", "a tiny task sends the SQL",
         ["Plain Postgres on tables, or", "aurora_analytics on S3"], "billed as extra ACU-seconds"),
        (355, PURPLE, FARGATE, "DuckDB on Fargate", "1 container, 4 vCPU, then 1",
         ["Aurora over the Postgres", "protocol, or Parquet from S3"], "billed per vCPU- and GB-second"),
        (680, ORANGE, GLUE, "Glue 6.0 Spark", "10 workers, then 2",
         ["Aurora over JDBC, or", "Parquet from S3"], "billed per DPU-second"),
    ]
    for x, color, icon, name, size, reads, billing in engines:
        c.box(x, 90, 290, 190, color)
        c.icon(x + 18, 106, icon, 48)
        c.text(x + 78, 127, name, 19, weight=700)
        c.text(x + 78, 150, size, 15, MUTED)
        c.lines(x + 18, 192, reads, 16)
        c.text(x + 18, 260, billing, 15, MUTED)
    # data
    c.box(120, 390, 340, 180, BLUE)
    c.icon(140, 410, AURORA, 56)
    c.text(212, 434, "Aurora PostgreSQL 17.11", 18, weight=700)
    c.text(212, 458, "Serverless v2, 0.5 to 16 ACU", 15, MUTED)
    c.lines(140, 502, ["ops.*   normal tables", "lake.*  foreign tables over S3"], 16, mono=True)
    c.box(540, 390, 340, 180, GREEN)
    c.icon(560, 410, S3, 56)
    c.text(632, 434, "Amazon S3", 18, weight=700)
    c.text(632, 458, "the same rows as Parquet", 15, MUTED)
    c.lines(560, 502, ["lake/*     Parquet, by month", "reports/*  one CSV per engine"], 16, mono=True)
    c.arrow([(175, 280), (175, 388)], BLUE)
    c.arrow([(470, 280), (470, 325), (290, 325), (290, 388)], PURPLE)
    c.arrow([(530, 280), (530, 325), (650, 325), (650, 388)], PURPLE)
    c.arrow([(795, 280), (795, 355), (400, 355), (400, 388)], ORANGE)
    c.arrow([(825, 280), (825, 388)], ORANGE)
    c.arrow([(460, 480), (538, 480)], BLUE)
    # support
    c.box(30, 620, 940, 110, GREY)
    for i, (n, label, sub) in enumerate([
        (S + "AmazonEventBridge", "EventBridge Scheduler", "starts the task nightly"),
        (S + "AmazonElasticContainerRegistry", "Amazon ECR", "one ARM64 image"),
        (S + "AWSSecretsManager", "Secrets Manager", "database login"),
        (S + "AmazonCloudWatch", "CloudWatch", "logs and ACU metric"),
    ]):
        x = 50 + i * 232
        c.icon(x, 652, n, 44)
        c.text(x + 54, 672, label, 15, weight=600)
        c.text(x + 54, 693, sub, 13.5, MUTED)
    c.save("02-test-bed")


def inside_aurora():
    c = Canvas(1000, 520)
    c.box(30, 54, 180, 96, GREY)
    c.text(120, 96, "Your query", 19, weight=700, anchor="middle")
    c.text(120, 124, "ordinary SQL", 16, MUTED, anchor="middle")
    c.box(270, 20, 700, 330, BLUE)
    c.icon(288, 36, AURORA, 46)
    c.text(346, 66, "Aurora PostgreSQL", 19, weight=700)
    c.box(300, 104, 260, 92, BLUE, fill="#fff")
    c.text(430, 140, "PostgreSQL reads it and asks:", 16, MUTED, anchor="middle")
    c.text(430, 168, "any files from S3?", 18, weight=700, anchor="middle")
    c.box(700, 104, 245, 118, PURPLE)
    c.text(822, 140, "DuckDB does the work", 18, weight=700, anchor="middle")
    c.lines(822, 170, ["only the columns it needs,", "on several CPU cores"], 16, MUTED, anchor="middle")
    c.box(300, 256, 260, 74, BLUE, fill="#fff")
    c.text(430, 286, "PostgreSQL does the work", 17, weight=700, anchor="middle")
    c.text(430, 312, "row by row, as always", 16, MUTED, anchor="middle")
    c.arrow([(210, 102), (240, 102), (240, 150), (298, 150)])
    c.arrow([(560, 150), (698, 150)], PURPLE, label="yes", at=(630, 139))
    c.arrow([(430, 196), (430, 254)], BLUE, label="no", at=(430, 231))
    c.box(300, 410, 260, 90, BLUE)
    c.icon(316, 430, AURORA, 48)
    c.text(378, 450, "Normal tables", 18, weight=600)
    c.text(378, 476, "live rows", 16, MUTED)
    c.box(700, 410, 245, 90, GREEN)
    c.icon(716, 430, S3, 48)
    c.text(778, 450, "Files in S3", 18, weight=600)
    c.text(778, 476, "older data", 16, MUTED)
    c.arrow([(430, 330), (430, 408)], BLUE)
    c.arrow([(822, 222), (822, 408)], PURPLE)
    c.arrow([(740, 222), (740, 380), (630, 380), (630, 455), (562, 455)], PURPLE, dashed=True)
    c.text(728, 300, "can join both", 15, PURPLE, 600, "end")
    c.save("03-inside-aurora")


def race():
    c = Canvas(1000, 590)
    c.box(30, 20, 940, 128, GREY)
    c.text(500, 50, "The same 12 million orders, stored twice", 18, weight=700, anchor="middle")
    for x, icon, title, sub in [(150, AURORA, "In Aurora", "as normal tables"), (590, S3, "In S3", "as Parquet files")]:
        c.icon(x, 74, icon, 52)
        c.text(x + 68, 96, title, 18, weight=600)
        c.text(x + 68, 120, sub, 16, MUTED)
    for x, color, icon, title, a, b in [
        (30, ORANGE, GLUE, "AWS Glue", "ten workers,", "then again with two"),
        (355, PURPLE, FARGATE, "DuckDB", "one container", "on AWS Fargate"),
        (680, BLUE, AURORA, "Aurora itself", "plain PostgreSQL, then", "with DuckDB inside"),
    ]:
        c.arrow([(x + 145, 148), (x + 145, 206)])
        c.box(x, 208, 290, 170, color)
        c.icon(x + 20, 228, icon, 56)
        c.text(x + 92, 264, title, 21, weight=700)
        c.lines(x + 20, 318, [a, b], 18, gap=1.5)
        c.arrow([(x + 145, 378), (x + 145, 456)], label="1 CSV", at=(x + 145, 420))
    c.box(30, 458, 940, 112, GREEN)
    c.text(500, 504, "Are all 20,000 rows the same?", 20, weight=700, anchor="middle")
    c.text(500, 538, "only then do we compare time and cost", 17, MUTED, anchor="middle")
    c.save("08-the-race")


if __name__ == "__main__":
    courier(), testbed(), inside_aurora(), race()
