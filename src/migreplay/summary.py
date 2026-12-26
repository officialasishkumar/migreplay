"""usage: summary.py utc.jsonl ist.jsonl > summary.json"""
import collections, json, re, sys

WHY = {1: "persistence", 2: "new column default", 4: "column type", 8: "access method"}


def load(p): return [json.loads(l) for l in open(p)]
def rewrites(r): return [(f["file"], e["i"], x["table"], x["why"], e["do"], e["sql"]) for f in r["files"] for e in f["events"] for x in e["rewrites"]]


def kind(old, new, using):
    """why this type change rewrites, and whether a cheaper statement gives the same column"""
    base = lambda t: re.sub(r"\(.*?\)", "", t).strip(); n = lambda t: re.search(r"\((\d+)", t)
    o, w = base(old), base(new)
    if old == new: return "same type again (USING expression)"
    if {o, w} == {"timestamp without time zone", "timestamp with time zone"}:
        if w.endswith("with time zone") and n(new): return "timestamp to timestamptz(n): the (n) forces it"
        return ("timestamp to timestamptz with a USING expression" if using else "timestamp to timestamptz") if w.endswith("with time zone") else "timestamptz to timestamp"
    if o == w and o.startswith("timestamp"): return "timestamp precision lowered"
    if w in ("character varying", "character") and o in ("text", "character varying", "character"): return "text or varchar to a shorter varchar(n)"
    if (o, w) in (("integer", "bigint"), ("smallint", "bigint"), ("smallint", "integer")): return "bigger integer"
    if w in ("jsonb", "json"): return "to json or jsonb"
    if w == "text": return ("enum or other type" if o not in ("uuid", "integer", "bigint", "json", "jsonb", "bytea") else o) + " to text"
    if "." in w or w not in KNOWN: return "to an enum or domain"
    return "other"


KNOWN = {"numeric", "double precision", "real", "uuid", "boolean", "bytea", "date", "interval", "inet", "integer", "bigint", "smallint", "text[]", "uuid[]", "integer[]", "jsonb[]", "citext", "tsvector", "oid", "timestamp without time zone", "timestamp with time zone", "name", "cidr", "bigint[]", "character varying[]"}


def main(a, b):
    U = load(a); I = {r["repo"]: r for r in load(b)}
    ok = [r for r in U if not r["failed"]]; part = [r for r in U if r["failed"] and len(r["files"]) >= 10]; use = ok + part
    s = {"sets": len(U), "complete": len(ok), "stopped_after_10_or_more": len(part), "used": len(use), "files": sum(len(r["files"]) for r in use), "statements": sum(f["n"] for r in use for f in r["files"])}
    c = collections.Counter(); proj = collections.defaultdict(set); per = []; tools = collections.Counter(r["tool"] for r in use)
    for r in use:
        w = rewrites(r); held = []
        for f in r["files"]:
            touched = {t for e in f["events"] for t, m in e["locks"] if m == "AccessExclusiveLock"}
            if f["tables_before"] and touched: c["files that lock an existing table completely"] += 1
            if f["tables_before"]: c["files with something before them"] += 1
            if len(touched) >= 5: c["files that lock 5 or more existing tables"] += 1; proj["5+ tables at once"].add(r["repo"])
            for e in f["events"]:
                L = {m for _, m in e["locks"]}
                for d in e["do"]:
                    if d == "CreateIndex" and e["locks"]: c["CREATE INDEX without CONCURRENTLY on an existing table"] += 1; proj["plain CREATE INDEX"].add(r["repo"])
                    if d == "AddConstraint:FOREIGN" and e["locks"]: c["foreign key without NOT VALID on an existing table"] += 1; proj["foreign key"].add(r["repo"])
                    if d == "SetNotNull": c["SET NOT NULL"] += 1; proj["SET NOT NULL"].add(r["repo"])
            if any("CreateIndex:Concurrently" in e["do"] for e in f["events"]) : pass
        for x in w: c["rewrite: " + "+".join(v for k, v in WHY.items() if x[3] & k)] += 1
        if w: proj["rewrite"].add(r["repo"])
        per.append({"repo": r["repo"], "stars": r["stars"], "tool": r["tool"], "files": len(r["files"]), "complete": not r["failed"], "rewrites": len(w), "rewriting_files": len({x[0] for x in w}), "most_tables_locked": max([f["tables_locked"] for f in r["files"]] or [0])})
    # session time zone
    diff = {}
    for r in use:
        q = I.get(r["repo"])
        if not q: continue
        A = {x[:3] for x in rewrites(r)}; B = {x[:3]: x for x in rewrites(q)}; done = {f["file"] for f in q["files"]}
        d = [B[k] for k in B if k not in A]
        if d: diff[r["repo"]] = len(d)
        c["rewrites only when the session is not in UTC"] += len(d); c["rewrites only in UTC"] += len([k for k in A if k not in B and k[0] in done])
    typ = collections.Counter(); ex = {}
    for r in use:
        for f, i, t, why, do, sql in rewrites(r):
            for m in re.finditer(r"(?:set\s+data\s+)?type\s+\"?([\w. ]+?)\"?(\(\d+(?:,\s*\d+)?\))?(?:\[\])?\s*(?:using|,|;|$|collate)", sql, re.I) if why & 4 else []: typ[m.group(1).lower().strip()] += 1; ex.setdefault(m.group(1).lower().strip(), (r["repo"], f, sql[:200]))
    ty = collections.Counter(); pr = collections.defaultdict(set); st = collections.Counter()
    for r in use:
        for f in r["files"]:
            for e in f["events"]:
                if any(x["why"] & 4 for x in e["rewrites"]) and e.get("types"):
                    ks = {kind(o, n, e["using"]) for _, o, n in e["types"] if n}
                    ks = {k for k in ks if k != "same type again (USING expression)"} or ks
                    for k in ks: ty[k] += 1; pr[k].add(r["repo"])
                    if ks == {"timestamp to timestamptz(n): the (n) forces it"}: st["statements that would not rewrite without the (n), session in UTC"] += 1
    s |= {"type_changes": ty.most_common(), "type_change_projects": {k: len(v) for k, v in pr.items()}, "avoidable": st, "tools": tools, "counts": c, "projects": {k: len(v) for k, v in proj.items()}, "rewrite_target_types": typ.most_common(25), "examples": {k: ex[k] for k, _ in typ.most_common(12)}, "timezone_projects": diff,
          "failures": collections.Counter(re.sub(r'"[^"]*"', '"…"', r["failed"]["error"].split("\n")[0])[:90] for r in U if r["failed"]).most_common(30), "per_project": sorted(per, key=lambda p: -p["stars"])}
    return s


if __name__ == "__main__": print(json.dumps(main(*sys.argv[1:3]), indent=1))
