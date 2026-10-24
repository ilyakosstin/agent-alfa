-- Сюжеты (модуль ../news_rating): событие news_parser (events) + карточка сюжета и анализ влияния.
-- story_json — модель Story целиком (карточка, вектор факторов риска, адресат-теги, инсайты); остальные поля — для фильтров и индексов.
ALTER TABLE events ADD COLUMN story_id text;
ALTER TABLE events ADD COLUMN story_json jsonb;
ALTER TABLE events ADD COLUMN card_version int NOT NULL DEFAULT 0;
ALTER TABLE events ADD COLUMN analyzed_version int;
ALTER TABLE events ADD COLUMN story_status text;
ALTER TABLE events ADD COLUMN story_updated_at timestamptz;
CREATE UNIQUE INDEX events_story_id_idx ON events (story_id);
CREATE INDEX events_story_updated_idx ON events (story_updated_at DESC) WHERE story_json IS NOT NULL;
