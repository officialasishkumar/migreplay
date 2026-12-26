from migreplay.sets import find, order_drizzle, wanted


def test_prisma_drizzle_up_diesel():
    p = ["prisma/migrations/migration_lock.toml", "prisma/migrations/2_b/migration.sql", "prisma/migrations/1_a/migration.sql", "d/meta/_journal.json", "d/0000_x.sql", "m/10_c.up.sql", "m/9_b.up.sql", "m/9_b.down.sql", "e/2020_a/up.sql", "e/2020_a/down.sql"]
    s = {x["tool"]: x for x in find(p)}
    assert s["prisma"]["files"] == ["prisma/migrations/1_a/migration.sql", "prisma/migrations/2_b/migration.sql"]
    assert s["drizzle"]["files"] == ["d/0000_x.sql"] and s["diesel"]["root"] == "e"
    assert s["up.sql"]["files"] == ["m/9_b.up.sql", "m/10_c.up.sql"]          # by number, not by letter


def test_drizzle_order():
    j = {"entries": [{"idx": 1, "tag": "0001_b"}, {"idx": 0, "tag": "0000_z"}]}
    assert order_drizzle(j, ["d/0001_b.sql", "d/0000_z.sql"]) == ["d/0000_z.sql", "d/0001_b.sql"]
    assert order_drizzle(j, ["d/0001_b.sql"]) is None


def test_wanted():
    f = ["x"] * 10
    assert wanted({"root": "db/migrations", "files": f}) and not wanted({"root": "db/mysql/migrations", "files": f}) and not wanted({"root": "db", "files": ["x"]})
