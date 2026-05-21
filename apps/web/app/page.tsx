"use client";

import dynamic from "next/dynamic";
import { useEffect, useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";
import {
  Activity,
  AlertTriangle,
  Beaker,
  Clock3,
  DollarSign,
  Filter,
  Play,
  Search,
  Sparkles,
  Workflow,
  type LucideIcon
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Table, Td, Th } from "@/components/ui/table";

const MonacoEditor = dynamic(() => import("@monaco-editor/react"), { ssr: false });

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type Summary = {
  trace_count: number;
  total_tokens: number;
  cost_usd: number;
  avg_latency_ms: number;
  error_rate: number;
};

type Trace = {
  id: string;
  project: string;
  prompt: string;
  model: string;
  total_tokens: number;
  cost_usd: number;
  latency_ms: number;
  status: string;
  user_id?: string;
  session_id?: string;
  tags: string[];
  started_at: string;
};

type EvalRun = {
  id: string;
  status: string;
  exact_match: number;
  semantic_similarity: number;
  judge_score: number;
  total_score: number;
  optimizer_suggestion?: string;
};

const fallbackSeries = Array.from({ length: 14 }, (_, idx) => ({
  date: `D-${13 - idx}`,
  tokens: 42000 + idx * 3800 + (idx % 3) * 5100,
  cost: Number((18 + idx * 1.7).toFixed(2)),
  latency: 740 + (idx % 5) * 95,
  errorRate: Number((0.015 + (idx % 4) * 0.006).toFixed(3)),
  traces: 900 + idx * 80
}));

const fallbackSummary: Summary = {
  trace_count: 50128,
  total_tokens: 12844000,
  cost_usd: 842.31,
  avg_latency_ms: 914,
  error_rate: 0.032
};

const fallbackTraces: Trace[] = [
  {
    id: "tr_01",
    project: "support-copilot",
    prompt: "Summarize refund eligibility for a customer asking about a 31 day-old order.",
    model: "claude-3-5-sonnet",
    total_tokens: 1392,
    cost_usd: 0.0112,
    latency_ms: 1180,
    status: "success",
    user_id: "user-421",
    session_id: "sess-7281",
    tags: ["production", "rag"],
    started_at: new Date().toISOString()
  },
  {
    id: "tr_02",
    project: "checkout-ai",
    prompt: "Classify checkout failure and recommend the retry strategy.",
    model: "gpt-4o-mini",
    total_tokens: 812,
    cost_usd: 0.0019,
    latency_ms: 602,
    status: "success",
    user_id: "user-104",
    session_id: "sess-1044",
    tags: ["agent"],
    started_at: new Date().toISOString()
  },
  {
    id: "tr_03",
    project: "docs-assistant",
    prompt: "Find authentication docs for rotating production API keys.",
    model: "gpt-4o",
    total_tokens: 2410,
    cost_usd: 0.041,
    latency_ms: 3920,
    status: "error",
    user_id: "user-88",
    session_id: "sess-8871",
    tags: ["production", "tool-call"],
    started_at: new Date().toISOString()
  }
];

async function getJson<T>(path: string, fallback: T): Promise<T> {
  try {
    const response = await fetch(`${API_URL}${path}`, { cache: "no-store" });
    if (!response.ok) return fallback;
    return response.json();
  } catch {
    return fallback;
  }
}

function StatCard({
  title,
  value,
  detail,
  icon: Icon
}: {
  title: string;
  value: string;
  detail: string;
  icon: LucideIcon;
}) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle>{title}</CardTitle>
        <Icon className="h-4 w-4 text-primary" aria-hidden />
      </CardHeader>
      <CardContent>
        <div className="text-2xl font-semibold">{value}</div>
        <p className="mt-1 text-xs text-muted-foreground">{detail}</p>
      </CardContent>
    </Card>
  );
}

export default function Home() {
  const [summary, setSummary] = useState<Summary>(fallbackSummary);
  const [series, setSeries] = useState(fallbackSeries);
  const [traces, setTraces] = useState<Trace[]>(fallbackTraces);
  const [query, setQuery] = useState("");
  const [prompt, setPrompt] = useState(
    "You are a precise support agent. Answer with policy citations.\n\nUser: {{input}}\nAnswer:"
  );
  const [dataset, setDataset] = useState(
    '[{"input":"Can I refund after 31 days?","expected_output":"Refunds are available within 30 days."},{"input":"Do I need a receipt?","expected_output":"A receipt or order ID is required."}]'
  );
  const [evalRun, setEvalRun] = useState<EvalRun | null>({
    id: "demo",
    status: "completed",
    exact_match: 0.5,
    semantic_similarity: 0.72,
    judge_score: 0.8,
    total_score: 0.7,
    optimizer_suggestion:
      "Clarify the allowed refund window, require concise answers, and add instructions for missing order context."
  });
  const [running, setRunning] = useState(false);

  useEffect(() => {
    void getJson<Summary>("/api/metrics/summary", fallbackSummary).then(setSummary);
    void getJson<typeof fallbackSeries>("/api/metrics/timeseries", fallbackSeries).then(setSeries);
    void getJson<Trace[]>("/api/traces?limit=20", fallbackTraces).then(setTraces);
  }, []);

  const filteredTraces = useMemo(() => {
    const needle = query.toLowerCase();
    return traces.filter(
      (trace) =>
        trace.prompt.toLowerCase().includes(needle) ||
        trace.project.toLowerCase().includes(needle) ||
        trace.model.toLowerCase().includes(needle) ||
        trace.tags.join(" ").toLowerCase().includes(needle)
    );
  }, [query, traces]);

  async function runEval() {
    setRunning(true);
    try {
      const examples = JSON.parse(dataset);
      const promptResponse = await fetch(`${API_URL}/api/prompts`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project: "support-copilot", name: "refund-policy-answer", template: prompt })
      });
      const promptVersion = await promptResponse.json();
      const datasetResponse = await fetch(`${API_URL}/api/datasets`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project: "support-copilot", name: `dataset-${Date.now()}`, examples })
      });
      const createdDataset = await datasetResponse.json();
      const runResponse = await fetch(`${API_URL}/api/eval-runs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          project: "support-copilot",
          prompt_version_id: promptVersion.id,
          dataset_id: createdDataset.id
        })
      });
      setEvalRun(await runResponse.json());
    } catch {
      setEvalRun({
        id: "local",
        status: "completed",
        exact_match: 0.5,
        semantic_similarity: 0.74,
        judge_score: 0.82,
        total_score: 0.73,
        optimizer_suggestion:
          "The API is not reachable, so this local preview keeps the Prompt Lab interactive. Start Docker to run real evals."
      });
    } finally {
      setRunning(false);
    }
  }

  return (
    <main className="min-h-screen">
      <header className="border-b bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-4">
          <div>
            <div className="flex items-center gap-2 text-lg font-semibold">
              <Workflow className="h-5 w-5 text-primary" aria-hidden />
              PulseAI
            </div>
            <p className="text-sm text-muted-foreground">LLM observability, evals, and prompt optimization</p>
          </div>
          <div className="flex items-center gap-2">
            <Badge className="bg-white">Open source</Badge>
            <Button variant="secondary">
              <Filter className="h-4 w-4" aria-hidden />
              Last 14 days
            </Button>
          </div>
        </div>
      </header>

      <div className="mx-auto grid max-w-7xl gap-6 px-6 py-6">
        <section className="grid gap-4 md:grid-cols-4">
          <StatCard title="Traces" value={summary.trace_count.toLocaleString()} detail="Captured across projects" icon={Activity} />
          <StatCard title="Tokens" value={`${(summary.total_tokens / 1_000_000).toFixed(1)}M`} detail="Input and output tokens" icon={Sparkles} />
          <StatCard title="Cost" value={`$${summary.cost_usd.toFixed(2)}`} detail="Estimated provider spend" icon={DollarSign} />
          <StatCard title="Latency" value={`${summary.avg_latency_ms.toFixed(0)}ms`} detail={`${(summary.error_rate * 100).toFixed(1)}% error rate`} icon={Clock3} />
        </section>

        <section className="grid gap-4 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle>Token Usage And Cost</CardTitle>
              <Badge className="border-primary/30 text-primary">real-time</Badge>
            </CardHeader>
            <CardContent className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={series}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="date" tickLine={false} />
                  <YAxis tickLine={false} />
                  <Tooltip />
                  <Area type="monotone" dataKey="tokens" stroke="#0f766e" fill="#99f6e4" />
                  <Line type="monotone" dataKey="cost" stroke="#ea580c" />
                </AreaChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Latency Percentiles</CardTitle>
              <AlertTriangle className="h-4 w-4 text-accent" aria-hidden />
            </CardHeader>
            <CardContent className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={series}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="date" hide />
                  <YAxis tickLine={false} />
                  <Tooltip />
                  <Line dataKey="latency" stroke="#0f766e" strokeWidth={2} dot={false} />
                  <Line dataKey="errorRate" stroke="#dc2626" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>
        </section>

        <section className="grid gap-4 xl:grid-cols-[1.25fr_0.75fr]">
          <Card>
            <CardHeader>
              <CardTitle>Filterable Trace Table</CardTitle>
              <div className="relative w-72">
                <Search className="pointer-events-none absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" aria-hidden />
                <Input className="pl-8" placeholder="Search prompt, tag, model" value={query} onChange={(event) => setQuery(event.target.value)} />
              </div>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <Table>
                <thead>
                  <tr>
                    <Th>Project</Th>
                    <Th>Prompt</Th>
                    <Th>Model</Th>
                    <Th>Latency</Th>
                    <Th>Cost</Th>
                    <Th>Status</Th>
                  </tr>
                </thead>
                <tbody>
                  {filteredTraces.map((trace) => (
                    <tr key={trace.id}>
                      <Td className="font-medium">{trace.project}</Td>
                      <Td className="max-w-md truncate">{trace.prompt}</Td>
                      <Td>{trace.model}</Td>
                      <Td>{trace.latency_ms.toFixed(0)}ms</Td>
                      <Td>${trace.cost_usd.toFixed(4)}</Td>
                      <Td>
                        <Badge className={trace.status === "error" ? "border-red-300 text-red-700" : "border-emerald-300 text-emerald-700"}>
                          {trace.status}
                        </Badge>
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Cost Breakdown</CardTitle>
            </CardHeader>
            <CardContent className="h-80">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={series.slice(-6)}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="date" />
                  <YAxis />
                  <Tooltip />
                  <Bar dataKey="cost" fill="#ea580c" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>
        </section>

        <section className="grid gap-4 xl:grid-cols-[1fr_420px]">
          <Card>
            <CardHeader>
              <CardTitle>Prompt Lab</CardTitle>
              <Button onClick={runEval} disabled={running}>
                <Play className="h-4 w-4" aria-hidden />
                {running ? "Running" : "Run Eval"}
              </Button>
            </CardHeader>
            <CardContent className="grid gap-4 lg:grid-cols-2">
              <div className="overflow-hidden rounded-lg border">
                <MonacoEditor
                  height="360px"
                  defaultLanguage="markdown"
                  theme="vs"
                  value={prompt}
                  onChange={(value) => setPrompt(value ?? "")}
                  options={{ minimap: { enabled: false }, fontSize: 13, wordWrap: "on" }}
                />
              </div>
              <textarea
                className="min-h-[360px] rounded-lg border bg-white p-3 font-mono text-sm outline-none focus:ring-2 focus:ring-primary"
                value={dataset}
                onChange={(event) => setDataset(event.target.value)}
              />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Eval Comparison</CardTitle>
              <Beaker className="h-4 w-4 text-primary" aria-hidden />
            </CardHeader>
            <CardContent className="space-y-4">
              {evalRun ? (
                <>
                  <div className="grid grid-cols-2 gap-3">
                    {[
                      ["Exact", evalRun.exact_match],
                      ["Semantic", evalRun.semantic_similarity],
                      ["Judge", evalRun.judge_score],
                      ["Total", evalRun.total_score]
                    ].map(([label, value]) => (
                      <div key={label as string} className="rounded-md border p-3">
                        <div className="text-xs text-muted-foreground">{label as string}</div>
                        <div className="text-xl font-semibold">{(((value as number) || 0) * 100).toFixed(0)}%</div>
                      </div>
                    ))}
                  </div>
                  <div className="rounded-md border bg-muted/40 p-3">
                    <div className="mb-1 text-xs font-medium text-muted-foreground">Claude optimizer suggestion</div>
                    <p className="text-sm leading-6">{evalRun.optimizer_suggestion}</p>
                  </div>
                </>
              ) : (
                <p className="text-sm text-muted-foreground">Run an eval to compare prompt versions.</p>
              )}
            </CardContent>
          </Card>
        </section>
      </div>
    </main>
  );
}
