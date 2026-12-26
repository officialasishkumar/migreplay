-- the same column, asked for in two ways, on five million rows.   psql -f cost.sql   (PostgreSQL 19)
\set ON_ERROR_STOP on
drop database if exists cost; create database cost; \c cost
set timezone = 'UTC';
create type st as enum ('new', 'paid', 'sent', 'gone'); create type st2 as enum ('new', 'paid', 'sent');
create table orders (id int primary key, created timestamp(3) not null, status st not null, code varchar(20), qty int not null, note text);
insert into orders select i, timestamp '2024-01-01' + i * interval '3 seconds', (array['new','paid','sent']::st[])[1 + i % 3], 'C' || i, i % 50, 'a note about order ' || i from generate_series(1, 5000000) i;
create index on orders (created); create index on orders (status); vacuum analyze orders; checkpoint;
select pg_size_pretty(pg_table_size('orders')) as "table", pg_size_pretty(pg_indexes_size('orders')) as indexes;
create function pg_temp.t(what text, q text) returns text language plpgsql as $$
declare a oid; b oid; s timestamptz := clock_timestamp(); r text;
begin select relfilenode into a from pg_class where relname = 'orders'; begin execute q; select relfilenode into b from pg_class where relname = 'orders'; r := format('%s ms, %s | %s | %s', lpad(round(extract(epoch from clock_timestamp() - s) * 1000)::text, 7), case when a = b then 'no rewrite' else 'REWRITE   ' end, what, q); raise exception 'undo'; exception when raise_exception then null; end; return r; end $$;
\t on
checkpoint; select pg_temp.t('timestamptz(3)', 'alter table orders alter created type timestamptz(3)');
checkpoint; select pg_temp.t('timestamptz, USING', 'alter table orders alter created type timestamptz using created at time zone ''UTC''');
checkpoint; select pg_temp.t('timestamptz, plain', 'alter table orders alter created type timestamptz');
checkpoint; select pg_temp.t('enum: drop a value', 'alter table orders alter status type st2 using status::text::st2');
checkpoint; select pg_temp.t('enum: check instead', 'alter table orders add constraint no_gone check (status <> ''gone'') not valid');
checkpoint; select pg_temp.t('int to bigint', 'alter table orders alter id type bigint');
checkpoint; select pg_temp.t('text to varchar(255)', 'alter table orders alter note type varchar(255)');
checkpoint; select pg_temp.t('text: check instead', 'alter table orders add constraint short check (length(note) <= 255) not valid');
checkpoint; select pg_temp.t('volatile default', 'alter table orders add ref uuid default gen_random_uuid()');
checkpoint; select pg_temp.t('uuid, no default', 'alter table orders add ref uuid');
checkpoint; select pg_temp.t('index, plain (blocks writes)', 'create index on orders (qty)');
set timezone = 'Asia/Kolkata';
checkpoint; select pg_temp.t('timestamptz, plain, session not UTC', 'alter table orders alter created type timestamptz');
set timezone = 'UTC'; drop index orders_created_idx;
checkpoint; select pg_temp.t('timestamptz, plain, no index on it', 'alter table orders alter created type timestamptz');
\c postgres
drop database cost;
