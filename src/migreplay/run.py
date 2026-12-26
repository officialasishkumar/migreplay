"""usage: run.py DIR OUT.jsonl [timezone]     env PG: libpq settings of a throwaway server"""
import hashlib, json, os, sys, psycopg
from concurrent.futures import ProcessPoolExecutor
from migreplay.replay import replay
PG = os.environ.get("PG", "host=migpg user=postgres"); TZ = sys.argv[3] if len(sys.argv) > 3 else "UTC"


def one(s):
    d = f"{sys.argv[1]}/sql/{s['n']}"; db = "m" + hashlib.md5((s["n"] + TZ).encode()).hexdigest()[:16]
    files = [(f, open(f"{d}/{i:05}.sql").read()) for i, f in enumerate(s["files"]) if os.path.exists(f"{d}/{i:05}.sql")]
    o = {k: s[k] for k in ("repo", "stars", "tool", "root", "n")} | {"total": len(s["files"]), "have": len(files)}
    try:
        with psycopg.connect(PG, autocommit=True) as c: c.execute(f"drop database if exists {db} with (force)"); c.execute(f"create database {db}")
        o |= replay(f"{PG} dbname={db}", files, TZ, tool=s["tool"])
    except Exception as e: o |= {"files": [], "failed": {"file": None, "error": f"{type(e).__name__}: {e}"[:300]}}
    try:
        with psycopg.connect(PG, autocommit=True) as c: c.execute(f"drop database if exists {db} with (force)")
    except Exception: pass
    return o


if __name__ == "__main__":
    S = [json.loads(l) for l in open(sys.argv[1] + "/sets.jsonl")]
    with ProcessPoolExecutor(6) as ex, open(sys.argv[2], "w") as f:
        for r in ex.map(one, S): f.write(json.dumps(r) + "\n"); f.flush()
