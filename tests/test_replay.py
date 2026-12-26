"""needs a PostgreSQL server: PGTEST='host=... user=postgres'"""
import os, uuid, psycopg, pytest
from migreplay.replay import replay
D = os.environ.get("PGTEST")
pytestmark = pytest.mark.skipif(not D, reason="no PGTEST")
BASE = ("1", "create table t(id serial primary key, a varchar(20), n int, at timestamp); create table u(id int primary key, t_id int);")


def run(*sql, tz="UTC"):
    n = "x" + uuid.uuid4().hex[:10]
    with psycopg.connect(D, autocommit=True) as c: c.execute(f"create database {n}")
    r = replay(f"{D} dbname={n}", [BASE] + [(str(i + 2), s) for i, s in enumerate(sql)], tz)
    with psycopg.connect(D, autocommit=True) as c: c.execute(f"drop database {n}")
    return r


def rew(r): return [(x["table"], x["why"]) for f in r["files"] for e in f["events"] for x in e["rewrites"]]
def modes(r, i=1): return {(t, m) for e in r["files"][i]["events"] for t, m in e["locks"]}


def test_int_to_bigint_rewrites(): assert rew(run("alter table t alter n type bigint")) == [("t", 4)]
def test_varchar_to_text_does_not(): assert rew(run("alter table t alter a type text")) == []
def test_timestamptz_depends_on_session_zone():
    s = "alter table t alter at type timestamptz"
    assert rew(run(s)) == [] and rew(run(s, tz="Asia/Kolkata")) == [("t", 4)]
def test_volatile_default(): assert rew(run("alter table t add x uuid default gen_random_uuid()")) == [("t", 2)] and rew(run("alter table t add x int default 5")) == []
def test_new_table_in_same_file_is_not_counted(): assert rew(run("create table n(a int); alter table n alter a type bigint")) == []
def test_locks():
    assert ("t", "ShareLock") in modes(run("create index on t(n)"))
    assert modes(run("alter table u add foreign key (t_id) references t")) >= {("t", "ShareRowExclusiveLock"), ("u", "ShareRowExclusiveLock")}
    assert modes(run("create index concurrently on t(n)")) == set()
def test_failure_is_reported():
    r = run("alter table nope add x int"); assert r["failed"]["file"] == "2" and len(r["files"]) == 1
def test_characters_outside_ascii():
    r = run("insert into t(a) values ('\U0001f552 \u00fc'); alter table t alter n type bigint; -- \u2713\nselect 1"); assert not r["failed"] and rew(r) == [("t", 4)]
def test_concurrent_drop_and_reindex(): assert not run("create index i on t(n)", "drop index concurrently i", "create index i on t(n)", "reindex index concurrently i")["failed"]
def test_types_are_recorded():
    r = run('alter table t alter n type bigint, alter a type varchar(5)'); e = r["files"][1]["events"][0]
    assert sorted(e["types"]) == [["a", "character varying(20)", "character varying(5)"], ["n", "integer", "bigint"]] and not e["using"]
