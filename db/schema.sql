-- Every table that holds source-derived facts carries the source publication date,
-- so any query can be run "as of" a date without reading later documents.

create table if not exists documents (
  doc_id      text primary key,
  source      text not null,
  country     text not null,
  title       text not null,
  url         text,
  published   date not null,
  path        text not null,
  sha256      text not null,
  license     text
);

create table if not exists pages (
  doc_id   text references documents(doc_id),
  page_no  int not null,
  text     text not null,
  primary key (doc_id, page_no)
);

-- World Bank International Debt Statistics, one row per country, creditor, series, year, vintage.
create table if not exists ids_series (
  country       text not null,
  creditor_code text not null,
  creditor      text not null,
  series        text not null,
  year          int  not null,
  value         double precision,
  vintage       text not null,
  published     date not null,
  primary key (country, creditor_code, series, year, vintage)
);

create table if not exists liabilities (
  liability_id      text primary key,
  source            text not null,
  doc_id            text,
  page_no           int,
  country           text not null,
  published         date not null,
  creditor_raw      text not null,
  creditor_norm     text,
  creditor_type     text,
  instrument        text,
  project           text,
  currency          text,
  committed         double precision,
  disbursed         double precision,
  outstanding       double precision,
  amount_usd        double precision,
  as_of             date,
  commitment_date   date,
  maturity_date     date,
  interest_rate     text,
  collateral        text,
  guarantee         text,
  governing_law     text,
  cac               text,
  contingent        text,
  preferred_creditor boolean,
  state_company     boolean,
  quote             text
);

create table if not exists match_clusters (
  liability_id text references liabilities(liability_id),
  cluster_id   text not null,
  match_prob   double precision,
  primary key (liability_id)
);

create table if not exists flags (
  flag_id     text primary key,
  country     text not null,
  as_of       date not null,
  kind        text not null,
  subject     text not null,
  amount_usd  double precision,
  confidence  double precision,
  evidence    jsonb not null
);

create table if not exists reviews (
  review_id   serial primary key,
  item_kind   text not null,
  item_id     text not null,
  decision    text not null check (decision in ('accept', 'reject')),
  note        text,
  created_at  timestamptz default now()
);
