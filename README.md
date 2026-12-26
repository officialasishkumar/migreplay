# migreplay

Replay a project's SQL migrations on an empty PostgreSQL and list every lock and table rewrite.

Each file runs in one transaction, from the first migration to the last, except statements that can't run inside one. Before the commit, `pg_locks` shows which tables that existed before the file are locked. A `table_rewrite` event trigger reports each rewrite and its reason. SQL from the internet runs only in containers on a private network.

```
PYTHONPATH=src python3 -m migreplay.fetch      # migration files of the most-starred repositories
PYTHONPATH=src python3 -m migreplay.run DIR OUT.jsonl UTC
PYTHONPATH=src python3 src/migreplay/summary.py utc.jsonl ist.jsonl > results/summary.json
psql -f experiment/cost.sql
```

Results: [results/RESULTS.md](results/RESULTS.md). Tests: `PGTEST='host=... user=postgres' PYTHONPATH=src python3 -m pytest tests`.

MIT licence.
