# OpenEnergy Intelligence

[English](README.md) · [简体中文](README.zh-CN.md)

即使 agent 已完成产量回测，若主机禁止写文件，分析员仍可能拿不到保存的回执。OpenEnergy 为 agent 提供本地 CLI 和 MCP 流程来运行回测和资产筛选，并返回可独立核验的结果。

这是依据公开产品描述独立实现的 clean-room 项目，与 Enverus 和德克萨斯州铁路委员会（RRC）均无关联。仓库不含供应商源代码、私有产品数据、受限凭据或重新分发的监管数据。**随附的虚构地图示例不能用于运营决策。**

## 快速开始：让 Codex 筛选公开事件

以下步骤会用哈希固定的 Saskatchewan 公开快照准备独立本地数据库。准备快照需要 Docker Compose 和网络；筛选 CLI 本身只访问本地数据库，不发起网络请求。路径已经存在时，请换一个 Compose 项目名和输出目录。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\Activate.ps1
python scripts\demo_saskatchewan_corridor.py --project oe-agent-cli-screen --web-port 4181 --db-port 15436 --output-dir data\reference\downloads\agent-cli-screen-demo --no-browser
$env:DATABASE_URL = "postgresql://openenergy:openenergy-dev-only@127.0.0.1:15436/openenergy"
```

**Caller and request:** 在 Codex 中打开本仓库并提出请求：“只使用本地 OpenEnergy CLI，不操作网页、不下载数据。筛选 WGS84 范围 `-108.5,52,-107.5,53` 内的 `reported_incident`，保存 CSV 和 JSON 回执。独立核对 53 条记录、唯一 `(dataset_id,source_key)`、范围/类型、文件 SHA-256、来源权利信息和质心位置警示。不要推断事件与管线的关系。返回回执及产物路径。”

**Invocation:**

```powershell
$env:DATABASE_URL = "postgresql://openenergy:openenergy-dev-only@127.0.0.1:15436/openenergy"
.\.venv\Scripts\python.exe -m backend.app.cli assets screen --bbox=-108.5,52,-107.5,53 --record-type=reported_incident --output=data/reference/downloads/agent-cli-screen/incidents.csv --receipt=data/reference/downloads/agent-cli-screen/incidents.json
```

**Expected result:** 退出码 `0`，stdout 返回 `openenergy.asset-screen/v1` 回执，`record_count: 53`，并在指定路径生成两个文件。Codex 独立核对行数/来源键、范围/类型和 SHA，再汇报来源与位置警示。零条匹配也会成功；失败时 stderr 返回 JSON `code` 与 `next_action`。完整字段、上限和恢复方式见[Agent CLI 接口契约](docs/research/agent-cli-screen-contract.md)。

## 快速开始：通过 Codex MCP 运行产量历史回测

该计算只使用请求中提供的输入，不需要 Docker、数据库、联网、供应商凭证或人工批准。安装可选 MCP SDK 后，在仓库根目录注册本地 stdio 服务：

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-mcp.txt
codex mcp add openenergy -- .\.venv\Scripts\python.exe -m backend.app.mcp_server
```

添加后重启 Codex。**Caller and request:** 向 Codex 提出：“只使用 OpenEnergy MCP 服务。列出可用工作流，查看 `production-history-backtest` 的说明，然后运行下面的三个月示例。如果主机允许写入目标路径，就把完整结果保存为 `data/reference/downloads/iteration15/production-history-backtest.json`；否则返回完整结果并说明回执没有保存。从输入独立重算 MAE、RMSE、WAPE、偏差、MAPE 和区间覆盖率，并说明来源引用和校准方面的限制。不要调用 HTTP API，也不要等待人工批准。”

**Invocation:** 依次调用 `list_workflows`、使用 `workflow_id: "production-history-backtest"` 调用 `describe_workflow`，然后用以下参数调用 `run_workflow`：

```json
{
  "workflow_id": "production-history-backtest",
  "inputs": {
    "series_name": "Synthetic producing well backtest",
    "product": "oil",
    "observations": [
      {"period":"2026-01","actual_volume":"1500","low_forecast_volume":"1400","central_forecast_volume":"1500","high_forecast_volume":"1600","actual_source_ref":"synthetic:actual-2026-01","forecast_source_ref":"synthetic:forecast-2026-01"},
      {"period":"2026-02","actual_volume":"1400","low_forecast_volume":"1300","central_forecast_volume":"1380","high_forecast_volume":"1450","actual_source_ref":"synthetic:actual-2026-02","forecast_source_ref":"synthetic:forecast-2026-02"},
      {"period":"2026-03","actual_volume":"1290","low_forecast_volume":"1200","central_forecast_volume":"1300","high_forecast_volume":"1400","actual_source_ref":"synthetic:actual-2026-03","forecast_source_ref":"synthetic:forecast-2026-03"}
    ]
  }
}
```

**Expected result:** 完整 JSON 结果包含规范化输入、计算指标、单位、方法、局限、保留的来源引用、工作流/引擎版本，以及输入/输出 SHA-256。核对 MAE `10`、RMSE `12.909944`、WAPE `0.72%`、偏差 `-0.24%`、MAPE `0.73%`、包含边界的高低区间覆盖率 `100.00%`。接受结果前应独立重算。只有主机允许写入目标路径时，才要求 Codex 将结果保存为回执；若写入被阻止，Codex 应返回完整结果并明确说明没有保存回执。来源引用只是调用方填写的标签，不代表文件已核实；高低边界也不是概率区间。校验错误会指出字段或时间段并给出修复提示。见[工作流引擎证据与限制](docs/research/workflow-engine.md#agent-mcp-execution)。

Agent 会直接收到并核验结果。是否保存回执取决于主机的文件写入策略：

```mermaid
flowchart TD
    agent["Codex agent"] -->|stdio MCP| server["OpenEnergy MCP"]
    server --> engine["Decimal 引擎"]
    engine -->|结果| agent
    agent --> verify["独立核验"]
    agent -.->|"主机允许写入时"| receipt["JSON 回执"]
```

常见错误和调用方动作：

| Code | 处理方式 |
|---|---|
| `FILTER_REQUIRED`, `INVALID_FILTER` | 添加非空筛选，或修正范围、UUID 和命令格式。 |
| `DATABASE_UNAVAILABLE`, `SCREENING_FAILED` | 启动/检查本地数据库，或查看 API/CLI 错误和日志。 |
| `LIMIT_EXCEEDED`, `EXPORT_TOO_LARGE` | 缩小筛选范围；行数超限时可将 `--max-rows` 调至 1,000。 |
| `OUTPUT_EXISTS`, `OUTPUT_WRITE_FAILED` | 改用新路径；写入失败时检查权限和磁盘空间。 |
| `RESULT_CHANGED` | 对稳定的本地数据快照重跑。 |

Codex 完成后，人可以打开[本地证据查看器](http://127.0.0.1:4181/?demo=saskatchewan-corridor)检查结果；这是可选的事后查看步骤。管线线段是发布方描述的最佳拟合地图几何，部分历史事件位置使用 legal-subdivision 质心，不能据此建立事件与管线的关系。

这轮回测之后的方向尚未预选：只有留出检查通过，且目标用户确认工作流执行比合法数据覆盖更有价值，才扩展到第二个 agent 工作流。当前合成数据评估不能证明用户价值、节省时间或降低成本；没有匹配的人工基线，不作 90% 自动化声明。

如遇错误或数据覆盖问题，请通过 [GitHub Issues](https://github.com/stancsz/open-energy-intelligence/issues) 反馈，并附上版本、错误 `code` 和使用合成或可分享数据的复现步骤。

## 可选的事后人工查看工作区

完整工作区供人查看地图、来源、文档证据或计算结果；完成上面的 Codex CLI 任务不需要打开它。

需要 Docker Desktop 或带 Compose 的 Docker Engine。

```powershell
docker compose up --build
```

打开 [http://localhost:4173](http://localhost:4173)。如果工作区为空，选择 **Load synthetic demo**，查看地图、来源面板和导出。使用 **Add data** 导入地图点位。选择 **Workflow lab** 可运行 16 个跨能源业务的计算工作流，其中包括用户产量历史回测和 JIB 对账；选择 **Data registry** 可导入非空间 CSV/JSON/GeoJSON 记录、生成精确匹配候选并人工审核跨来源关联；选择 **Evidence desk** 可在本地提取可搜索 PDF 和文本，并把已复核注释绑定到原文段落。Web 应用和可选数据库开发端口仅绑定回环地址，不对局域网开放。

本地 API 和交互文档：

- [http://localhost:4173/api/v1/health](http://localhost:4173/api/v1/health)
- [http://localhost:4173/api/docs](http://localhost:4173/api/docs)
- [产品目录 JSON](http://localhost:4173/api/v1/products)

运行 `docker compose down` 停止服务并保留本地数据库。运行 `docker compose down -v` 会一并删除导入的本地数据库卷。

## 已实现功能

- 134 条来自选定官方页面的产品、工作流、应用、模块和支持别名目录。可按产品、业务组合、工作流、公开状态、权利依赖和开源能力搜索。它是公开名称清单，不代表完整的在售 SKU 或客户授权目录。
- 使用 PostgreSQL/PostGIS 在本地保存导入的点位、数据集来源信息和逐行导入问题。
- 支持 CSV、GeoJSON `Point` / `LineString` / `MultiLineString` 和点 Shapefile ZIP。CSV 可选 CRS；`LAT83` / `LONG83` 会识别为 NAD83；GeoJSON 使用 WGS84；Shapefile 使用 `.prj`，若存在 NAD83 属性则优先使用。
- 识别常见 API、井号、许可编号、运营商、县、状态和坐标字段。许可编号与序列号可组合为主键。无效坐标、不支持的几何、缺失 CRS 和重复来源主键都会留下拒绝原因。
- 支持文本、记录类型、县、运营商、来源数据集和地图 WGS84 范围筛选；可拖拽选择范围，也可输入精确坐标；查看原始属性、位置可靠性、基准面、数据集条款、来源链接和文件摘要。
- 支持按当前筛选条件导出 CSV 和 GeoJSON，导出内容包含来源数据集、权利状态、原始属性和溯源字段。
- 响应式本地地图可绘制点位和管线线段；合成演示会叠加手绘的德州示意轮廓。地图不连接第三方瓦片、地理编码或遥测服务。
- 可选 stdio MCP 服务提供结构化资产筛选/检查/导出工具，以及本地确定性产量历史回测的发现和执行。回测返回带版本与哈希的回执，不写数据库，也不需要人工批准。见 [AI 工具接口](docs/research/ai-tool-contract.md) 和 [Iteration 15 评估](docs/research/iteration-15-evaluation.md)。
- 单独的非空间实体登记表，可导入公司、项目、市场、土地、发票或用户自定义记录；保留来源主键、全部原始字段和数据集溯源，不要求经纬度。
- 跨来源实体关联需先提交关系类型、方法、置信度和证据说明，再由人工确认或拒绝。系统不会自动模糊匹配实体身份。
- 16 个独立实现的工作流：Arps 产量递减、用户产量历史回测、油田开发排期、矿权现金流、土地租约分级、中游净回值、油服活动机会排序、电力选址、并网队列分级、电力持仓情景分析、资本资产 DCF 估值、发票异常核查、矿权结算单核对、业主权益 decimal 核对、JIB 联合权益账单对账和排放情景。
- 通用 JIB CSV 转换接口要求用户显式映射六个标准字段，返回带文件哈希和 CSV 行号出处的标准输入；不会保留上传文件，也不假设供应商专有格式。详见[工作流引擎说明](docs/research/workflow-engine.md)。
- 严格 JSON 输入模式，拒绝未声明字段；每个流程均公开合成示例、计算方法和局限。运行记录保留规范化输入/输出、用户填写的来源引用、引擎与流程版本、规范化 SHA-256 摘要、重放关联以及追加式人工通过/拒绝记录。
- 本地文档证据台支持 UTF-8 文本、Markdown 和可搜索 PDF。保存按页提取的文本，为原始文件计算摘要但不保留文件字节；可标注逐字引用、页码和字符位置，可绑定登记表实体并追加人工审核记录。当前不做 OCR、产权判断、法律结论或远程文档处理。
- 为 134 个已收录的公开产品名称逐项列出能力映射、已实现的独立组件和明确缺口。该目录只覆盖选定公开页面；这些能力不是 Enverus 产品复刻，也不代表功能等价。

### 可导入的真实公开参考数据

- [EIA-860 2025 得州电厂登记表](data/reference/eia860_2025_texas_plant_registry.csv)：1,533 条真实电厂记录，可从 **Data Registry** 导入（实体类型 `power_plant`、主键 `plant_code`、名称字段 `plant_name`）。经纬度以原始属性保留，因为源表未给出坐标基准面；此文件不生成地图点。
- [EPA eGRID2023 分区排放率](data/reference/egrid2023_subregion_emissions.csv)：27 条区域年平均排放率，含来源字段映射和哈希清单。CO₂e 输出率的单位为 lb/MWh；转换为现有排放工作流使用的 kg/MWh 时乘以 `0.45359237`。该数值不是实时或边际排放因子。
- [EPA GHGRP 2023 能源设施排放登记表](data/reference/epa_ghgrp_2023_energy_facilities.csv)：来自四个官方报表页签的 7,428 行记录，可导入 **Data Registry**（实体类型 `ghgrp_facility`、主键 `source_key`、名称字段 `facility_name`）。每行保留原报表页签；原始经纬度没有被转成地图几何。
- [OpenEI URDB 已批准费率索引](data/reference/openei_urdb_approved_rate_index.csv)：58,920 条费率检索记录，可导入 **Data Registry**（实体类型 `utility_rate`、主键 `source_key`、名称字段 `rate_name`）。该索引不含完整电价阶梯/时段，也没有可验证的服务区域，因此不能据此计算账单或绘制费率区域。
- [USGS 矿废弃物 v2 多边形](data/reference/usgs_national_mine_waste_v2_polygons.geojson)：764 个 CC0 多边形并附来源哈希清单，可按 `Ftr_ID` 导入 **Data Registry**。登记表保留 GeoJSON 几何作为来源证据，但不会自动生成矿废弃物地图图层。
- [USGS DOWDB 2026 Andrews County 得州样本](data/reference/public_snapshots/usgs_dowdb_2026_andrews_texas_orphan_wells.geojson)：27 条 CC0 孤井点位并附来源响应哈希，可作为 **Data Registry** 小样本。这不是得州全量清单；来源也没有独立的运营商或许可字段。
- [Saskatchewan 公共管线与事件导入器](scripts/import_saskatchewan_corridor.py)：按用户指定的 WGS84 小范围下载官方 ArcGIS 管线和已报告事件图层；检查每个来源页面声明的 Government of Saskatchewan Standard Unrestricted Use Data License（Version 2.0）；保存原始分页及规范化 GeoJSON 的 SHA-256，并导入本地地图。2026-11-30 试点严格筛选后保留 44 条管线和 53 条事件点位；每个图层各有 1 条 ArcGIS ID 候选的真实几何落在 AOI 外，因此排除。原始快照位于 Git 忽略目录，不随仓库分发。需先启动 `http://127.0.0.1:4173` 本地 API：

  ```powershell
  docker compose up -d --build
  python scripts/import_saskatchewan_corridor.py
  ```

  完成后在地图上点击 **Show Saskatchewan pilot area**。发布方说明管线是可能更新的最佳拟合制图线；历史事件点可能使用法定分区中心点。该演示只支持区域筛查，不能替代工程或事件调查记录。详见[数据来源与验收记录](docs/research/iteration-14-saskatchewan-corridor.md)。
- 也可以用一条命令运行独立的首次使用演示：`python scripts/demo_saskatchewan_corridor.py`。它会在仅绑定本机的 4174/15433 端口启动独立 Compose 项目；首次使用新数据库卷时确认数据库为空；先下载并校验固定快照的哈希，再导入任何记录；逐项检查六个本地任务；生成保留来源信息的案件包和基准记录；最后在浏览器打开区域视图。演示数据库会保留运行以供查看，可用 `docker compose -p oe-corridor-demo down` 停止。端口被占用时可传入 `--web-port` 和 `--db-port`。来源哈希变化时流程会停止，需先复核再更新固定值。
- 当前本地 **Data Registry** 有 71 个已记录再利用依据的数据集、501,541 条记录。忽略目录中的快照覆盖得州产量、电厂发电、ERCOT 与市场序列、周度储气、LBNL 并网队列、NLR ATB、产出水、EIA-861 公用事业背景、USGS 矿产记录，以及 USGS EGDB v2 得州地下地球化学样本（6,164 条）和精确连接的分析结果（114,320 条）。18 个场景搜索入口覆盖电力、上游、地下化学、价格、储气、队列和矿产，另有县级电力上下文视图。这些是带版本日期的研究快照，不是实时数据流或已验证的设施级联查；见[最新数据扩展记录](docs/plans/open-data-expansion-iteration-12.md)。
- Registry Desk 另有得州县级电力上下文视图：按 EIA 报告的 utility number 关联同一公用事业记录，并将同县 LBNL 排队项目作为独立背景列出。它不代表具体地址已获得供电，也不把排队项目归属给某个公用事业。
- 查看[开放能源数据目录](docs/research/open-energy-data-catalog.md)了解 EIA、LBNL、USGS 产出水/地球化学/井档案/孤井、NLR ATB 等数据及各自许可边界。PHMSA/RRC 等虽可公开访问但再利用条款未确认的来源仍排除在数据包外。原始批量下载仅保存在本地忽略目录。

## RRC 小范围数据读取与权利说明

[RRC 免费数据下载页面](https://www.rrc.texas.gov/resource-center/research/data-sets-available-for-download/)列出按县井图层、全州 API 数据、钻井许可文件和产量下载。仓库不附带 RRC 文件。免费访问并不自动赋予再分发权。[RRC 数字地图指南](https://www.rrc.texas.gov/media/kmld3uzj/digital-map-information-user-guide.pdf)指出，历史记录可能缺少标识号，点位准确度也有限；保留可靠性字段，并对重要记录回查原始来源。[RRC 公共 GIS 查看器免责声明](https://www.rrc.texas.gov/resource-center/research/gis-viewer/)说明地图数据仅供信息参考，不是权威记录，且可能不适合法律、工程或测绘用途。地图点位只用于近似筛查；重要记录需回查权威原始文件。当前应用不会自动解析 RRC 固定宽度许可文件。[单独的 MAF016 读取器](docs/research/rrc-maf016-workflow.md)可以解析 240 字符 ASCII 全州 API 文件，并按 API 对点位数据生成候选关联。受 rights-state 防护的 OGA049M 命令行工具可在使用者明确声明权利状态后，将筛选出的许可字段和来源摘要写到仓库之外。两种解析器目前都只用合成记录验证，既未验证当前 RRC 文件兼容性，也未证明真实井到许可关联；只有具体来源条款允许计划中的本地转换后才能运行。

若要单独演示孤井筛查，可使用有 CC0 条款的[USGS DOWDB 有界读取器](docs/research/usgs-dowdb-workflow.md)，按州和小范围下载 GeoJSON 并附来源摘要文件。该数据没有独立的 operator 或 permit 字段，也不能替代 RRC 人工试点。

RRC [网站复制政策](https://www.rrc.texas.gov/site-policies/railroad-commission-of-texas-site-policies/)一般允许非商业复制，但要求内容保持未修改且不得误导；单个页面或文件另有说明时除外。其 [GIS 数据 FAQ](https://www.rrc.texas.gov/about-us/faqs/general-faq/digital-map-information-gis-data/)又称数字地图数据仅供 RRC 内部使用。这些条款不能明确授权转换或再分发相关记录，因此本项目仍将 RRC 数据权利标为未解决，且不在仓库中包含 RRC 记录。[数据权利询问邮件草稿](docs/research/rrc-rights-request-draft.md)已准备好但尚未发送。将数据用于已确认权利的试点集或分发转换后的记录前，应先取得针对该数据源的明确许可。

仓库提供一个只读、限范围的 RRC Public GIS Viewer 井点读取器。它只向官方地图服务发送用户选定的 WGS84 边界框，把 GeoJSON 和摘要清单写到仓库以外；每边最多 0.1 度，每次最多 1,000 个点：

```powershell
python -m backend.app.rrc_source --bbox=-101.95,32.01,-101.94,32.02 --output "$env:TEMP\openenergy-rrc\wells.geojson"
```

随后通过 **Add data** 导入生成的 GeoJSON。来源 URL 填 RRC GIS Viewer 页面，权利状态选 **Public record · terms unverified**，并保留生成的 SHA-256 清单。这个地图图层提供来源行 ID、API 值、井号、可靠性代码和点几何；不含运营商、县、许可、产量或所有权字段。它不是批量下载工具；若命中传输上限，应缩小范围。数据条款仍未核实，仓库不会重新分发这些数据。

得州产量按租约上报，可能被修订，且存在报告延迟。当前地图工作台不导入产量，不能把租约数据描述为单井产量。产量预测工作流只是根据用户输入的 Arps 假设计算，不是 RRC 导入数据或经过验证的供应商级预测。详见 [RRC 产量 FAQ](https://www.rrc.texas.gov/about-us/faqs/oil-gas-faq/production-data-query-system-faqs/) 和 [`docs/research/source-audit.md`](docs/research/source-audit.md)。

代码采用 Apache-2.0 许可。数据集、地图底图和文档的权利分别处理。仓库包含虚构演示点，以及单独注明来源与许可的 EIA/EPA 公共领域、OpenEI CC BY 和 USGS CC0 参考数据。原始工作簿和 RRC 记录不提交到仓库。

## 开发

前端：

```powershell
cd web
npm ci
npm run dev
```

Vite 会将 `/api` 转发到 `http://localhost:8000`。

API 和数据库：

```powershell
docker compose up -d db
```

安装 `backend/requirements.txt` 到 Python 环境，并在仓库根目录运行 `uvicorn backend.app.main:app --reload --port 8000`。设置 `DATABASE_URL` 为 Compose 数据库地址：`postgresql://openenergy:openenergy-dev-only@localhost:15432/openenergy`。API 启动时会创建 PostGIS schema。另一个终端按前端步骤启动页面。

运行现有后端检查：

```powershell
python -m pytest backend/tests -q
```

应用从 `docs/research/product-catalog.csv` 读取目录。登记表接口包括 `/api/v1/registry/import`、`/api/v1/registry/datasets`、`/api/v1/registry/entities`、`/api/v1/registry/entities/{id}`、`/api/v1/registry/match-candidates`、`/api/v1/registry/links` 和 `/api/v1/registry/links/{id}/review`。精确候选会比较同一实体类型下两个数据集各自指定的标量字段；匹配经过 Unicode 归一化，保留歧义和来源信息，但不会自动建关联。详细限制见[登记表说明](docs/research/data-registry.md)。文档证据接口为 `POST /api/v1/evidence-documents`、`GET /api/v1/evidence-documents`、`GET /api/v1/evidence-documents/{id}`、`POST /api/v1/evidence-documents/{id}/annotations` 和 `POST /api/v1/evidence-annotations/{id}/review`。工作流 API 为 `/api/v1/workflows`、`/api/v1/workflow-runs`、`/api/v1/workflow-runs/{id}`、`/api/v1/workflow-runs/{id}/replay` 和 `/api/v1/workflow-runs/{id}/review`。此外还提供地图资产、文件导入、数据集、产品目录和导出接口。地图筛选可输入 `west,south,east,north` 顺序的 WGS84 范围，也可拖拽选择。

## 研究边界和验证状态

项目的[公开能力映射](docs/research/enverus-capability-map.md)、[产品逐项覆盖表](docs/research/product-implementation-coverage.csv)、[数据登记表说明](docs/research/data-registry.md)、[文档证据说明](docs/research/evidence-documents.md)、工作流计算说明、来源审计和区域筛选协议都在 [docs/](docs/)。当前[前 5% 路线图](docs/plans/iteration-14-top-5-percent-roadmap.md)定义了 100 分质量量表和 22 个 GitHub 同类仓库；在完成独立评分和用户试点前，项目不会宣称已经进入前 5%。工作流公式有合成测试，但不代表实测预测准确率或客户价值。[人工试点执行说明](docs/research/human-pilot-run-sheet.md)和[空白结果表](docs/research/benchmark-results-template.csv)已就绪，等待权利清晰的数据源和真实操作者。一次限范围 RRC 地图快照已用于 12 个技术区域核验；这不等于人工计时试点，也不能证明许可、运营商、县或产量覆盖。[USGS 来源决策](docs/research/source-alternative-decision.md)说明其 CC0 孤井数据可作单独演示，但不能替代原定德州 RRC 试点。

请阅读 [`CONTRIBUTING.md`](CONTRIBUTING.md) 了解 clean-room 贡献规则和本地检查。

下一步数据门槛：核实 RRC 数据使用条款；获取并映射适用的县级井/API 文件和每日许可文件；随后按冻结的协议开展人工计时试点，并使用前瞻性留出任务验证。
