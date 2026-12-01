import React, { useEffect, useRef, useState } from "react";
import { Drawer } from "antd";
import { Link } from "@umijs/max";
import { valuationObservation as api } from "../../services/valuationObservation";
import type { Task } from "../../types/valuationObservatory";
import type {
  IndustryBoard,
  IndustryTile,
  BoardObject,
  BoardTag,
  ApplicabilityStatus,
} from "../../types/industryBoard";
import identities from "./industry-identities.json";
import { Sources, show, statusLabel } from "./Presentation";
import { numeric } from "./Trend";
const seed = identities as IndustryTile[];
const defaultIds = new Set(
  seed.flatMap((t) => t.representatives.map((s) => s.entity_id)),
);
const states: Record<string, string> = {
  VALID: "有效结果",
  PE_NOT_APPLICABLE: "亏损 / PE不适用",
  INSUFFICIENT_HISTORY: "样本不足",
  DATA_MISSING: "数据待补齐",
  DATA_STALE: "数据过期",
  REQUEST_FAILED: "请求失败",
  METHOD_UNVERIFIED: "供应商口径待核",
};
export const boardStatus = (o: BoardObject) =>
  states[o.data_status ?? ""] ?? "数据状态待核";
export const applicabilityLabels: Record<string, string> = {
  REFERENCE_OK: "可作历史参照",
  CAUTION: "谨慎参照",
  NOT_APPLICABLE: "当前 PE 不适用",
  UNKNOWN: "适用性待核",
};
export const applicabilityLabel = (o: BoardObject) =>
  applicabilityLabels[o.applicability?.status ?? "UNKNOWN"] ?? "适用性待核";
export function retrospectiveState(o: BoardObject) {
  if (o.applicability?.status === "NOT_APPLICABLE") return undefined;
  return o.retrospective_observation?.eligible === true
    ? o.retrospective_observation.state
    : undefined;
}
export function retrospectiveLabel(o: BoardObject) {
  const state = retrospectiveState(o);
  return (
    (
      {
        BELOW_REFERENCE: "回溯低位观察",
        ABOVE_REFERENCE: "回溯高位观察",
        WITHIN_REFERENCE: "回溯区间内",
        IN_REFERENCE: "回溯区间内",
      } as Record<string, string>
    )[state ?? ""] ?? (state ? `回溯位置：${state}` : "回溯观察未启用")
  );
}
export function observationTone(o: BoardObject) {
  if (
    o.applicability?.status === "CAUTION" ||
    o.tags?.some((t) => t.category === "FUNDAMENTAL")
  )
    return "caution";
  if (o.applicability?.status !== "REFERENCE_OK") return "unknown";
  return retrospectiveState(o) === "BELOW_REFERENCE"
    ? "low"
    : retrospectiveState(o) === "ABOVE_REFERENCE"
      ? "high"
      : "unknown";
}
export function ObservationLabels({
  object: o,
  onOpen,
}: {
  object: BoardObject;
  onOpen: () => void;
}) {
  return (
    <div className="vo-observation-labels">
      <button
        className={`vo-tag tag-${o.applicability?.status === "CAUTION" ? "caution" : "unknown"}`}
        onClick={onOpen}
        title={o.applicability?.summary}
      >
        {applicabilityLabel(o)}
      </button>
      <button className={`vo-tag tag-${observationTone(o)}`} onClick={onOpen}>
        {retrospectiveLabel(o)}
      </button>
    </div>
  );
}
export const peDisplay = (v: unknown) => {
  const n = numeric(v);
  return n === null ? "—" : n.toFixed(2);
};
export const percentileLabel = (o: BoardObject) =>
  o.pit === false ? "回溯分位" : "分位";
export function IndexMetrics({ object: o }: { object: BoardObject }) {
  return (
    <span>
      PE {peDisplay(o.current_pe)} · {percentileLabel(o)}{" "}
      {percent(o.percentile)}
    </span>
  );
}
export const percent = (v: unknown) =>
  numeric(v) === null ? "—" : `${Number(v).toFixed(1)}%`;
export function important(o: BoardObject) {
  return (
    ["BELOW_REFERENCE", "ABOVE_REFERENCE"].includes(
      retrospectiveState(o) ?? "",
    ) ||
    o.applicability?.status === "CAUTION" ||
    (o.tags ?? []).some((t) =>
      ["VALUATION", "FUNDAMENTAL", "USER"].includes(t.category),
    )
  );
}
export function filteredTiles(
  tiles: IndustryTile[],
  search: string,
  filter: string,
  sort: string,
  favorites: string[],
  applicability = "all",
) {
  const matches = (o: BoardObject) =>
    filter === "low"
      ? retrospectiveState(o) === "BELOW_REFERENCE"
      : filter === "high"
        ? retrospectiveState(o) === "ABOVE_REFERENCE"
        : filter === "fundamental"
          ? o.tags?.some((t) => t.category === "FUNDAMENTAL")
          : filter === "data"
            ? [
                "INSUFFICIENT_HISTORY",
                "DATA_MISSING",
                "DATA_STALE",
                "REQUEST_FAILED",
                "METHOD_UNVERIFIED",
              ].includes(o.data_status ?? "") &&
              !(
                o.data_status === "METHOD_UNVERIFIED" &&
                o.retrospective_observation?.eligible === true
              )
            : false;
  const starred = (t: IndustryTile) =>
    [t.industry_id, ...t.representatives.map((s) => s.entity_id)].some((id) =>
      favorites.includes(id),
    );
  const focus = (t: IndustryTile) =>
    starred(t) || [t.industry, ...t.representatives].some(important);
  const rank = (t: IndustryTile) =>
    sort === "industry"
      ? t.industry.data_status === "VALID"
        ? numeric(t.industry.percentile)
        : null
      : sort === "stock"
        ? t.representatives.reduce<number | null>((n, s) => {
            const v = numeric(s.percentile);
            return v === null ? n : n === null ? v : Math.min(n, v);
          }, null)
        : null;
  return tiles
    .filter((t) =>
      (
        t.industry_name +
        " " +
        t.representatives
          .map((s) => s.name + " " + (s.stock_code ?? s.entity_id))
          .join(" ")
      )
        .toLowerCase()
        .includes(search.toLowerCase()),
    )
    .filter(
      (t) =>
        filter === "all" ||
        (filter === "mine"
          ? starred(t)
          : filter === "focus"
            ? focus(t)
            : [t.industry, ...t.representatives].some(
                (o) =>
                  matches(o) &&
                  (applicability === "all" ||
                    (o.applicability?.status ?? "UNKNOWN") === applicability),
              )),
    )
    .filter(
      (t) =>
        applicability === "all" ||
        [t.industry, ...t.representatives].some(
          (o) => (o.applicability?.status ?? "UNKNOWN") === applicability,
        ),
    )
    .sort((a, b) => {
      if (sort === "focus")
        return (
          Number(focus(b)) - Number(focus(a)) ||
          a.display_order - b.display_order
        );
      if (sort === "industry" || sort === "stock") {
        const x = rank(a),
          y = rank(b);
        return (
          (x === null ? Infinity : x) - (y === null ? Infinity : y) ||
          a.display_order - b.display_order
        );
      }
      return a.display_order - b.display_order;
    });
}
function Tags({
  object,
  onReason,
}: {
  object: BoardObject;
  onReason: (o: BoardObject, t: BoardTag) => void;
}) {
  const tags = [...(object.tags ?? [])]
    .filter(
      (t) =>
        t.category !== "RESEARCH" &&
        t.category !== "VALUATION" &&
        t.category !== "APPLICABILITY",
    )
    .sort(
      (a, b) =>
        (({
          FUNDAMENTAL: 0,
          VALUATION: 1,
          DATA: 2,
          HISTORY: 3,
          USER: 3,
          RESEARCH: 4,
          APPLICABILITY: 0,
        })[a.category] ?? 5) -
        ({
          FUNDAMENTAL: 0,
          VALUATION: 1,
          DATA: 2,
          HISTORY: 3,
          USER: 3,
          RESEARCH: 4,
          APPLICABILITY: 0,
        }[b.category] ?? 5),
    );
  return (
    <div className="vo-tags">
      {tags.slice(0, 2).map((t, i) => (
        <button
          key={i}
          className={`vo-tag tag-${t.category.toLowerCase()}`}
          onClick={() => onReason(object, t)}
        >
          {t.category === "FUNDAMENTAL"
            ? "⚠ "
            : t.category === "DATA"
              ? "▧ "
              : ""}
          {t.label}
        </button>
      ))}
      {tags.length > 2 && (
        <details>
          <summary>+{tags.length - 2}项</summary>
          {tags.slice(2).map((t, i) => (
            <button key={i} onClick={() => onReason(object, t)}>
              {t.label}
            </button>
          ))}
        </details>
      )}
    </div>
  );
}
export function IndustryCard({
  tile: t,
  favorites,
  onStar,
  onOpen,
  onReason,
  starBusy,
  years,
}: {
  tile: IndustryTile;
  favorites: string[];
  onStar: (id: string) => void;
  onOpen: (o: BoardObject, t: IndustryTile) => void;
  onReason: (o: BoardObject, t: BoardTag) => void;
  starBusy: boolean;
  years: number;
}) {
  const count = t.representatives.filter(important).length;
  return (
    <article
      className={`vo-tile ${count ? "vo-tile-attention" : ""}`}
      data-industry-id={t.industry_id}
    >
      <div className="vo-tile-heading">
        <button
          className="vo-title-button"
          onClick={() => onOpen(t.industry, t)}
        >
          {t.industry_name}
        </button>
        <span>{t.representatives.length}只</span>
        <button
          className="vo-star"
          aria-label={`关注${t.industry_name}`}
          aria-pressed={favorites.includes(t.industry_id)}
          disabled={starBusy}
          onClick={() => onStar(t.industry_id)}
        >
          {favorites.includes(t.industry_id) ? "★" : "☆"}
        </button>
      </div>
      {count > 0 && <small>⚑ 代表股需关注 {count} 只</small>}
      <button
        className="vo-industry-metric"
        onClick={() => onOpen(t.industry, t)}
      >
        行业整体PE / {percentileLabel(t.industry)}：
        {t.industry.data_status === "VALID"
          ? `${peDisplay(t.industry.current_pe)} / ${percent(t.industry.percentile)}`
          : boardStatus(t.industry)}
      </button>
      <ObservationLabels
        object={t.industry}
        onOpen={() => onOpen(t.industry, t)}
      />
      <Tags object={t.industry} onReason={onReason} />
      <div className="vo-stock-list">
        {t.representatives.map((s) => (
          <div className="vo-stock-row" key={s.entity_id}>
            <div className="vo-stock-heading">
              <button onClick={() => onOpen(s, t)}>
                {s.name} <small>{s.stock_code ?? s.entity_id}</small>
              </button>
              <button
                className="vo-star"
                aria-label={`关注${s.name}`}
                aria-pressed={favorites.includes(s.entity_id)}
                disabled={starBusy}
                onClick={() => onStar(s.entity_id)}
              >
                {favorites.includes(s.entity_id) ? "★" : "☆"}
              </button>
            </div>
            <div className="vo-stock-numbers">
              <span>
                {["TTM", "CONSOLIDATED_PARENT_NETPROFIT_TTM"].includes(
                  String(s.method?.earnings_measure),
                )
                  ? "PE_TTM"
                  : "PE（口径见详情）"}{" "}
                <b>{peDisplay(s.pe_ttm ?? s.current_pe)}</b>
              </span>
              <span>
                {years}年{percentileLabel(s)} <b>{percent(s.percentile)}</b>
              </span>
            </div>
            <small title={(s.reasons ?? []).join("；")}>
              {boardStatus(s)} · {show(s.latest_point_date)}
            </small>
            <ObservationLabels object={s} onOpen={() => onOpen(s, t)} />
            <Tags object={s} onReason={onReason} />
            {s.research_mode_label && (
              <details className="vo-research-tag">
                <summary title={s.research_mode_label}>
                  静态研究用途：{s.research_mode_label}
                </summary>
                <small>{s.research_mode_label}（非动态风险结论）</small>
              </details>
            )}
          </div>
        ))}
      </div>
      <footer>
        数据日期：
        {show(
          t.industry.latest_point_date ??
            t.representatives
              .map((s) => s.latest_point_date)
              .filter(Boolean)
              .sort()
              .slice(-1)[0],
        )}
        <button onClick={() => onOpen(t.industry, t)}>查看详情</button>
      </footer>
    </article>
  );
}
export function taskRefreshSignal(task: Task) {
  const terminal = !["QUEUED", "RUNNING"].includes(task.status);
  return task.latest_published_snapshot_id || terminal
    ? `${task.task_id}|${task.latest_published_snapshot_id ?? ""}|${terminal ? "terminal" : "published"}`
    : null;
}
export default function Board({
  renderDetail,
}: {
  renderDetail: (
    entity: BoardObject,
    snapshot: string,
    years: number,
  ) => React.ReactNode;
}) {
  const [data, setData] = useState<IndustryBoard>();
  const [years, setYears] = useState(8);
  const [reload, setReload] = useState(0);
  const [boardRevision, setBoardRevision] = useState(0);
  const taskRefreshSeen = useRef<string>();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [favorites, setFavorites] = useState<string[]>([]);
  const [starBusy, setStarBusy] = useState(false);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("all");
  const [applicability, setApplicability] = useState("all");
  const [sort, setSort] = useState("stable");
  const [selected, setSelected] = useState<{
    object: BoardObject;
    tile?: IndustryTile;
    snapshot: string | null;
    years: number;
  }>();
  const [reason, setReason] = useState<{
    object: BoardObject;
    tag: BoardTag;
  }>();
  const [task, setTask] = useState<Task>();
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  const [apiMs, setApiMs] = useState<number>();
  useEffect(() => {
    const c = new AbortController();
    setLoading(true);
    setError("");
    const started = performance.now();
    api
      .board(years, c.signal)
      .then((d) => {
        if (c.signal.aborted) return;
        if (d.years !== years || !Array.isArray(d.tiles))
          throw Error("看板窗口或数据合同不匹配");
        setData(d);
        setApiMs(Math.round(performance.now() - started));
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(String(e));
      })
      .finally(() => {
        if (!c.signal.aborted) setLoading(false);
      });
    return () => c.abort();
  }, [years, reload, boardRevision]);
  useEffect(() => {
    const c = new AbortController();
    api
      .preferences(c.signal)
      .then((p) => {
        if (!c.signal.aborted) setFavorites(p.favorites);
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(String(e));
      });
    api
      .overview(c.signal)
      .then((o) => {
        if (!c.signal.aborted) setTask(o.latest_task);
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(String(e));
      });
    return () => c.abort();
  }, [reload]);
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
  useEffect(() => {
    if (!task) return;
    const signal = taskRefreshSignal(task);
    if (!signal || taskRefreshSeen.current === signal) return;
    taskRefreshSeen.current = signal;
    setBoardRevision((v) => v + 1);
  }, [task?.task_id, task?.status, task?.latest_published_snapshot_id]);
  async function star(id: string) {
    if (lock.current) return;
    lock.current = true;
    setStarBusy(true);
    try {
      const p = await api.favorite(id, !favorites.includes(id));
      setFavorites(p.favorites);
    } catch (e) {
      setError(String(e));
    } finally {
      lock.current = false;
      setStarBusy(false);
    }
  }
  async function run(action: string) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    try {
      setTask(
        ["cancel", "retry", "resume"].includes(action) && task
          ? await api.control(task.task_id, action)
          : await api.create(action, data?.snapshot_id ?? undefined),
      );
    } catch (e) {
      setError(String(e));
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  const tiles = data?.tiles ?? seed;
  const shown = filteredTiles(
    tiles,
    search,
    filter,
    sort,
    favorites,
    applicability,
  );
  const shownYears = data?.years ?? years;
  // A drawer opened while the cached board is loading must follow the published
  // object once it arrives; the seed only supplies fixed identities.
  const selectedTile =
    selected && !selected.snapshot && data?.years === selected.years
      ? data.tiles.find(
          (tile) =>
            tile.industry_id === selected.tile?.industry_id ||
            tile.industry.entity_id === selected.object.entity_id ||
            tile.representatives.some(
              (stock) => stock.entity_id === selected.object.entity_id,
            ),
        )
      : undefined;
  const selectedObject =
    selectedTile && selected
      ? selectedTile.industry.entity_id === selected.object.entity_id
        ? selectedTile.industry
        : (selectedTile.representatives.find(
            (stock) => stock.entity_id === selected.object.entity_id,
          ) ?? selected.object)
      : selected?.object;
  const selectedView =
    selected && selectedObject
      ? {
          ...selected,
          object: selectedObject,
          tile: selectedTile ?? selected.tile,
          snapshot:
            selected.snapshot ??
            (data?.years === selected.years ? data.snapshot_id : null),
          years: selected.years,
        }
      : undefined;
  const open = (object: BoardObject, tile?: IndustryTile) =>
    setSelected({
      object,
      tile,
      snapshot: data?.snapshot_id ?? null,
      years: shownYears,
    });
  return (
    <div className="vo vo-board">
      <header>
        <div className="vo-board-top">
          <div>
            <h1>行业估值观察</h1>
            <p>
              申万2021一级 · 31行业 / 35只固定代表股 · 研究观察，不生成交易指令
            </p>
            <p>
              当前修订口径下的回溯估值与分位，不代表历史当时可得信息，不构成历史信号或PIT排名。
            </p>
          </div>
          <div>
            <button
              disabled={
                busy || ["QUEUED", "RUNNING"].includes(task?.status ?? "")
              }
              onClick={() => run("REFRESH_ALL")}
            >
              更新观察数据
            </button>
            <button disabled={loading} onClick={() => setReload((x) => x + 1)}>
              读取最新结果
            </button>
          </div>
        </div>
        <p>
          数据交易日：{show(data?.as_of_trade_date)}
          {loading ? " · 读取中，保留上次结果" : ""}
          {data && data.years !== years
            ? ` · 当前仍显示${data.years}年，等待${years}年结果`
            : ""}
        </p>
        <div className="vo-board-progress">
          {["stocks", "industries", "indices"].map((k, i) => {
            const c = data?.coverage[k];
            return (
              <div key={k}>
                {["个股", "完整行业", "指数"][i]}：回溯可用{" "}
                {show(c?.retrospective_eligible)} /{[35, 31, 7][i]} · 曲线{" "}
                {show(c?.with_curve)}
                <details>
                  <summary>覆盖与适用性明细</summary>
                  <p>
                    有当前数据 {show(c?.with_current_pe)} · 历史统计达标{" "}
                    {show(c?.reference_valid)} · 历史信号数据资格{" "}
                    {show(c?.historical_signal_eligible)}
                  </p>
                  {Object.entries(applicabilityLabels).map(
                    ([status, label]) => (
                      <p key={status}>
                        {label}：
                        {show(
                          c?.applicability_counts?.[
                            status as ApplicabilityStatus
                          ],
                        )}
                      </p>
                    ),
                  )}
                </details>
              </div>
            );
          })}
        </div>
        {task && (
          <p>
            任务：{statusLabel(task.status)} · {task.current_step}{" "}
            {task.completed_steps ?? "未知"}/{task.total_steps ?? "未知"}{" "}
            {task.allowed_actions?.map((a) => (
              <button key={a} disabled={busy} onClick={() => run(a)}>
                {{ cancel: "取消", retry: "重试", resume: "继续" }[a]}
              </button>
            ))}
            {task.error_detail}
            {task.latest_published_snapshot_id &&
              task.latest_published_snapshot_id !== data?.snapshot_id &&
              " · 任务产生了中间快照；看板保留最近完整结果"}
          </p>
        )}
      </header>
      {error && (
        <p role="alert">{error}；保留最近成功结果，未加载时仅显示配置身份。</p>
      )}
      <div className="vo-index-strip" aria-label="大盘指数概览">
        {data?.indices.map((o) => (
          <button key={o.entity_id} onClick={() => open(o)}>
            <strong>{o.name}</strong>
            <IndexMetrics object={o} />
            <small>
              {boardStatus(o)} · {show(o.latest_point_date)}
            </small>
            <small>
              {applicabilityLabel(o)} · {retrospectiveLabel(o)}
            </small>
          </button>
        ))}
        {!data?.indices.length && <p>指数概览尚未取得，不影响行业身份展示。</p>}
      </div>
      <div className="vo-board-tools">
        <input
          aria-label="搜索行业或股票"
          placeholder="搜索行业 / 股票 / 代码"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <select
          aria-label="筛选事项"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        >
          {[
            ["all", "全部"],
            ["focus", "重点关注"],
            ["mine", "我的关注"],
            ["low", "回溯低位观察"],
            ["high", "回溯高位观察"],
            ["fundamental", "基本面待核"],
            ["data", "数据待补齐"],
          ].map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </select>
        <select
          aria-label="筛选适用性"
          value={applicability}
          onChange={(e) => setApplicability(e.target.value)}
        >
          <option value="all">全部适用性</option>
          {Object.entries(applicabilityLabels).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <select
          aria-label="排序依据"
          value={sort}
          onChange={(e) => setSort(e.target.value)}
        >
          {[
            ["stable", "稳定行业顺序"],
            ["focus", "关注优先"],
            ["industry", "完整行业分位由低到高"],
            ["stock", "代表股最低分位由低到高"],
          ].map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </select>
        <select
          aria-label="看板历史窗口"
          value={years}
          onChange={(e) => setYears(Number(e.target.value))}
        >
          {[3, 5, 8, 10].map((y) => (
            <option key={y} value={y}>
              {y}年
            </option>
          ))}
        </select>
      </div>
      <p>
        搜索与筛选同时满足；高低位、基本面、数据事项与适用性须匹配同一对象；星标及重点关注按行业卡筛选。展示{" "}
        {shown.length}/31 个行业 ·{" "}
        {shown.reduce(
          (n, t) =>
            n +
            t.representatives.filter((s) => defaultIds.has(s.entity_id)).length,
          0,
        )}
        /35 只默认代表股；用户覆盖另计 {data?.user_override_count ?? 0}{" "}
        项。星标独立保存，不改变默认名单。
        {!data && "当前仅为V2配置身份，尚未取得计算结果。"}
      </p>
      <div className="vo-board-grid">
        {shown.map((t) => (
          <IndustryCard
            key={t.industry_id}
            tile={t}
            favorites={favorites}
            onStar={star}
            onOpen={open}
            onReason={(object, tag) => setReason({ object, tag })}
            starBusy={starBusy}
            years={shownYears}
          />
        ))}
      </div>
      {shown.length === 0 && <p>没有符合当前筛选的行业。</p>}
      <details>
        <summary>口径、覆盖与运行信息</summary>
        <p>
          默认8年周样本，当前点不计入历史参考；120周、至少3年与80%覆盖为项目门槛。完整行业独立计算，不使用代表股平均。低位不代表买入或未来上涨概率。
        </p>
        {Object.entries(data?.coverage ?? {}).map(([k, c]) => (
          <p key={k}>
            {k}：
            {Object.entries(c)
              .map(
                ([a, b]) =>
                  `${a}=${typeof b === "object" && b !== null ? JSON.stringify(b) : show(b)}`,
              )
              .join("；")}
          </p>
        ))}
        <p>
          用户覆盖：{JSON.stringify(data?.user_overrides ?? "尚未返回")}
          ；本次缓存API往返 {show(apiMs)}ms（含网络）；后端本次计算{" "}
          {show(data?.calculation_ms)}ms。公开数据采集耗时未返回。
        </p>
      </details>
      <Drawer
        open={!!selectedView}
        width={900}
        title={selectedView?.object.name}
        onClose={() => setSelected(undefined)}
        destroyOnClose
      >
        {selectedView && (
          <>
            <div className="vo">
              <p>
                {boardStatus(selectedView.object)} ·{" "}
                {(selectedView.object.reasons ?? []).join("；")}
              </p>
              <p>{selectedView.object.valuation_guidance}</p>
              <p>
                研究用途：{show(selectedView.object.research_mode_label)}
                （非动态风险结论）
              </p>
              <Tags
                object={selectedView.object}
                onReason={(object, tag) => setReason({ object, tag })}
              />
              <Sources value={selectedView.object.sources} />
              {selectedView.object.entity_type === "stock" &&
                selectedView.snapshot && (
                  <p>
                    <Link
                      to={`/decisions/${selectedView.object.entity_id.split(":")[1]}?strategy=value&pe_snapshot=${encodeURIComponent(selectedView.snapshot)}&pe_window=${selectedView.years}`}
                    >
                      查看公司研究与估值对照 →
                    </Link>
                  </p>
                )}
              <details>
                <summary>人工研究配置依据（非动态警报）</summary>
                <p>
                  {selectedView.object.selection_basis?.selection_reason ??
                    "配置理由未返回"}
                </p>
                <p>
                  评审日期：
                  {show(selectedView.object.selection_basis?.reviewed_on)}
                </p>
                <Sources value={selectedView.object.selection_basis?.sources} />
                <p>
                  {
                    selectedView.object.selection_basis
                      ?.latest_review_note_scope
                  }
                </p>
                {selectedView.object.selection_basis?.latest_review_notes?.map(
                  (n, i) => (
                    <p key={i}>{n}</p>
                  ),
                )}
              </details>
              {selectedView.tile && (
                <div className="vo-controls">
                  <button
                    onClick={() =>
                      setSelected({
                        ...selectedView,
                        object: selectedView.tile!.industry,
                      })
                    }
                  >
                    行业整体
                  </button>
                  {selectedView.tile.representatives.map((s) => (
                    <button
                      key={s.entity_id}
                      onClick={() =>
                        setSelected({ ...selectedView, object: s })
                      }
                    >
                      {s.name}
                    </button>
                  ))}
                </div>
              )}
              {selectedView.snapshot ? (
                renderDetail(
                  selectedView.object,
                  selectedView.snapshot,
                  selectedView.years,
                )
              ) : (
                <p>该对象尚无可读取的完整序列；已列出身份不代表已完成估值。</p>
              )}
            </div>
          </>
        )}
      </Drawer>
      <Drawer
        open={!!reason}
        title={`为什么关注：${reason?.object.name ?? ""}`}
        onClose={() => setReason(undefined)}
        width={520}
      >
        {reason && (
          <>
            <h3>{reason.tag.label}</h3>
            <p>{reason.tag.reason ?? "后端未提供具体解释，待核验。"}</p>
            <p>事实：{JSON.stringify(reason.tag.values ?? "未提供")}</p>
            <p>规则：{reason.tag.rule ?? "未提供"}</p>
            <p>
              期间：{reason.tag.period ?? "未提供"}；比较期：
              {reason.tag.comparison_period ?? "未提供"}
            </p>
            <p>更新时间：{reason.tag.updated_at ?? "未提供"}</p>
            <Sources value={reason.tag.source_refs} />
          </>
        )}
      </Drawer>
    </div>
  );
}
