import {
  BarChart, Bar, XAxis, YAxis, Tooltip, Legend, ResponsiveContainer,
  CartesianGrid, LabelList,
} from 'recharts';
import { useState } from 'react';
import BenchmarkDetail from './BenchmarkDetail';

/* ------------------------------------------------------------------ */
/* Types                                                               */
/* ------------------------------------------------------------------ */

interface TaskResult {
  task_id: string;
  traditional_reward: number;
  ontoskills_reward: number;
  traditional_passed: boolean;
  ontoskills_passed: boolean;
}

interface Summary {
  pass_rate: number;
  avg_reward: number;
  tasks_passed: number;
  total_tasks: number;
  avg_input_tokens: number;
  avg_output_tokens: number;
  total_cost_usd: number;
  tasks_partial?: number;
  tasks_failed?: number;
}

interface ComparisonData {
  benchmark: string;
  model: string;
  date: string;
  traditional: Summary;
  ontoskills: Summary;
  per_task: TaskResult[];
}

/* ------------------------------------------------------------------ */
/* Embedded data                                                       */
/* ------------------------------------------------------------------ */

const DATA: ComparisonData = {
  "benchmark": "skillsbench",
  "model": "glm-5.1",
  "date": "2026-04-30",
  "traditional": {
    "pass_rate": 0.391, "avg_reward": 0.504, "tasks_passed": 9, "total_tasks": 23,
    "avg_input_tokens": 20411, "avg_output_tokens": 7795, "total_cost_usd": 10.70,
    "tasks_partial": 4, "tasks_failed": 10,
  },
  "ontoskills": {
    "pass_rate": 0.478, "avg_reward": 0.561, "tasks_passed": 11, "total_tasks": 23,
    "avg_input_tokens": 15111, "avg_output_tokens": 5703, "total_cost_usd": 7.11,
    "tasks_partial": 3, "tasks_failed": 9,
  },
  "per_task": [
    {"task_id": "3d-scan-calc", "traditional_reward": 1.000, "ontoskills_reward": 1.000, "traditional_passed": true, "ontoskills_passed": true},
    {"task_id": "adaptive-cruise-control", "traditional_reward": 0.000, "ontoskills_reward": 0.000, "traditional_passed": false, "ontoskills_passed": false},
    {"task_id": "earthquake-plate-calc", "traditional_reward": 1.000, "ontoskills_reward": 1.000, "traditional_passed": true, "ontoskills_passed": true},
    {"task_id": "econ-detrending", "traditional_reward": 1.000, "ontoskills_reward": 1.000, "traditional_passed": true, "ontoskills_passed": true},
    {"task_id": "edit-pdf", "traditional_reward": 0.889, "ontoskills_reward": 0.889, "traditional_passed": false, "ontoskills_passed": false},
    {"task_id": "exceltable-in-ppt", "traditional_reward": 1.000, "ontoskills_reward": 1.000, "traditional_passed": true, "ontoskills_passed": true},
    {"task_id": "flink-query", "traditional_reward": 0.000, "ontoskills_reward": 0.000, "traditional_passed": false, "ontoskills_passed": false},
    {"task_id": "flood-risk-analysis", "traditional_reward": 0.000, "ontoskills_reward": 0.000, "traditional_passed": false, "ontoskills_passed": false},
    {"task_id": "glm-lake-mendota", "traditional_reward": 0.000, "ontoskills_reward": 1.000, "traditional_passed": false, "ontoskills_passed": true},
    {"task_id": "invoice-fraud", "traditional_reward": 1.000, "ontoskills_reward": 1.000, "traditional_passed": true, "ontoskills_passed": true},
    {"task_id": "jax-computing", "traditional_reward": 1.000, "ontoskills_reward": 1.000, "traditional_passed": true, "ontoskills_passed": true},
    {"task_id": "jpg-ocr-stat", "traditional_reward": 0.000, "ontoskills_reward": 0.000, "traditional_passed": false, "ontoskills_passed": false},
    {"task_id": "multilingual-video", "traditional_reward": 0.000, "ontoskills_reward": 0.000, "traditional_passed": false, "ontoskills_passed": false},
    {"task_id": "pddl-tpp-planning", "traditional_reward": 0.500, "ontoskills_reward": 1.000, "traditional_passed": false, "ontoskills_passed": true},
    {"task_id": "protein-expression", "traditional_reward": 1.000, "ontoskills_reward": 1.000, "traditional_passed": true, "ontoskills_passed": true},
    {"task_id": "quantum-numerical", "traditional_reward": 1.000, "ontoskills_reward": 1.000, "traditional_passed": true, "ontoskills_passed": true},
    {"task_id": "r2r-mpc-control", "traditional_reward": 0.000, "ontoskills_reward": 0.000, "traditional_passed": false, "ontoskills_passed": false},
    {"task_id": "sales-pivot", "traditional_reward": 0.900, "ontoskills_reward": 0.000, "traditional_passed": false, "ontoskills_passed": false},
    {"task_id": "simpo-code", "traditional_reward": 0.000, "ontoskills_reward": 0.000, "traditional_passed": false, "ontoskills_passed": false},
    {"task_id": "spring-boot", "traditional_reward": 0.300, "ontoskills_reward": 0.300, "traditional_passed": false, "ontoskills_passed": false},
    {"task_id": "syzkaller-ppdev", "traditional_reward": 0.000, "ontoskills_reward": 0.714, "traditional_passed": false, "ontoskills_passed": false},
    {"task_id": "taxonomy-tree", "traditional_reward": 0.000, "ontoskills_reward": 0.000, "traditional_passed": false, "ontoskills_passed": false},
    {"task_id": "virtualhome-agent", "traditional_reward": 1.000, "ontoskills_reward": 1.000, "traditional_passed": true, "ontoskills_passed": true},
  ],
};

/* ------------------------------------------------------------------ */
/* Model pricing                                                       */
/* ------------------------------------------------------------------ */

interface ModelPrice {
  label: string;
  input: number;   // $/MTok
  output: number;  // $/MTok
  used: boolean;   // true = the model actually ran the benchmark
}

const MODELS: Record<string, ModelPrice> = {
  "glm-5.1":        { label: "GLM-5.1",         input: 1.40, output: 4.40, used: true },
  "glm-5":          { label: "GLM-5",            input: 1.00, output: 3.20, used: false },
  "glm-5-turbo":    { label: "GLM-5 Turbo",      input: 1.20, output: 4.00, used: false },
  "glm-4.7":        { label: "GLM-4.7",          input: 0.60, output: 2.20, used: false },
  "claude-opus":    { label: "Claude Opus 4.7",   input: 15.00, output: 75.00, used: false },
  "claude-sonnet":  { label: "Claude Sonnet 4.6",     input: 3.00, output: 15.00, used: false },
  "claude-haiku":   { label: "Claude Haiku 4.5",      input: 0.80, output: 4.00, used: false },
  "gpt-5.4":        { label: "GPT-5.4",           input: 2.50, output: 15.00, used: false },
  "gpt-5.4-mini":   { label: "GPT-5.4 mini",      input: 0.75, output: 4.50, used: false },
};

const TOTAL_INPUT_TRAD = DATA.traditional.total_tasks * DATA.traditional.avg_input_tokens;
const TOTAL_OUTPUT_TRAD = DATA.traditional.total_tasks * DATA.traditional.avg_output_tokens;
const TOTAL_INPUT_ONTO = DATA.ontoskills.total_tasks * DATA.ontoskills.avg_input_tokens;
const TOTAL_OUTPUT_ONTO = DATA.ontoskills.total_tasks * DATA.ontoskills.avg_output_tokens;

function modelCost(m: ModelPrice, mode: 'traditional' | 'ontoskills'): number {
  const inp = mode === 'traditional' ? TOTAL_INPUT_TRAD : TOTAL_INPUT_ONTO;
  const out = mode === 'traditional' ? TOTAL_OUTPUT_TRAD : TOTAL_OUTPUT_ONTO;
  return (inp * m.input + out * m.output) / 1_000_000;
}

/* ------------------------------------------------------------------ */
/* Copy                                                               */
/* ------------------------------------------------------------------ */

type Lang = 'en' | 'zh';

const copyEn = {
  avgScore: 'Avg Score',
  passRate: 'Pass Rate',
  tokensPerTask: 'Tokens / Task',
  costOf: (model: string) => `Cost (${model})`,
  solvedA: 'OntoSkills solved',
  solvedB: 'that Traditional failed',
  overall: (onto: number, total: number, trad: number) =>
    `Overall, OntoSkills passed ${onto}/${total} vs ${trad}/${total}.`,
  perTaskTitle: 'Per-Task Score',
  perTaskNote: 'Score = tests passed / tests total. Evaluated via Docker + pytest (deterministic).',
  tokenTitle: 'Token Usage',
  tokenNote: (model: string, total: number) =>
    `Per-task averages measured from ${model} (claude engine, ${total} tasks, seed=7). OntoSkills uses MCP tool calls instead of reading full markdown files.`,
  inputTokens: 'Input Tokens / Task',
  outputTokens: 'Output Tokens / Task',
  totalTokens: 'Total Tokens / Task',
  costTitle: 'Estimated Cost by Model',
  costNote: (model: string, total: number) =>
    `Token usage measured from ${model} benchmark (${total} tasks, seed=7). Costs for other models are extrapolated from the same token counts; they did not run the benchmark. Savings = (Traditional cost - OntoSkills cost) / Traditional cost.`,
  colModel: 'Model',
  colInput: 'Input $/MTok',
  colOutput: 'Output $/MTok',
  colTraditional: 'Traditional',
  colOnto: 'OntoSkills',
  colSavings: 'Savings',
  actual: 'actual',
  tasksTitle: 'Task Results — click a row for details',
  colTask: 'Task',
  colDelta: 'Delta',
  legendTraditional: 'Traditional',
  legendOnto: 'OntoSkills',
};

const copyZh: typeof copyEn = {
  avgScore: '平均得分',
  passRate: '通过率',
  tokensPerTask: '令牌 / 任务',
  costOf: (model: string) => `成本（${model}）`,
  solvedA: 'OntoSkills 解决了',
  solvedB: '个传统模式失败的任务',
  overall: (onto: number, total: number, trad: number) =>
    `总体而言，OntoSkills 通过 ${onto}/${total}，传统为 ${trad}/${total}。`,
  perTaskTitle: '逐任务得分',
  perTaskNote: '得分 = 通过测试数 / 测试总数。在 Docker 容器中运行并由 pytest 评分（确定性）。',
  tokenTitle: '令牌使用',
  tokenNote: (model: string, total: number) =>
    `每任务平均值，测量自 ${model}（claude 引擎，${total} 个任务，seed=7）。OntoSkills 使用 MCP 工具调用，而不是阅读完整的 markdown 文件。`,
  inputTokens: '输入令牌 / 任务',
  outputTokens: '输出令牌 / 任务',
  totalTokens: '总令牌 / 任务',
  costTitle: '按模型估算的成本',
  costNote: (model: string, total: number) =>
    `令牌用量测量自 ${model} 基准测试（${total} 个任务，seed=7）。其他模型的成本由相同令牌数外推，它们并未运行该基准测试。节省 =（传统成本 - OntoSkills 成本）/ 传统成本。`,
  colModel: '模型',
  colInput: '输入 $/MTok',
  colOutput: '输出 $/MTok',
  colTraditional: '传统',
  colOnto: 'OntoSkills',
  colSavings: '节省',
  actual: '实际',
  tasksTitle: '任务结果 — 点击某一行查看详情',
  colTask: '任务',
  colDelta: '差值',
  legendTraditional: '传统',
  legendOnto: 'OntoSkills',
};

/* ------------------------------------------------------------------ */
/* Helpers                                                             */
/* ------------------------------------------------------------------ */

const TRAD = '#9763e1';  // --accent-purple
const ONTO = '#52c7e8';  // --accent-cyan
const PASS = '#85f496';  // --accent-mint
const PARTIAL = '#fbbf24';
const FAIL = '#6b7280';

function rewardCell(v: number) {
  if (v >= 1.0) return <span style={{ color: PASS, fontWeight: 700, fontSize: 13 }}>PASS</span>;
  if (v > 0) return <span style={{ color: PARTIAL, fontWeight: 700, fontSize: 13 }}>{(v * 100).toFixed(0)}%</span>;
  return <span style={{ color: FAIL, fontSize: 13 }}>-</span>;
}

function fmtTok(n: number) {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}k`;
  return String(n);
}

/* ------------------------------------------------------------------ */
/* Section wrapper                                                     */
/* ------------------------------------------------------------------ */

function Section({ title, children, note }: { title: string; children: React.ReactNode; note?: string }) {
  return (
    <div style={{
      background: 'var(--bg-elevated)',
      border: '1px solid var(--border)',
      borderRadius: 12,
      padding: 24,
      marginBottom: 24,
      overflow: 'hidden',
      minWidth: 0,
    }}>
      <h3 style={{ marginTop: 0, marginBottom: note ? 4 : 16, fontSize: 16, fontWeight: 700, color: 'var(--text-primary)' }}>
        {title}
      </h3>
      {note && <p style={{ marginTop: 0, marginBottom: 16, fontSize: 12, color: 'var(--text-muted)' }}>{note}</p>}
      {children}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Per-task chart                                                      */
/* ------------------------------------------------------------------ */

function RewardChart({ tradLabel, ontoLabel }: { tradLabel: string; ontoLabel: string }) {
  const chartData = DATA.per_task.map(t => ({
    name: t.task_id.length > 16 ? t.task_id.slice(0, 14) + '...' : t.task_id,
    [tradLabel]: t.traditional_reward,
    [ontoLabel]: t.ontoskills_reward,
  }));

  return (
    <ResponsiveContainer width="100%" height={300}>
      <BarChart data={chartData} margin={{ top: 28, right: 12, bottom: 48, left: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.06)" />
        <XAxis
          dataKey="name"
          tick={{ fontSize: 10, fill: 'var(--text-muted)' }}
          stroke="rgba(255,255,255,0.06)"
          angle={-40}
          textAnchor="end"
          interval={0}
        />
        <YAxis
          domain={[0, 1]}
          tick={{ fontSize: 11, fill: 'var(--text-muted)' }}
          stroke="rgba(255,255,255,0.06)"
          tickFormatter={v => `${(v * 100).toFixed(0)}%`}
          width={40}
        />
        <Tooltip
          formatter={(value: number | undefined, name: string) => [
            `${((value ?? 0) * 100).toFixed(0)}%`,
            name,
          ]}
          contentStyle={{
            background: '#1a1a1a',
            border: '1px solid rgba(255,255,255,0.12)',
            borderRadius: 8,
            fontSize: 12,
            color: '#f5f5f5',
          }}
          itemStyle={{ color: '#f5f5f5' }}
        />
        <Legend wrapperStyle={{ fontSize: 12, paddingTop: 8 }} />
        <Bar dataKey={tradLabel} fill={TRAD} radius={[3, 3, 0, 0]} maxBarSize={28}>
          <LabelList dataKey={tradLabel} position="top" fontSize={10} fontWeight={600}
            fill="var(--text-muted)"
            formatter={(v: number | string) => !v || v === 0 ? '' : `${(Number(v) * 100).toFixed(0)}%`}
          />
        </Bar>
        <Bar dataKey={ontoLabel} fill={ONTO} radius={[3, 3, 0, 0]} maxBarSize={28}>
          <LabelList dataKey={ontoLabel} position="top" fontSize={10} fontWeight={600}
            fill="var(--text-muted)"
            formatter={(v: number | string) => !v || v === 0 ? '' : `${(Number(v) * 100).toFixed(0)}%`}
          />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

/* ------------------------------------------------------------------ */
/* Main component                                                      */
/* ------------------------------------------------------------------ */

export default function BenchmarkApp({ lang = 'en' }: { lang?: Lang }) {
  const L = lang === 'zh' ? copyZh : copyEn;
  const t = DATA.traditional;
  const o = DATA.ontoskills;
  const deltaReward = o.avg_reward - t.avg_reward;
  const deltaTokenPct = (((t.avg_input_tokens + t.avg_output_tokens) - (o.avg_input_tokens + o.avg_output_tokens)) / (t.avg_input_tokens + t.avg_output_tokens) * 100);

  const [selectedTaskId, setSelectedTaskId] = useState<string | null>(null);

  const totalTasks = t.total_tasks;
  const tradPassed = DATA.per_task.filter(x => x.traditional_passed).length;
  const ontoPassed = DATA.per_task.filter(x => x.ontoskills_passed).length;
  const ontoOnly = DATA.per_task.filter(x => x.ontoskills_passed && !x.traditional_passed).length;

  const selectedTask = selectedTaskId
    ? DATA.per_task.find(x => x.task_id === selectedTaskId) ?? null
    : null;

  // Build minimal TaskData for the detail view
  const buildTaskDetail = (pt: typeof DATA.per_task[0]): TaskData => ({
    task_id: pt.task_id,
    best_reward: Math.max(pt.traditional_reward, pt.ontoskills_reward),
    cases: {
      'acp+hints': {
        engine: DATA.model, model: DATA.model, mode: 'acp', hints: true,
        best_reward: pt.traditional_reward, passed: pt.traditional_passed,
        attempts: [], attempts_completed: 0,
      },
      'acp-mcp+hints': {
        engine: DATA.model, model: DATA.model, mode: 'acp-mcp', hints: true,
        best_reward: pt.ontoskills_reward, passed: pt.ontoskills_passed,
        attempts: [], attempts_completed: 0,
      },
    },
  });

  return (
    <div style={{ width: '100%', minWidth: 0 }}>

      {/* -- Headline metrics -- */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: 12, marginBottom: 28 }}>
        {[
          {
            label: L.avgScore,
            trad: `${(t.avg_reward * 100).toFixed(0)}%`,
            onto: `${(o.avg_reward * 100).toFixed(0)}%`,
            delta: deltaReward > 0 ? `+${(deltaReward * 100).toFixed(0)}pp` : undefined,
          },
          {
            label: L.passRate,
            trad: `${(t.pass_rate * 100).toFixed(0)}%`,
            onto: `${(o.pass_rate * 100).toFixed(0)}%`,
            delta: o.pass_rate > t.pass_rate ? `+${((o.pass_rate - t.pass_rate) * 100).toFixed(0)}pp` : undefined,
          },
          {
            label: L.tokensPerTask,
            trad: fmtTok(t.avg_input_tokens + t.avg_output_tokens),
            onto: fmtTok(o.avg_input_tokens + o.avg_output_tokens),
            delta: deltaTokenPct > 0 ? `-${deltaTokenPct.toFixed(0)}%` : undefined,
          },
          {
            label: L.costOf(DATA.model),
            trad: `$${t.total_cost_usd.toFixed(2)}`,
            onto: `$${o.total_cost_usd.toFixed(2)}`,
            delta: t.total_cost_usd > 0 ? `-${((t.total_cost_usd - o.total_cost_usd) / t.total_cost_usd * 100).toFixed(0)}%` : undefined,
          },
        ].map(m => (
          <div key={m.label} style={{
            padding: '14px 16px', borderRadius: 10,
            border: '1px solid var(--border)', background: 'var(--bg-elevated)',
          }}>
            <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: 0.8, marginBottom: 8 }}>
              {m.label}
            </div>
            <div style={{ display: 'flex', alignItems: 'baseline', gap: 6 }}>
              <span style={{ fontSize: 20, fontWeight: 700, color: TRAD, fontFamily: "'JetBrains Mono', monospace" }}>{m.trad}</span>
              <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>vs</span>
              <span style={{ fontSize: 20, fontWeight: 700, color: ONTO, fontFamily: "'JetBrains Mono', monospace" }}>{m.onto}</span>
              {m.delta && (
                <span style={{ fontSize: 11, color: PASS, fontWeight: 600, marginLeft: 2 }}>{m.delta}</span>
              )}
            </div>
          </div>
        ))}
      </div>

      {/* -- Insight banner -- */}
      {ontoOnly > 0 && (
        <div style={{
          padding: '12px 20px', borderRadius: 10, marginBottom: 24,
          background: 'rgba(82,199,232,0.06)',
          border: '1px solid rgba(82,199,232,0.15)',
          fontSize: 13, color: 'var(--text-secondary)', lineHeight: 1.6,
        }}>
          {L.solvedA} <strong style={{ color: ONTO }}>{ontoOnly} {lang === 'zh' ? '个' : <>task{ontoOnly > 1 ? 's' : ''}</>}</strong> {L.solvedB}
          {' '}({DATA.per_task.filter(x => x.ontoskills_passed && !x.traditional_passed).map(x => x.task_id).join(', ')}).
          {ontoPassed > tradPassed && ` ${L.overall(ontoPassed, totalTasks, tradPassed)}`}
        </div>
      )}

      {/* -- Per-task chart -- */}
      <Section title={L.perTaskTitle} note={L.perTaskNote}>
        <RewardChart tradLabel={L.legendTraditional} ontoLabel={L.legendOnto} />
      </Section>

      {/* -- Token usage -- */}
      <Section title={L.tokenTitle} note={L.tokenNote(DATA.model, totalTasks)}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 12 }}>
          {[
            { label: L.inputTokens, trad: t.avg_input_tokens, onto: o.avg_input_tokens },
            { label: L.outputTokens, trad: t.avg_output_tokens, onto: o.avg_output_tokens },
            { label: L.totalTokens, trad: t.avg_input_tokens + t.avg_output_tokens, onto: o.avg_input_tokens + o.avg_output_tokens },
          ].map(row => {
            const diff = ((row.trad - row.onto) / row.trad * 100);
            return (
              <div key={row.label} style={{
                padding: '12px 16px', borderRadius: 8,
                border: '1px solid var(--border)', background: 'rgba(255,255,255,0.02)',
              }}>
                <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: 0.6, marginBottom: 6 }}>
                  {row.label}
                </div>
                <div style={{ display: 'flex', alignItems: 'baseline', gap: 8, fontSize: 14, fontFamily: "'JetBrains Mono', monospace" }}>
                  <span style={{ color: TRAD, fontWeight: 600 }}>{fmtTok(row.trad)}</span>
                  <span style={{ color: 'var(--text-muted)', fontSize: 11 }}>vs</span>
                  <span style={{ color: ONTO, fontWeight: 600 }}>{fmtTok(row.onto)}</span>
                  {diff > 0 && <span style={{ color: PASS, fontSize: 11, fontWeight: 600 }}>-{diff.toFixed(0)}%</span>}
                </div>
              </div>
            );
          })}
        </div>
      </Section>

      {/* -- Cost comparison table -- */}
      <Section
        title={L.costTitle}
        note={L.costNote(DATA.model, totalTasks)}
      >
        <div style={{ overflowX: 'auto', WebkitOverflowScrolling: 'touch' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13, minWidth: 560 }}>
          <thead>
            <tr style={{ borderBottom: '2px solid var(--border)' }}>
              <th style={{ textAlign: 'left', padding: '8px 8px', fontWeight: 600 }}>{L.colModel}</th>
              <th style={{ textAlign: 'right', padding: '8px 8px', fontWeight: 600, color: 'var(--text-muted)', fontSize: 11 }}>{L.colInput}</th>
              <th style={{ textAlign: 'right', padding: '8px 8px', fontWeight: 600, color: 'var(--text-muted)', fontSize: 11 }}>{L.colOutput}</th>
              <th style={{ textAlign: 'right', padding: '8px 8px', fontWeight: 600, color: TRAD }}>{L.colTraditional}</th>
              <th style={{ textAlign: 'right', padding: '8px 8px', fontWeight: 600, color: ONTO }}>{L.colOnto}</th>
              <th style={{ textAlign: 'right', padding: '8px 8px', fontWeight: 600 }}>{L.colSavings}</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(MODELS).map(([id, m]) => {
              const tradCost = modelCost(m, 'traditional');
              const ontoCost = modelCost(m, 'ontoskills');
              const savings = ((tradCost - ontoCost) / tradCost * 100);
              return (
                <tr key={id} style={{
                  borderBottom: '1px solid rgba(255,255,255,0.04)',
                  background: m.used ? 'rgba(82,199,232,0.05)' : 'transparent',
                }}>
                  <td style={{ padding: '8px 8px', fontWeight: m.used ? 600 : 400 }}>
                    {m.label}
                    {m.used && <span style={{ fontSize: 9, marginLeft: 6, color: ONTO, fontWeight: 600, textTransform: 'uppercase', letterSpacing: 0.5 }}>{L.actual}</span>}
                  </td>
                  <td style={{ padding: '8px 8px', textAlign: 'right', color: 'var(--text-muted)', fontFamily: "'JetBrains Mono', monospace", fontSize: 12 }}>
                    ${m.input.toFixed(2)}
                  </td>
                  <td style={{ padding: '8px 8px', textAlign: 'right', color: 'var(--text-muted)', fontFamily: "'JetBrains Mono', monospace", fontSize: 12 }}>
                    ${m.output.toFixed(2)}
                  </td>
                  <td style={{ padding: '8px 8px', textAlign: 'right', fontFamily: "'JetBrains Mono', monospace", color: TRAD }}>
                    ${tradCost.toFixed(2)}
                  </td>
                  <td style={{ padding: '8px 8px', textAlign: 'right', fontFamily: "'JetBrains Mono', monospace", color: ONTO }}>
                    ${ontoCost.toFixed(2)}
                  </td>
                  <td style={{
                    padding: '8px 8px', textAlign: 'right', fontWeight: 600,
                    color: savings > 0 ? PASS : FAIL,
                    fontFamily: "'JetBrains Mono', monospace", fontSize: 12,
                  }}>
                    {savings > 0 ? '-' : '+'}{Math.abs(savings).toFixed(0)}%
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        </div>
      </Section>

      {/* -- Per-task detail table -- */}
      {selectedTaskId && selectedTask ? (
        <BenchmarkDetail
          lang={lang}
          task={buildTaskDetail(selectedTask)}
          onBack={() => setSelectedTaskId(null)}
        />
      ) : (
        <Section title={L.tasksTitle}>
          <div style={{ overflowX: 'auto', WebkitOverflowScrolling: 'touch' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13, minWidth: 420 }}>
            <thead>
              <tr style={{ borderBottom: '2px solid var(--border)' }}>
                <th style={{ textAlign: 'left', padding: '8px 8px', fontWeight: 600 }}>{L.colTask}</th>
                <th style={{ textAlign: 'center', padding: '8px 8px', fontWeight: 600, color: TRAD, minWidth: 80 }}>{L.colTraditional}</th>
                <th style={{ textAlign: 'center', padding: '8px 8px', fontWeight: 600, color: ONTO, minWidth: 80 }}>{L.colOnto}</th>
                <th style={{ textAlign: 'center', padding: '8px 8px', fontWeight: 600, minWidth: 60 }}>{L.colDelta}</th>
              </tr>
            </thead>
            <tbody>
              {DATA.per_task.map(t => {
                const delta = t.ontoskills_reward - t.traditional_reward;
                return (
                  <tr key={t.task_id}
                    onClick={() => setSelectedTaskId(t.task_id)}
                    style={{
                      borderBottom: '1px solid rgba(255,255,255,0.04)',
                      cursor: 'pointer',
                      transition: 'background 0.15s',
                    }}
                    onMouseEnter={e => (e.currentTarget.style.background = 'rgba(255,255,255,0.03)')}
                    onMouseLeave={e => (e.currentTarget.style.background = 'transparent')}
                  >
                    <td style={{ padding: '8px 8px', fontFamily: "'JetBrains Mono', monospace", fontSize: 12 }}>
                      {t.task_id}
                    </td>
                    <td style={{ textAlign: 'center', padding: '8px 8px' }}>{rewardCell(t.traditional_reward)}</td>
                    <td style={{ textAlign: 'center', padding: '8px 8px' }}>{rewardCell(t.ontoskills_reward)}</td>
                    <td style={{ textAlign: 'center', padding: '8px 8px', fontFamily: "'JetBrains Mono', monospace", fontSize: 12,
                      color: delta > 0 ? PASS : delta < 0 ? '#f87171' : 'var(--text-muted)',
                      fontWeight: delta !== 0 ? 600 : 400,
                    }}>
                      {delta > 0 ? '+' : ''}{delta > 0 ? `${(delta * 100).toFixed(0)}%` : delta < 0 ? `${(delta * 100).toFixed(0)}%` : '-'}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          </div>
        </Section>
      )}
    </div>
  );
}
