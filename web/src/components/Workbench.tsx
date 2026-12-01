import { Link, useLocation } from "@umijs/max";
import type { PropsWithChildren } from "react";
import { ConfigProvider } from "antd";
import "./workbench.css";

const groups = [
  {
    title: "投资研究",
    links: [
      ["/daily", "今日决策"],
      ["/strategy/value", "价值策略"],
      ["/strategy/hotspot", "热点策略"],
    ],
  },
  {
    title: "持仓与复核",
    links: [
      ["/portfolio", "我的持仓"],
      ["/history", "交易复盘"],
      ["/alerts", "提醒与待办"],
      ["/daily#confirmations", "需要我确认"],
    ],
  },
  {
    title: "系统",
    links: [
      ["/project", "模块与运行"],
      ["/system", "数据状态"],
    ],
  },
];

export function Workbench({ children }: PropsWithChildren) {
  const { pathname, search, hash } = useLocation();
  const strategy = new URLSearchParams(search).get("strategy");
  const section = pathname.startsWith("/decisions/")
    ? strategy === "value"
      ? "/strategy/value"
      : strategy === "hotspot"
        ? "/strategy/hotspot"
        : "/daily"
    : pathname === "/strategy/value/valuation"
      ? pathname
      : pathname.startsWith("/strategy/value/")
        ? "/strategy/value"
        : pathname +
          (pathname === "/daily" && hash === "#confirmations" ? hash : "");

  return (
    <ConfigProvider
      theme={{
        token: {
          colorPrimary: "#901d2b",
          colorLink: "#901d2b",
          colorLinkHover: "#b33042",
        },
      }}
    >
      <div className="workbench-shell">
        <aside className="workbench-sidebar">
          <Link className="workbench-brand" to="/daily">
            <span aria-hidden="true">研</span>
            投资研究工作台
          </Link>
          <nav aria-label="工作台主导航" className="workbench-nav">
            {groups.map((group) => (
              <div className="workbench-nav-group" key={group.title}>
                <p>{group.title}</p>
                {group.links.map(([href, name]) => (
                  <div key={href}>
                    <Link
                      to={href}
                      aria-current={section === href ? "page" : undefined}
                    >
                      {name}
                    </Link>
                    {href === "/strategy/value" && (
                      <div
                        className="workbench-subnav"
                        aria-label="价值策略子目录"
                      >
                        <Link
                          to="/strategy/value/valuation"
                          aria-current={
                            section === "/strategy/value/valuation"
                              ? "page"
                              : undefined
                          }
                        >
                          行业估值观察
                        </Link>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            ))}
          </nav>
        </aside>
        <main className="workbench-content">{children}</main>
      </div>
    </ConfigProvider>
  );
}
