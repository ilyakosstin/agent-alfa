-- Заявки на разбор URL через API (POST /api/v1/parse): статья с priority > 0 обрабатывается worker-ом вне очереди,
-- без фильтра «не про бизнес», отсечки по возрасту и порога релевантности для body.

ALTER TABLE articles ADD COLUMN priority int NOT NULL DEFAULT 0;
ALTER TABLE articles ADD COLUMN requested_at timestamptz;
CREATE INDEX articles_requested_idx ON articles (requested_at) WHERE priority > 0;
