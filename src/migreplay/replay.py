"""Replay one migration set on an empty PostgreSQL database, one transaction per file, and write down for every statement
which locks it took on tables that existed before the file started, and whether PostgreSQL rewrote the table."""
import re
import pglast, psycopg
from pglast import ast, enums

TRIGGER = """
create schema _w; create function _w.f() returns event_trigger language plpgsql as $$
begin raise notice 'REWRITE % %', pg_event_trigger_table_rewrite_oid()::oid, pg_event_trigger_table_rewrite_reason(); end $$;
create event trigger _w on table_rewrite execute function _w.f();"""
STRONG = ("AccessExclusiveLock", "ExclusiveLock", "ShareRowExclusiveLock", "ShareLock")       # each of them blocks writes
AT = enums.AlterTableType


def describe(raw):
    """what the statement does, from the parse tree: a list of labels"""
    s = raw.stmt; out = []
    if isinstance(s, ast.AlterTableStmt):
        for c in s.cmds or ():
            n = AT(c.subtype).name[3:]
            if n == "AddConstraint":
                k = enums.ConstrType(c.def_.contype).name[7:]
                out.append(f"AddConstraint:{k}" + (":NotValid" if c.def_.skip_validation else ""))
            elif n == "AddColumn":
                con = {enums.ConstrType(x.contype).name[7:] for x in c.def_.constraints or ()}
                out.append("AddColumn" + "".join(":" + x for x in sorted(con)))
            else: out.append(n)
    elif isinstance(s, ast.IndexStmt): out.append("CreateIndex" + (":Concurrently" if s.concurrent else ""))
    else: out.append(type(s).__name__ + (":Concurrently" if getattr(s, "concurrent", False) or any(p.defname == "concurrently" for p in getattr(s, "params", None) or () if isinstance(p, ast.DefElem)) else ""))
    return out


def split(sql):
    """-> [(text, RawStmt)]"""
    out = []                                                   # pglast gives positions in characters
    for r in pglast.parse_sql(sql):
        a = r.stmt_location; n = r.stmt_len or len(sql) - a
        out.append((sql[a:a + n], r))
    return out


# each tool creates its bookkeeping table before the first migration, and some migrations refer to it
BOOK = {"prisma": "create table _prisma_migrations(id varchar(36) primary key, checksum varchar(64) not null, finished_at timestamptz, migration_name varchar(255) not null, logs text, rolled_back_at timestamptz, started_at timestamptz not null default now(), applied_steps_count integer not null default 0)",
        "up.sql": "create table schema_migrations(version bigint not null primary key, dirty boolean not null)",
        "diesel": "create table __diesel_schema_migrations(version varchar(50) primary key, run_on timestamp not null default current_timestamp)"}


TYPES = "select attname, format_type(atttypid, atttypmod) from pg_attribute where attrelid = to_regclass(%s) and attname = any(%s)"


def altered(r):
    """(quoted table name, [columns]) when the statement changes column types"""
    s = r.stmt
    if not isinstance(s, ast.AlterTableStmt): return None
    c = [x.name for x in s.cmds or () if AT(x.subtype).name == "AT_AlterColumnType"]
    q = lambda n: '"' + n.replace('"', '""') + '"'
    return (".".join(q(n) for n in (s.relation.schemaname, s.relation.relname) if n), c) if c else None


def replay(dsn, files, tz="UTC", timeout="20s", tool=None):
    """files: [(name, sql)] -> {"files": [...], "failed": None or {...}}"""
    notes = []
    con = psycopg.connect(dsn, autocommit=True, prepare_threshold=None)
    con.add_notice_handler(lambda d: notes.append(d.message_primary) if d.message_primary.startswith("REWRITE ") else None)
    con.execute(TRIGGER); con.execute(f"set timezone='{tz}'"); con.execute(f"set statement_timeout='{timeout}'"); con.execute("set lock_timeout='5s'")
    if tool in BOOK: con.execute(BOOK[tool])
    res = {"files": [], "failed": None}
    for name, sql in files:
        try: st = split(sql.replace("\ufeff", ""))
        except Exception as e: res["failed"] = {"file": name, "error": f"parse: {e}"[:300]}; break
        old = {o: (n, c) for o, n, c in con.execute("select c.oid::int8, c.oid::regclass::text, (select count(*) from pg_attribute where attrelid=c.oid and attnum>0 and not attisdropped) from pg_class c join pg_namespace s on s.oid=relnamespace where relkind in ('r','p') and nspname not in ('pg_catalog','information_schema','pg_toast','_w') and relname not in ('_prisma_migrations','schema_migrations','__diesel_schema_migrations')")}
        idx = dict(con.execute("select indexrelid::int8, indrelid::int8 from pg_index"))
        out = {"file": name, "n": len(st), "events": [], "own_tx": any(isinstance(r.stmt, ast.TransactionStmt) for _, r in st)}
        solo = any(d.endswith(":Concurrently") for _, r in st for d in describe(r)) or out["own_tx"]
        held = {}
        try:
            if not solo: con.execute("begin")
            for i, (text, r) in enumerate(st):
                al = altered(r); before = dict(con.execute(TYPES, al).fetchall()) if al else {}
                notes.clear(); con.execute(text, prepare=False); after = dict(con.execute(TYPES, al).fetchall()) if al else {}
                rw = {}
                for m in notes:
                    _, o, why = m.split(); rw[int(o)] = rw.get(int(o), 0) | int(why)
                new = []
                if not solo:
                    for rel, mode in con.execute("select relation::int8, mode from pg_locks where pid=pg_backend_pid() and locktype='relation' and granted"):
                        rel = idx.get(rel, rel)
                        if rel in old and mode in STRONG and (rel, mode) not in held: held[rel, mode] = i; new.append((old[rel][0], mode))
                if new or rw:
                    out["events"].append({"i": i, "do": describe(r), "locks": sorted(set(new)), "rewrites": [{"table": old[o][0], "why": w} for o, w in rw.items() if o in old], "sql": text.strip()[:600], "types": [[k, before[k], after.get(k)] for k in before], "using": bool(re.search(r"\busing\b", text, re.I))})
            if not solo: con.execute("commit")
        except Exception as e:
            res["failed"] = {"file": name, "error": f"{type(e).__name__}: {e}"[:300]}; break
        out["tables_locked"] = len({r for r, m in held if m == "AccessExclusiveLock"}); out["tables_before"] = len(old)
        res["files"].append(out)
        con.execute("reset search_path"); con.execute(f"set timezone='{tz}'"); con.execute(f"set statement_timeout='{timeout}'")
    con.close(); return res
