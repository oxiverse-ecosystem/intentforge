"""Train the binary commercial-intent probe (softmax-free logistic over the
same Candle embeddings the intent engine uses).

Positive class: `transactional` queries in config/calibration_corpus.csv
(purchase/ordering/product queries). Negative class: every other intent.
```
python train_commercial_probe.py            # write config/commercial_probe.json
python train_commercial_probe.py --dry-run
```
Requires an embedding cache (config/.embed_cache.json) produced by
train_linear_probe.py, or a running intent-engine container on port 3005.
"""
import argparse
import csv
import json
import os
import subprocess
import urllib.parse

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
CORPUS = os.path.join(HERE, "config", "calibration_corpus.csv")
CACHE = os.path.join(HERE, "config", ".embed_cache.json")
OUTPUT = os.path.join(HERE, "config", "commercial_probe.json")
CONTAINER = os.environ.get("INTENT_ENGINE_CONTAINER", "if-dev-intent-engine")
THRESHOLD = 0.55


def fetch_embedding(query: str) -> list[float]:
    enc = urllib.parse.quote(query, safe="")
    url = f"http://127.0.0.1:3005/embed?text={enc}"
    out = subprocess.run(
        ["docker", "exec", CONTAINER, "curl", "-s", "--max-time", "30", url],
        capture_output=True, text=True, timeout=60,
    )
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip() or "embed request failed")
    return json.loads(out.stdout)["embedding"]


def load_embeddings(queries):
    cache = {}
    if os.path.exists(CACHE):
        try:
            cache = json.load(open(CACHE, encoding="utf-8"))
        except Exception:
            cache = {}
    missing = [q for q in queries if q not in cache]
    for q in missing:
        cache[q] = fetch_embedding(q)
    if missing:
        json.dump(cache, open(CACHE, "w", encoding="utf-8"))
    return np.array([cache[q] for q in queries], dtype=np.float64)


def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-z))


def train(X, y, l2=1e-4, epochs=5000, lr=0.5):
    n, d = X.shape
    w = np.zeros(d)
    b = 0.0
    for _ in range(epochs):
        p = sigmoid(X @ w + b)
        g = (p - y) / n
        w -= lr * (X.T @ g + l2 * w)
        b -= lr * g.sum()
    return w, b


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    rows = [(r["query"].strip(), r["expected"].strip()) for r in csv.DictReader(open(CORPUS, encoding="utf-8"))]
    queries = [q for q, _ in rows]
    y = np.array([1 if lbl == "transactional" else 0 for _, lbl in rows])
    X = load_embeddings(queries)

    # 5-fold cross-validation accuracy for reporting
    rng = np.random.default_rng(0)
    idx = rng.permutation(len(y))
    folds = np.array_split(idx, 5)
    accs = []
    for k in range(5):
        te = folds[k]
        tr = np.concatenate([folds[j] for j in range(5) if j != k])
        w, b = train(X[tr], y[tr])
        accs.append(float(((sigmoid(X[te] @ w + b) > THRESHOLD) == y[te]).mean()))
    print(f"5-fold CV accuracy: {np.mean(accs):.3f}  folds={np.round(accs,3)}")

    w, b = train(X, y)
    p = sigmoid(X @ w + b)
    print(f"train accuracy: {((p > THRESHOLD) == y).mean():.3f}")

    out = {
        "_description": "IntentForge v2 - commercial-intent logistic probe over Candle embeddings",
        "_positive_label": "transactional",
        "threshold": THRESHOLD,
        "bias": float(b),
        "weights": w.tolist(),
        "train_n": int(len(y)),
        "cv_accuracy": float(np.mean(accs)),
    }
    if args.dry_run:
        print("dry run: not writing")
        return
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(f"commercial probe exported to {OUTPUT}")


if __name__ == "__main__":
    main()
