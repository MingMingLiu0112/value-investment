import { useEffect, useState } from "react";
import { Link } from "@umijs/max";
import { Card } from "antd";
import { valuationObservation } from "../services/valuationObservation";
import type { Snapshot } from "../types/valuationObservatory";

export function ValuationObservationProgress() {
  const [snapshot, setSnapshot] = useState<Snapshot>();
  const [error, setError] = useState<string>();
  useEffect(() => {
    const controller = new AbortController();
    valuationObservation
      .overview(controller.signal)
      .then(setSnapshot)
      .catch((e) => {
        if (!controller.signal.aborted)
          setError(e instanceof Error ? e.message : "读取失败");
      });
    return () => controller.abort();
  }, []);
  const count = (key: string) =>
    typeof snapshot?.coverage[key] === "number"
      ? String(snapshot.coverage[key])
      : "未知";
  return (
    <Card title="VO1 · 行业估值观察">
      {error ? (
        <p role="alert">
          无法读取当前快照：{error}。不使用旧说明冒充当前结果。
        </p>
      ) : !snapshot ? (
        <p>读取已封存结果，不启动采集。</p>
      ) : (
        <>
          <p>
            数据日期：{snapshot.as_of_trade_date ?? "未知"} · 个股曲线{" "}
            {count("representative_stock_curves_ready")}/
            {count("representative_stock_curves_target")} · 完整行业曲线{" "}
            {count("industry_curves_ready")}/{count("industry_curves_target")} ·
            指数曲线 {count("index_curves_ready")}/
            {count("index_curves_target")}
          </p>
          <p>
            实际任务：{snapshot.latest_task?.status ?? "暂无"} ·{" "}
            {snapshot.latest_task?.current_step ?? "暂无步骤"} ·{" "}
            {snapshot.latest_task?.completed_steps ?? "未知"}/
            {snapshot.latest_task?.total_steps ?? "未知"}
            。有曲线不等于统计达标、方法适用或具备严格历史资格。
          </p>
          <details>
            <summary>人工维护的验收范围与缺口（独立于任务状态）</summary>
            {snapshot.engineering_milestones?.map((value, index) => {
              if (!value || typeof value !== "object") return null;
              const item = value as Record<string, unknown>;
              return (
                <section key={index}>
                  <strong>{String(item.title ?? "验收记录")}</strong>
                  <p>{String(item.scope ?? "范围未填写")}</p>
                </section>
              );
            })}
          </details>
          <details>
            <summary>快照与任务身份</summary>
            <p>{snapshot.snapshot_id ?? "未封存"}</p>
            <p>{snapshot.latest_task?.task_id ?? "无任务"}</p>
          </details>
        </>
      )}
      <Link to="/strategy/value/valuation">打开31行业与35股观察看板</Link>
    </Card>
  );
}
