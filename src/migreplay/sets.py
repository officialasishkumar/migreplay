"""From a repository's file list to ordered migration sets.  A set = one directory that one tool applies in one order."""
import re
from collections import defaultdict


def find(paths):
    """-> list of {tool, root, files} (drizzle needs its journal for the order: see order_drizzle)"""
    P = set(paths); out = []
    for p in sorted(P):
        if p.endswith("migration_lock.toml"):
            root = p.rsplit("/", 1)[0] if "/" in p else ""
            f = sorted(x for x in P if x.startswith(root + "/") and x.endswith("/migration.sql") and x.count("/") == root.count("/") + 2)
            if f: out.append({"tool": "prisma", "root": root, "files": f, "meta": p})
        if p.endswith("/meta/_journal.json"):
            root = p[:-len("/meta/_journal.json")]
            f = sorted(x for x in P if x.startswith(root + "/") and x.endswith(".sql") and x.count("/") == root.count("/") + 1)
            if f: out.append({"tool": "drizzle", "root": root, "files": f, "meta": p})
    up, di = defaultdict(list), defaultdict(list)
    for p in P:
        if p.endswith(".up.sql"): up[p.rsplit("/", 1)[0] if "/" in p else ""].append(p)
        elif re.search(r"/up\.sql$", p): di[p.rsplit("/", 2)[0] if p.count("/") > 1 else ""].append(p)
    num = lambda p: (int(m.group()) if (m := re.match(r"\d+", p)) else 10**20, p)
    out += [{"tool": "up.sql", "root": r, "files": sorted(f, key=lambda p: num(p.rsplit("/", 1)[-1]))} for r, f in up.items()]
    out += [{"tool": "diesel", "root": r, "files": sorted(f)} for r, f in di.items()]
    return out


def order_drizzle(journal, files):
    """order the .sql files by the journal; None if a listed file is missing"""
    have = {f.rsplit("/", 1)[-1][:-4]: f for f in files}
    tags = [e["tag"] for e in sorted(journal["entries"], key=lambda e: e["idx"])]
    return [have[t] for t in tags] if all(t in have for t in tags) else None


SKIP = re.compile(r"(^|/)(node_modules|vendor|examples?|tests?|testdata|fixtures?|__tests__|e2e|templates?|demos?|samples?|docs?|playground|benchmarks?|starters?|cookbook)(/|$)|(mysql|sqlite|mssql|clickhouse|cockroach|crdb|sqlserver|spanner|libsql|turso|duckdb|cassandra|oracle|mariadb)", re.I)


def wanted(s): return not SKIP.search(s["root"]) and len(s["files"]) >= 10
