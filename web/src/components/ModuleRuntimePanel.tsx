import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Alert, Button, Card, Select } from "antd";
import { Link } from "@umijs/max";
import {
  api,
  type ValueWorkbenchResponse,
  type ValueWorkbenchTask,
} from "../services/api";
import { useApi } from "../hooks/useApi";
import { taskFailure } from "./TransparentTaskControls";
import { valuationObservation } from "../services/valuationObservation";
import type { IndustryBoard } from "../types/industryBoard";
import type { Snapshot } from "../types/valuationObservatory";

const modules = [
  ["A", "evidence"],
  ["B", "selection"],
  ["C", "profile"],
  ["D2", "assumptions"],
  ["E1", "update_run_not_projected"],
  ["E2", "cash"],
  ["F1", "valuation"],
  ["F2", "price"],
  ["G1", "decision"],
] as const;

export function RuntimeResults({
  data,
  e1,
}: {
  data: ValueWorkbenchResponse;
  e1?: ReactNode;
}) {
  return (
    <>
      <p>
        以下为本次请求实际读取并核验的产物，不是模块工程完成率，也不证明今日执行过扫描。历史期间以原生结果为准。
      </p>
      {modules.map(([id, sectionId]) => {
        if (id === "E1" && e1) return <div key={id}>{e1}</div>;
        const section = data.sections.find((s) => s.id === sectionId);
        return (
          <details key={id}>
            <summary>
              {id} · {section?.title || "未提供产物"} ·{" "}
              {section?.status || "NO_VERIFIED_RECORD"}
            </summary>
            <p>{section?.summary}</p>
            <p>
              该结果不自动证明相邻模块消费了同一次运行；请核对下列版本与绑定。
            </p>
            <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
              {JSON.stringify(
                {
                  blockers: section?.blockers ?? ["NO_VERIFIED_RECORD"],
                  native_results: section?.data?.native_results,
                  source_bindings: section?.data?.source_bindings,
                },
                null,
                2,
              )}
            </pre>
          </details>
        );
      })}
    </>
  );
}

function CompanyRuntime({ symbol }: { symbol: string }) {
  const [peBoard, setPeBoard] = useState<IndustryBoard>();
  const [peOverview, setPeOverview] = useState<Snapshot>();
  const [peError, setPeError] = useState("");
  useEffect(() => {
    const c = new AbortController();
    Promise.all([
      valuationObservation.board(8, c.signal),
      valuationObservation.overview(c.signal),
    ])
      .then(([board, overview]) => {
        if (!c.signal.aborted) {
          setPeBoard(board);
          setPeOverview(overview);
        }
      })
      .catch((error) => {
        if (!c.signal.aborted) setPeError(String(error));
      });
    return () => c.abort();
  }, []);
  const peStock = peBoard?.tiles
    .flatMap((tile) => tile.representatives)
    .find((stock) => stock.entity_id.endsWith(`:${symbol}`));
  const loadFirst = useCallback(
    (signal: AbortSignal) => api.firstResearchInput(symbol, signal),
    [symbol],
  );
  const first = useApi(loadFirst);
  const e1 = (
    <details>
      <summary>
        E1 · 当前注册首编与后继版本 ·{" "}
        {first.loading
          ? "读取中"
          : first.error
            ? "读取失败"
            : first.data?.successor_update?.status || "无后继记录"}
      </summary>
      {first.loading && <p>正在核验当前注册回执及后继链。</p>}
      {first.error && <p>当前首编接口读取失败；不显示旧成功结果。</p>}
      {!first.loading && !first.error && first.data && (
        <>
          <p>
            当前首编：{first.data.status}；后继：
            {first.data.successor_update?.status || "未返回后继记录"}
          </p>
          <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
            {JSON.stringify(first.data, null, 2)}
          </pre>
        </>
      )}
    </details>
  );
  const load = useCallback(
    (signal: AbortSignal) => api.valueWorkbench(symbol, signal),
    [symbol],
  );
  const result = useApi(load);
  const [tasks, setTasks] = useState<ValueWorkbenchTask[] | null>(null);
  const [live, setLive] = useState<unknown[] | null>(null);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const readTasks = async () => {
    setBusy(true);
    setErrors([]);
    setTasks(null);
    setLive(null);
    const responses = await Promise.allSettled([
      api.valueWorkbenchTasks(symbol),
      api.horizonCashPolicyHistory(
        symbol,
        undefined,
        "operating-horizon-task-v25-full-schema-canonical-2027",
      ),
    ]);
    const messages: string[] = [];
    if (responses[0].status === "fulfilled") setTasks(responses[0].value.items);
    else messages.push("模块任务：" + taskFailure(responses[0].reason));
    if (responses[1].status === "fulfilled")
      setLive(responses[1].value.items.filter((t) => t.symbol === symbol));
    else messages.push("D1/D2模型任务：" + taskFailure(responses[1].reason));
    setErrors([...new Set(messages)]);
    setBusy(false);
  };
  return (
    <>
      <section aria-label="PE观察运行与研究版本">
        <h3>PE观察运行与研究版本</h3>
        {peError && <p role="alert">PE已发布快照读取失败：{peError}</p>}
        {!peBoard && !peError && <p>读取已有快照与任务，不启动更新。</p>}
        {peBoard && (
          <>
            <p>
              已发布快照 {peBoard.snapshot_id ?? "无"} · 观察日{" "}
              {peBoard.as_of_trade_date ?? "未知"} · 最近任务{" "}
              {peOverview?.latest_task?.task_id ?? "无"} /{" "}
              {peOverview?.latest_task?.status ?? "无"}
            </p>
            <p>
              本次仅读取缓存。个股：处理{" "}
              {peBoard.coverage?.stocks?.target ?? "未知"}、有曲线{" "}
              {peBoard.coverage?.stocks?.with_curve ?? "未知"}、统计达标{" "}
              {peBoard.coverage?.stocks?.reference_valid ?? "未知"}； 完整行业：
              {peBoard.coverage?.industries?.reference_valid ?? "未知"}/
              {peBoard.coverage?.industries?.target ?? "未知"}； 指数：
              {peBoard.coverage?.indices?.reference_valid ?? "未知"}/
              {peBoard.coverage?.indices?.target ?? "未知"}。
            </p>
            {peOverview?.latest_task?.status === "FAILED" && (
              <Alert
                type="warning"
                message={`最近更新失败：${peOverview.latest_task.error_detail || "原因未返回"}。展示的仍是上次发布快照；不能作当前高低位提醒。`}
              />
            )}
            {peOverview?.latest_task?.latest_published_snapshot_id &&
              peOverview.latest_task.latest_published_snapshot_id !==
                peBoard.snapshot_id && (
                <p role="alert">
                  最近任务发布的快照与当前展示快照不同，请分别核对。
                </p>
              )}
            <p>
              {peStock
                ? `${symbol}：PE ${peStock.pe_ttm ?? peStock.current_pe ?? "未知"}；8年分位 ${peStock.percentile ?? "未知"}%；适用性 ${peStock.applicability?.summary ?? "待核"}。`
                : `${symbol} 不在固定35股观察范围；原研究入口仍可使用。`}
            </p>
            {peStock && peBoard.snapshot_id && (
              <Link
                to={`/decisions/${symbol}?strategy=value&pe_snapshot=${encodeURIComponent(peBoard.snapshot_id)}&pe_window=8`}
              >
                查看同快照公司研究
              </Link>
            )}
            <p>
              PE仅是独立研究观察；当前运行记录尚不能证明 B、C、D2、F1、F2
              消费了这份快照。
            </p>
          </>
        )}
      </section>
      <Button
        onClick={() => {
          result.retry();
          first.retry();
        }}
        disabled={result.loading || first.loading}
      >
        重新核验公开产物
      </Button>
      <Link to={`/decisions/${symbol}?strategy=value`}>
        {" "}
        打开公司研究与条件价格
      </Link>
      {result.loading && (
        <p role="status">正在读取来源绑定产物；不启动研究或模型调用。</p>
      )}
      {result.error && (
        <Alert
          type="error"
          message="公开产物读取失败；不是零结果或执行成功。"
        />
      )}
      {!result.loading && !result.error && result.data && (
        <RuntimeResults data={result.data} e1={e1} />
      )}
      {(result.loading || result.error || !result.data) && e1}
      <h3>D1 / D2 / G2 · 实际持久任务</h3>
      <p>
        仅在点击后读取现有任务服务；需要本机研究授权，不读取私人持仓。任务执行成功与经济输入可用分开判断。
      </p>
      <Button onClick={readTasks} loading={busy}>
        读取实际任务记录
      </Button>
      {errors.map((error) => (
        <Alert key={error} type="warning" message={error} />
      ))}
      {tasks !== null && (
        <>
          <p>模块任务 {tasks.length} 条；无记录不等于模块未实现。</p>
          {tasks.map((t) => (
            <details key={t.task_id}>
              <summary>
                {t.module_id} · {t.operation} · {t.status} · {t.task_id}
              </summary>
              <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
                {JSON.stringify(
                  {
                    run_id: t.run_id,
                    module_version: t.module_version,
                    started_at: t.started_at,
                    finished_at: t.finished_at,
                    current_step: t.current_step,
                    steps: t.steps,
                    input_binding: t.input_binding,
                    current_validation: t.current_validation,
                    currently_consumable: t.currently_consumable,
                    error: t.error_code,
                    result: t.result,
                    warnings: t.warnings,
                  },
                  null,
                  2,
                )}
              </pre>
            </details>
          ))}
        </>
      )}
      {live !== null && (
        <>
          <p>
            D1/D2当前V25合同历史任务 {live.length}{" "}
            条（有界列表，不代表全部历史或当前候选）。
          </p>
          <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
            {JSON.stringify(live, null, 2)}
          </pre>
        </>
      )}
    </>
  );
}

export function ModuleRuntimePanel() {
  const loadCatalog = useCallback(
    (signal: AbortSignal) => api.valueModuleCatalog(signal),
    [],
  );
  const metadata = useApi(loadCatalog);
  const load = useCallback(
    (signal: AbortSignal) => api.valueWorkbenchCompanies(signal),
    [],
  );
  const registered = useApi(load);
  const [symbol, setSymbol] = useState<string>();
  return (
    <Card title="实际运行与产物核验（独立于人工进度说明）">
      <details>
        <summary>当前研究入口与历史版本边界</summary>
        <p>
          仅显式指定V25合同才是当前研究入口。省略版本仍走旧兼容服务，不会自动升级。历史读取与实验创建分别保留，不改写旧证据。
        </p>
        {metadata.error && <p>版本目录读取失败，不能确认当前入口。</p>}
        {!metadata.error &&
          metadata.data?.modules
            .filter((m) => m.version_policy)
            .map((m) => (
              <details key={m.module_id}>
                <summary>
                  {m.module_id} · 当前入口 / 历史读取 / 显式实验
                </summary>
                <pre
                  style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}
                >
                  {JSON.stringify(m.version_policy, null, 2)}
                </pre>
              </details>
            ))}
      </details>
      <p>
        公司列表来自当前注册表，不是买入名单。选择公司后读取现有消费者；不会采集新数据、启动模型或修改批准。
      </p>
      {registered.error && (
        <Alert
          type="error"
          message="注册表读取失败，无法确认公司范围；未回退为零公司。"
        />
      )}
      <Select
        aria-label="选择运行核验公司"
        placeholder="选择已注册公司"
        style={{ minWidth: 230 }}
        value={symbol}
        onChange={setSymbol}
        loading={registered.loading}
        options={registered.data?.items.map((row) => ({
          value: row.symbol,
          label: `${row.name || "已注册研究"} · ${row.symbol}`,
        }))}
      />
      {registered.data && (
        <p>注册来源状态：{registered.data.status}；登记不等于已重验。</p>
      )}
      {symbol && <CompanyRuntime key={symbol} symbol={symbol} />}
    </Card>
  );
}
