import { LongTermResearchPanel } from "../../components/LongTermResearchPanel";
import "./value-tracking.css";
import { LiveOperatingResearchPanel } from "../../components/LiveOperatingResearchPanel";
import { CompanyProfilePanel } from "../../components/CompanyProfilePanel";
import { OperatingAssumptionDraftPanel } from "../../components/OperatingAssumptionDraftPanel";
import { FirstResearchInputPanel } from "../../components/FirstResearchInputPanel";
import { CompanyPeComparison } from "../../components/CompanyPeComparison";
import { HotspotSampleReview } from "../../components/HotspotSampleReview";
import { useParams, Link } from "@umijs/max";
import { CurrentHolding } from "./CurrentHolding";
import { ResearchDraftPanel } from "./ResearchDraftPanel";
import { AgentResearchPanel } from "./AgentResearchPanel";
import { useCallback, useState } from "react";
import type { PropsWithChildren } from "react";
import {
  Alert,
  Button,
  Collapse,
  Descriptions,
  List,
  Space,
  Table,
  Tag,
  Typography,
} from "antd";
import { Workbench } from "../../components/Workbench";
import { StrategyReadinessPanel } from "../../components/StrategyReadiness";
import { ValueResearchAnalysis } from "../../components/ValueResearchAnalysis";
import { blockerText } from "../../utils/packet";
import {
  selectionPriceCondition,
  valueChannelName,
  SwingWaitExplanation,
} from "../../components/DualStrategySelection";
import { ProductContinuationCandidate } from "../../components/ProductContinuationCandidate";
import { HotspotLifecycleReview } from "../../components/HotspotLifecycleReview";
import { readinessStrategy } from "../../utils/strategyReadiness";
import { RemoteState } from "../../components/RemoteState";
import { useApi } from "../../hooks/useApi";
import { api } from "../../services/api";
import { DetailSection } from "../../components/DetailSection";
import {
  CurrentJudgmentChart,
  JudgmentSummary,
} from "../../components/CurrentJudgment";
import {
  fillLink,
  publicationVersionsMatch,
} from "../../utils/currentJudgment";
import { statusLabel } from "../../utils/presentation";
import { codeText, strategyText } from "../../utils/codes";
import {
  firstResearchText,
  publicBlockerText,
} from "../../utils/opportunityView";
import { shortDigest } from "../../utils/history";
import {
  bridgeExecutionView,
  formatScenarioValue,
  gateRowViews,
  marginText,
  nextActionLines,
  normalizeEvidenceLines,
  researchHeadline,
  splitReadingOrder,
  suggestedStateText,
  uniqueBlockerTexts,
  unknownText,
  type EvidenceLine,
  type GateView,
} from "../../utils/researchDetail";
import type {
  DecisionItem,
  ResearchDetail,
  ResearchEvidenceRef,
  ResearchModelValidity,
  ResearchPrice,
  ResearchStatusSummary,
  ResearchSuggestedState,
  ResearchValuation,
  ResearchValuationProvenance,
} from "../../types/api";

const READING_ORDER_PREVIEW = 8;

function Section({ title, children }: PropsWithChildren<{ title: string }>) {
  return (
    <section style={{ marginTop: 24 }}>
      <Typography.Title level={4} style={{ fontSize: 16 }}>
        {title}
      </Typography.Title>
      {children}
    </section>
  );
}

function SubTitle({ children }: PropsWithChildren) {
  return (
    <Typography.Title level={5} style={{ fontSize: 14, marginTop: 16 }}>
      {children}
    </Typography.Title>
  );
}

function TextLine({
  value,
  empty = "未提供",
}: {
  value?: string | null;
  empty?: string;
}) {
  return (
    <Typography.Text
      style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}
    >
      {value || empty}
    </Typography.Text>
  );
}

function BulletList({ items, empty }: { items: string[]; empty: string }) {
  if (!items.length)
    return <Typography.Text type="secondary">{empty}</Typography.Text>;
  return (
    <ul style={{ margin: 0, paddingLeft: 18 }}>
      {items.map((item, index) => (
        <li key={index}>{item}</li>
      ))}
    </ul>
  );
}

function EvidenceList({
  items,
  empty,
}: {
  items: EvidenceLine[];
  empty: string;
}) {
  if (!items.length) return <Alert type="info" showIcon message={empty} />;
  return (
    <List
      size="small"
      bordered
      dataSource={items}
      renderItem={(item) => (
        <List.Item style={{ overflowWrap: "anywhere" }}>
          <div>
            <div>{item.text}</div>
            {item.evidenceRefs.length > 0 && (
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                证据：{item.evidenceRefs.join("、")}
              </Typography.Text>
            )}
          </div>
        </List.Item>
      )}
    />
  );
}

function asStringList(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string")
    : [];
}

function gateStatusColor(view: GateView): string | undefined {
  if (view.status === "PASS") return "green";
  if (view.status === "BLOCKED") return "red";
  if (view.status === "CONDITIONAL") return "orange";
  return undefined;
}

function LegacyDecision({ decision }: { decision: DecisionItem }) {
  return (
    <>
      <Descriptions
        bordered
        column={1}
        style={{ marginTop: 24 }}
        items={[
          {
            key: "strategy",
            label: "策略",
            children: decision.strategy || "未提供",
          },
          {
            key: "action",
            label: "复核动作",
            children: statusLabel(decision.candidate_action),
          },
          {
            key: "date",
            label: "研究日期",
            children: decision.as_of || "未提供",
          },
          { key: "id", label: "决策 ID", children: decision.id },
        ]}
      />
      <DetailSection title="支持证据" value={decision.support} />
      <DetailSection title="反方分析" value={decision.counter_evidence} />
      <DetailSection title="价格与估值上下文" value={decision.price_context} />
      <DetailSection
        title="下一批事件与复核条件"
        value={decision.next_events}
      />
      <DetailSection title="失效条件" value={decision.thesis_breakers} />
      <DetailSection title="当前阻塞" value={decision.blockers} />
    </>
  );
}

function ResearchDecision({
  decision,
  research,
}: {
  decision: DecisionItem;
  research: ResearchDetail;
}) {
  const researchStatus = (research.research_status ??
    {}) as Partial<ResearchStatusSummary>;
  const valuation = (research.valuation ?? {}) as Partial<ResearchValuation>;
  const validity = (research.model_validity ??
    {}) as Partial<ResearchModelValidity>;
  const price = (research.price ?? {}) as Partial<ResearchPrice>;
  const bridge = bridgeExecutionView(
    research.price_bridge_execution,
    decision.symbol || research.symbol,
  );
  const state = (research.suggested_state ??
    {}) as Partial<ResearchSuggestedState>;
  const provenance = (research.valuation_provenance ??
    {}) as Partial<ResearchValuationProvenance>;
  const binding = research.research_binding ?? {
    status: "NOT_BOUND",
    path: null,
    sha256: null,
  };

  const gates = gateRowViews(research.gates);
  const reading = splitReadingOrder(
    research.reading_order,
    READING_ORDER_PREVIEW,
  );

  const supportLines = normalizeEvidenceLines(decision.support);
  const counterLines = normalizeEvidenceLines(decision.counter_evidence);
  const breakerLines = normalizeEvidenceLines(decision.thesis_breakers);
  const nextEventLines = normalizeEvidenceLines(research.next_events);

  const priceBlockers = asStringList(price.blockers);
  const currentPrice = price.current_price ?? null;
  const hasPrice = currentPrice !== null && String(currentPrice).trim() !== "";
  const marginBase = marginText(
    research.margin_to_base ?? price.margin_to_base,
  );
  const marginBear = marginText(
    research.margin_to_bear ?? price.margin_to_bear,
  );

  const blockers = uniqueBlockerTexts(asStringList(research.blockers));
  const exitConditions = asStringList(research.exit_conditions);
  const reopenTriggers = asStringList(research.reopen_triggers);
  const evidenceRefs = Array.isArray(research.evidence_refs)
    ? research.evidence_refs
    : [];

  const scenarioRows = [
    {
      key: "bear",
      label: "保守（Bear）",
      value: formatScenarioValue(valuation.bear),
    },
    {
      key: "base",
      label: "基准（Base）",
      value: formatScenarioValue(valuation.base),
    },
    {
      key: "bull",
      label: "乐观（Bull）",
      value: formatScenarioValue(valuation.bull),
    },
  ];

  const reviewMark =
    state.human_review_required === true
      ? "系统标记需要人工复核"
      : state.human_review_required === false
        ? "系统未标记人工复核要求，仍以人工复核为准"
        : "人工复核标记未提供";

  const headline = researchHeadline({
    valuation,
    bridge,
    researchDay: research.decision_cutoff,
    marginToBase: marginBase,
  });
  const nextSteps = nextActionLines(gates, bridge?.nextStep);

  return (
    <>
      <Section title="一句话研究结论">
        <Alert
          type="info"
          showIcon
          message={headline}
          description={
            (state.value ? suggestedStateText(state.value) + "。" : "") +
            (state.boundary ||
              "研究状态不等于买卖信号；系统只输出待人工复核的候选，不下单。")
          }
        />
      </Section>

      <Section title="研究结论与数据日期">
        <Descriptions
          bordered
          column={1}
          size="small"
          items={[
            {
              key: "company",
              label: "公司",
              children:
                research.company_name ||
                decision.name ||
                decision.symbol ||
                "未提供",
            },
            {
              key: "status",
              label: "研究状态",
              children: researchStatus.label || researchStatus.code || "未提供",
            },
            {
              key: "cutoff",
              label: "决策截止日",
              children: research.decision_cutoff || "未提供",
            },
            {
              key: "version",
              label: "研究版本",
              children: research.research_version || "未提供",
            },
            {
              key: "source",
              label: "估值来源版本",
              children: research.source_version || "未提供",
            },
            {
              key: "period",
              label: "财务期间",
              children: researchStatus.financial_period || "未提供",
            },
          ]}
        />
      </Section>

      <Section title="公司投资逻辑">
        {research.thesis ||
        research.return_driver ||
        research.mispricing_hypothesis ? (
          <Descriptions
            bordered
            column={1}
            size="small"
            labelStyle={{ whiteSpace: "nowrap" }}
            items={[
              ...(research.thesis
                ? [
                    {
                      key: "thesis",
                      label: "研究论点",
                      children: <TextLine value={research.thesis} />,
                    },
                  ]
                : []),
              ...(research.return_driver
                ? [
                    {
                      key: "driver",
                      label: "回报来源",
                      children: <TextLine value={research.return_driver} />,
                    },
                  ]
                : []),
              ...(research.mispricing_hypothesis
                ? [
                    {
                      key: "mispricing",
                      label: "错价假设",
                      children: (
                        <TextLine value={research.mispricing_hypothesis} />
                      ),
                    },
                  ]
                : []),
            ]}
          />
        ) : null}
        <SubTitle>支撑逻辑</SubTitle>
        <EvidenceList
          items={supportLines}
          empty="后端尚未提供可核验的支撑逻辑"
        />
        <SubTitle>关键反证</SubTitle>
        <EvidenceList
          items={counterLines}
          empty="后端尚未提供可核验的关键反证"
        />
      </Section>

      <Section title="估值区间与适用模型">
        <Descriptions
          bordered
          column={1}
          size="small"
          items={[
            {
              key: "model",
              label: "适用模型",
              children:
                valuation.model_type || research.valuation_model || "未提供",
            },
            {
              key: "model_version",
              label: "模型版本",
              children: valuation.model_version || "未提供",
            },
            {
              key: "valuation_date",
              label: "估值基准日",
              children: valuation.valuation_date || "未提供",
            },
            {
              key: "confidence",
              label: "置信度",
              children:
                valuation.confidence ||
                research.valuation_confidence ||
                "未提供",
            },
            {
              key: "status",
              label: "估值状态",
              children: valuation.status || "未提供",
            },
          ]}
        />
        <Table
          size="small"
          rowKey="key"
          pagination={false}
          dataSource={scenarioRows}
          columns={[
            { title: "情景", dataIndex: "label", width: 160 },
            {
              title: valuation.currency
                ? `每股价值（${valuation.currency}）`
                : "每股价值",
              dataIndex: "value",
            },
          ]}
        />
        {valuation.scope ? (
          <Typography.Paragraph
            type="secondary"
            style={{ marginTop: 12, whiteSpace: "pre-wrap" }}
          >
            {valuation.scope}
          </Typography.Paragraph>
        ) : null}
      </Section>

      <Section title="价格与估值的关系">
        {bridge?.snapshotScope && (
          <Typography.Paragraph
            type="secondary"
            style={{ overflowWrap: "anywhere" }}
          >
            {bridge.snapshotScope.notice}
          </Typography.Paragraph>
        )}
        {hasPrice ? (
          <Descriptions
            bordered
            column={1}
            size="small"
            items={[
              {
                key: "price",
                label: "当前价格",
                children: String(currentPrice),
              },
              {
                key: "price_as_of",
                label: "价格日期",
                children: price.price_as_of || research.price_as_of || "未提供",
              },
              ...(price.attractiveness_label
                ? [
                    {
                      key: "attractiveness",
                      label: "价格吸引力",
                      children: price.attractiveness_label,
                    },
                  ]
                : []),
            ]}
          />
        ) : (
          <Alert
            type="info"
            showIcon
            message="暂不可评估"
            description={
              <div>
                <div>原因：{price.unavailable_reason || "未提供"}</div>
                <div>需要补充：{price.needed_evidence || "未提供"}</div>
              </div>
            }
          />
        )}
        {(!bridge?.snapshotScope || bridge.comparable) &&
          (marginBase !== null || marginBear !== null) && (
            <Descriptions
              bordered
              column={1}
              size="small"
              style={{ marginTop: 12 }}
              items={[
                ...(marginBase !== null
                  ? [
                      {
                        key: "margin_base",
                        label: "相对 Base",
                        children: marginBase,
                      },
                    ]
                  : []),
                ...(marginBear !== null
                  ? [
                      {
                        key: "margin_bear",
                        label: "相对 Bear",
                        children: marginBear,
                      },
                    ]
                  : []),
              ]}
            />
          )}
        <SubTitle>价格阻塞</SubTitle>
        <BulletList items={priceBlockers} empty="未提供价格阻塞说明" />
      </Section>

      <Section title="价格桥接执行（已登记收盘行情）">
        {bridge ? (
          <>
            <Descriptions
              bordered
              column={1}
              size="small"
              style={
                bridge.snapshotScope
                  ? { overflowWrap: "anywhere", minWidth: 0 }
                  : undefined
              }
              items={[
                {
                  key: "bridge_status",
                  label: "价格桥接状态",
                  children: bridge.statusLabel,
                },
                {
                  key: "comparable",
                  label: "当前价格是否具备比较资格",
                  children: bridge.comparableLabel,
                },
                ...bridge.rows.map((row) => ({
                  key: row.key,
                  label: row.label,
                  children: row.value,
                })),
              ]}
            />
            {bridge.reason ? (
              <Alert
                type="warning"
                showIcon
                style={{ marginTop: 12 }}
                message={bridge.reason}
                description={
                  bridge.nextStep ? (
                    <div>重开条件：{bridge.nextStep}</div>
                  ) : null
                }
              />
            ) : null}
            {bridge.ladder.length > 0 && (
              <>
                <SubTitle>比较资格阶梯（逐级判定，互不替代）</SubTitle>
                <Descriptions
                  bordered
                  column={1}
                  size="small"
                  items={bridge.ladder.map((row) => ({
                    key: `ladder_${row.key}`,
                    label: row.label,
                    children: (
                      <span>
                        {row.eligible ? "通过" : "未通过"}
                        {row.reason ? `：${row.reason}` : ""}
                      </span>
                    ),
                  }))}
                />
              </>
            )}
            {bridge.sources.length > 0 && (
              <>
                <SubTitle>行情来源（双源已归档）</SubTitle>
                <List
                  size="small"
                  bordered
                  dataSource={bridge.sources}
                  renderItem={(row) => (
                    <List.Item style={{ overflowWrap: "anywhere" }}>
                      <div>
                        <div>
                          <Typography.Link
                            href={row.url}
                            target="_blank"
                            rel="noreferrer"
                          >
                            {row.label}
                          </Typography.Link>
                        </div>
                        <Typography.Text
                          type="secondary"
                          style={{ fontSize: 12 }}
                        >
                          SHA-256 {shortDigest(row.sha256) ?? "未提供"}
                        </Typography.Text>
                      </div>
                    </List.Item>
                  )}
                />
              </>
            )}
          </>
        ) : (
          <Alert
            type="info"
            showIcon
            message="尚未登记当前收盘行情绑定"
            description="没有已登记的收盘行情，因此本次没有可执行的价格桥接结果；价格与估值的关系保持暂停。"
          />
        )}
      </Section>

      <Section title="当前缺失的证据与门禁">
        <Table<GateView>
          size="small"
          rowKey="key"
          pagination={false}
          dataSource={gates}
          scroll={{ x: 720 }}
          columns={[
            { title: "门禁", dataIndex: "label", width: 120 },
            {
              title: "状态",
              dataIndex: "statusLabel",
              width: 96,
              render: (value: string, view) => (
                <Tag color={gateStatusColor(view)}>{value}</Tag>
              ),
            },
            {
              title: "原因",
              dataIndex: "reason",
              render: (value: string | null) => value || "未提供",
            },
            {
              title: "下一步",
              dataIndex: "nextAction",
              render: (value: string | null) => value || "未提供",
            },
          ]}
        />
      </Section>

      <Section title="行动状态与变化条件">
        <Alert
          type="info"
          showIcon
          message={suggestedStateText(state.value)}
          description={[
            reviewMark,
            state.boundary ||
              "研究状态不等于买卖信号；系统只输出待人工复核的候选，不下单。",
          ].join("。")}
        />
        <SubTitle>候选说明</SubTitle>
        <TextLine
          value={research.candidate_explanation}
          empty="后端尚未提供候选说明"
        />
        <SubTitle>当前阻塞</SubTitle>
        <BulletList items={blockers} empty="后端未提供阻塞列表" />
        <SubTitle>研究底稿阅读顺序（前 {READING_ORDER_PREVIEW} 条）</SubTitle>
        {reading.leading.length ? (
          <List
            size="small"
            bordered
            dataSource={reading.leading}
            renderItem={(row) => (
              <List.Item style={{ overflowWrap: "anywhere" }}>
                <Typography.Text strong>{row.label}</Typography.Text>：
                {row.value}
              </List.Item>
            )}
          />
        ) : (
          <Typography.Text type="secondary">
            后端未提供底稿阅读顺序
          </Typography.Text>
        )}
      </Section>

      <Section title="风险与失效条件">
        <SubTitle>论点失效条件</SubTitle>
        <EvidenceList items={breakerLines} empty="后端尚未提供失效条件" />
        <SubTitle>退出条件</SubTitle>
        <BulletList items={exitConditions} empty="后端尚未提供退出条件" />
        <SubTitle>重开与复核触发</SubTitle>
        <BulletList items={reopenTriggers} empty="后端尚未提供重开触发" />
        <SubTitle>下一批事件</SubTitle>
        <EvidenceList items={nextEventLines} empty="后端尚未提供下一批事件" />
      </Section>

      <Section title="下一步怎么做">
        <BulletList
          items={nextSteps}
          empty="当前没有需要你处理的步骤；继续按重开与复核触发条件观察。"
        />
      </Section>

      <Section title="官方证据与历史版本入口">
        {evidenceRefs.length ? (
          <List
            size="small"
            bordered
            dataSource={evidenceRefs}
            renderItem={(ref: ResearchEvidenceRef) => (
              <List.Item style={{ overflowWrap: "anywhere" }}>
                <div>
                  <div>
                    <Typography.Text strong>
                      {ref.id || "未提供编号"}
                    </Typography.Text>
                    <Typography.Text type="secondary">
                      {" "}
                      SHA-256 {shortDigest(ref.sha256) ?? "未提供"}
                    </Typography.Text>
                  </div>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    文件位于本地 runtime 归档：{ref.path || "未提供路径"}
                  </Typography.Text>
                </div>
              </List.Item>
            )}
          />
        ) : (
          <Alert type="info" showIcon message="后端未提供官方证据引用" />
        )}
        <Typography.Paragraph type="secondary" style={{ marginTop: 12 }}>
          研究版本与决策截止日见上方；完整历史版本对比见页面底部的历史判断入口。
        </Typography.Paragraph>
      </Section>

      <Collapse
        ghost
        style={{ marginTop: 24 }}
        items={[
          {
            key: "technical",
            label: <Typography.Text strong>技术详情</Typography.Text>,
            children: (
              <>
                <Descriptions
                  bordered
                  column={1}
                  size="small"
                  items={[
                    {
                      key: "research_version",
                      label: "research_version",
                      children: research.research_version || "未提供",
                    },
                    {
                      key: "decision_cutoff",
                      label: "decision_cutoff",
                      children: research.decision_cutoff || "未提供",
                    },
                    {
                      key: "binding_status",
                      label: "research_binding.status",
                      children: binding.status || "未提供",
                    },
                    {
                      key: "binding_path",
                      label: "research_binding.path",
                      children: binding.path || "未提供",
                    },
                    {
                      key: "binding_sha",
                      label: "research_binding.sha256",
                      children: binding.sha256 || "未提供",
                    },
                    {
                      key: "model_validity",
                      label: "model_validity.status",
                      children: validity.status || "未提供",
                    },
                    {
                      key: "portfolio_input",
                      label: "portfolio_input_status",
                      children: research.portfolio_input_status || "未提供",
                    },
                    {
                      key: "position_guidance",
                      label: "position_guidance",
                      children: unknownText(research.position_guidance),
                    },
                    {
                      key: "quote_admission",
                      label: "quote_admission_status",
                      children:
                        research.quote_admission_status ||
                        price.quote_admission_status ||
                        "未提供",
                    },
                    {
                      key: "bound_decision",
                      label: "valuation_provenance.bound_decision",
                      children: provenance.bound_decision || "未提供",
                    },
                    {
                      key: "bound_version",
                      label: "valuation_provenance.bound_research_version",
                      children: provenance.bound_research_version || "未提供",
                    },
                    {
                      key: "registered_note",
                      label: "valuation_provenance.registered_research_note",
                      children: provenance.registered_research_note || "未提供",
                    },
                  ]}
                />
                <SubTitle>原始门禁键与状态码</SubTitle>
                <BulletList
                  items={gates.map(
                    (view) => `${view.key} — ${view.status ?? "未提供"}`,
                  )}
                  empty="未提供门禁记录"
                />
                <SubTitle>
                  底稿阅读顺序（其余 {reading.trailing.length} 条）
                </SubTitle>
                {reading.trailing.length ? (
                  <List
                    size="small"
                    bordered
                    dataSource={reading.trailing}
                    renderItem={(row) => (
                      <List.Item style={{ overflowWrap: "anywhere" }}>
                        <Typography.Text strong>{row.label}</Typography.Text>：
                        {row.value}
                      </List.Item>
                    )}
                  />
                ) : (
                  <Typography.Text type="secondary">
                    没有更多底稿行
                  </Typography.Text>
                )}
              </>
            ),
          },
        ]}
      />
    </>
  );
}

export function OnDemandSection({
  label,
  children,
}: PropsWithChildren<{ label: string }>) {
  const [requested, setRequested] = useState(false);
  return requested ? (
    <>{children}</>
  ) : (
    <Button onClick={() => setRequested(true)}>{label}</Button>
  );
}

export default function DecisionDetail() {
  const { id = "" } = useParams<{ id: string }>();
  const [operatingSymbol, setOperatingSymbol] = useState("");
  const [researchOpen, setResearchOpen] = useState(false);
  const requestedStrategy =
    typeof window === "undefined"
      ? null
      : new URLSearchParams(window.location.search).get("strategy");
  const strategy =
    requestedStrategy === "value" || requestedStrategy === "hotspot"
      ? requestedStrategy
      : undefined;
  const load = useCallback(
    (signal: AbortSignal) => api.detail(id, signal, strategy),
    [id, strategy],
  );
  const { data, loading, error, retry } = useApi(load);
  const packet = useApi(api.packet);
  const daily = useApi(api.daily);
  const decision = data?.decision;
  const readinessItem =
    decision &&
    !loading &&
    !error &&
    !packet.loading &&
    !packet.error &&
    !daily.loading &&
    !daily.error &&
    data?.action === "no_order" &&
    daily.data?.action === "no_order" &&
    data.publication?.packet_status === "CURRENT" &&
    daily.data.publication?.packet_status === "CURRENT" &&
    packet.data?.packet_status === "CURRENT" &&
    publicationVersionsMatch(
      data.publication.publication_id,
      packet.data.publication_id,
    ) &&
    publicationVersionsMatch(
      data.publication.publication_id,
      daily.data.publication.publication_id,
    )
      ? daily.data.actionable_evaluation?.items.find(
          (item) =>
            item.symbol === decision.symbol &&
            readinessStrategy(item.strategy) ===
              readinessStrategy(decision.strategy),
        )
      : undefined;
  const progress = data?.financial_progress;
  const factSource = progress?.source_original;
  const factSourceUsable =
    factSource?.symbol === decision?.symbol &&
    /^\d{4}-12-31$/.test(factSource?.period ?? "") &&
    /^[a-f0-9]{64}$/.test(factSource?.sha256 ?? "") &&
    /^https:\/\/static\.cninfo\.com\.cn\/finalpage\/\d{4}-\d{2}-\d{2}\/\d+\.PDF$/.test(
      factSource?.source_url ?? "",
    ) &&
    Number.isFinite(Date.parse(factSource?.available_at ?? ""));
  const replay = data?.review_replay;
  const verifiedProgress =
    progress?.status === "VERIFIED_FACT_ADOPTION" &&
    progress.action === "no_order" &&
    progress.formal_eligibility === false &&
    progress.symbol === decision?.symbol &&
    progress.research_inputs_updated === true &&
    Number.isSafeInteger(progress.adopted_fact_count) &&
    progress.adopted_fact_count > 0 &&
    [progress.quality_coverage_before, progress.quality_coverage_after].every(
      (value) =>
        typeof value === "string" &&
        value.trim() !== "" &&
        Number.isFinite(Number(value)) &&
        Number(value) >= 0 &&
        Number(value) <= 1,
    );
  const research = decision?.research ?? null;
  const publicReview = data?.strategy_evaluation;
  const publicReviewIntent = publicReview?.public_action_intent;
  const showPublicReview =
    data?.action === "no_order" &&
    publicReview?.action === "no_order" &&
    publicReview.symbol === decision?.symbol &&
    publicReview.strategy === "CORE_VALUE" &&
    ["value", "CORE_VALUE"].includes(String(decision?.strategy)) &&
    publicReview.decision_action === "CONDITIONAL_MANUAL_REVIEW" &&
    publicReview.evaluation_status === "EVALUATED_CONDITIONAL_REVIEW" &&
    publicReview.eligibility === false &&
    publicReview.review_quantity === null &&
    publicReview.position_range === null &&
    publicReview.available_cash_impact === null &&
    publicReviewIntent &&
    ["OPEN", "ADD", "HOLD", "REDUCE", "EXIT"].includes(publicReviewIntent);
  const funding = progress?.source_financial_funding_scope;
  const composition = funding?.industrial_financing_composition;
  const compositionBound =
    verifiedProgress &&
    factSourceUsable &&
    factSource &&
    funding &&
    funding.action === "no_order" &&
    funding.financial_fact_admitted === false &&
    funding.symbol === decision?.symbol &&
    composition &&
    composition.version === "OFFICIAL_FINANCING_COMPOSITION_OBSERVATION_V1" &&
    composition.status ===
      "SOURCE_BOUND_PARTIAL_COMPOSITION_NOT_COMPLETE_DEBT" &&
    composition.action === "no_order" &&
    composition.complete_debt_verified === false &&
    composition.economic_approval === false &&
    composition.interest_bearing_debt === null &&
    composition.source_binding?.symbol === decision?.symbol &&
    composition.source_binding?.period === factSource.period &&
    composition.source_binding?.path === factSource.path &&
    composition.source_binding?.sha256 === factSource.sha256 &&
    composition.source_binding?.source_url === factSource.source_url &&
    [
      composition.six_balance_buckets_cny,
      composition.six_buckets_plus_other_noncurrent_cny,
      composition.reported_interest_contracts_total_cny,
      composition.balance_subset_minus_reported_interest_contracts_cny,
    ].every(
      (v) =>
        typeof v === "string" &&
        /^-?\d+(?:\.\d+)?$/.test(v) &&
        Number.isFinite(Number(v)),
    );
  const fundingLabels: Record<string, string> = {
    financial_deposits_and_interbank: "吸收存款及同业存放",
    central_bank_borrowings: "向中央银行借款",
    interbank_borrowings: "拆入资金",
    repurchase_financing: "卖出回购金融资产款",
  };
  const relevantFunding =
    verifiedProgress &&
    funding &&
    Array.isArray(funding.required_fields) &&
    funding.required_fields.length > 0;
  const fundingBound =
    relevantFunding &&
    funding.action === "no_order" &&
    funding.symbol === decision?.symbol &&
    funding.financial_fact_admitted === false &&
    /^\d{4}-(?:12-31|06-30)$/.test(funding.period_label) &&
    /^[a-f0-9]{64}$/.test(funding.source_binding?.sha256 ?? "") &&
    Array.isArray(research?.evidence_refs) &&
    research.evidence_refs.filter(
      (ref) =>
        ref &&
        ref.path === funding.source_binding?.path &&
        ref.sha256 === funding.source_binding?.sha256,
    ).length === 1 &&
    /^https:\/\/static\.cninfo\.com\.cn\/finalpage\/\d{4}-\d{2}-\d{2}\/\d+\.PDF$/.test(
      funding.source_binding?.source_url ?? "",
    ) &&
    Array.isArray(funding.observations);
  const fundingRows = fundingBound
    ? funding.observations.filter(
        (row) =>
          row !== null &&
          typeof row === "object" &&
          Object.prototype.hasOwnProperty.call(fundingLabels, row.field_name) &&
          row.period_label === funding.period_label &&
          row.unit === "CNY" &&
          row.currency === "CNY" &&
          row.statement_scope === "consolidated" &&
          Number.isSafeInteger(row.page) &&
          row.page > 0 &&
          typeof row.excerpt === "string" &&
          !!row.excerpt.trim() &&
          typeof row.value === "string" &&
          /^\d+(?:\.\d+)?$/.test(row.value) &&
          Number.isFinite(Number(row.value)),
      )
    : [];
  const cashContext = funding?.research_context;
  const cashLabels: Record<string, { label: string; scope: string }> = {
    controlling_group_deposits: {
      label: "控股集团存款及应计利息",
      scope: "financial_subsidiary_depositor",
    },
    financial_deposits_and_interbank: {
      label: "吸收存款及同业存放",
      scope: "consolidated",
    },
    consolidated_cash_and_equivalents: {
      label: "合并现金及现金等价物",
      scope: "consolidated",
    },
    issuer_parent_cash_and_equivalents: {
      label: "上市公司母公司现金及现金等价物",
      scope: "issuer_parent",
    },
  };
  const cashContextBound =
    fundingBound &&
    cashContext &&
    cashContext.schema_version === "funding-cash-research-observations-v1" &&
    cashContext.symbol === decision?.symbol &&
    cashContext.period_label === funding.period_label &&
    cashContext.action === "no_order" &&
    cashContext.financial_fact_admitted === false &&
    cashContext.formal_eligibility === false &&
    cashContext.source_binding?.path === funding.source_binding.path &&
    cashContext.source_binding?.sha256 === funding.source_binding.sha256;
  const cashRows =
    cashContextBound && Array.isArray(cashContext.observations)
      ? cashContext.observations.filter(
          (row) =>
            row &&
            Object.prototype.hasOwnProperty.call(cashLabels, row.field_name) &&
            row.statement_scope === cashLabels[row.field_name].scope &&
            row.symbol === decision?.symbol &&
            row.period_label === funding.period_label &&
            row.unit === "CNY" &&
            row.currency === "CNY" &&
            typeof row.value === "string" &&
            /^\d+(?:\.\d+)?$/.test(row.value) &&
            Number.isFinite(Number(row.value)) &&
            Number.isSafeInteger(row.page) &&
            row.page > 0 &&
            typeof row.excerpt === "string" &&
            !!row.excerpt.trim() &&
            row.source_binding?.path === funding.source_binding.path &&
            row.source_binding?.sha256 === funding.source_binding.sha256 &&
            cashContext.observations.filter(
              (other) => other.field_name === row.field_name,
            ).length === 1,
        )
      : [];
  const concentration =
    cashContextBound && Array.isArray(cashContext.derivations)
      ? cashContext.derivations.find(
          (row) =>
            row.field_name === "controlling_group_deposit_concentration" &&
            row.unit === "ratio" &&
            row.symbol === decision?.symbol &&
            row.period_label === funding.period_label &&
            typeof row.value === "string" &&
            row.value.trim() !== "" &&
            Number.isFinite(Number(row.value)) &&
            Number(row.value) >= 0 &&
            Number(row.value) <= 1 &&
            row.source_binding?.path === funding.source_binding.path &&
            row.source_binding?.sha256 === funding.source_binding.sha256 &&
            Array.isArray(row.input_observation_ids) &&
            row.input_observation_ids.length === 2 &&
            [
              "controlling_group_deposits",
              "financial_deposits_and_interbank",
            ].every((field) =>
              cashRows.some(
                (input) =>
                  input.field_name === field &&
                  row.input_observation_ids.includes(input.observation_id),
              ),
            ),
        )
      : undefined;
  const chain =
    packet.data?.publication_id &&
    packet.data.publication_id === data?.publication?.publication_id
      ? packet.data.company_statuses?.[decision?.symbol ?? ""]?.decision_chain
      : undefined;
  const valuePage =
    strategy !== "hotspot" &&
    /^[0-9]{6}$/.test(id) &&
    decision?.strategy !== "HOTSPOT_SATELLITE" &&
    decision?.strategy !== "hotspot";
  const candidate =
    !loading && !error && data?.action === "no_order"
      ? data.selection_candidate
      : undefined;
  const matches =
    candidate?.channel_evaluations?.filter((item) => item.status === "PASS") ??
    [];
  const historical =
    candidate &&
    "detail_source" in candidate &&
    candidate.detail_source === "LEGACY_SELECTION_CONTEXT_NOT_CURRENT_SSE";
  const DetailContainer = valuePage ? "details" : "div";
  return (
    <Workbench>
      <header className="workbench-hero">
        {valuePage && <Link to="/strategy/value">← 返回价值候选池</Link>}
        <Typography.Title level={2}>
          {valuePage
            ? [!loading && !error && decision?.name, id]
                .filter(Boolean)
                .join(" · ")
            : strategy === "hotspot"
              ? "热点波段跟踪"
              : "公司研究与条件判断"}
        </Typography.Title>
        {valuePage && (
          <section aria-label="跟踪理由">
            <Typography.Title level={4}>
              {historical ? "当时为什么跟踪" : "为什么关注这家公司"}
            </Typography.Title>
            {loading ? (
              <p>正在读取候选记录…</p>
            ) : error ? (
              <p>候选记录读取失败，请在下方重试。</p>
            ) : matches.length ? (
              <ul>
                {matches.map((item) => (
                  <li key={item.channel}>
                    <strong>{valueChannelName(item.channel)}</strong> ·{" "}
                    {blockerText(item.reason)}
                  </li>
                ))}
              </ul>
            ) : (
              <p>
                {candidate?.reasons
                  ?.map(blockerText)
                  .filter(Boolean)
                  .join("；") ||
                  decision?.why_selected ||
                  decision?.reason ||
                  "尚无可核验的入池理由。"}
              </p>
            )}
            {candidate && (
              <small>
                {historical ? "历史候选记录" : "筛选记录"} ·{" "}
                {candidate.industry || "行业待核实"} · 资料日期{" "}
                {candidate.source_available_at ||
                  candidate.quote_date ||
                  candidate.trade_date ||
                  "未提供"}
              </small>
            )}
          </section>
        )}
      </header>
      {valuePage && (
        <div className="workbench-surface value-tracking-modules" key={id}>
          <nav aria-label="公司研究步骤">
            <Space wrap>
              <Button
                onClick={() => {
                  setOperatingSymbol(id);
                  setResearchOpen(true);
                  document
                    .getElementById("operating-research")
                    ?.scrollIntoView();
                }}
              >
                研究任务与历史
              </Button>
              <a href="#company-valuation">现金、三情景与价格复核</a>
              <a href="#company-profile">企业画像</a>
            </Space>
            <p>查看已有结果不产生模型费用；新建或续跑任务前会核验现有预算。</p>
          </nav>
          <LongTermResearchPanel symbol={id} />
          <CompanyPeComparison symbol={id} />
          <details id="company-profile">
            <summary>
              <strong>企业画像</strong>　公司靠什么赚钱，适合怎样估值
            </summary>
            <CompanyProfilePanel symbol={id} />
          </details>
          <details
            id="operating-research"
            open={researchOpen}
            onToggle={(event) => {
              setResearchOpen(event.currentTarget.open);
              if (event.currentTarget.open) setOperatingSymbol(id);
            }}
          >
            <summary>
              <strong>经营研究</strong>　利润和现金能否持续
            </summary>
            {operatingSymbol === id && (
              <>
                <LiveOperatingResearchPanel key={"live-" + id} symbol={id} />
                <details>
                  <summary>已有经营草案（核对版本后使用）</summary>
                  <OperatingAssumptionDraftPanel key={id} symbol={id} />
                </details>
              </>
            )}
          </details>
          <details id="company-valuation" open>
            <summary>
              <strong>股东现金、估值与价格判断</strong>　三情景与当前比价依据
            </summary>
            <FirstResearchInputPanel key={"first-" + id} symbol={id} />
          </details>
        </div>
      )}
      <DetailContainer>
        {valuePage && <summary>筛选明细、原始证据与复核记录</summary>}
        <div id="company-decision" />
        <RemoteState loading={loading} error={error} retry={retry}>
          {!decision ? (
            <Alert
              type="info"
              showIcon
              message="暂无可核验的操作逻辑"
              description={data?.reason || data?.status || "未找到该决策"}
            />
          ) : (
            <>
              <Typography.Title level={3}>
                {String(decision.name || decision.symbol || decision.id)}{" "}
                {decision.name && decision.symbol}
              </Typography.Title>
              {data?.action === "no_order" && data.research_draft && (
                <ResearchDraftPanel draft={data.research_draft} />
              )}
              {data?.action === "no_order" && data.selection_candidate && (
                <section aria-label="公开候选依据">
                  <h3>
                    {strategy === "hotspot"
                      ? "热点结构观察"
                      : "价值初筛研究依据"}
                  </h3>
                  {strategy !== "hotspot" &&
                  "detail_source" in data.selection_candidate &&
                  data.selection_candidate.detail_source ===
                    "CURRENT_VERIFIED_SSE_SCREEN" ? (
                    <p>
                      来源可得时间：
                      {data.selection_candidate.source_available_at || "未提供"}
                      ；行情日期：
                      {data.selection_candidate.quote_date || "待核验"}
                      {data.selection_candidate.quote_date
                        ? "（原来源日期，交易日资格待核验）"
                        : ""}
                      。来源可得时间不代表行情交易日。
                    </p>
                  ) : strategy !== "hotspot" &&
                    "detail_source" in data.selection_candidate &&
                    data.selection_candidate.detail_source ===
                      "LEGACY_SELECTION_CONTEXT_NOT_CURRENT_SSE" ? (
                    <p>
                      历史候选参考，当前SSE未核验。历史记录行情日期：
                      {data.selection_candidate.quote_date ||
                        data.selection_candidate.trade_date ||
                        "未提供"}
                      ；来源可得时间：
                      {data.selection_candidate.source_available_at || "未提供"}
                      。不作为当前沪市主板候选依据。
                    </p>
                  ) : (
                    <p>
                      资料日期：
                      {data.selection_candidate.quote_date ||
                        data.selection_candidate.trade_date ||
                        "未提供"}
                    </p>
                  )}
                  <p>
                    行业：{data.selection_candidate.industry || "未提供"}。
                    初筛候选不是已批准操作计划。
                  </p>
                  <ul>
                    {data.selection_candidate.channel_evaluations?.map(
                      (item) => (
                        <li key={item.channel}>
                          {item.channel} · {item.status} · {item.reason}
                        </li>
                      ),
                    )}
                  </ul>
                  <ul>
                    {data.selection_candidate.reasons?.map((reason) => (
                      <li key={reason}>{blockerText(reason)}</li>
                    ))}
                  </ul>
                  {strategy === "hotspot" ? (
                    <>
                      <p>
                        确认条件：
                        {selectionPriceCondition(
                          data.selection_candidate.entry_condition,
                        )}
                      </p>
                      <p>
                        失效条件：
                        {selectionPriceCondition(
                          data.selection_candidate.invalidation_condition,
                          true,
                        )}
                      </p>
                      <SwingWaitExplanation row={data.selection_candidate} />
                      <HotspotSampleReview
                        sample={data.hotspot_sample_review}
                        symbol={String(decision.symbol ?? decision.id)}
                      />
                    </>
                  ) : (
                    <p>
                      此初筛记录本身不包含深度经营研究及条件估值，不据此判断低估；已形成的独立研究见上方对应研究区。
                    </p>
                  )}
                  <ul>
                    {data.selection_candidate.blockers?.map((reason) => (
                      <li key={reason}>{blockerText(reason)}</li>
                    ))}
                  </ul>
                </section>
              )}
              {!loading &&
                !error &&
                data?.action === "no_order" &&
                (data.publication?.packet_status === "CURRENT" ||
                  decision.research_analysis != null) &&
                decision.strategy !== "hotspot" &&
                decision.strategy !== "HOTSPOT_SATELLITE" && (
                  <ValueResearchAnalysis decision={decision} />
                )}
              {showPublicReview && publicReview && publicReviewIntent && (
                <Typography.Paragraph role="status">
                  证券级条件性人工复核：
                  {
                    {
                      OPEN: "建仓",
                      ADD: "加仓",
                      HOLD: "持有",
                      REDUCE: "减仓",
                      EXIT: "退出",
                    }[publicReviewIntent]
                  }
                  。{publicReview.decision_reason}
                  未核验个人资金与持仓，不提供个人可操作股数，也不是下单许可。
                </Typography.Paragraph>
              )}
              {readinessItem?.readiness && (
                <StrategyReadinessPanel
                  item={readinessItem}
                  decision={decision}
                  company={
                    packet.data?.source_bindings_verified === true
                      ? packet.data.company_statuses?.[readinessItem.symbol]
                      : undefined
                  }
                />
              )}
              {chain?.research_conclusion?.evidence_verified &&
                chain.research_conclusion.summary && (
                  <Alert
                    type="warning"
                    showIcon
                    message="当前研究判断（不构成投资批准）"
                    description={chain.research_conclusion.summary}
                    style={{ marginTop: 12 }}
                  />
                )}
              {verifiedProgress && progress && (
                <Typography.Paragraph role="status">
                  财务补证已回流研究：已核验采纳 {progress.adopted_fact_count}{" "}
                  个派生事实，财务覆盖从{" "}
                  {(Number(progress.quality_coverage_before) * 100).toFixed(1)}%
                  到{" "}
                  {(Number(progress.quality_coverage_after) * 100).toFixed(1)}
                  %。 这是财务输入更新；估值、事件审核和投资资格仍独立核验。
                  {Array.isArray(progress.adopted_metrics) &&
                    progress.adopted_metrics
                      .filter(
                        (metric) =>
                          [
                            "debt_ratio",
                            "revenue_yoy",
                            "net_income_yoy",
                            "net_income",
                          ].includes(metric.field_name) &&
                          metric.unit ===
                            (metric.field_name === "net_income"
                              ? "CNY"
                              : "percent") &&
                          typeof metric.value === "string" &&
                          metric.value.trim() !== "" &&
                          Number.isFinite(Number(metric.value)) &&
                          /^\d{4}-12-31$/.test(metric.period_label),
                      )
                      .map((metric) => (
                        <span
                          key={`${metric.field_name}-${metric.period_label}`}
                          style={{ display: "block" }}
                        >
                          {metric.period_label} ·{" "}
                          {
                            {
                              debt_ratio: "资产负债率",
                              revenue_yoy: "营业收入同比",
                              net_income_yoy: "归母净利润同比",
                              net_income: "归母净利润",
                            }[metric.field_name]
                          }
                          ：{Number(metric.value).toFixed(2)}
                          {metric.field_name === "net_income" ? " 元" : "%"}
                        </span>
                      ))}
                  {factSourceUsable && factSource && (
                    <span
                      style={{ display: "block", overflowWrap: "anywhere" }}
                    >
                      <a
                        href={factSource.source_url}
                        target="_blank"
                        rel="noreferrer"
                      >
                        原始财报
                      </a>
                      {" · "}
                      <span title={factSource.sha256}>
                        SHA-256 {shortDigest(factSource.sha256)}
                      </span>
                      {" · 取得时间（北京时间）"}
                      {new Date(factSource.available_at).toLocaleString(
                        "zh-CN",
                        {
                          timeZone: "Asia/Shanghai",
                          hour12: false,
                        },
                      )}
                      {progress.verification_methods?.includes(
                        "OFFICIAL_BALANCE_RECONCILIATION_V1",
                      ) &&
                        " · 资产负债率：官方报表单一来源勾稽核验，非双源验证或审计鉴证。"}
                    </span>
                  )}
                </Typography.Paragraph>
              )}
              {compositionBound && composition && (
                <Typography.Paragraph role="status">
                  融资构成已补证（{composition.source_binding.period}
                  ，合并口径）：六类融资相关账面余额
                  {(
                    Number(composition.six_balance_buckets_cny) / 100000000
                  ).toFixed(2)}
                  亿元； 加其他非流动负债后为
                  {(
                    Number(composition.six_buckets_plus_other_noncurrent_cny) /
                    100000000
                  ).toFixed(2)}
                  亿元； 报告另披露的带息合同合计
                  {(
                    Number(composition.reported_interest_contracts_total_cny) /
                    100000000
                  ).toFixed(2)}
                  亿元。 两个范围仍相差
                  {Number(
                    composition.balance_subset_minus_reported_interest_contracts_cny,
                  ).toLocaleString("zh-CN", { maximumFractionDigits: 2 })}
                  元。
                  当前与非当前租赁分别归类，不重复计入；其他融资性质与范围差额尚未核清，完整有息债仍未确认，不将这些合计直接用于净负债估值。
                </Typography.Paragraph>
              )}
              {relevantFunding && (
                <Typography.Paragraph role="status">
                  {fundingBound &&
                  funding.status ===
                    "SOURCE_BOUND_CLASSIFICATIONS_VALIDATED_NOT_NEW_FACT_ADMISSION" &&
                  Array.isArray(funding.unresolved_fields) &&
                  funding.unresolved_fields.length === 0 &&
                  new Set(funding.required_fields).size ===
                    funding.required_fields.length &&
                  funding.required_fields.every(
                    (field) =>
                      fundingRows.filter((row) => row.field_name === field)
                        .length === 1,
                  )
                    ? "金融融资范围已显式分类；完整债务及投资资格仍单独核验。"
                    : "金融融资范围仍需核验：不能只按工业借款与租赁判断完整有息负债。"}
                  以下仅为官方原件观察，未采纳为完整债务；不是母公司可分配现金，也不从权益估值重复扣除。
                  {fundingRows.map((row) => (
                    <span
                      key={`${row.field_name}-${row.page}`}
                      style={{ display: "block" }}
                    >
                      {row.period_label} · {fundingLabels[row.field_name]}：
                      {(Number(row.value) / 100000000).toLocaleString("zh-CN", {
                        maximumFractionDigits: 2,
                      })}
                      亿元（合并账面余额，原件第{row.page}页，非本金拆分）。
                    </span>
                  ))}
                  {fundingRows.length === 0 &&
                    "当前融资金额或出处不能可靠展示，不能据此认定没有该项义务。"}
                  空白项目不等于零；利息口径、其他债务、独立核验及母公司资金可取性仍需分别评价。
                  {cashRows.length > 0 && (
                    <span style={{ display: "block" }}>
                      同期资金与现金口径观察（{cashContext?.period_label}）：
                      {cashRows.map((row) => (
                        <span key={row.field_name} style={{ display: "block" }}>
                          {cashLabels[row.field_name].label}：
                          {Number(row.value).toLocaleString("zh-CN", {
                            minimumFractionDigits: 2,
                            maximumFractionDigits: 2,
                          })}
                          元；原件第{row.page}页。
                        </span>
                      ))}
                      {concentration && (
                        <>
                          控股集团存款占比：
                          {(Number(concentration.value) * 100).toFixed(2)}
                          %（来源金额推导）。
                        </>
                      )}
                      合并现金与母公司现金不可相加，均不等于已证明可全部分配的现金；存款来源集中不证明其稳定存续。单期观察不代表跨期变化。
                    </span>
                  )}
                </Typography.Paragraph>
              )}
              {(replay?.status === "VERIFIED_EXACT_INPUT_REPLAY" ||
                replay?.status === "VERIFIED_NEW_INPUT_CANDIDATE") &&
                replay.symbol === decision.symbol &&
                replay.action === "no_order" &&
                replay.formal_eligibility === false &&
                replay.approval_changed === false &&
                replay.research_admitted === false &&
                replay.price_admitted === false &&
                replay.scope === "UNADMITTED_WEB_RESEARCH_SUPPLEMENT_ONLY" && (
                  <Typography.Paragraph role="status">
                    {replay.status === "VERIFIED_NEW_INPUT_CANDIDATE"
                      ? "新来源版本已完成研究消费，可办理精确版本审核；研究日为 "
                      : "原研究已按当前程序核验重放，研究日仍为 "}
                    {replay.research_as_of}
                    {replay.valuation_basis_scope ===
                      "EX_POST_PRIOR_COMPLETED_SESSION" &&
                      replay.valuation_basis_date && (
                        <>
                          ；估值基准为 {replay.valuation_basis_date}
                          收盘，属事后估计，不代表当前行情有效
                        </>
                      )}
                    ；未获经济或买卖批准。{" "}
                    <a href="#value-review-handoff">
                      查看有权审核人的材料与签署路径
                    </a>
                  </Typography.Paragraph>
                )}
              {replay?.status === "SOURCE_UNAVAILABLE" && (
                <Typography.Paragraph role="status">
                  研究审核材料当前核验未通过，不能据此办理审核或更新操作资格。
                </Typography.Paragraph>
              )}
              <JudgmentSummary
                decision={decision}
                boundDraft={
                  data?.research_draft?.schema_version ===
                  "public-research-draft-v2"
                }
                personalContext={
                  decision.symbol && /^\d{6}$/.test(decision.symbol) ? (
                    <OnDemandSection key={decision.symbol} label="查看私人持仓">
                      <CurrentHolding decision={decision} />
                    </OnDemandSection>
                  ) : undefined
                }
              />
              {(decision.strategy === "hotspot" ||
                decision.strategy === "HOTSPOT_SATELLITE") && (
                <HotspotLifecycleReview
                  symbol={decision.symbol ?? ""}
                  plan={decision.price_action_plan}
                  review={data?.hotspot_lifecycle_review}
                  available={
                    !loading &&
                    !error &&
                    data?.action === "no_order" &&
                    data.publication?.packet_status === "CURRENT"
                  }
                />
              )}
              {!loading && !error && data?.action === "no_order" && (
                <ProductContinuationCandidate
                  symbol={decision.symbol ?? ""}
                  value={data.product_continuation_candidate}
                />
              )}
              <Space wrap style={{ margin: "12px 0" }}>
                {decision.symbol && /^\d{6}$/.test(decision.symbol) && (
                  <Link to={`${fillLink(decision)}#portfolio-fill`}>
                    <Button type="primary">记录我的实际成交</Button>
                  </Link>
                )}
                <Link to="/daily">
                  <Button>返回每日建议</Button>
                </Link>
                <Link to="/history">
                  <Button>查看历史判断</Button>
                </Link>
              </Space>
              {decision.symbol && /^\d{6}$/.test(decision.symbol) && (
                <OnDemandSection key={decision.symbol} label="加载 AI 研究材料">
                  <AgentResearchPanel symbol={decision.symbol} />
                </OnDemandSection>
              )}
              {!!chain?.gaps.length && (
                <details>
                  <summary>
                    下一步办理路径与未满足条件（{chain.gaps.length}）
                  </summary>
                  <ul>
                    {chain.gaps.map((gap, index) => (
                      <li key={`${gap.code}-${index}`}>
                        {
                          {
                            ENGINEERING: "工程接线",
                            DATA: "数据待补齐",
                            EVIDENCE: "研究证据不足",
                            HUMAN: "有权审核人办理",
                            STRATEGY: "策略尚未验证",
                            PRIVATE: "本人资料待确认",
                          }[gap.classification]
                        }
                        ：{gap.reason}{" "}
                        <Link to={gap.next_url}>查看办理材料</Link>
                      </li>
                    ))}
                  </ul>
                </details>
              )}
              {(decision.strategy === "hotspot" ||
                decision.strategy === "HOTSPOT_SATELLITE") &&
                decision.price_action_plan && (
                  <CurrentJudgmentChart decision={decision} />
                )}
              <details>
                <summary>展开研究底稿、估值与历史资格核验</summary>
                {!decision.price_action_plan && (
                  <section aria-label="操作摘要" style={{ maxWidth: 960 }}>
                    <Typography.Text type="secondary">
                      {strategyText(decision.strategy)} ·{" "}
                      {decision.as_of || "研究日期待核验"}
                    </Typography.Text>
                    <Descriptions
                      column={1}
                      size="small"
                      style={{ marginTop: 12 }}
                      items={[
                        {
                          key: "action",
                          label: "当前能做什么",
                          children:
                            "以本页正式操作资格与未满足条件为准；不自动下单",
                        },
                        {
                          key: "reason",
                          label: "为什么关注",
                          children:
                            decision.reason ||
                            decision.why_selected ||
                            "关注理由尚待核验",
                        },
                        {
                          key: "trigger",
                          label: "何时再复核",
                          children:
                            firstResearchText(decision.next_events) ||
                            "触发条件仍待研究",
                        },
                        {
                          key: "risk",
                          label: "关键风险",
                          children:
                            firstResearchText(decision.counter_evidence) ||
                            firstResearchText(decision.thesis_breakers) ||
                            publicBlockerText(decision.blockers?.[0]) ||
                            "主要风险仍待核验",
                        },
                      ]}
                    />
                    {decision.status !== "FORMALLY_ADMITTED_REVIEW" && (
                      <Typography.Text type="secondary">
                        {codeText(decision.blockers?.[0]) ||
                          "研究、价格或组合条件尚未全部通过。"}
                      </Typography.Text>
                    )}
                  </section>
                )}
                {research ? (
                  <ResearchDecision decision={decision} research={research} />
                ) : decision.price_action_plan ? null : (
                  <LegacyDecision decision={decision} />
                )}
              </details>
            </>
          )}
        </RemoteState>
      </DetailContainer>
    </Workbench>
  );
}
