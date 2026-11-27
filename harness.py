"""DeepLogTrace Phase 0 evaluation harness (skeleton).

Compares anomaly backends on labeled time windows. Pure stdlib so it runs anywhere.

Input: JSONL, one window per line, in chronological order:
  {"window_id": "w0001", "start": "2026-11-01T00:00:00", "counts": {"T12": 5, "T7": 1}, "label": 0}
  label: 0 = normal, 1 = anomalous

Usage:
  python harness.py --data windows.jsonl --backend baseline --train-frac 0.5
  python harness.py --selftest
"""
from __future__ import annotations

import argparse
import json
import math
import random
from abc import ABC, abstractmethod
from collections import defaultdict
from dataclasses import dataclass


# ── Data ──────────────────────────────────────────────
@dataclass
class Window:
    window_id: str
    start: str
    counts: dict[str, int]
    label: int


def load_windows(path: str) -> list[Window]:
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                d = json.loads(line)
                out.append(Window(d["window_id"], d["start"], d["counts"], int(d["label"])))
    return out


# ── Backends (register new ones in BACKENDS) ──────────
class Backend(ABC):
    @abstractmethod
    def fit(self, normal_windows: list[Window]) -> None: ...

    @abstractmethod
    def score(self, w: Window) -> float:
        """Higher = more anomalous."""


class ZScoreBaseline(Backend):
    """Per-template count z-score + new-template penalty. Score = max over templates."""

    def __init__(self, new_template_score: float = 10.0):
        self.mean: dict[str, float] = {}
        self.std: dict[str, float] = {}
        self.new_template_score = new_template_score

    def fit(self, normal_windows: list[Window]) -> None:
        n = len(normal_windows)
        if n == 0:
            raise ValueError("No normal windows to fit on")
        seen = set().union(*(w.counts.keys() for w in normal_windows))
        for t in seen:
            vals = [w.counts.get(t, 0) for w in normal_windows]
            m = sum(vals) / n
            var = sum((v - m) ** 2 for v in vals) / n
            self.mean[t] = m
            self.std[t] = max(math.sqrt(var), 1.0)  # floor avoids div-by-~0 on rare templates

    def score(self, w: Window) -> float:
        best = 0.0
        for t, c in w.counts.items():
            if t not in self.mean:
                best = max(best, self.new_template_score)  # never-seen template
            else:
                best = max(best, abs(c - self.mean[t]) / self.std[t])
        return best


BACKENDS: dict[str, type[Backend]] = {"baseline": ZScoreBaseline}
# Later: BACKENDS["lstm"] = LSTMBackend  (gated by anomaly.backend config)


# ── Metrics ───────────────────────────────────────────
def prf(labels: list[int], preds: list[int]) -> tuple[float, float, float]:
    tp = sum(1 for l, p in zip(labels, preds) if l and p)
    fp = sum(1 for l, p in zip(labels, preds) if not l and p)
    fn = sum(1 for l, p in zip(labels, preds) if l and not p)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return prec, rec, f1


def evaluate(backend: Backend, test: list[Window], windows_per_day: float, fp_budget_per_day: float):
    scores = [backend.score(w) for w in test]
    labels = [w.label for w in test]
    thresholds = sorted(set(scores))
    rows = []
    for th in thresholds:
        preds = [1 if s >= th else 0 for s in scores]
        p, r, f1 = prf(labels, preds)
        fps = sum(1 for l, pr in zip(labels, preds) if not l and pr)
        days = len(test) / windows_per_day if windows_per_day else 1.0
        fp_per_day = fps / days if days else float(fps)
        rows.append({"threshold": th, "precision": p, "recall": r, "f1": f1, "fp_per_day": fp_per_day})
    best_f1 = max(rows, key=lambda r: r["f1"]) if rows else None
    within_budget = [r for r in rows if r["fp_per_day"] <= fp_budget_per_day]
    best_in_budget = max(within_budget, key=lambda r: r["recall"]) if within_budget else None
    return best_f1, best_in_budget


# ── Runner ────────────────────────────────────────────
def run(windows: list[Window], backend_name: str, train_frac: float, windows_per_day: float, fp_budget: float):
    if backend_name not in BACKENDS:
        raise SystemExit(f"Unknown backend '{backend_name}'. Available: {', '.join(BACKENDS)}")
    split = int(len(windows) * train_frac)  # chronological split, no shuffling (avoids leakage)
    train = [w for w in windows[:split] if w.label == 0]
    test = windows[split:]
    if not any(w.label for w in test):
        print("WARNING: no anomalous windows in test split; recall is meaningless.")
    backend = BACKENDS[backend_name]()
    backend.fit(train)
    best_f1, best_budget = evaluate(backend, test, windows_per_day, fp_budget)

    print(f"[backend]  {backend_name}")
    print(f"[data]     train(normal)={len(train)}  test={len(test)}  test_anomalies={sum(w.label for w in test)}")
    if best_f1:
        print(f"[best-F1]  th={best_f1['threshold']:.2f} P={best_f1['precision']:.3f} "
              f"R={best_f1['recall']:.3f} F1={best_f1['f1']:.3f} FP/day={best_f1['fp_per_day']:.2f}")
    if best_budget:
        print(f"[in-budget] FP/day<={fp_budget}: th={best_budget['threshold']:.2f} "
              f"P={best_budget['precision']:.3f} R={best_budget['recall']:.3f} FP/day={best_budget['fp_per_day']:.2f}")
    else:
        print(f"[in-budget] no threshold meets FP/day<={fp_budget}")


# ── Self-test with synthetic data ─────────────────────
def synthetic(n: int = 400, seed: int = 7) -> list[Window]:
    rng = random.Random(seed)
    out = []
    for i in range(n):
        counts = {"T1": max(0, int(rng.gauss(20, 3))), "T2": max(0, int(rng.gauss(5, 1.5))), "T3": rng.choice([0, 1, 2])}
        label = 0
        if i > n // 2 and rng.random() < 0.08:  # anomalies only in the test half
            label = 1
            if rng.random() < 0.5:
                counts["T1"] *= 4            # rate spike
            else:
                counts["T99"] = rng.randint(3, 10)  # new template
        out.append(Window(f"w{i:04d}", f"2026-11-01T00:{i % 60:02d}:00", counts, label))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="DeepLogTrace anomaly backend evaluation")
    ap.add_argument("--data", help="JSONL of labeled windows")
    ap.add_argument("--backend", default="baseline")
    ap.add_argument("--train-frac", type=float, default=0.5)
    ap.add_argument("--windows-per-day", type=float, default=288.0, help="288 = 5-minute windows")
    ap.add_argument("--fp-budget", type=float, default=5.0, help="max false positives per day")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        windows = synthetic()
    elif a.data:
        windows = load_windows(a.data)
    else:
        ap.error("provide --data or --selftest")
    run(windows, a.backend, a.train_frac, a.windows_per_day, a.fp_budget)


if __name__ == "__main__":
    main()
