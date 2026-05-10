import React, { useCallback, useEffect, useMemo, useState } from "react";
import ReactFlow, {
  Background,
  Controls,
  MiniMap,
  Panel,
  addEdge,
  useEdgesState,
  useNodesState,
  MarkerType,
  type Connection,
  type Edge,
  type Node,
} from "reactflow";
import "reactflow/dist/style.css";

type Agent = {
  id: string;
  name: string;
  role: string;
  system_prompt: string;
  model: string;
  tools_json: unknown;
  channels_json: unknown;
  schedule_cron: string | null;
  memory_profile: string | null;
  skills_json: unknown;
  interaction_rules: string | null;
  guardrails: string | null;
  created_at: string;
};

type ToolDef = { id: string; description: string };

type WorkflowTemplate = {
  id: string;
  slug: string;
  name: string;
  description: string;
  template_kind: string;
  definition_json: { nodes: any[]; edges: any[] };
};

type WorkflowRun = {
  id: string;
  workflow_id: string;
  status: string;
  input_text: string;
  output_text: string | null;
  tokens_prompt: number;
  tokens_completion: number;
  started_at: string | null;
  ended_at: string | null;
};

type ApiChatMessage = {
  id: string;
  run_id: string | null;
  role: string;
  agent_name: string | null;
  content: string;
  channel: string;
  created_at: string;
};

type ApiRunEvent = {
  id: string;
  run_id: string;
  kind: string;
  agent_name: string | null;
  payload_json: Record<string, unknown> | unknown[] | null;
  created_at: string;
};

type TimelineRow =
  | { sort: string; t: "msg"; m: ApiChatMessage }
  | { sort: string; t: "evt"; e: ApiRunEvent };

type Tab = "run" | "agents" | "builder";

function mergeTimeline(messages: ApiChatMessage[], events: ApiRunEvent[]): TimelineRow[] {
  const rows: TimelineRow[] = [];
  for (const m of messages) {
    rows.push({ sort: m.created_at, t: "msg", m });
  }
  for (const e of events) {
    rows.push({ sort: e.created_at, t: "evt", e });
  }
  rows.sort((a, b) => a.sort.localeCompare(b.sort));
  return rows;
}

function payloadObj(e: ApiRunEvent): Record<string, unknown> {
  const p = e.payload_json;
  if (p && typeof p === "object" && !Array.isArray(p)) return p as Record<string, unknown>;
  return {};
}

function formatTraceTime(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString(undefined, {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  } catch {
    return iso;
  }
}

function TraceSep() {
  return <div className="tl-sep">----</div>;
}

function RunTraceTimeline(props: { rows: TimelineRow[] }) {
  const { rows } = props;
  if (!rows.length) {
    return <div className="muted">No trace yet — start a run or pick one from Recent runs.</div>;
  }

  return (
    <div className="timeline-wrap">
      {rows.map((row, idx) => {
        if (row.t === "msg") {
          const m = row.m;
          const isUser = m.role === "user";
          if (isUser) {
            return (
              <div key={`m-${m.id}-${idx}`} className="tl-block">
                <div className="tl-label tl-label-user">User message:</div>
                <div className="tl-body">{m.content}</div>
                <div className="timeline-meta">{formatTraceTime(m.created_at)}</div>
                <TraceSep />
              </div>
            );
          }
          return (
            <div key={`m-${m.id}-${idx}`} className="tl-block">
              <div className="tl-label tl-label-bot">Bot response:</div>
              {m.agent_name ? <div className="tl-sub">Agent: {m.agent_name}</div> : null}
              <div className="tl-body">{m.content}</div>
              <div className="timeline-meta">{formatTraceTime(m.created_at)}</div>
              <TraceSep />
            </div>
          );
        }

        const e = row.e;
        const p = payloadObj(e);
        const who = e.agent_name ? `${e.agent_name}` : "";

        if (e.kind === "agent_llm") {
          const content = typeof p.content === "string" ? p.content : "";
          const toolRound = Boolean(p.tool_round);
          return (
            <div key={`e-${e.id}-${idx}`} className="tl-block">
              <div className="tl-label tl-label-bot">Bot response:</div>
              {who ? (
                <div className="tl-sub">
                  Agent: {who}
                  {toolRound ? " · (model chose tools next)" : ""}
                </div>
              ) : toolRound ? (
                <div className="tl-sub">(model chose tools next)</div>
              ) : null}
              <div className="tl-body">{content || "(empty)"}</div>
              <div className="timeline-meta">{formatTraceTime(e.created_at)}</div>
              <TraceSep />
            </div>
          );
        }

        if (e.kind === "agent_tool_call") {
          const tool = typeof p.tool === "string" ? p.tool : "?";
          const args = p.arguments;
          return (
            <div key={`e-${e.id}-${idx}`} className="tl-block">
              <div className="tl-label tl-label-tool-call">Tool call:</div>
              <div className="tl-sub">
                {who ? `${who} · ` : ""}
                {tool}
              </div>
              <pre className="tl-pre">{JSON.stringify(args, null, 2)}</pre>
              <div className="timeline-meta">{formatTraceTime(e.created_at)}</div>
              <TraceSep />
            </div>
          );
        }

        if (e.kind === "agent_tool_result") {
          const tool = typeof p.tool === "string" ? p.tool : "?";
          const out = typeof p.output === "string" ? p.output : JSON.stringify(p.output ?? "");
          return (
            <div key={`e-${e.id}-${idx}`} className="tl-block">
              <div className="tl-label tl-label-tool-result">Tool result:</div>
              <div className="tl-sub">
                {who ? `${who} · ` : ""}
                {tool}
              </div>
              <pre className="tl-pre">{out}</pre>
              <div className="timeline-meta">{formatTraceTime(e.created_at)}</div>
              <TraceSep />
            </div>
          );
        }

        if (e.kind === "agent_step") {
          const keys = Array.isArray(p.keys) ? (p.keys as unknown[]).join(", ") : "";
          const pt = p.prompt_tokens;
          const ct = p.completion_tokens;
          return (
            <div key={`e-${e.id}-${idx}`} className="tl-block">
              <div className="tl-label tl-label-system">Workflow step:</div>
              <div className="tl-body">
                Node: {e.agent_name || "?"}
                {"\n"}
                State keys: {keys || "—"}
                {pt != null || ct != null
                  ? `\nTokens (cumulative): prompt ${String(pt ?? "—")} · completion ${String(ct ?? "—")}`
                  : ""}
              </div>
              <div className="timeline-meta">{formatTraceTime(e.created_at)}</div>
              <TraceSep />
            </div>
          );
        }

        if (e.kind === "run_started") {
          const slug = typeof p.workflow_slug === "string" ? p.workflow_slug : "";
          return (
            <div key={`e-${e.id}-${idx}`} className="tl-block">
              <div className="tl-label tl-label-system">Run started:</div>
              <div className="tl-body">{slug || "(workflow)"}</div>
              <div className="timeline-meta">{formatTraceTime(e.created_at)}</div>
              <TraceSep />
            </div>
          );
        }

        if (e.kind === "run_failed") {
          const err = typeof p.error === "string" ? p.error : JSON.stringify(p.error ?? "");
          return (
            <div key={`e-${e.id}-${idx}`} className="tl-block">
              <div className="tl-label" style={{ color: "#ff9a9a" }}>
                Error:
              </div>
              <pre className="tl-pre">{err}</pre>
              <div className="timeline-meta">{formatTraceTime(e.created_at)}</div>
              <TraceSep />
            </div>
          );
        }

        return (
          <div key={`e-${e.id}-${idx}`} className="tl-block">
            <div className="tl-label tl-label-system">{e.kind}:</div>
            <pre className="tl-pre">{JSON.stringify(e.payload_json, null, 2)}</pre>
            <div className="timeline-meta">{formatTraceTime(e.created_at)}</div>
            <TraceSep />
          </div>
        );
      })}
    </div>
  );
}

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    cache: "no-store",
    ...init,
    headers: { "content-type": "application/json", ...(init?.headers || {}) },
  });
  if (!res.ok) {
    const t = await res.text();
    throw new Error(`${res.status} ${t}`);
  }
  return (await res.json()) as T;
}

function toRF(def: WorkflowTemplate["definition_json"]): { nodes: Node[]; edges: Edge[] } {
  const nodes: Node[] = (def.nodes || []).map((n) => ({
    id: n.id,
    position: n.position || { x: 0, y: 0 },
    data: {
      ...(n.data || {}),
      label: n.data?.label || n.id,
      kind: n.data?.kind || "agent",
      agent_id: n.data?.agent_id || "",
    },
  }));
  const edges: Edge[] = (def.edges || []).map((e) => ({
    id: e.id,
    source: e.source,
    target: e.target,
    label: e.label,
    markerEnd: { type: MarkerType.ArrowClosed },
  }));
  return { nodes, edges };
}

function serialize(nodes: Node[], edges: Edge[]) {
  return {
    nodes: nodes.map((n) => ({
      id: n.id,
      position: n.position,
      data: {
        label: (n.data as any)?.label || n.id,
        kind: (n.data as any)?.kind || "agent",
        agent_id: (n.data as any)?.agent_id || "",
      },
    })),
    edges: edges.map((e, i) => ({
      id: e.id && String(e.id).trim() ? String(e.id) : `e_${e.source}_${e.target}_${i}`,
      source: e.source,
      target: e.target,
    })),
  };
}

/** Drop duplicate source→target pairs only (DAG allows branch + merge). */
function normalizePipelineEdges<T extends { id: string; source: string; target: string }>(edges: T[]): T[] {
  const pairSeen = new Set<string>();
  return edges.filter((e) => {
    const k = `${e.source}->${e.target}`;
    if (pairSeen.has(k)) return false;
    pairSeen.add(k);
    return true;
  });
}

function defaultDefinition(agentId: string) {
  return {
    nodes: [
      { id: "start", position: { x: 40, y: 140 }, data: { kind: "start", label: "Start" } },
      {
        id: "agent_1",
        position: { x: 320, y: 140 },
        data: { kind: "agent", label: "Agent", agent_id: agentId },
      },
      { id: "end", position: { x: 600, y: 140 }, data: { kind: "end", label: "End" } },
    ],
    edges: [
      { id: "e_s_a", source: "start", target: "agent_1" },
      { id: "e_a_e", source: "agent_1", target: "end" },
    ],
  };
}

/** New workflows: only Start + End, no edges — build from scratch (Save still validates). */
function scratchDefinition(): WorkflowTemplate["definition_json"] {
  return {
    nodes: [
      { id: "start", position: { x: 40, y: 140 }, data: { kind: "start", label: "Start" } },
      { id: "end", position: { x: 600, y: 140 }, data: { kind: "end", label: "End" } },
    ],
    edges: [],
  };
}

export default function App() {
  const [tab, setTab] = useState<Tab>("run");
  const [agents, setAgents] = useState<Agent[]>([]);
  const [toolsCatalog, setToolsCatalog] = useState<ToolDef[]>([]);
  const [workflows, setWorkflows] = useState<WorkflowTemplate[]>([]);
  const [runs, setRuns] = useState<WorkflowRun[]>([]);

  const [selectedWorkflowId, setSelectedWorkflowId] = useState<string>("");
  const [inputText, setInputText] = useState<string>("Summarize what I should do tonight.");

  const [activeRunId, setActiveRunId] = useState<string>("");
  const [timeline, setTimeline] = useState<TimelineRow[]>([]);
  const [runDetail, setRunDetail] = useState<WorkflowRun | null>(null);

  const refreshActiveRun = useCallback(async () => {
    if (!activeRunId) return;
    try {
      const [evts, msgs, run] = await Promise.all([
        api<ApiRunEvent[]>(`/runs/${activeRunId}/events`),
        api<ApiChatMessage[]>(`/runs/${activeRunId}/messages`),
        api<WorkflowRun>(`/runs/${activeRunId}`),
      ]);
      setTimeline(mergeTimeline(msgs, evts));
      setRunDetail(run);
    } catch (e) {
      // Stale run id (e.g. UI kept polling after Docker volume wipe / new DB).
      if (e instanceof Error && /^404\b/.test(e.message)) {
        setActiveRunId("");
        setTimeline([]);
        setRunDetail(null);
        return;
      }
      console.error(e);
    }
  }, [activeRunId]);

  const pipelineWorkflows = useMemo(
    () => workflows.filter((w) => w.template_kind === "pipeline" || w.template_kind === "custom_ui"),
    [workflows],
  );

  const selectedWorkflow = useMemo(
    () => workflows.find((w) => w.id === selectedWorkflowId) || null,
    [workflows, selectedWorkflowId],
  );

  const [builderWorkflowId, setBuilderWorkflowId] = useState<string>("");
  const [builderSlug, setBuilderSlug] = useState("my_workflow");
  const [builderName, setBuilderName] = useState("My workflow");
  const [builderDesc, setBuilderDesc] = useState("");
  const [builderErr, setBuilderErr] = useState<string>("");
  const [builderSelId, setBuilderSelId] = useState<string>("");

  const [nodes, setNodes, onNodesChange] = useNodesState<Node>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);

  const selectedBuilderWf = useMemo(
    () => workflows.find((w) => w.id === builderWorkflowId) || null,
    [workflows, builderWorkflowId],
  );

  async function refresh(opts?: { preserveWorkflowSelectors?: boolean }) {
    const [a, t, w, r] = await Promise.all([
      api<Agent[]>("/agents"),
      api<ToolDef[]>("/tools"),
      api<WorkflowTemplate[]>("/workflows"),
      api<WorkflowRun[]>("/runs"),
    ]);
    setAgents(a);
    setToolsCatalog(t);
    setWorkflows(w);
    setRuns(r);

    if (opts?.preserveWorkflowSelectors) return;

    const pipes = w.filter((x) => x.template_kind === "pipeline" || x.template_kind === "custom_ui");
    setSelectedWorkflowId((cur) => {
      if (cur && pipes.some((p) => p.id === cur)) return cur;
      return pipes[0]?.id ?? "";
    });
    setBuilderWorkflowId((cur) => {
      if (cur && pipes.some((p) => p.id === cur)) return cur;
      return pipes[0]?.id ?? "";
    });
  }

  useEffect(() => {
    refresh().catch((e) => console.error(e));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!builderWorkflowId) return;
    const wf = workflows.find((w) => w.id === builderWorkflowId);
    if (!wf || (wf.template_kind !== "pipeline" && wf.template_kind !== "custom_ui")) return;
    const x = toRF(wf.definition_json || { nodes: [], edges: [] });
    setNodes(x.nodes);
    setEdges(x.edges);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [builderWorkflowId, workflows]);

  useEffect(() => {
    if (!activeRunId) {
      setTimeline([]);
      return;
    }
    refreshActiveRun().catch(console.error);
    const tick = window.setInterval(() => refreshActiveRun().catch(console.error), 480);
    return () => window.clearInterval(tick);
  }, [activeRunId, refreshActiveRun]);

  useEffect(() => {
    if (!activeRunId) return;
    const wsProto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${wsProto}://${location.host}/ws/runs/${activeRunId}`);
    ws.onmessage = () => refreshActiveRun().catch(console.error);
    return () => ws.close();
  }, [activeRunId, refreshActiveRun]);

  const onConnect = useCallback(
    (params: Connection) => {
      if (!params.source || !params.target) return;
      const srcNode = nodes.find((n) => n.id === params.source);
      const tgtNode = nodes.find((n) => n.id === params.target);
      const srcKind = (srcNode?.data as any)?.kind as string | undefined;
      const tgtKind = (tgtNode?.data as any)?.kind as string | undefined;
      if (srcKind === "end") {
        alert("End cannot have outgoing edges.");
        return;
      }
      if (tgtKind === "start") {
        alert("Cannot connect to Start.");
        return;
      }
      setEdges((eds) => {
        if (eds.some((e) => e.source === params.source && e.target === params.target)) return eds;
        return addEdge({ ...params, markerEnd: { type: MarkerType.ArrowClosed } }, eds);
      });
    },
    [setEdges, nodes],
  );

  async function startRun() {
    const wfId = selectedWorkflowId;
    if (!wfId) {
      alert("Create a workflow in the Builder tab first.");
      return;
    }
    const run = await api<WorkflowRun>("/runs", {
      method: "POST",
      body: JSON.stringify({ workflow_id: wfId, input_text: inputText, channel: "web" }),
    });
    setActiveRunId(run.id);
    setTimeline([]);
    setRunDetail(run);
    await refresh();
  }

  const [draftTools, setDraftTools] = useState<string[]>([]);

  function toggleDraftTool(id: string) {
    setDraftTools((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  }

  const [draftAgent, setDraftAgent] = useState<Partial<Agent>>({
    name: "",
    role: "assistant",
    system_prompt: "",
    model: "llama3.2:1b",
    tools_json: [],
    channels_json: ["web"],
    schedule_cron: "",
    memory_profile: "",
    skills_json: [],
    interaction_rules: "",
    guardrails: "",
  });

  async function createAgent() {
    await api("/agents", {
      method: "POST",
      body: JSON.stringify({
        name: draftAgent.name,
        role: draftAgent.role,
        system_prompt: draftAgent.system_prompt,
        model: draftAgent.model,
        tools_json: draftTools,
        channels_json: draftAgent.channels_json ?? [],
        schedule_cron: draftAgent.schedule_cron || null,
        memory_profile: draftAgent.memory_profile || null,
        skills_json: draftAgent.skills_json ?? [],
        interaction_rules: draftAgent.interaction_rules || null,
        guardrails: draftAgent.guardrails || null,
      }),
    });
    await refresh();
  }

  async function saveBuilderDefinition() {
    setBuilderErr("");
    const wfId = builderWorkflowId;
    if (!wfId) {
      setBuilderErr("Choose a workflow in the list above (not “(none)”), then save.");
      return;
    }
    const ids = nodes.map((n) => n.id);
    const seen = new Set<string>();
    for (const id of ids) {
      if (seen.has(id)) {
        setBuilderErr(`Duplicate canvas node id "${id}" — each node needs a unique id (avoid duplicate/paste without changing id).`);
        return;
      }
      seen.add(id);
    }
    const body = serialize(nodes, edges);
    body.edges = normalizePipelineEdges(body.edges);
    const updated = await api<WorkflowTemplate>(`/workflows/${wfId}`, {
      method: "PATCH",
      body: JSON.stringify({ definition_json: body }),
    });
    await refresh({ preserveWorkflowSelectors: true });
    setWorkflows((prev) => prev.map((w) => (w.id === wfId ? updated : w)));
  }

  async function createPipelineWorkflow() {
    setBuilderErr("");
    const wf = await api<WorkflowTemplate>("/workflows", {
      method: "POST",
      body: JSON.stringify({
        slug: builderSlug.trim(),
        name: builderName.trim(),
        description: builderDesc.trim(),
        template_kind: "pipeline",
        definition_json: scratchDefinition(),
      }),
    });
    const g = toRF(wf.definition_json || scratchDefinition());
    setBuilderWorkflowId(wf.id);
    setSelectedWorkflowId(wf.id);
    setNodes(g.nodes);
    setEdges(g.edges);
    setBuilderSelId("");
    await refresh({ preserveWorkflowSelectors: true });
  }

  async function deletePipelineWorkflow() {
    const wfId = builderWorkflowId;
    if (!wfId) return;
    if (!confirm("Delete this workflow? No runs must exist.")) return;
    await api(`/workflows/${wfId}`, { method: "DELETE" });
    setBuilderWorkflowId("");
    await refresh();
  }

  function addAgentNode() {
    const id = `agent_${crypto.randomUUID().slice(0, 8)}`;
    const fallback = agents[0]?.id || "";
    setNodes((nds) =>
      nds.concat({
        id,
        position: { x: 220 + nds.length * 40, y: 60 + nds.length * 20 },
        data: { kind: "agent", label: "Agent", agent_id: fallback },
      }),
    );
  }

  function resetSimpleChainTemplate() {
    const aid = agents[0]?.id || "";
    const x = toRF(defaultDefinition(aid));
    setNodes(x.nodes);
    setEdges(x.edges);
  }

  function addOrchestratorNode() {
    const id = `orch_${crypto.randomUUID().slice(0, 8)}`;
    const fallback = agents[0]?.id || "";
    setNodes((nds) =>
      nds.concat({
        id,
        position: { x: 220 + nds.length * 40, y: 60 + nds.length * 20 },
        data: { kind: "orchestrator", label: "Orchestrator", agent_id: fallback },
      }),
    );
  }

  return (
    <div className="page">
      <h2 style={{ marginTop: 0 }}>Agent Orchestration</h2>
      <div className="muted">
        Create <strong>agents</strong> (attach pre-built tools), wire workflows from Start to End — acyclic graphs branch/merge; cyclic orchestrator loops are supported with JSON routing (see Workflow builder).
        Then run.
      </div>

      <div className="tabs">
        <button className={`tab ${tab === "run" ? "active" : ""}`} onClick={() => setTab("run")}>
          Run
        </button>
        <button className={`tab ${tab === "agents" ? "active" : ""}`} onClick={() => setTab("agents")}>
          Agents & tools
        </button>
        <button className={`tab ${tab === "builder" ? "active" : ""}`} onClick={() => setTab("builder")}>
          Workflow builder
        </button>
      </div>

      {tab === "run" ? (
        <div className="row">
          <div className="card">
            <label>Workflow</label>
            <select
              value={selectedWorkflowId}
              onChange={(e) => setSelectedWorkflowId(e.target.value)}
              disabled={!pipelineWorkflows.length}
            >
              {!pipelineWorkflows.length ? (
                <option value="">No workflows yet — use Workflow builder</option>
              ) : (
                pipelineWorkflows.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.name} ({w.slug})
                  </option>
                ))
              )}
            </select>

            <div style={{ height: 12 }} />

            <label>Input</label>
            <textarea value={inputText} onChange={(e) => setInputText(e.target.value)} />

            <div style={{ height: 12 }} />

            <button onClick={() => startRun().catch((e) => alert(String(e)))}>Run</button>

            <div style={{ height: 12 }} />

            {runDetail ? (
              <div className="muted">
                <div>
                  <strong>status:</strong> {runDetail.status}
                </div>
                <div>
                  <strong>tokens:</strong> prompt {runDetail.tokens_prompt} / completion {runDetail.tokens_completion}
                </div>
                <div style={{ marginTop: 10 }}>
                  <strong>output</strong>
                </div>
                <div className="log">{runDetail.output_text || "(pending)"}</div>
              </div>
            ) : null}
          </div>

          <div className="card">
            <label>Run trace ({activeRunId ? activeRunId.slice(0, 8) + "…" : "none"})</label>
            <div className="muted" style={{ marginBottom: 10 }}>
              Transcript-style log: <strong>User message</strong>, <strong>Bot response</strong>, <strong>Tool call</strong> /{" "}
              <strong>Tool result</strong>, then <code>----</code> separators. Oldest first; updates while the run is active.
            </div>
            <RunTraceTimeline rows={timeline} />
            <div style={{ height: 12 }} />
            <button className="secondary" onClick={() => refreshActiveRun().catch(console.error)}>
              Refresh trace
            </button>
            <button className="secondary" style={{ marginLeft: 8 }} onClick={() => refresh().catch(console.error)}>
              Refresh lists
            </button>
            <div style={{ marginTop: 12 }} className="muted">
              Recent runs
            </div>
            <div className="list" style={{ marginTop: 10 }}>
              {runs.slice(0, 8).map((r) => (
                <div key={r.id} className="item">
                  <strong>{r.id.slice(0, 8)}…</strong> — {r.status}{" "}
                  <button className="secondary" style={{ float: "right", padding: "6px 8px" }} onClick={() => setActiveRunId(r.id)}>
                    watch
                  </button>
                  <div className="muted" style={{ marginTop: 6 }}>
                    {r.input_text.slice(0, 120)}
                    {r.input_text.length > 120 ? "…" : ""}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      ) : null}

      {tab === "agents" ? (
        <div className="row">
          <div className="card">
            <h3 style={{ marginTop: 0 }}>New agent</h3>
            <label>Name</label>
            <input value={draftAgent.name || ""} onChange={(e) => setDraftAgent({ ...draftAgent, name: e.target.value })} />
            <label style={{ marginTop: 10 }}>Role</label>
            <input value={draftAgent.role || ""} onChange={(e) => setDraftAgent({ ...draftAgent, role: e.target.value })} />
            <label style={{ marginTop: 10 }}>System prompt</label>
            <textarea value={draftAgent.system_prompt || ""} onChange={(e) => setDraftAgent({ ...draftAgent, system_prompt: e.target.value })} />

            <label style={{ marginTop: 10 }}>Pre-built tools</label>
            <div className="muted" style={{ marginBottom: 8 }}>
              Toggle tools this agent may call (Ollama tool-calling).
            </div>
            <div className="tools-catalog">
              {toolsCatalog.map((t) => {
                const inputId = `tool-${t.id}`;
                return (
                  <div key={t.id} className="tools-catalog-row">
                    <input
                      id={inputId}
                      type="checkbox"
                      checked={draftTools.includes(t.id)}
                      onChange={() => toggleDraftTool(t.id)}
                    />
                    <label htmlFor={inputId} className="tools-catalog-label">
                      <strong>{t.id}</strong>
                      <span className="tools-catalog-desc">{t.description}</span>
                    </label>
                  </div>
                );
              })}
            </div>

            <div style={{ height: 12 }} />
            <button onClick={() => createAgent().catch((e) => alert(String(e)))}>Create agent</button>
          </div>

          <div className="card">
            <h3 style={{ marginTop: 0 }}>Agents</h3>
            <div className="list">
              {agents.map((a) => (
                <div key={a.id} className="item">
                  <h4 style={{ margin: "0 0 6px 0" }}>
                    {a.name} <span className="muted">({a.role})</span>
                  </h4>
                  <div className="muted" style={{ fontSize: 12 }}>
                    tools: {JSON.stringify(a.tools_json)}
                  </div>
                  <p style={{ margin: "8px 0 0 0" }}>{a.system_prompt?.slice(0, 200) || ""}</p>
                  <div className="muted" style={{ fontSize: 12, marginTop: 6 }}>
                    id: {a.id}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      ) : null}

      {tab === "builder" ? (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Workflow graph</h3>
          <div className="muted">
            Exactly one <strong>Start</strong> and one <strong>End</strong>. <strong>Acyclic</strong> graphs run in parallel layers (branch + merge).{" "}
            <strong>Cycles</strong> (e.g. orchestrator ↔ specialist agents until done) are allowed if <strong>Start</strong> has only one outgoing edge;
            an orchestrator with multiple outgoing edges must end its reply with JSON routing{" "}
            <code style={{ whiteSpace: "nowrap" }}>{`{"workflow_route":"<next_node_id>"}`}</code> or{" "}
            <code style={{ whiteSpace: "nowrap" }}>{`{"workflow_route":"end"}`}</code>.{" "}
            <strong>Create workflow</strong> opens Start + End only; use <strong>Reset Start→Agent→End</strong> for a minimal chain.
          </div>

          <div style={{ height: 12 }} />

          <div className="row">
            <div className="card" style={{ margin: 0 }}>
              <label>Workflow</label>
              <select value={builderWorkflowId} onChange={(e) => setBuilderWorkflowId(e.target.value)}>
                <option value="">(none)</option>
                {pipelineWorkflows.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.name} ({w.slug})
                  </option>
                ))}
              </select>

              <label style={{ marginTop: 10 }}>New slug</label>
              <input value={builderSlug} onChange={(e) => setBuilderSlug(e.target.value)} />
              <label style={{ marginTop: 10 }}>Name</label>
              <input value={builderName} onChange={(e) => setBuilderName(e.target.value)} />
              <label style={{ marginTop: 10 }}>Description</label>
              <input value={builderDesc} onChange={(e) => setBuilderDesc(e.target.value)} />

              <div style={{ height: 12 }} />
              <button className="secondary" onClick={() => createPipelineWorkflow().catch((e) => alert(String(e)))}>
                Create workflow
              </button>
              <button className="secondary" style={{ marginLeft: 8 }} onClick={() => deletePipelineWorkflow().catch((e) => alert(String(e)))}>
                Delete
              </button>

              <div style={{ height: 12 }} />
              <button
                type="button"
                onClick={() => saveBuilderDefinition().catch((e) => setBuilderErr(String(e)))}
              >
                Save graph
              </button>
              {builderErr ? <div style={{ marginTop: 10, color: "#ffb4b4" }}>{builderErr}</div> : null}
              <div style={{ marginTop: 10 }} className="muted">
                Editing: <strong>{selectedBuilderWf?.slug || "—"}</strong>
              </div>
            </div>

            <div className="card" style={{ margin: 0 }}>
              <label>Node</label>
              <BuilderInspector selectedId={builderSelId} nodes={nodes} agents={agents} setNodes={setNodes} />
            </div>
          </div>

          <div style={{ height: 12 }} />

          <div className="flow">
            <ReactFlow
              nodes={nodes}
              edges={edges}
              fitView
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              onConnect={onConnect}
              onNodeClick={(_, n) => setBuilderSelId(n.id)}
              nodesDraggable
              nodesConnectable
              elementsSelectable
            >
              <MiniMap />
              <Controls />
              <Background />
              <Panel position="top-left">
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <button className="secondary" onClick={addAgentNode}>
                    Add agent node
                  </button>
                  <button className="secondary" onClick={addOrchestratorNode}>
                    Add orchestrator node
                  </button>
                  <button className="secondary" onClick={resetSimpleChainTemplate}>
                    Reset Start→Agent→End
                  </button>
                  <button className="secondary" onClick={() => refresh().catch(console.error)}>
                    Reload
                  </button>
                </div>
              </Panel>
            </ReactFlow>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function cloneNodeData(data: unknown): Record<string, unknown> {
  return data && typeof data === "object" && !Array.isArray(data) ? { ...(data as Record<string, unknown>) } : {};
}

function BuilderInspector(props: {
  selectedId: string;
  nodes: Node[];
  agents: Agent[];
  setNodes: React.Dispatch<React.SetStateAction<Node[]>>;
}) {
  const selected = props.nodes.find((n) => n.id === props.selectedId);
  const kind = (selected?.data as any)?.kind as string | undefined;

  return (
    <div>
      <label>Node id</label>
      <input value={props.selectedId} readOnly />

      {!selected ? <div className="muted" style={{ marginTop: 10 }}>Click a node on the canvas.</div> : null}

      {selected && (kind === "agent" || kind === "orchestrator") ? (
        <div style={{ marginTop: 10 }} key={props.selectedId}>
          <label>Node role</label>
          <select
            key={`kind-${props.selectedId}`}
            value={kind === "orchestrator" ? "orchestrator" : "agent"}
            onChange={(e) => {
              const newKind = e.target.value;
              const editingNodeId = props.selectedId;
              props.setNodes((nds) =>
                nds.map((n) => {
                  if (n.id !== editingNodeId) return n;
                  return {
                    ...n,
                    data: {
                      ...cloneNodeData(n.data),
                      kind: newKind,
                      label: newKind === "orchestrator" ? "Orchestrator" : "Agent",
                    },
                  };
                }),
              );
            }}
          >
            <option value="agent">Agent</option>
            <option value="orchestrator">Orchestrator</option>
          </select>

          <label style={{ marginTop: 10 }}>Agent (bound by UUID)</label>
          <select
            key={`agent-bind-${props.selectedId}`}
            value={String((selected.data as any)?.agent_id ?? "")}
            onChange={(e) => {
              const v = e.target.value;
              const editingNodeId = props.selectedId;
              props.setNodes((nds) =>
                nds.map((n) => {
                  if (n.id !== editingNodeId) return n;
                  return {
                    ...n,
                    data: { ...cloneNodeData(n.data), agent_id: v },
                  };
                }),
              );
            }}
          >
            <option value="">(pick)</option>
            {props.agents.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name} · {a.id.slice(0, 8)}…
              </option>
            ))}
          </select>

          <label style={{ marginTop: 10 }}>Label</label>
          <input
            key={`label-${props.selectedId}`}
            value={String((selected.data as any)?.label ?? "")}
            onChange={(e) => {
              const v = e.target.value;
              const editingNodeId = props.selectedId;
              props.setNodes((nds) =>
                nds.map((n) => {
                  if (n.id !== editingNodeId) return n;
                  return {
                    ...n,
                    data: { ...cloneNodeData(n.data), label: v },
                  };
                }),
              );
            }}
          />
          {kind === "orchestrator" ? (
            <div className="muted" style={{ marginTop: 10, fontSize: 12 }}>
              If this node has <strong>multiple outgoing edges</strong>, the bound agent&apos;s reply must include JSON such as{" "}
              <code style={{ whiteSpace: "pre-wrap" }}>{`{"workflow_route":"worker_node_id"}`}</code> or{" "}
              <code style={{ whiteSpace: "pre-wrap" }}>{`{"workflow_route":"end"}`}</code> (use the exact target node id from the canvas). Single outgoing edge:
              no routing JSON needed.
            </div>
          ) : (
            <div className="muted" style={{ marginTop: 8, fontSize: 12 }}>
              Each graph node has its own id (above). Agent nodes need exactly one outgoing edge when the workflow contains cycles.
            </div>
          )}
        </div>
      ) : null}

      {selected && kind === "start" ? <div className="muted" style={{ marginTop: 10 }}>Start</div> : null}
      {selected && kind === "end" ? <div className="muted" style={{ marginTop: 10 }}>End</div> : null}
    </div>
  );
}
