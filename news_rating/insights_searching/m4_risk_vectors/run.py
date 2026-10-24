"""M4. Векторы факторов риска: пары отбираются арифметикой над векторами, LLM только проверяет и формулирует.
effect(s, f) = sens(компания, f) × shock(сюжет, f); отрицательный — удар, положительный — выигрыш.
Кандидат-пара (A, B): оба сюжета заметно задевают компанию (|effect| ≥ τ), доминирующие факторы РАЗНЫЕ (иначе это «давление по
фактору», а не пара); тип по знакам: удар+удар (ножницы), удар+выигрыш (компенсация/возможность), выигрыш+выигрыш (слабее).
Ранг = min(|effA|, |effB|) × (1 + разнообразие факторов) × вес типа. Топ-8 → проверка strong."""
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations

from common.factors import FACTORS
from common.runner import main
from common.verify import verify_pair

NAME = "m4_risk_vectors"
TAU, TOP = 0.10, 8
TYPE_W = {"harm+harm": 1.0, "harm+gain": 1.0, "gain+gain": 0.6}


def effects(b, shock):
    """{factor: effect} для сюжета; sens × shock."""
    return {f: b["sens"][f]["value"] * r["shock"] for f, r in shock.items() if f in b["sens"] and b["sens"][f]["value"] != 0}


def describe(b, shock):
    return "; ".join(f"{f} ({FACTORS[f][0]}): {e:+.2f}" for f, e in sorted(effects(b, shock).items(), key=lambda x: -abs(x[1])))


def candidates(b, stories, enriched):
    eff = {s["id"]: effects(b, enriched.get(s["id"], {}).get("shock", {})) for s in stories}
    active = {sid: e for sid, e in eff.items() if e and max(abs(v) for v in e.values()) >= TAU}
    out = []
    for a, c in combinations(sorted(active), 2):
        ea, ec = active[a], active[c]
        fa, fc = max(ea, key=lambda f: abs(ea[f])), max(ec, key=lambda f: abs(ec[f]))
        if set(f for f in ea if abs(ea[f]) >= TAU) == set(f for f in ec if abs(ec[f]) >= TAU) or fa == fc:
            continue   # давление по одному фактору — не пара
        sa, sc = ea[fa], ec[fc]
        typ = "harm+harm" if sa < 0 and sc < 0 else "gain+gain" if sa > 0 and sc > 0 else "harm+gain"
        diversity = 1.0 if fa.split(".")[0] != fc.split(".")[0] else 0.5
        score = min(abs(sa), abs(sc)) * (1 + diversity) * TYPE_W[typ]
        out.append((score, typ, a, c, fa, fc))
    return sorted(out, key=lambda r: -r[0]), eff


def find_pairs(llm, b, stories, enriched, trace):
    by_id = {s["id"]: s for s in stories}
    ranked, eff = candidates(b, stories, enriched)
    trace["effects"] = {k: {f: round(v, 2) for f, v in e.items()} for k, e in eff.items() if e}
    trace["candidates"] = [[round(r[0], 3), *r[1:]] for r in ranked[:25]]
    trace["n_candidates"] = len(ranked)

    def verify(r):
        _, typ, a, c, fa, fc = r
        hint = (f"векторный отбор: {typ}. A: {describe(b, enriched[a]['shock'])}. B: {describe(b, enriched[c]['shock'])}. "
                "Значения effect = уязвимость компании × сдвиг фактора; минус — удар, плюс — выигрыш.")
        return verify_pair(llm, "strong", b, by_id[a], by_id[c], hint, by_id, NAME, with_sens=True, tag="m4_verify")

    with ThreadPoolExecutor(4) as ex:
        res = [p for p in ex.map(verify, ranked[:TOP]) if p]
    return sorted(res, key=lambda p: -p["confidence"])[:5]


if __name__ == "__main__":
    main(NAME, find_pairs)
