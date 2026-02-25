\# openclaw-cost-optimizer



An \[OpenClaw](https://github.com/openclaw/openclaw) plugin that automatically routes LLM requests to the optimal model using live pricing and quality data from \[ai-price-router](https://github.com/connerbarry/ai-price-router).



Every time your OpenClaw agent needs to call an LLM, this plugin intercepts the request, classifies the task, and selects the cheapest model that meets quality standards — without you doing anything.



```

"Summarize this email"        →  gpt-oss-120b      $0.000053  (99.5% cheaper than Opus)

"Write a binary search tree"  →  gemini-3-flash    $0.000831  (91.7% cheaper than Opus)

"Solve this integral"         →  deepseek-v3.2     $0.000127  (98.7% cheaper than Opus)

```



---



\## How it works



```

OpenClaw agent

&nbsp;     ↓

route\_llm\_request tool  (this plugin)

&nbsp;     ↓

route\_request.py  (Python bridge)

&nbsp;     ↓

ai-price-router  (routing engine)

&nbsp;     ↓  classify task (local Qwen 3B, free)

&nbsp;     ↓  filter by quality floors

&nbsp;     ↓  rank by quality-per-dollar

&nbsp;     ↓

Optimal model selected

```



The plugin is a thin adapter. All routing intelligence lives in \[ai-price-router](https://github.com/connerbarry/ai-price-router) — a standalone Python library that collects live pricing from OpenRouter, LiteLLM, and Artificial Analysis daily.



---



\## Requirements



\- \[OpenClaw](https://github.com/openclaw/openclaw) installed and running

\- \[ai-price-router](https://github.com/connerbarry/ai-price-router) installed and populated

\- Python 3.11+

\- Node.js 18+



---



\## Setup



\*\*1. Install ai-price-router first\*\*



Follow the setup instructions at \[ai-price-router](https://github.com/connerbarry/ai-price-router). Make sure `python agent\_mr\_price.py` has run at least once to populate the database.



\*\*2. Clone this repo\*\*

```bash

git clone https://github.com/connerbarry/openclaw-cost-optimizer

cd openclaw-cost-optimizer

npm install

```



\*\*3. Point the plugin at your ai-price-router installation\*\*



Set the `AI\_PRICE\_ROUTER\_DIR` environment variable:



```bash

\# macOS / Linux — add to ~/.bashrc or ~/.zshrc

export AI\_PRICE\_ROUTER\_DIR=/path/to/ai-price-router



\# Windows — PowerShell

$env:AI\_PRICE\_ROUTER\_DIR = "C:\\path\\to\\ai-price-router"



\# Windows — permanently via System Properties → Environment Variables

AI\_PRICE\_ROUTER\_DIR = C:\\path\\to\\ai-price-router

```



If not set, the plugin will search for `ai-price-router`, `price-tracker`, or `mr-price` directories near its install location.



\*\*4. Install the plugin in OpenClaw\*\*

```bash

openclaw plugin install path C:\\path\\to\\openclaw-cost-optimizer

```



\*\*5. Verify it loaded\*\*

```bash

openclaw gateway

```

Look for `\[ai-cost-optimizer] loaded (enabled=true)` in the startup output.



---



\## Usage



\### Automatic routing



Ask your OpenClaw agent to route any task:



```

Use the route\_llm\_request tool with task="Write a Python function to parse CSV"

```



The agent will return the selected model, cost estimate, and reasoning:



```

Selected Model : google/gemini-3-flash-preview

Task Type      : coding

Estimated Cost : $0.00083

Savings        : $0.0092 vs baseline (91.7% cheaper)

Reasoning      : 14 models qualified; Gemini 3 Flash won on coding\_index (42.6) at $2.375/MTok

```



\### Cost report



Run `/cost-report` in any OpenClaw chat to see a summary of all routed requests:



```

📊 AI Cost Optimizer Report

─────────────────────────────

Total requests:  47

Live routed:     45  |  Static routed: 2

Actual cost:     $0.0312

Baseline cost:   $0.4700

Total savings:   $0.4388 (93.4% saved)



By model:

&nbsp; openai/gpt-oss-120b: 18 calls — $0.000958

&nbsp; google/gemini-3-flash-preview: 15 calls — $0.012469

&nbsp; deepseek/deepseek-v3.2: 12 calls — $0.001522

```



---



\## Configuration



Optional settings in `openclaw.plugin.json`:



```json

{

&nbsp; "config": {

&nbsp;   "enabled": true,

&nbsp;   "logPath": "~/.openclaw/cost\_log.json",

&nbsp;   "defaultTier": 1

&nbsp; }

}

```



| Setting | Default | Description |

|---------|---------|-------------|

| `enabled` | `true` | Enable/disable routing |

| `logPath` | `~/.openclaw/cost\_log.json` | Where to write the cost log |

| `defaultTier` | `1` | Fallback tier if routing fails |



---



\## Fallback behavior



If `ai-price-router` is unavailable (database not found, Python error, etc.), the plugin falls back to a static cost table with three tiers:



| Tier | Models | Use case |

|------|--------|----------|

| 1 | gemini-2.0-flash, gpt-4o-mini | Simple tasks |

| 2 | claude-sonnet-4.6, gpt-4o | Standard tasks |

| 3 | claude-opus-4.6, o3 | Complex tasks |



OpenClaw never breaks — routing always returns a model.



---



\## Using with other platforms



The routing logic in `route\_request.py` is not OpenClaw-specific. You can call it directly from any Python application:



```python

import subprocess, json



result = subprocess.run(

&nbsp;   \["python", "route\_request.py", "--task", "Write a sorting algorithm"],

&nbsp;   capture\_output=True, text=True

)

routing = json.loads(result.stdout)

print(routing\["model"])   # google/gemini-3-flash-preview

```



Or import ai-price-router directly and skip this adapter entirely.



---



\## License



MIT

