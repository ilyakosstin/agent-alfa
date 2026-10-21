# Архитектура news_parser

```mermaid
flowchart TB
    subgraph worker["worker (python -m news_parser run) — один поток"]
        direction TB
        LOOP[главный цикл<br/>tick_sec] --> DISC[discovery due-источников]
        LOOP --> QUEUE[process_queue:<br/>fetch → extract → filter → header → body]
        BUD{{бюджет LLM<br/>llm_calls за сутки МСК}} -.-> QUEUE
    end

    subgraph ext["Внешнее"]
        SITES[(Сайты СМИ и регуляторов)]
        LLMAPI[(LLM API кейса<br/>Gemma 4 / GLM-5.3)]
        MD[(Markdown аналитики<br/>Альфа-Банка)]
    end

    DISC -->|robots, rate limit,<br/>conditional GET| SITES
    QUEUE -->|fetch| SITES
    QUEUE -->|JSON без tools| LLMAPI
    MD -->|ingest-alfa| QUEUE

    subgraph pg["PostgreSQL 16 + pgvector"]
        T1[sources] --- T2[articles] --- T3[raw_pages]
        T2 --- T4[chunks] --- T5[facts] --- T6[numbers]
        T7[llm_calls]
    end
    worker --> pg

    API[api: FastAPI read-only] --> pg
    DASH[dashboard: $mol] --> API
    RANK[ранжирование и интерпретация<br/>другие модули] --> pg
```

Конфигурация — только файлы: `config/*.yaml`, `prompts/*.md`, `.env`. Код их читает и ничего не хардкодит.
