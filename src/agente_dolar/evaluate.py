"""Evaluación por ejecución (execution accuracy).

Para cada pregunta del golden set se ejecuta un SQL de referencia sobre la misma base,
y la respuesta del agente acierta si contiene ese número (con tolerancia).
Así el set sigue sirviendo aunque los datos se actualicen todos los días.

    python -m agente_dolar.evaluate run --out eval/results/v1.csv --min-accuracy 0.9
    python -m agente_dolar.evaluate compare eval/results/v1.csv eval/results/v2.csv
"""
from __future__ import annotations

import argparse
import csv
import math
import re
from pathlib import Path

from .agent import get_agent

NUMBER = re.compile(r"[-+]?\d{1,3}(?:\.\d{3})+(?:,\d+)?|[-+]?\d+\.\d+|[-+]?\d+(?:,\d+)?")
NO_DATA = re.compile(r"no tengo|no hay|sin datos|no dispongo|solo tengo", re.IGNORECASE)


def parse_numbers(text: str) -> list[float]:
    """Extrae números en formato argentino (1.234,56) o con punto decimal (1234.56)."""
    values = []
    for token in NUMBER.findall(text):
        if "," in token or re.fullmatch(r"[-+]?\d{1,3}(?:\.\d{3})+", token):
            token = token.replace(".", "").replace(",", ".")
        try:
            values.append(float(token))
        except ValueError:
            continue
    return values


def is_correct(row: dict, result: dict, db) -> tuple[bool, float | None]:
    if row["tipo"] == "sin_datos":
        return result["estado"] == "sin_datos" or bool(NO_DATA.search(result["respuesta"])), None
    reference = db.query(row["sql_referencia"])["filas"][0][0]
    found = parse_numbers(result["respuesta"])
    if row["tipo"] == "porcentaje":
        ok = any(abs(abs(v) - abs(reference)) <= 0.15 for v in found)
    else:
        ok = any(abs(v - reference) <= max(0.01, abs(reference) * 0.002) for v in found)
    return ok, reference


def wilson_interval(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = successes / n
    center = (p + z**2 / (2 * n)) / (1 + z**2 / n)
    half = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / (1 + z**2 / n)
    return (center - half, center + half)


def mcnemar_exact(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2**n)


def run_eval(golden: str, out: str) -> float:
    agent = get_agent()
    with open(golden, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    results = []
    for row in rows:
        result = agent.answer(row["pregunta"])
        ok, reference = is_correct(row, result, agent.db)
        results.append({"id": row["id"], "pregunta": row["pregunta"], "referencia": reference, "acierta": ok,
                        "estado": result["estado"], "tokens": result["tokens"], "respuesta": result["respuesta"]})
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    hits, n = sum(r["acierta"] for r in results), len(results)
    low, high = wilson_interval(hits, n)
    tokens = sum(r["tokens"] for r in results)
    print(f"Datos: {agent.db.fuente()}")
    print(f"Aciertos: {hits}/{n} = {hits / n:.0%}  (IC 95%: {low:.0%} a {high:.0%})  ·  tokens: {tokens}")
    for r in results:
        if not r["acierta"]:
            print(f"  Falla #{r['id']}: {r['pregunta']}  →  {r['respuesta'][:120]}")
    return hits / n


def compare(path_a: str, path_b: str) -> float:
    def load(path: str) -> dict[str, bool]:
        with open(path, encoding="utf-8") as f:
            return {r["id"]: r["acierta"] == "True" for r in csv.DictReader(f)}

    a, b = load(path_a), load(path_b)
    ids = sorted(set(a) & set(b), key=int)
    only_a = sum(a[i] and not b[i] for i in ids)
    only_b = sum(b[i] and not a[i] for i in ids)
    p = mcnemar_exact(only_a, only_b)
    print(f"A: {sum(a[i] for i in ids)}/{len(ids)}  B: {sum(b[i] for i in ids)}/{len(ids)}  "
          f"Solo A: {only_a}  Solo B: {only_b}  McNemar p = {p:.3f}")
    return p


def main() -> None:
    parser = argparse.ArgumentParser(prog="agente_dolar.evaluate")
    sub = parser.add_subparsers(dest="command", required=True)
    p_run = sub.add_parser("run")
    p_run.add_argument("--golden", default="eval/golden_set.csv")
    p_run.add_argument("--out", default="eval/results/actual.csv")
    p_run.add_argument("--min-accuracy", type=float, default=None)
    p_cmp = sub.add_parser("compare")
    p_cmp.add_argument("a")
    p_cmp.add_argument("b")
    args = parser.parse_args()
    if args.command == "compare":
        compare(args.a, args.b)
        return
    accuracy = run_eval(args.golden, args.out)
    if args.min_accuracy is not None:
        if accuracy < args.min_accuracy:
            print(f"GATE FALLIDO: {accuracy:.0%} < mínimo {args.min_accuracy:.0%}")
            raise SystemExit(1)
        print(f"Gate OK: {accuracy:.0%} >= mínimo {args.min_accuracy:.0%}")


if __name__ == "__main__":
    main()
