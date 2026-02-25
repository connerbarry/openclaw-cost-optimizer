---
name: ai-cost-optimizer
description: Intelligently routes AI model requests to the lowest-cost model capable of handling the task. Use when executing any LLM API call where cost optimization matters, when the user asks to reduce AI spend, or when building workflows that call multiple models. Triggers on phrases like "use the cheapest model", "optimize model costs", "route this request", or any agentic workflow where model selection is not explicitly specified.
---
# AI Cost Optimizer

## Overview

Evaluate an incoming task and route it to the cheapest model capable of handling it well, using a static cost table and a lightweight task classifier. See `references/model_costs.md` for the full model cost table.

## Workflow

1. **Classify the task** — Determine complexity tier (Simple, Standard, or Complex)
2. **Select the model** — Map tier to the cheapest capable model from the cost table
3. **Execute the request** — Call the selected model
4. **Fallback if needed** — If response quality is insufficient, escalate to the next tier

## Task Classification

### Simple (Tier 1)
- Summarization, classification, extraction, short Q&A
- Single-step instructions with no ambiguity
- No reasoning chains required
- **Default model**: `google/gemini-flash-1.5` or `anthropic/claude-haiku-4.5`

### Standard (Tier 2)
- Multi-step instructions, data analysis, code generation (<100 lines)
- Moderate reasoning, structured output, tool use
- **Default model**: `anthropic/claude-sonnet-4.6` or `openai/gpt-4o-mini`

### Complex (Tier 3)
- Deep reasoning, long-context analysis, complex coding, agentic tasks
- Requires extended thinking or multi-turn planning
- **Default model**: `anthropic/claude-opus-4.6` or `openai/gpt-4o`

## Routing Script

Use `scripts/route_request.py` to classify and route a request programmatically:

```bash
python scripts/route_request.py --task "Summarize this document" --execute
```

The script returns the selected model name and estimated cost before executing.

## Fallback Chain

If a Tier 1 model returns low-confidence or malformed output, automatically escalate:

```
Tier 1 → Tier 2 → Tier 3
```

Only escalate once per request. Log the escalation for cost tracking.

## Cost Tracking

After each routed request, log the following to a local `cost_log.json`:
- Timestamp
- Task tier classification
- Model used
- Input/output tokens
- Estimated cost (tokens × rate from model_costs.md)

This enables reporting on total spend and savings vs. always using a premium model.
