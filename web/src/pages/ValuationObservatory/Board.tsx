import React, { useEffect, useRef, useState } from "react";
import { Drawer } from "antd";
import { valuationObservation as api } from "../../services/valuationObservation";
import type { Entity, Task } from "../../types/valuationObservatory";
import type {
  IndustryBoard,
  IndustryTile,
  BoardObject,
  BoardTag,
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
  return (o.tags ?? []).some((t) =>
    ["VALUATION", "FUNDAMENTAL", "USER"].includes(t.category),
  );
}
export function filteredTiles(
  tiles: IndustryTile[],
  search: string,
  filter: string,
  sort: string,
  favorites: string[],
) {
  const matches = (o: BoardObject) =>
    filter === "low"
      ? o.tags?.some((t) => t.category === "VALUATION") &&
        o.observation_state === "BELOW_REFERENCE"
      : filter === "high"
        ? o.tags?.some((t) => t.category === "VALUATION") &&
          o.observation_state === "ABOVE_REFERENCE"
        : filter === "fundamental"
          ? o.tags?.some((t) => t.category === "FUNDAMENTAL")
          : filter === "data"
            ? [
                "INSUFFICIENT_HISTORY",
                "DATA_MISSING",
                "DATA_STALE",
                "REQUEST_FAILED",
                "METHOD_UNVERIFIED",
              ].includes(o.data_status ?? "")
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
            : [t.industry, ...t.representatives].some(matches)),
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
    .filter((t) => t.category !== "RESEARCH")
    .sort(
      (a, b) =>
        (({ FUNDAMENTAL: 0, VALUATION: 1, DATA: 2, USER: 3, RESEARCH: 4 })[
          a.category
        ] ?? 5) -
        ({ FUNDAMENTAL: 0, VALUATION: 1, DATA: 2, USER: 3, RESEARCH: 4 }[
          b.category
        ] ?? 5),
    );
  return (
    <div className="vo-tags">
      {tags.slice(0, 2).map((t, i) => (
        <button
          key={i}
          className={`vo-tag tag-${t.category.toLowerCase()} ${t.category === "VALUATION" ? (object.observation_state === "BELOW_REFERENCE" ? "tag-low" : "tag-high") : ""}`}
          onClick={() => onReason(object, t)}
        >
          {t.category === "FUNDAMENTAL"
            ? "⚠ "
            : t.category === "DATA"
              ? "▧ "
              : t.category === "VALUATION"
                ? object.observation_state === "BELOW_REFERENCE"
                  ? "↓ "
                  : "↑ "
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
      {count > 0 && <small>⚑ 代表股关注 {count} 只</small>}
      <button
        className="vo-industry-metric"
        onClick={() => onOpen(t.industry, t)}
      >
        行业整体PE / {percentileLabel(t.industry)}：
        {t.industry.data_status === "VALID"
          ? `${peDisplay(t.industry.current_pe)} / ${percent(t.industry.percentile)}`
          : "完整行业数据待补齐"}
      </button>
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
            <small title={(s.reasons ?? []).join("；")}>{boardStatus(s)}</small>
            <Tags object={s} onReason={onReason} />
            {s.research_mode_label && (
              <small className="vo-research-tag">
                研究用途：{s.research_mode_label}
              </small>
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
  const shown = filteredTiles(tiles, search, filter, sort, favorites);
  const shownYears = data?.years ?? years;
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
              <span key={k}>
                {["个股", "完整行业", "指数"][i]}：有效 {show(c?.valid)} /{" "}
                {show(c?.target)} · 曲线 {show(c?.with_curve)}
              </span>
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
            ["low", "低位待研究"],
            ["high", "估值偏高"],
            ["fundamental", "基本面待核"],
            ["data", "数据待补齐"],
          ].map(([v, l]) => (
            <option key={v} value={v}>
              {l}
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
        展示 {shown.length}/31 个行业 ·{" "}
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
              .map(([a, b]) => `${a}=${show(b)}`)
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
        open={!!selected}
        width={900}
        title={selected?.object.name}
        onClose={() => setSelected(undefined)}
        destroyOnClose
      >
        {selected && (
          <>
            <div className="vo">
              <p>
                {boardStatus(selected.object)} ·{" "}
                {(selected.object.reasons ?? []).join("；")}
              </p>
              <p>{selected.object.valuation_guidance}</p>
              <p>
                研究用途：{show(selected.object.research_mode_label)}
                （非动态风险结论）
              </p>
              <Tags
                object={selected.object}
                onReason={(object, tag) => setReason({ object, tag })}
              />
              <Sources value={selected.object.sources} />
              <details>
                <summary>人工研究配置依据（非动态警报）</summary>
                <p>
                  {selected.object.selection_basis?.selection_reason ??
                    "配置理由未返回"}
                </p>
                <p>
                  评审日期：{show(selected.object.selection_basis?.reviewed_on)}
                </p>
                <Sources value={selected.object.selection_basis?.sources} />
                <p>
                  {selected.object.selection_basis?.latest_review_note_scope}
                </p>
                {selected.object.selection_basis?.latest_review_notes?.map(
                  (n, i) => (
                    <p key={i}>{n}</p>
                  ),
                )}
              </details>
              {selected.tile && (
                <div className="vo-controls">
                  <button
                    onClick={() =>
                      setSelected({
                        ...selected,
                        object: selected.tile!.industry,
                      })
                    }
                  >
                    行业整体
                  </button>
                  {selected.tile.representatives.map((s) => (
                    <button
                      key={s.entity_id}
                      onClick={() => setSelected({ ...selected, object: s })}
                    >
                      {s.name}
                    </button>
                  ))}
                </div>
              )}
              {selected.snapshot &&
              (selected.object.default_series_id ||
                selected.object.available_series?.length) ? (
                renderDetail(selected.object, selected.snapshot, selected.years)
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
