"""NLI-модель — кросс-энкодер логического вывода (SPEC_tags.md §8.1): мультиязычная, 3 класса, обучена на XNLI.

Направление всегда (посылка, гипотеза): P_ent(A, B) — вероятность того, что из A следует B;
P_con(A, B) — вероятность противоречия. Модель по умолчанию — mDeBERTa-v3-base, дообученная на MNLI+XNLI:
многоязычный кросс-энкодер того семейства, что рекомендует SPEC_tags.md §8.1.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass

DEFAULT_MODEL = "MoritzLaurer/mDeBERTa-v3-base-mnli-xnli"


@dataclass
class NliStats:
    calls: int = 0          # число forward-проходов (батчей)
    pairs: int = 0          # число пар (посылка, гипотеза)
    seconds: float = 0.0


class NliScorer:
    name = DEFAULT_MODEL

    def __init__(self, model: str = DEFAULT_MODEL, device: str | None = None, batch_size: int = 16):
        self.model_name = model
        self.batch_size = batch_size
        self._device_pref = device
        self._tok = None
        self._model = None
        self._ent_idx: int | None = None
        self._con_idx: int | None = None
        self.stats = NliStats()
        self._lock = threading.Lock()         # torch-модель — общий процесс-синглтон, forward не потокобезопасен (MPS/segfault)

    def _ensure(self) -> None:
        if self._model is not None:
            return
        with self._lock:
            if self._model is not None:        # двойная проверка: гонка потоков при первой загрузке
                return
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer

            self._tok = AutoTokenizer.from_pretrained(self.model_name)
            model = AutoModelForSequenceClassification.from_pretrained(self.model_name)
            # CPU по умолчанию: тот же выбор, что и у остальных локальных моделей репозитория (README —
            # "CPU, без бюджета"), и устойчивее под конкурентной нагрузкой из ThreadPoolExecutor, чем MPS
            # (на Apple Silicon параллельные forward-проходы на MPS из разных потоков нестабильны).
            device = self._device_pref or "cpu"
            model.to(device)
            model.eval()
            self._device = device
            id2label = {int(k): v.lower() for k, v in model.config.id2label.items()}
            self._ent_idx = next(i for i, l in id2label.items() if "entail" in l)
            self._con_idx = next(i for i, l in id2label.items() if "contrad" in l)
            self._model = model

    def _forward(self, pairs: list[tuple[str, str]]):
        import torch

        self._ensure()
        premises = [p for p, _ in pairs]
        hyps = [h for _, h in pairs]
        enc = self._tok(premises, hyps, return_tensors="pt", padding=True, truncation=True, max_length=512)
        enc = {k: v.to(self._device) for k, v in enc.items()}
        with torch.no_grad():
            logits = self._model(**enc).logits
        probs = torch.softmax(logits, dim=-1).cpu().numpy()
        return probs

    def scores(self, pairs: list[tuple[str, str]]) -> list[tuple[float, float]]:
        """P_ent, P_con для каждой пары (посылка, гипотеза). Батчируется по self.batch_size."""
        if not pairs:
            return []
        self._ensure()
        out: list[tuple[float, float]] = []
        with self._lock:
            for i in range(0, len(pairs), self.batch_size):
                batch = pairs[i : i + self.batch_size]
                t0 = time.perf_counter()
                probs = self._forward(batch)
                self.stats.calls += 1
                self.stats.pairs += len(batch)
                self.stats.seconds += time.perf_counter() - t0
                for row in probs:
                    out.append((float(row[self._ent_idx]), float(row[self._con_idx])))
        return out

    def p_ent(self, premise: str, hypothesis: str) -> float:
        return self.scores([(premise, hypothesis)])[0][0]

    def p_con(self, premise: str, hypothesis: str) -> float:
        return self.scores([(premise, hypothesis)])[0][1]


_SHARED: dict[tuple[str, str | None], "NliScorer"] = {}


def get_shared_nli(model: str = DEFAULT_MODEL, device: str | None = None) -> "NliScorer":
    """Процесс-синглтон: см. embed.get_shared_embedder — та же причина (одна копия модели на процесс)."""
    key = (model, device)
    if key not in _SHARED:
        _SHARED[key] = NliScorer(model, device)
    return _SHARED[key]
