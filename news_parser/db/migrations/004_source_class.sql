-- Класс достоверности источника (config/source_classes.yaml): 1–9 или alfa. trust — достоверность класса,
-- используется только для порога sources.min_trust.
ALTER TABLE sources ADD COLUMN IF NOT EXISTS credibility_class text;
