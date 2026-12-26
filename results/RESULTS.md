# Results

PostgreSQL 19, 27 December 2026. We looked at 6,151 of the most-starred repositories (TypeScript, Go, Rust, JavaScript, and the topics postgresql, self-hosted and saas). 138 have at least ten plain SQL migration files for PostgreSQL (Prisma, Drizzle, diesel or numbered `.up.sql` files).

104 replay from start to end, 9 more stop after ten or more files and count up to that point, 25 fail early and don't count. That leaves 113 projects, 16,431 files and 77,187 statements.

- 83 projects rewrite an existing table at least once: 689 rewrites, 604 of them through a type change.
- Type changes that rewrite: 163 to an enum or domain (97 of them from one version of an enum to the next), 82 from text or varchar to a shorter varchar, 77 from timestamp to timestamptz, 74 to a bigger integer, 45 to json or jsonb.
- The 77 timestamp changes come from five projects. All would have kept the table with plain `timestamptz` in a session set to UTC: 37 ask for a precision, `timestamptz(3)`, and 40 use `USING ... AT TIME ZONE 'UTC'`.
- With the session in Asia/Kolkata instead of UTC, 13 more statements in 3 projects rewrite.
- 104 projects create an index on an existing table without CONCURRENTLY (3,260 statements). 94 add a foreign key without NOT VALID (4,575). 77 have a file that locks five or more existing tables.
- 30 rewrites picked at random and read by hand: all correct.

## What it costs

Five million rows (444 MB, two indexes), data directory in memory, so a real disk will be slower. Each line is one statement, rolled back afterwards. Full output in `cost.txt`.

| change of a column | time | table rewritten |
|---|---|---|
| `timestamp(3)` to `timestamptz(3)` | 17.7 s | yes |
| same, to `timestamptz` with `USING ... AT TIME ZONE 'UTC'` | 17.9 s | yes |
| same, to plain `timestamptz`, session in UTC, column has an index | 2.0 s | no |
| same, column has no index | 1 ms | no |
| same, session not in UTC | 8.4 s | yes |
| enum to a new enum | 8.5 s | yes |
| `int` to `bigint` | 8.7 s | yes |
| `text` to `varchar(255)` | 8.4 s | yes |
| a check constraint with NOT VALID instead of the last one | 3 ms | no |

What it can't show: an empty database says what would be locked, not how big the table was. A migration from a project's first week probably hurt nobody.
