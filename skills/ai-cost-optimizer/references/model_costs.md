# Model Cost Table

All prices in USD per million tokens (MTok). Updated February 2026.

## Tier 1 — Simple Tasks (Cheapest)

| Model | Input $/MTok | Output $/MTok | Context | Notes |
|-------|-------------|---------------|---------|-------|
| google/gemini-flash-2.0 | $0.10 | $0.40 | 1M | Best Tier 1 value |
| anthropic/claude-haiku-4.5 | $1.00 | $5.00 | 200K | Fast, reliable |
| openai/gpt-4o-mini | $0.15 | $0.60 | 128K | Good for structured output |
| meta/llama-3.1-8b | $0.06 | $0.06 | 128K | Via OpenRouter, free tier available |
| mistral/mistral-7b | $0.07 | $0.07 | 32K | Lightweight tasks |

## Tier 2 — Standard Tasks (Balanced)

| Model | Input $/MTok | Output $/MTok | Context | Notes |
|-------|-------------|---------------|---------|-------|
| anthropic/claude-sonnet-4.6 | $3.00 | $15.00 | 200K | Best overall balance |
| openai/gpt-4o | $5.00 | $15.00 | 128K | Strong tool use |
| google/gemini-pro-1.5 | $1.25 | $5.00 | 1M | Long context value |
| mistral/mistral-large | $2.00 | $6.00 | 128K | Good reasoning |

## Tier 3 — Complex Tasks (Premium)

| Model | Input $/MTok | Output $/MTok | Context | Notes |
|-------|-------------|---------------|---------|-------|
| anthropic/claude-opus-4.6 | $5.00 | $25.00 | 1M | Best reasoning, agentic tasks |
| openai/o3 | $10.00 | $40.00 | 200K | Deep reasoning, math |
| google/gemini-ultra-1.5 | $7.00 | $21.00 | 1M | Multimodal complex tasks |

## Free Tier Models (via OpenRouter)

| Model | Notes |
|-------|-------|
| meta/llama-3.1-8b:free | Rate limited, good for testing |
| google/gemini-flash-1.5:free | Rate limited |
| mistral/mistral-7b:free | Rate limited |

## Cost Optimization Features

| Feature | Savings | Notes |
|---------|---------|-------|
| Prompt caching (Anthropic) | Up to 90% on repeated inputs | Min 1024 tokens to cache |
| Batch API (Anthropic) | 50% off | Non-urgent workloads only |
| Batch API (OpenAI) | 50% off | 24hr turnaround |

## Routing Decision Reference

| Task Type | Recommended Tier | Example Models |
|-----------|-----------------|----------------|
| Classification, extraction | Tier 1 | gemini-flash, haiku |
| Summarization (<10 pages) | Tier 1 | gemini-flash, haiku |
| Code generation (<100 lines) | Tier 2 | sonnet, gpt-4o |
| Data analysis, structured output | Tier 2 | sonnet, gpt-4o |
| Long doc analysis (>50 pages) | Tier 2-3 | gemini-pro (long ctx) |
| Complex reasoning, planning | Tier 3 | opus, o3 |
| Agentic multi-step tasks | Tier 3 | opus |
| Simple Q&A, chat | Tier 1 | haiku, gpt-4o-mini |
