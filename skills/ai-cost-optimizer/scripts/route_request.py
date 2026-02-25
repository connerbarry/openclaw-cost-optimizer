#!/usr/bin/env python3
"""
AI Cost Optimizer - Request Router (v2)
----------------------------------------
Upgraded from static cost table to live routing via Agent Mr. Price data.

Delegates model selection to router.py (price-tracker), which:
  - Filters by available API keys
  - Enforces quality floors per task type
  - Optimizes by quality-per-dollar within qualified candidates

Falls back to static tier logic if router.py / database is unavailable.
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# ── Import from ai-price-router ───────────────────────────────────────────────
# Set AI_PRICE_ROUTER_DIR in your environment to point at your ai-price-router
# installation. If not set, falls back to checking common sibling locations.
MR_PRICE_DIR = None

_env_path = os.environ.get("AI_PRICE_ROUTER_DIR")
if _env_path and Path(_env_path).exists():
    MR_PRICE_DIR = Path(_env_path)
else:
    # Try common sibling directory names
    _base = Path(__file__).resolve().parent
    for _candidate in ["ai-price-router", "price-tracker", "mr-price"]:
        for _levels in range(4):
            _try = _base.parents[_levels] / _candidate if _levels > 0 else _base / _candidate
            if _try.exists() and (_try / "router.py").exists():
                MR_PRICE_DIR = _try
                break
        if MR_PRICE_DIR:
            break

if MR_PRICE_DIR:
    sys.path.insert(0, str(MR_PRICE_DIR))

LIVE_ROUTER_AVAILABLE = False
try:
    from router import route as live_route
    from config import DB_FILE, BASELINE_MODEL, AVG_INPUT_TOKENS, AVG_OUTPUT_TOKENS
    LIVE_ROUTER_AVAILABLE = True
except ImportError:
    DB_FILE           = None
    BASELINE_MODEL    = "anthropic/claude-opus-4.6"
    AVG_INPUT_TOKENS  = 500
    AVG_OUTPUT_TOKENS = 300

CLASSIFIER_AVAILABLE = False
try:
    from classifier import classify as ai_classify
    CLASSIFIER_AVAILABLE = True
except ImportError:
    pass

# ── Log file (next to this script) ────────────────────────────────────────────
LOG_FILE = Path(__file__).parent / "cost_log.json"

# ── Static fallback (original logic, kept as safety net) ─────────────────────
STATIC_COSTS = {
    "google/gemini-2.0-flash-001":   {"input": 0.10,  "output": 0.40,  "tier": 1},
    "anthropic/claude-haiku-4.5":    {"input": 1.00,  "output": 5.00,  "tier": 1},
    "openai/gpt-4o-mini":            {"input": 0.15,  "output": 0.60,  "tier": 1},
    "anthropic/claude-sonnet-4.6":   {"input": 3.00,  "output": 15.00, "tier": 2},
    "openai/gpt-4o":                 {"input": 2.50,  "output": 10.00, "tier": 2},
    "google/gemini-2.5-pro":         {"input": 1.25,  "output": 10.00, "tier": 2},
    "anthropic/claude-opus-4.6":     {"input": 5.00,  "output": 25.00, "tier": 3},
    "openai/o3":                     {"input": 2.00,  "output": 8.00,  "tier": 3},
}

STATIC_TIER_DEFAULTS = {
    1: "google/gemini-2.0-flash-001",
    2: "anthropic/claude-sonnet-4.6",
    3: "anthropic/claude-opus-4.6",
}

TIER3_SIGNALS = [
    "reason", "plan", "architect", "design system", "multi-step", "agent",
    "complex", "analyze deeply", "long document", "entire codebase", "refactor"
]
TIER2_SIGNALS = [
    "code", "function", "script", "analyze", "compare", "structured",
    "extract", "transform", "generate", "write a", "explain in detail"
]

# ── Task type detection ────────────────────────────────────────────────────────
# Maps task signals to router.py task_type strings
TASK_TYPE_SIGNALS = {
    "coding": [
        "code", "function", "script", "program", "implement", "debug",
        "refactor", "class", "algorithm", "api", "endpoint", "parse",
        "regex", "sql", "query", "html", "css", "javascript", "python",
        "typescript", "bash", "shell"
    ],
    "math": [
        "math", "calculate", "equation", "integral", "derivative", "solve",
        "proof", "algebra", "calculus", "statistics", "probability",
        "matrix", "linear algebra", "arithmetic", "formula"
    ],
    "reasoning": [
        "reason", "analyze", "evaluate", "compare", "assess", "critique",
        "argument", "logic", "infer", "deduce", "implication", "strategy",
        "plan", "architect", "design", "think through", "pros and cons"
    ],
    "knowledge": [
        "explain", "what is", "how does", "describe", "define", "history",
        "who was", "when did", "facts about", "overview", "summary of",
        "what caused", "why did", "what happened", "who is", "what was",
        "tell me about", "background on", "origins of", "what are the"
    ],
    "simple": [
        "summarize", "translate", "rephrase", "list", "format", "convert",
        "classify", "categorize", "label", "tag", "short", "quick", "brief"
    ],
}


def detect_task_type(task: str) -> str:
    """Detect the most appropriate task type from prompt keywords."""
    task_lower = task.lower()
    scores = {task_type: 0 for task_type in TASK_TYPE_SIGNALS}
    for task_type, signals in TASK_TYPE_SIGNALS.items():
        for signal in signals:
            if signal in task_lower:
                scores[task_type] += 1
    best = max(scores, key=lambda t: scores[t])
    return best if scores[best] > 0 else "general"


def static_classify_tier(task: str) -> int:
    task_lower = task.lower()
    for signal in TIER3_SIGNALS:
        if signal in task_lower:
            return 3
    for signal in TIER2_SIGNALS:
        if signal in task_lower:
            return 2
    return 1


def static_estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    if model not in STATIC_COSTS:
        return 0.0
    rates = STATIC_COSTS[model]
    return (input_tokens / 1_000_000 * rates["input"]) + \
           (output_tokens / 1_000_000 * rates["output"])


# ── Baseline cost ─────────────────────────────────────────────────────────────
BASELINE_STATIC = 0.01   # fallback if DB unavailable

def get_baseline_cost(input_tokens: int = 500, output_tokens: int = 300) -> float:
    """
    Query DB for current OR price of baseline model and compute estimated cost.
    Falls back to static value if DB unavailable.
    """
    try:
        import sqlite3
        conn = sqlite3.connect(str(DB_FILE))
        row = conn.execute("""
            SELECT input_cost_mtok, output_cost_mtok
            FROM price_snapshots
            WHERE source = 'openrouter'
              AND model_id = ?
              AND snapshot_ts = (
                SELECT MAX(snapshot_ts) FROM price_snapshots WHERE source = 'openrouter'
              )
            LIMIT 1
        """, (BASELINE_MODEL,)).fetchone()
        conn.close()
        if row:
            inp, out = row
            return round((inp * input_tokens + out * output_tokens) / 1_000_000, 8)
    except Exception:
        pass
    return BASELINE_STATIC


def log_request(task: str, model: str, task_type: str,
                estimated_cost: float, routing_mode: str,
                reasoning: str = ""):
    entry = {
        "timestamp":         datetime.now(timezone.utc).isoformat(),
        "task_preview":      task[:100],
        "task_type":         task_type,
        "model":             model,
        "routing_mode":      routing_mode,   # 'live' or 'static'
        "estimated_cost_usd": round(estimated_cost, 6),
        "reasoning":         reasoning,
    }
    log = []
    if LOG_FILE.exists():
        try:
            with open(LOG_FILE) as f:
                log = json.load(f)
        except (json.JSONDecodeError, OSError):
            log = []
    log.append(entry)
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG_FILE, "w") as f:
            json.dump(log, f, indent=2)
    except OSError:
        pass  # non-fatal


# ── Main routing function ──────────────────────────────────────────────────────
def route_request(task: str, force_task_type: str = None,
                  verbose: bool = False) -> dict:
    """
    Route a task to the optimal model.
    Returns dict with model, cost, task_type, routing_mode, reasoning.
    """

    # ── Live routing via router.py ─────────────────────────────────────────────
    if LIVE_ROUTER_AVAILABLE:
        # Detect task type — AI classifier if available, keyword fallback otherwise
        if force_task_type:
            task_type       = force_task_type
            classify_method = "forced"
        elif CLASSIFIER_AVAILABLE:
            task_type, classify_method = ai_classify(task)
        else:
            task_type       = detect_task_type(task)
            classify_method = "keyword"

        try:
            model, blended_cost, reasoning = live_route(
                task, task_type=task_type, top_n=5, verbose=verbose
            )
            if model:
                est_cost      = blended_cost * (500 + 300 * 3) / 4 / 1_000_000
                baseline_cost = get_baseline_cost()
                log_request(task, model, task_type, est_cost, "live", reasoning)
                return {
                    "task":               task[:100],
                    "task_type":          task_type,
                    "classify_method":    classify_method,
                    "model":              model,
                    "routing_mode":       "live",
                    "blended_mtok":       blended_cost,
                    "estimated_cost_usd": round(est_cost, 8),
                    "baseline_cost_usd":  baseline_cost,
                    "reasoning":          reasoning,
                }
        except Exception as e:
            if verbose:
                print(f"  [live router error: {e} — falling back to static]")

    # ── Static fallback ────────────────────────────────────────────────────────
    if verbose:
        print("  [using static routing — run agent_mr_price.py to enable live routing]")

    tier  = static_classify_tier(task)
    model = STATIC_TIER_DEFAULTS[tier]
    task_type = force_task_type or detect_task_type(task)
    est_cost = static_estimate_cost(model, 500, 300)
    reasoning = f"static tier={tier} model={model}"

    log_request(task, model, task_type, est_cost, "static", reasoning)
    return {
        "task":              task[:100],
        "task_type":         task_type,
        "model":             model,
        "routing_mode":      "static",
        "blended_mtok":      None,
        "estimated_cost_usd": round(est_cost, 6),
        "fallback_model":    STATIC_TIER_DEFAULTS.get(tier + 1),
        "reasoning":         reasoning,
    }


def print_cost_summary():
    if not LOG_FILE.exists():
        print("No cost log found.")
        return
    with open(LOG_FILE) as f:
        log = json.load(f)

    total = sum(e["estimated_cost_usd"] for e in log)
    by_model = {}
    by_mode  = {"live": 0, "static": 0}
    for entry in log:
        m = entry["model"]
        by_model[m] = by_model.get(m, 0) + entry["estimated_cost_usd"]
        by_mode[entry.get("routing_mode", "static")] += 1

    print(f"\n  Total requests : {len(log)}")
    print(f"  Live routed    : {by_mode['live']}  |  Static routed: {by_mode['static']}")
    print(f"  Total est. cost: ${total:.4f}")
    print("\n  By model:")
    for model, cost in sorted(by_model.items(), key=lambda x: -x[1]):
        print(f"    {model}: ${cost:.6f}")


# ── CLI ────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="AI Cost Optimizer - Route requests to optimal model"
    )
    parser.add_argument("--task",    type=str, help="Task to route")
    parser.add_argument("--type",    type=str, help="Override task type detection")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--summary", action="store_true", help="Show cost log summary")
    args = parser.parse_args()

    if args.summary:
        print_cost_summary()
        sys.exit(0)

    if not args.task:
        parser.print_help()
        sys.exit(1)

    result = route_request(args.task, force_task_type=args.type, verbose=args.verbose)

    if not args.verbose:
        print(json.dumps(result, indent=2))
    else:
        print(f"\n  → Route to  : {result['model']}")
        print(f"  → Task type : {result['task_type']}")
        print(f"  → Mode      : {result['routing_mode']}")
        print(f"  → Est. cost : ${result['estimated_cost_usd']:.8f}")
