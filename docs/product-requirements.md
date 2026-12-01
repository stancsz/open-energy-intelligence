# OpenEnergy Intelligence 产品需求

## 产品目标

对中小油气公司来说，企业级能源情报平台的订阅费可能超出预算，数据访问和日常工作流程一旦绑在同一家供应商的平台上，迁移也费时费钱。OpenEnergy Intelligence 是一个本地优先的开源项目，目标是让这些公司也用得起井位筛选、资产分析等核心能力。团队可以通过开放接口接入自己常用的 AI 工具，导出的结果保留数据出处和计算假设。

For small and midsize oil and gas companies, enterprise energy intelligence subscriptions can strain budgets, and tying data access and workflows to one vendor makes switching costly. OpenEnergy Intelligence is a local-first, open-source project that aims to make core workflows such as well screening and asset analysis affordable for these teams. Open interfaces let teams use their preferred AI tools, and exportable results preserve data sources and calculation assumptions.

让个人、独立分析师和小型能源团队，用自己常用的 AI 工具完成原来需要购买专业平台或跨多个系统手工完成的能源分析。用开源工具、可追溯的数据和可复算的计算降低单次任务成本，逐个工作流验证能否替代当前做法。

## 首个用户任务

用户在 AI 客户端提出「帮我筛出这个区域的井位，给我一份能复核的清单」。AI 调用 OpenEnergy 工具，按用户给出的边界和可用数据筛选，解释数据覆盖范围，并交付可分享的清单。具备经核对的许可数据后，可在同一流程中查询相关钻井许可。

## 首版功能需求

1. **跨客户端接入。** 在现有 API 上提供开放的工具定义与结构化输入输出，保留 HTTP 接入，并通过可选 MCP stdio 服务支持兼容客户端。用户可选择客户端和模型。
2. **区域筛选和导出。** 支持输入明确的地理范围、查询井位、查看原始记录并导出 CSV 或 GeoJSON。范围含糊时，由 AI 请用户补充边界。
3. **出处与数据缺口。** 交付物包含来源、数据日期、覆盖范围、筛选条件和可用的记录标识。显式说明缺失字段、被拒绝的记录和数据版本。明确区分有证据支持的结论及待查事项。
4. **可复核与可复算。** 保留数据快照标识、查询参数和工具版本。后续估值与情景分析保留输入、单位、假设及计算方法，使同事可以用同一版本重跑。
5. **可衡量的低成本。** 记录每次成功交付分摊的模型、计算和数据成本，包括重试和可归属的维护成本。记录用户耗时和人工审核时间。先测基线，再设定价格目标。

## 首版验收

- 两个不同的 AI 客户端分别完成同一组固定任务，能够生成带出处的可复核清单。
- 与人工基线核对范围、记录、漏项、出处和交付时间。区域筛选沿用项目现有留出验收目标，四个留出任务的人工完成时间中位数不超过手工基线的 50%，且正确性不下降。
- 用同一数据快照和参数重复运行，核对结果。来源缺失或查询失败时，用户能看到具体原因。
- 分别记录单次任务实际成本与未测成本。取得试点证据后再评估替代范围和定价。

## 后续需求

- **油气资产分析。** 从单一地区的井位与许可扩展到资产对比、现金流和估值敏感性。
- **电力与可再生能源。** 增加选址、并网队列以及单一市场的历史电价和修订记录。
- **高级场景。** 有明确用户任务、可用输入和独立验证案例后，再评估电力求解器接入及用户自有油藏模拟结果导入。

每次扩展以一个可验证的用户任务为单位。数据使用公开且条款已记录的来源，或经授权的用户自有数据。现有技术验证和后续实测以项目路线图为准。

当前 MCP/HTTP 工具仅执行本地导入数据的只读筛选、记录检查和限量导出。Claude Code 与 Codex 已完成一条合成数据的同任务互通演练；人工基线比较、12+4 留出试点和可核实的实际单次成本仍未完成。详见 [AI 工具接口与验收状态](research/ai-tool-contract.md) 与 [客户端演练记录](research/mcp-client-smoke.md)。

- [项目路线图](plans/enverus-open-source-plan.md)
- [六家能源平台的官方能力对照](wiki/001-energy-platform-capabilities.md)
