import { Type } from "@sinclair/typebox";
import type { OpenClawPluginApi } from "openclaw/plugin-sdk";
import * as fs from "fs";
import * as path from "path";
import * as os from "os";
import { execSync } from "child_process";

// ── Config ────────────────────────────────────────────────────────────────────

const ROUTE_SCRIPT   = "C:\\Users\\conne\\ai-cost-optimizer-plugin\\skills\\ai-cost-optimizer\\scripts\\route_request.py";
const BASELINE_COST  = 0.01;   // Claude Opus @ avg 500 input / 300 output tokens

// ── Static fallback (used if Python subprocess fails) ─────────────────────────

const STATIC_COSTS: Record<string, { input: number; output: number }> = {
  "google/gemini-2.0-flash-001":   { input: 0.10,  output: 0.40  },
  "anthropic/claude-haiku-4.5":    { input: 1.00,  output: 5.00  },
  "openai/gpt-4o-mini":            { input: 0.15,  output: 0.60  },
  "anthropic/claude-sonnet-4.6":   { input: 3.00,  output: 15.00 },
  "anthropic/claude-opus-4.6":     { input: 5.00,  output: 25.00 },
};

const TIER_DEFAULTS: Record<number, string> = {
  1: "google/gemini-2.0-flash-001",
  2: "anthropic/claude-sonnet-4.6",
  3: "anthropic/claude-opus-4.6",
};

const BASELINE_MODEL = "anthropic/claude-opus-4.6";

const TIER3_SIGNALS = ["reason", "plan", "architect", "multi-step", "agent", "complex", "refactor"];
const TIER2_SIGNALS = ["code", "function", "script", "analyze", "compare", "generate", "write a"];

function classifyTaskStatic(task: string): number {
  const lower = task.toLowerCase();
  for (const s of TIER3_SIGNALS) if (lower.includes(s)) return 3;
  for (const s of TIER2_SIGNALS) if (lower.includes(s)) return 2;
  return 1;
}

function estimateCostStatic(model: string, inputTokens: number, outputTokens: number): number {
  const rates = STATIC_COSTS[model];
  if (!rates) return 0;
  return (inputTokens / 1_000_000) * rates.input + (outputTokens / 1_000_000) * rates.output;
}

// ── Live routing via Python subprocess ───────────────────────────────────────

interface LiveRouteResult {
  model:           string;
  task_type:       string;
  routing_mode:    string;
  blended_mtok:    number | null;
  estimated_cost:  number;
  baseline_cost:   number | null;
  reasoning:       string;
}

function callPythonRouter(task: string, taskType?: string): LiveRouteResult | null {
  try {
    const typeArg = taskType ? ` --type ${taskType}` : "";
    // Escape single quotes in task
    const safeTask = task.replace(/'/g, "").slice(0, 200);
    const cmd = `python "${ROUTE_SCRIPT}" --task "${safeTask}"${typeArg}`;
    const output = execSync(cmd, { timeout: 15000, encoding: "utf8" });
    const parsed = JSON.parse(output.trim());
    return {
      model:          parsed.model,
      task_type:      parsed.task_type       ?? "general",
      routing_mode:   parsed.routing_mode    ?? "static",
      blended_mtok:   parsed.blended_mtok    ?? null,
      estimated_cost: parsed.estimated_cost_usd ?? 0,
      baseline_cost:  parsed.baseline_cost_usd  ?? null,
      reasoning:      parsed.reasoning       ?? "",
    };
  } catch {
    return null;
  }
}

// ── Logging ───────────────────────────────────────────────────────────────────

function resolveLogPath(logPath: string): string {
  return logPath.startsWith("~") ? path.join(os.homedir(), logPath.slice(1)) : logPath;
}

function appendCostLog(logPath: string, entry: object) {
  const resolved = resolveLogPath(logPath);
  let log: object[] = [];
  try {
    if (fs.existsSync(resolved)) log = JSON.parse(fs.readFileSync(resolved, "utf8"));
  } catch { log = []; }
  log.push(entry);
  fs.mkdirSync(path.dirname(resolved), { recursive: true });
  fs.writeFileSync(resolved, JSON.stringify(log, null, 2));
}

function buildCostReport(logPath: string): string {
  const resolved = resolveLogPath(logPath);
  let log: any[] = [];
  try {
    if (fs.existsSync(resolved)) log = JSON.parse(fs.readFileSync(resolved, "utf8"));
  } catch { return "No cost data yet."; }
  if (!log.length) return "No cost data yet. Route some requests first.";

  const totalCost     = log.reduce((s: number, e: any) => s + (e.estimatedCostUSD ?? 0), 0);
  const totalBaseline = log.reduce((s: number, e: any) => s + (e.baselineCostUSD  ?? BASELINE_COST), 0);
  const totalSavings  = totalBaseline - totalCost;
  const savingsPct    = totalBaseline > 0 ? ((totalSavings / totalBaseline) * 100).toFixed(1) : "0";

  const byModel:   Record<string, { count: number; cost: number }> = {};
  const byMode:    Record<string, number> = { live: 0, static: 0 };

  for (const e of log) {
    const m = e.selectedModel ?? e.model ?? "unknown";
    if (!byModel[m]) byModel[m] = { count: 0, cost: 0 };
    byModel[m].count++;
    byModel[m].cost += e.estimatedCostUSD ?? 0;
    const mode = e.routingMode ?? "static";
    byMode[mode] = (byMode[mode] ?? 0) + 1;
  }

  let report = `📊 AI Cost Optimizer Report\n`;
  report += `─────────────────────────────\n`;
  report += `Total requests:  ${log.length}\n`;
  report += `Live routed:     ${byMode.live ?? 0}  |  Static routed: ${byMode.static ?? 0}\n`;
  report += `Actual cost:     $${totalCost.toFixed(4)}\n`;
  report += `Baseline cost:   $${totalBaseline.toFixed(4)}\n`;
  report += `Total savings:   $${totalSavings.toFixed(4)} (${savingsPct}% saved)\n\n`;
  report += `By model:\n`;
  for (const [model, { count, cost }] of Object.entries(byModel)) {
    report += `  ${model}: ${count} calls — $${cost.toFixed(6)}\n`;
  }
  return report;
}

// ── Tool Schema ───────────────────────────────────────────────────────────────

const RouteRequestSchema = Type.Object({
  task:      Type.String({ description: "The task or prompt to be routed to an LLM" }),
  task_type: Type.Optional(Type.String({
    description: "Override task type: coding | math | reasoning | knowledge | simple | general"
  })),
});

// ── Plugin ────────────────────────────────────────────────────────────────────

const aiCostOptimizerPlugin = {
  id: "ai-cost-optimizer",
  name: "AI Cost Optimizer",
  description: "Routes LLM requests to the cheapest capable model using live pricing and quality data",

  register(api: OpenClawPluginApi) {
    const config          = (api.pluginConfig ?? {}) as Record<string, any>;
    const logPath         = config.logPath        ?? "~/.openclaw/cost_log.json";
    const defaultTier     = config.defaultTier    ?? 1;
    const optimizerEnabled = config.enabled       !== false;

    api.logger.info(`[ai-cost-optimizer] loaded (enabled=${optimizerEnabled})`);

    // ── Tool ──────────────────────────────────────────────────────────────────
    api.registerTool({
      name: "route_llm_request",
      label: "Route LLM Request",
      description: "Route a task to the optimal AI model using live pricing + quality scores. Returns selected model, cost estimate, and savings vs baseline.",
      parameters: RouteRequestSchema,

      async execute(_toolCallId: string, params: any) {
        const json = (payload: unknown) => ({
          content: [{ type: "text" as const, text: JSON.stringify(payload, null, 2) }],
          details: payload,
        });

        try {
          if (!optimizerEnabled) {
            return json({ model: BASELINE_MODEL, message: "Optimizer disabled." });
          }

          const task = String(params?.task ?? "").trim();
          if (!task) throw new Error("task is required");

          const taskTypeOverride = params?.task_type as string | undefined;

          // ── Try live Python router first ───────────────────────────────────
          const live = callPythonRouter(task, taskTypeOverride);

          if (live && live.model) {
            const baselineCost = (live as any).baseline_cost ?? BASELINE_COST;
            const savings      = baselineCost - live.estimated_cost;

            appendCostLog(logPath, {
              timestamp:        new Date().toISOString(),
              task:             task.slice(0, 100),
              taskType:         live.task_type,
              selectedModel:    live.model,
              baselineModel:    BASELINE_MODEL,
              routingMode:      live.routing_mode,
              estimatedCostUSD: live.estimated_cost,
              baselineCostUSD:  baselineCost,
              savingsUSD:       savings,
              reasoning:        live.reasoning,
            });

            return json({
              selectedModel:    live.model,
              taskType:         live.task_type,
              routingMode:      live.routing_mode,
              blendedMTok:      live.blended_mtok,
              estimatedCostUSD: live.estimated_cost,
              baselineCostUSD:  baselineCost,
              savingsUSD:       savings,
              savingsPct:       baselineCost > 0
                ? ((savings / baselineCost) * 100).toFixed(1) + "%"
                : "0%",
              reasoning:        live.reasoning,
            });
          }

          // ── Static fallback ────────────────────────────────────────────────
          const tier          = classifyTaskStatic(task);
          const selectedModel = TIER_DEFAULTS[tier] ?? TIER_DEFAULTS[defaultTier];
          const avgInput      = 500;
          const avgOutput     = 300;
          const estimatedCost = estimateCostStatic(selectedModel, avgInput, avgOutput);
          const baselineCost  = estimateCostStatic(BASELINE_MODEL, avgInput, avgOutput);
          const savings       = baselineCost - estimatedCost;

          appendCostLog(logPath, {
            timestamp:        new Date().toISOString(),
            task:             task.slice(0, 100),
            taskType:         "static-tier-" + tier,
            selectedModel,
            baselineModel:    BASELINE_MODEL,
            routingMode:      "static",
            estimatedCostUSD: estimatedCost,
            baselineCostUSD:  baselineCost,
            savingsUSD:       savings,
          });

          return json({
            selectedModel,
            tier,
            routingMode:      "static",
            estimatedCostUSD: estimatedCost,
            baselineCostUSD:  baselineCost,
            savingsUSD:       savings,
            savingsPct:       baselineCost > 0
              ? ((savings / baselineCost) * 100).toFixed(1) + "%"
              : "0%",
          });

        } catch (err) {
          return json({ error: err instanceof Error ? err.message : String(err) });
        }
      },
    });

    // ── Slash Command ─────────────────────────────────────────────────────────
    api.registerCommand({
      name: "cost-report",
      description: "Show AI cost optimization savings report",
      acceptsArgs: false,
      requireAuth: true,
      handler: () => ({ text: buildCostReport(logPath) }),
    });

    // ── Service ───────────────────────────────────────────────────────────────
    api.registerService({
      id: "ai-cost-optimizer-monitor",
      start: () => { api.logger.info("[ai-cost-optimizer] monitor started"); },
      stop:  () => { api.logger.info("[ai-cost-optimizer] monitor stopped"); },
    });
  },
};

export default aiCostOptimizerPlugin;
