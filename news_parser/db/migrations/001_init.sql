-- Схема news_parser (SPEC §12). {{EMBEDDING_DIM}} подставляется из embeddings.dim при применении миграции.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE sources (
  id                text PRIMARY KEY,
  name              text NOT NULL,
  description       text,
  homepage          text NOT NULL,
  rss               text,
  type              text NOT NULL,          -- news_agency | media | regulator | company_disclosure | alfa_analytics
  trust             real NOT NULL,
  lang              text NOT NULL DEFAULT 'ru',
  poll_interval_min int NOT NULL,
  enabled           boolean NOT NULL DEFAULT true,
  extractor_config  jsonb NOT NULL DEFAULT '{}',   -- discovery_method, найденные rss/sitemap, url_templates
  http_cache        jsonb NOT NULL DEFAULT '{}',   -- etag / last_modified по URL
  last_polled_at    timestamptz,
  last_ok_at        timestamptz,
  last_error        text
);

CREATE TABLE raw_pages (
  id           bigserial PRIMARY KEY,
  url          text NOT NULL,
  fetched_at   timestamptz NOT NULL DEFAULT now(),
  status_code  int,
  headers      jsonb,
  content_type text,                         -- text/html | text/markdown
  html_gz      bytea                         -- gzip исходника
);

CREATE TABLE articles (
  id                  bigserial PRIMARY KEY,
  source_id           text NOT NULL REFERENCES sources(id),
  url                 text NOT NULL,
  url_canonical       text NOT NULL UNIQUE,
  discovery_method    text,                  -- rss | sitemap | homepage_heuristic | file
  rubric              text,
  feed_title          text,                  -- заголовок из ленты, до скачивания
  published_at        timestamptz,
  published_at_source text,                  -- jsonld | og | trafilatura | feed | file | unknown
  fetched_at          timestamptz,
  raw_page_id         bigint REFERENCES raw_pages(id),
  title               text,
  description         text,
  meta_json           jsonb,                 -- JSON-LD/OG как есть
  text                text,
  paragraphs          jsonb,
  extraction_method   text,                  -- trafilatura | llm_fallback | markdown
  content_hash        text,
  prefilter_score     real,
  filter_reason       text,
  header_json         jsonb,
  business_relevance  real,                  -- копия из header для индексов и фильтров
  event_type          text,                  -- копия из header
  embedding           vector({{EMBEDDING_DIM}}),
  header_quotes_total int NOT NULL DEFAULT 0,
  header_quote_misses int NOT NULL DEFAULT 0,
  body_quotes_total   int NOT NULL DEFAULT 0,
  body_quote_misses   int NOT NULL DEFAULT 0,
  status              text NOT NULL,         -- см. SPEC §12.2
  error               text,
  attempts            int NOT NULL DEFAULT 0,
  duplicate_of        bigint REFERENCES articles(id),
  event_id            bigint,                -- заполнится при кластеризации (позже)
  created_at          timestamptz NOT NULL DEFAULT now(),
  updated_at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON articles (status);
CREATE INDEX ON articles (published_at DESC);
CREATE INDEX ON articles (content_hash);
CREATE INDEX ON articles (source_id);
CREATE INDEX ON articles USING gin (header_json jsonb_path_ops);

CREATE TABLE events (                          -- создаётся сейчас, заполняется позже (SPEC §19)
  id                 bigserial PRIMARY KEY,
  primary_article_id bigint REFERENCES articles(id),
  first_seen_at      timestamptz,
  n_sources          int,
  summary            text,
  header_json        jsonb,
  embedding          vector({{EMBEDDING_DIM}})
);
ALTER TABLE articles ADD CONSTRAINT fk_event FOREIGN KEY (event_id) REFERENCES events(id);

CREATE TABLE chunks (
  id          bigserial PRIMARY KEY,
  article_id  bigint NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
  idx         int NOT NULL,
  text        text NOT NULL,
  n_tokens    int,
  embedding   vector({{EMBEDDING_DIM}}),
  UNIQUE (article_id, idx)
);

CREATE TABLE facts (
  id          bigserial PRIMARY KEY,
  article_id  bigint NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
  chunk_id    bigint REFERENCES chunks(id) ON DELETE SET NULL,
  text        text NOT NULL,
  quote       text NOT NULL,
  kind        text NOT NULL,                 -- fact | forecast | opinion
  confidence  real
);
CREATE INDEX ON facts (article_id);

CREATE TABLE numbers (
  id          bigserial PRIMARY KEY,
  article_id  bigint NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
  chunk_id    bigint REFERENCES chunks(id) ON DELETE SET NULL,
  metric      text NOT NULL,
  value       double precision NOT NULL,
  unit        text,
  date        date,
  period      text,
  quote       text NOT NULL
);
CREATE INDEX ON numbers (article_id);

CREATE TABLE llm_calls (
  id            bigserial PRIMARY KEY,
  ts            timestamptz NOT NULL DEFAULT now(),
  stage         text NOT NULL,
  article_id    bigint REFERENCES articles(id) ON DELETE SET NULL,
  model_role    text NOT NULL,               -- fast | strong | embedding
  model         text NOT NULL,
  prompt_name   text NOT NULL,
  tokens_in     int,
  tokens_out    int,
  cost_rub      real,
  latency_ms    int,
  ok            boolean NOT NULL,
  error         text
);
CREATE INDEX ON llm_calls (ts);
