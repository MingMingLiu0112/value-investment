import { Workbench } from "../../components/Workbench";
import {
  CoverageSummary,
  SeriesSummary,
  Dividends,
  Sources,
  statusLabel,
  downloadSeries,
} from "./Presentation";
import React, { useCallback, useEffect, useState } from "react";
import { valuationObservation as api } from "../../services/valuationObservation";
import type {
  Entity,
  Series,
  Detail,
  Snapshot,
  Catalog,
  Task,
  BandMode,
} from "../../types/valuationObservatory";
import Trend, { numeric } from "./Trend";
import "./valuation-observatory.css";
export function Facts({ value }: { value: unknown }) {
  if (value === null || value === undefined) return <span>未知</span>;
  if (Array.isArray(value))
    return (
      <ul>
        {value.map((v, i) => (
          <li key={i}>
            <Facts value={v} />
          </li>
        ))}
      </ul>
    );
  if (typeof value === "object")
    return (
      <dl>
        {Object.entries(value).map(([k, v]) => (
          <React.Fragment key={k}>
            <dt>{k}</dt>
            <dd>
              <Facts value={v} />
            </dd>
          </React.Fragment>
        ))}
      </dl>
    );
  const text = String(value);
  return /^https?:\/\//.test(text) ? (
    <a href={text} target="_blank" rel="noreferrer">
      查看原始来源
    </a>
  ) : (
    <span>{text}</span>
  );
}
export function matches(
  s: Series,
  e: Entity,
  snapshot: string,
  id: string,
  years: number,
  mode: BandMode,
) {
  return (
    s.identity.snapshot_id === snapshot &&
    s.identity.entity_type === e.entity_type &&
    s.identity.entity_id === e.entity_id &&
    s.identity.series_id === id &&
    s.method.window_years === years &&
    s.method.band_mode === mode
  );
}
function EntityView({
  entity,
  snapshot,
  onSelect,
}: {
  entity: Entity;
  snapshot: string;
  onSelect: (e: Entity) => void;
}) {
  const [detail, setDetail] = useState<Detail>();
  const [id, setId] = useState("");
  const [years, setYears] = useState(8);
  const [mode, setMode] = useState<BandMode>("CURRENT_WINDOW_FIXED");
  const [series, setSeries] = useState<Series>();
  const [error, setError] = useState("");
  const [evidenceId, setEvidenceId] = useState("");
  const [evidence, setEvidence] = useState<unknown>();
  useEffect(() => {
    const c = new AbortController();
    api
      .entity(entity, snapshot, c.signal)
      .then((d) => {
        if (c.signal.aborted) return;
        if (
          d.identity.snapshot_id !== snapshot ||
          d.identity.entity_id !== entity.entity_id ||
          d.identity.entity_type !== entity.entity_type
        )
          throw Error("实体身份不符");
        setDetail(d);
        setId(d.default_series_id ?? d.available_series[0]?.series_id ?? "");
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(String(e));
      });
    return () => c.abort();
  }, [entity, snapshot]);
  useEffect(() => {
    setSeries(undefined);
    setError("");
    if (!id) return;
    const c = new AbortController();
    api
      .series(entity, snapshot, id, years, mode, c.signal)
      .then((s) => {
        if (c.signal.aborted) return;
        if (!matches(s, entity, snapshot, id, years, mode))
          throw Error("曲线身份或窗口不符，已拒绝显示");
        setSeries(s);
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(String(e));
      });
    return () => c.abort();
  }, [entity, snapshot, id, years, mode]);
  useEffect(() => {
    setEvidence(undefined);
    if (!evidenceId) return;
    const c = new AbortController();
    api
      .evidence(evidenceId, c.signal)
      .then((x) => {
        if (!c.signal.aborted) setEvidence(x);
      })
      .catch((e) => {
        if (!c.signal.aborted) setEvidence({ error: String(e) });
      });
    return () => c.abort();
  }, [evidenceId]);
  const openEvidence = useCallback((id: string) => setEvidenceId(id), []);
  const visible =
    series && matches(series, entity, snapshot, id, years, mode)
      ? series
      : undefined;
  return (
    <article>
      <h2>
        {entity.name} · {entity.entity_id}
      </h2>
      <div className="vo-controls">
        <select
          aria-label="系列"
          value={id}
          onChange={(e) => setId(e.target.value)}
        >
          {detail?.available_series.map((s) => (
            <option key={s.series_id} value={s.series_id}>
              {s.name ?? s.series_id}
            </option>
          ))}
        </select>
        <select
          aria-label="窗口"
          value={years}
          onChange={(e) => setYears(Number(e.target.value))}
        >
          {[3, 5, 8, 10].map((y) => (
            <option key={y} value={y}>
              {y}年
            </option>
          ))}
        </select>
        <select
          aria-label="参考模式"
          value={mode}
          onChange={(e) => setMode(e.target.value as BandMode)}
        >
          <option value="CURRENT_WINDOW_FIXED">当前窗口固定线</option>
          <option value="ROLLING_ASOF">滚动参考线</option>
        </select>
      </div>
      {error && <p role="alert">{error}</p>}
      {!id && (
        <p>
          尚无可用系列：
          {detail?.reason ??
            String(entity.reason ?? "该对象尚未取得可核验的估值数据")}
        </p>
      )}
      {visible && (
        <>
          <p>
            {mode === "CURRENT_WINDOW_FIXED"
              ? "当前窗口回看参考线；不表示历史当时已知的信号。"
              : "按该已提供序列滚动计算；输入历史可得性须独立核验。"}
          </p>
          <SeriesSummary series={visible} />
          <button onClick={() => downloadSeries(visible)}>
            导出当前真实序列 CSV
          </button>
          <details>
            <summary>技术详情：方法、覆盖与统计</summary>
            <Facts value={visible.method} />
            <Facts value={visible.coverage} />
            <Facts value={visible.summary} />
          </details>
          <Trend series={visible} onEvidence={openEvidence} />
          <details>
            <summary>市值与 TTM 利润（人民币元）</summary>
            <p>
              {String(
                visible.method.component_explanation ??
                  "来源未提供市值或利润明细；不能用指数点位或 PE 倒推利润。",
              )}
            </p>
            <Trend
              field="market_cap"
              series={visible}
              onEvidence={openEvidence}
            />
            <Trend
              field="earnings_ttm"
              series={visible}
              onEvidence={openEvidence}
            />
          </details>
          <details>
            <summary>逐点数据与证据</summary>
            <table>
              <thead>
                <tr>
                  <th>日期</th>
                  <th>PE</th>
                  <th>缺口</th>
                  <th>来源</th>
                </tr>
              </thead>
              <tbody>
                {visible.points.map((p) => (
                  <tr key={p.date}>
                    <td>{p.date}</td>
                    <td>{p.pe ?? "不适用"}</td>
                    <td>{p.reason_code}</td>
                    <td>
                      {p.point_evidence_id && (
                        <button
                          onClick={() => openEvidence(p.point_evidence_id!)}
                        >
                          查看依据
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        </>
      )}
      {detail && (
        <>
          {entity.entity_type === "stock" && <Dividends detail={detail} />}
          {[
            ...(detail.industry_links ?? []),
            ...(detail.index_links ?? []),
          ].map((e) => (
            <button
              key={e.entity_type + e.entity_id}
              onClick={() => onSelect(e)}
            >
              {e.name}
            </button>
          ))}
        </>
      )}
      {evidenceId && (
        <aside className="vo-evidence" role="dialog" aria-label="点位证据">
          <button onClick={() => setEvidenceId("")}>关闭</button>
          <h3>原值、方法与来源</h3>
          <Sources value={evidence} />
          <details>
            <summary>技术详情：原始证据与版本</summary>
            <Facts value={evidence ?? "读取中…"} />
          </details>
          <p>供应商仅 PE 时，分子与分母不可核验。</p>
        </aside>
      )}
    </article>
  );
}
export default function ValuationObservatory() {
  const [overview, setOverview] = useState<Snapshot>();
  const [catalog, setCatalog] = useState<Catalog>();
  const [tab, setTab] = useState<
    "ranking" | "industries" | "indices" | "method"
  >("ranking");
  const [items, setItems] = useState<Entity[]>([]);
  const [entity, setEntity] = useState<Entity>();
  const [error, setError] = useState("");
  const [task, setTask] = useState<Task>();
  const [busy, setBusy] = useState(false);
  const [search, setSearch] = useState("");
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const c = new AbortController();
    Promise.all([api.overview(c.signal), api.catalog(c.signal)])
      .then(([o, catalog]) => {
        if (c.signal.aborted) return;
        setOverview(o);
        setCatalog(catalog);
        setEntity(undefined);
        setTask(o.latest_task);
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(String(e));
      });
    return () => c.abort();
  }, [revision]);
  useEffect(() => {
    setItems([]);
    setEntity(undefined);
    if (tab === "method") return;
    if (!overview?.snapshot_id) {
      if (tab === "indices") setItems(catalog?.indices ?? []);
      return;
    }
    const c = new AbortController();
    api
      .list(tab, overview.snapshot_id, c.signal)
      .then((d) => {
        if (c.signal.aborted) return;
        const rows = d.items.map((e) => ({
          ...e,
          entity_type:
            e.entity_type ??
            (tab === "ranking"
              ? "stock"
              : tab === "industries"
                ? "industry"
                : "index"),
          entity_id:
            e.entity_id ?? String(e.stock_id ?? e.industry_id ?? e.index_id),
        }));
        setItems(
          tab === "indices"
            ? (catalog?.indices ?? [])
                .map((c) => rows.find((r) => r.entity_id === c.entity_id) ?? c)
                .concat(
                  rows.filter(
                    (r) =>
                      !(catalog?.indices ?? []).some(
                        (c) => c.entity_id === r.entity_id,
                      ),
                  ),
                )
            : rows,
        );
        setEntity(
          rows[0] ??
            (tab === "ranking"
              ? overview?.entities?.find((e) => e.entity_type === "stock")
              : undefined),
        );
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(String(e));
      });
    return () => c.abort();
  }, [tab, overview?.snapshot_id, catalog]);
  useEffect(() => {
    if (!task || !["QUEUED", "RUNNING"].includes(task.status)) return;
    const c = new AbortController();
    const timer = setTimeout(
      () =>
        api
          .task(task.task_id, c.signal)
          .then((t) => {
            if (!c.signal.aborted) setTask(t);
          })
          .catch((e) => {
            if (!c.signal.aborted) setError(String(e));
          }),
      3000,
    );
    return () => {
      clearTimeout(timer);
      c.abort();
    };
  }, [task]);
  async function run(action: string) {
    setBusy(true);
    setError("");
    try {
      setTask(
        ["cancel", "retry", "resume"].includes(action) && task
          ? await api.control(task.task_id, action)
          : await api.create(action, overview?.snapshot_id),
      );
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  const discovered = [
    ...(catalog?.entities ?? []),
    ...(catalog?.stocks ?? []),
    ...(overview?.entities ?? []),
  ].filter((e) => e.entity_type === "stock");
  return (
    <Workbench>
      <div className="vo">
        <header>
          <h1>高股息与估值观察台</h1>
          <p>沪深北普通 A 股 · 剔除 ST 与退市整理 · 税前已除息现金股息率 TTM</p>
          <p>仅供研究观察，不生成交易指令</p>
          <p>
            交易日：{overview?.as_of_trade_date ?? "未知"} ·{" "}
            {overview ? statusLabel(overview.readiness) : "读取中"} ·{" "}
            {overview?.ranking_scope === "VERIFIED_DEFINED_UNIVERSE"
              ? "定义范围排名"
              : "已覆盖样本；不代表全范围排名"}
          </p>
          <CoverageSummary coverage={overview?.coverage} />
          <details>
            <summary>技术详情：快照覆盖</summary>
            <Facts value={overview?.coverage} />
          </details>
          <div className="vo-controls">
            <button disabled={busy} onClick={() => run("REFRESH_ALL")}>
              更新全部 / 初始化
            </button>
            <button
              disabled={busy || !overview?.snapshot_id}
              onClick={() => run("COMPLETE_MISSING")}
            >
              补齐缺失
            </button>
            <button onClick={() => setRevision((x) => x + 1)}>
              读取最新快照
            </button>
          </div>
        </header>
        {error && <p role="alert">{error}</p>}
        {task && (
          <section>
            <h2>任务：{statusLabel(task.status)}</h2>
            <p>
              {task.current_step} {task.completed_steps ?? "未知"} /{" "}
              {task.total_steps ?? "未知"}
            </p>
            <p>{task.error_detail}</p>
            {task.allowed_actions?.map((a) => (
              <button
                key={{ cancel: "取消", retry: "重试", resume: "继续" }[a]}
                disabled={busy}
                onClick={() => run(a)}
              >
                {{ cancel: "取消", retry: "重试", resume: "继续" }[a]}
              </button>
            ))}
            {task.latest_published_snapshot_id &&
              task.latest_published_snapshot_id !== overview?.snapshot_id && (
                <p>新数据可用，请点击“读取最新快照”整套切换。</p>
              )}
          </section>
        )}
        <nav>
          {(["ranking", "industries", "indices", "method"] as const).map(
            (t, i) => (
              <button
                key={t}
                aria-pressed={tab === t}
                onClick={() => setTab(t)}
              >
                {["高股息前30", "对应行业", "大盘与红利指数", "算法与进度"][i]}
              </button>
            ),
          )}
        </nav>
        {tab === "method" ? (
          <section>
            <h2>黄阳方法与实施差异</h2>
            <p>
              PE = 市值 / TTM
              归母利润；整体法先汇总市值与利润，包含亏损，不平均个股
              PE。行业使用完整成分，不能用入榜股票代替。
            </p>
            <p>
              默认八年周样本，均值 ±
              样本标准差（ddof=1）；至少104个正PE周且覆盖80%才能显示参考线。经验分位不是上涨概率；实际区间覆盖不是固定68.27%。低PE可能来自盈利恶化。
            </p>
            <p>
              历史披露、成员、股本、覆盖与盈利期间分别标识。供应商报告值不等于自算或历史PIT验证。当前成员回看存在幸存者偏差。
            </p>
            <h3>工程进度</h3>
            <Facts value={overview?.engineering_milestones} />
            <h3>运行与数据进度</h3>
            <Facts value={overview?.runtime_progress} />
          </section>
        ) : (
          <>
            <input
              aria-label="查找对象"
              placeholder="查找代码或名称"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <div className="vo-table">
              <table>
                <thead>
                  <tr>
                    <th>对象</th>
                    {tab === "indices" ? (
                      <th>最新点日期</th>
                    ) : (
                      <>
                        <th>税前已除息股息率 TTM</th>
                        <th>每股现金</th>
                      </>
                    )}
                    <th>最新 PE</th>
                    <th>状态 / 风险</th>
                  </tr>
                </thead>
                <tbody>
                  {items
                    .filter((e) => (e.name + e.entity_id).includes(search))
                    .map((e) => (
                      <tr key={e.entity_type + e.entity_id}>
                        <td>
                          <button onClick={() => setEntity(e)}>
                            {e.name} {e.entity_id}
                          </button>
                        </td>
                        {tab === "indices" ? (
                          <td>{String(e.latest_point_date ?? "未知")}</td>
                        ) : (
                          <>
                            <td>
                              {numeric(e.dividend_yield) === null
                                ? "未知"
                                : (numeric(e.dividend_yield)! * 100).toFixed(
                                    2,
                                  ) + "%"}
                            </td>
                            <td>{String(e.dps_ttm_ex ?? "未知")}</td>
                          </>
                        )}
                        <td>{String(e.latest_pe ?? "不适用")}</td>
                        <td>
                          <span>
                            {statusLabel(e.status ?? e.chart_readiness)}
                          </span>
                          <p>{String(e.reason ?? "")}</p>
                          {e.flags ? <small>{String(e.flags)}</small> : null}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
            {!items.length && (
              <p>
                {tab === "industries"
                  ? "行业数据尚未通过来源与分类口径核验，不以入榜股票子集代替行业。"
                  : "暂无已核验排名。已实施分红、股份换算和同日收盘价须逐项核验；未知不当零。"}
              </p>
            )}
            {tab === "industries" && overview?.industry_preflight && (
              <details>
                <summary>行业来源及本次失败原因</summary>
                <p>{overview.industry_preflight.reason}</p>
                <Sources value={overview.industry_preflight.source_url} />
              </details>
            )}
            {!!overview?.warnings?.length && (
              <details>
                <summary>来源核验明细与待补项</summary>
                <ul>
                  {overview.warnings.map((warning, i) => (
                    <li key={i}>{warning}</li>
                  ))}
                </ul>
              </details>
            )}
            {tab === "ranking" && discovered.length > 0 && (
              <section>
                <h3>已发现股票（非排名）</h3>
                {discovered.map((e) => (
                  <button
                    key={e.entity_type + e.entity_id}
                    onClick={() => setEntity(e)}
                  >
                    {e.name}
                  </button>
                ))}
              </section>
            )}
            {entity && overview?.snapshot_id && (
              <EntityView
                key={
                  overview.snapshot_id + entity.entity_type + entity.entity_id
                }
                entity={entity}
                snapshot={overview.snapshot_id}
                onSelect={setEntity}
              />
            )}
          </>
        )}
      </div>
    </Workbench>
  );
}
