-- Локальные эмбеддинги (multilingual-e5-base, 768): привести колонки к embeddings.dim.
-- До этой миграции эмбеддинги не считались (на LLM API нет /embeddings) — колонки пустые; после неё
-- векторы досчитываются командой `python -m news_parser embed`.
ALTER TABLE articles ALTER COLUMN embedding TYPE vector({{EMBEDDING_DIM}}) USING NULL;
ALTER TABLE events   ALTER COLUMN embedding TYPE vector({{EMBEDDING_DIM}}) USING NULL;
ALTER TABLE chunks   ALTER COLUMN embedding TYPE vector({{EMBEDDING_DIM}}) USING NULL;
