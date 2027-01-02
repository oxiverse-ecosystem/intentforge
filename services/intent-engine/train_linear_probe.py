"""Train the intent-engine's linear probe (softmax over Candle embeddings).

Training data: config/calibration_corpus.csv (query, expected). Embeddings are
fetched from the RUNNING intent-engine container's /embed endpoint, so the
probe is fit on exactly the representation the engine uses at inference time.

Usage:
    python train_linear_probe.py            # train + export config/intent_weights.json
    python train_linear_probe.py --dry-run  # train, print metrics, do not write
"""
import argparse
import csv
import json
import os
import subprocess
import sys
import urllib.parse

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
CORPUS = os.path.join(HERE, "config", "calibration_corpus.csv")
OUTPUT = os.path.join(HERE, "config", "intent_weights.json")
CONTAINER = os.environ.get("INTENT_ENGINE_CONTAINER", "if-dev-intent-engine")
LABELS = ["comparison", "fresh", "how-to", "informational", "local", "navigational", "technical", "transactional"]


def fetch_embedding(query: str) -> list[float]:
    enc = urllib.parse.quote(query, safe="")
    url = f"http://127.0.0.1:3005/embed?text={enc}"
    out = subprocess.run(
        ["docker", "exec", CONTAINER, "curl", "-s", "--max-time", "30", url],
        capture_output=True, text=True, timeout=60,
    )
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip() or "embed request failed")
    data = json.loads(out.stdout)
    return data["embedding"]


def load_dataset():
    rows = []
    with open(CORPUS, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            q = (r.get("query") or "").strip()
            y = (r.get("expected") or "").strip()
            if q and y in LABELS:
                rows.append((q, y))
    return rows


def softmax(z):
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def train(X, y_idx, n_classes, l2=1e-2, lr=0.5, epochs=400, seed=0):
    """Multinomial logistic regression trained with full-batch gradient descent."""
    rng = np.random.default_rng(seed)
    n, d = X.shape
    W = rng.normal(0, 0.01, (d, n_classes))
    b = np.zeros(n_classes)
    Y = np.eye(n_classes)[y_idx]
    for _ in range(epochs):
        P = softmax(X @ W + b)
        G = (P - Y) / n
        gradW = X.T @ G + l2 * W
        gradb = G.sum(axis=0)
        W -= lr * gradW
        b -= lr * gradb
    return W.T, b  # (n_classes, d), (n_classes,)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--l2", type=float, default=1e-3)
    ap.add_argument("--epochs", type=int, default=3000)
    ap.add_argument("--lr", type=float, default=1.0)
    args = ap.parse_args()

    rows = load_dataset()
    print(f"{len(rows)} training queries from {os.path.basename(CORPUS)}")
    queries = [q for q, _ in rows]
    y = [LABELS.index(lbl) for _, lbl in rows]

    cache_path = os.path.join(HERE, "config", ".embed_cache.json")
    cache = {}
    if os.path.exists(cache_path):
        try:
            cache = json.load(open(cache_path, encoding="utf-8"))
        except Exception:
            cache = {}
    missing = [q for q in queries if q not in cache]
    if missing:
        print(f"Fetching {len(missing)} embeddings from the running intent engine...")
        for q in missing:
            cache[q] = fetch_embedding(q)
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(cache, f)
    X = np.array([cache[q] for q in queries], dtype=np.float64)
    print(f"embeddings: {X.shape}")

    y_idx = np.array(y)
    W, b = train(X, y_idx, len(LABELS), l2=args.l2, lr=args.lr, epochs=args.epochs)

    P = softmax(X @ W.T + b)
    pred = P.argmax(axis=1)
    acc = (pred == y_idx).mean()
    print(f"train accuracy: {acc:.3f}")

    probes = [
        "wireless earbuds", "noise buds", "boat airdopes", "nike", "nike running shoes",
        "kurta", "jeans", "smartwatch", "gaming laptop", "rust ownership",
        "how to cook rice", "python web framework not django",
        "iphone vs pixel 9", "latest ai news this week",
    ]
    for q in probes:
        e = np.array(fetch_embedding(q), dtype=np.float64)
        p = softmax(e[None, :] @ W.T + b)[0]
        top = np.argsort(-p)[:2]
        print(f"  {q:<38} -> {LABELS[top[0]]:<14} {p[top[0]]:.2f}  (tx={p[LABELS.index('transactional')]:.2f})")

    if args.dry_run:
        print("dry run: not writing weights")
        return

    out = {
        "_description": "IntentForge v2 - Linear Probe Weights (trained on Candle embeddings)",
        "_version": 3,
        "labels": LABELS,
        "weights": W.tolist(),
        "bias": b.tolist(),
        "temperature": 0.5,
        "confidence": {"base": 0.25, "margin_multiplier": 1.0},
    }
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(f"weights exported to {OUTPUT}")


if __name__ == "__main__":
    main()
