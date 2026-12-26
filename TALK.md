# Proposed for pgDay Paris 2027 (Paris, 18 March 2027), talk, 45 minutes, English

Speakers: Asish Kumar, Akash Kumar. Track: App Developer. Level: Intermediate.

## Title
We Replayed 16,431 Migrations and Wrote Down Every Lock

## Abstract
Your migration ran in 40 milliseconds on your laptop. In production the same file held a lock on the orders table for half a minute, and nobody could buy anything. Which lines did that?

There are good lists of dangerous `ALTER TABLE` forms. We wanted to know which of them people really ship. So we took the migration files of popular open source applications that use plain SQL (Cal.diy, Mattermost, Langfuse, Lemmy, Coder, Vaultwarden, Harbor and many more), started an empty PostgreSQL 19, and applied every project's history from the first file to the last. Before each commit we asked `pg_locks` what was locked, and an event trigger told us each time PostgreSQL rewrote a table.

113 projects, 16,431 migration files, 77,187 statements. What we saw:

- 83 of the 113 projects rewrote an existing table at least once, 689 rewrites in total.
- The most common reason is not a famous one. It's moving a column to another enum type, most often a new version of the enum it already had.
- 104 projects created an index on an existing table without `CONCURRENTLY`, so nobody could write to that table while it was built.
- In five projects we found 77 statements that rewrote a table only because of how they were written. Going from `timestamp(3)` to `timestamptz(3)` copies every row. Leave out the `(3)`, run it in a session set to UTC, and the table stays where it is. Same data, three characters less.

In the talk we'll go through the most common cases one at a time. For each you'll see the statement as people write it, what it locks and for how long on a table of a few million rows, and what to write instead. Some have a cheap version. Some don't, and then we'll talk about doing it in steps. We'll also look at what happens when one file touches many tables, because locks are kept until the end of the transaction. 77 of the 113 projects have a migration that locks five or more existing tables at the same time.

At the end we'll show how to do this with your own migrations. It takes an empty database, one event trigger and one query on `pg_locks`, and it fits in a CI job.

You should have written a migration before. You don't need to know the lock table by heart. We don't either.
