import React from "react";
import { Workbench } from "../../components/Workbench";
import Board from "./Board";
import BoardDetail from "./BoardDetail";
import type {
  Series,
  Entity,
  BandMode,
} from "../../types/valuationObservatory";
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
export default function ValuationObservatory() {
  return (
    <Workbench>
      <Board
        renderDetail={(entity, snapshot, years) => (
          <BoardDetail
            key={snapshot + entity.entity_type + entity.entity_id + years}
            object={entity}
            snapshot={snapshot}
            years={years}
          />
        )}
      />
    </Workbench>
  );
}
