"""usage: fetch.py REPOS.json TREES.jsonl OUT   -> OUT/sets.jsonl (one PostgreSQL migration set per repository, the longest) and OUT/sql/<n>/<i>.sql"""
import json, sys, urllib.request, urllib.parse, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from migreplay.sets import find, order_drizzle, wanted


def raw(repo, ref, path):
    for i in range(3):
        try: return urllib.request.urlopen(f"https://raw.githubusercontent.com/{repo}/{urllib.parse.quote(ref)}/{urllib.parse.quote(path)}", timeout=30).read().decode("utf8", "replace")
        except Exception as e:
            if getattr(e, "code", 0) == 404: return None
            time.sleep(1 + i)


def main():
    R = json.load(open(sys.argv[1])); O = Path(sys.argv[3]); (O / "sql").mkdir(parents=True, exist_ok=True)
    T = [json.loads(l) for l in open(sys.argv[2])]; stat = {"repos": len(T), "with_sets": 0, "not_postgres": 0}
    def pick(t):
        S = sorted((s for s in find(t["paths"] or []) if wanted(s)), key=lambda s: -len(s["files"])); npg = False
        for s in S:
            ref = R[t["repo"]]["branch"]
            if s["tool"] == "prisma":
                m = raw(t["repo"], ref, s["meta"]) or ""
                if "postgresql" not in m: npg = True; continue
            if s["tool"] == "drizzle":
                try: j = json.loads(raw(t["repo"], ref, s["meta"]) or "")
                except ValueError: continue
                if j.get("dialect") not in ("postgresql", "pg"): npg = True; continue
                f = order_drizzle(j, s["files"])
                if not f: continue
                s["files"] = f
            return {"repo": t["repo"], "stars": R[t["repo"]]["stars"], "ref": ref, **s}, bool(S)
        return None, bool(S)
    with ThreadPoolExecutor(12) as ex: P = list(ex.map(pick, T))
    stat["with_sets"] = sum(b for _, b in P); sets = [s for s, _ in P if s]
    jobs = []
    for s in sets:
        s["n"] = s["repo"].replace("/", "__"); (O / "sql" / s["n"]).mkdir(exist_ok=True); jobs += [(s, i, f) for i, f in enumerate(s["files"])]
    def get(j):
        s, i, f = j; p = O / "sql" / s["n"] / f"{i:05}.sql"
        if p.exists(): return True
        b = raw(s["repo"], s["ref"], f)
        if b is None: return False
        p.write_text(b); return True
    print(stat, len(sets), "sets", len(jobs), "files", flush=True)
    with ThreadPoolExecutor(24) as ex: ok = list(ex.map(get, jobs))
    print("downloaded", sum(ok), "of", len(ok), flush=True)
    with open(O / "sets.jsonl", "w") as f:
        for s in sets: f.write(json.dumps(s) + "\n")


if __name__ == "__main__": main()
