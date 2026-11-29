# OpenEnergy Intelligence

[English](README.md) · [简体中文](README.zh-CN.md)

小型上游团队常常要在公共记录、运营商动态和地图页面之间来回核对，才能筛选一个区域。OpenEnergy Intelligence 是一个本地优先的工作台，把用户提供的能源记录放到可搜索的地图里，并为每条记录保留来源轨迹。

这是一个依据公开产品描述独立实现的 clean-room 开源项目，与 Enverus 和德克萨斯州铁路委员会（RRC）均无关联。仓库不含供应商源代码、私有产品数据、受限凭据或重新分发的监管数据。**内置地图点位是虚构的合成示例，不能用于运营决策。**

## 启动本地工作区

需要 Docker Desktop 或带 Compose 的 Docker Engine。

```powershell
docker compose up --build
```

打开 [http://localhost:4173](http://localhost:4173)。如果工作区为空，选择 **Load synthetic demo**，查看地图、来源面板和导出。使用 **Add data** 导入 CSV、GeoJSON 或含点 Shapefile 的 ZIP。Web 应用和可选数据库开发端口仅绑定回环地址，不对局域网开放。

本地 API 和交互文档：

- [http://localhost:4173/api/v1/health](http://localhost:4173/api/v1/health)
- [http://localhost:4173/api/docs](http://localhost:4173/api/docs)
- [产品目录 JSON](http://localhost:4173/api/v1/products)

运行 `docker compose down` 停止服务并保留本地数据库。运行 `docker compose down -v` 会一并删除导入的本地数据库卷。

## 已实现功能

- 95 条公开命名的产品、工作流、应用和支持别名目录。可按产品、业务组合、工作流、公开状态、权利依赖和开源能力搜索。它是公开名称清单，不代表完整的在售 SKU 或客户授权目录。
- 使用 PostgreSQL/PostGIS 在本地保存导入的点位、数据集来源信息和逐行导入问题。
- 支持 CSV、GeoJSON `Point` 和点 Shapefile ZIP。CSV 可选 CRS；`LAT83` / `LONG83` 会识别为 NAD83；GeoJSON 使用 WGS84；Shapefile 使用 `.prj`，若存在 NAD83 属性则优先使用。
- 识别常见 API、井号、许可编号、运营商、县、状态和坐标字段。许可编号与序列号可组合为主键。无效坐标、非点要素、缺失 CRS 和重复来源主键都会留下拒绝原因。
- 支持文本、记录类型、县、运营商、来源数据集和地图 WGS84 范围筛选；可拖拽选择范围，也可输入精确坐标；查看原始属性、位置可靠性、基准面、数据集条款、来源链接和文件摘要。
- 支持按当前筛选条件导出 CSV 和 GeoJSON，导出内容包含来源数据集、权利状态、原始属性和溯源字段。
- 响应式本地地图使用手绘的德州示意轮廓，不连接第三方地图瓦片、地理编码或遥测服务。

## RRC 小范围数据读取与权利说明

[RRC 免费数据下载页面](https://www.rrc.texas.gov/resource-center/research/data-sets-available-for-download/)列出按县井图层、全州 API 数据、钻井许可文件和产量下载。仓库不附带 RRC 文件。免费访问并不自动赋予再分发权。[RRC 数字地图指南](https://www.rrc.texas.gov/media/kmld3uzj/digital-map-information-user-guide.pdf)指出，历史记录可能缺少标识号，点位准确度也有限；保留可靠性字段，并对重要记录回查原始来源。[RRC 公共 GIS 查看器免责声明](https://www.rrc.texas.gov/resource-center/research/gis-viewer/)说明地图数据仅供信息参考，不是权威记录，且可能不适合法律、工程或测绘用途。地图点位只用于近似筛查；重要记录需回查权威原始文件。当前应用不会自动解析 RRC 固定宽度许可文件；请先转换并确认获准使用的 CSV 或 GeoJSON。

RRC [网站复制政策](https://www.rrc.texas.gov/site-policies/railroad-commission-of-texas-site-policies/)一般允许非商业复制，但要求内容保持未修改且不得误导；单个页面或文件另有说明时除外。其 [GIS 数据 FAQ](https://www.rrc.texas.gov/about-us/faqs/general-faq/digital-map-information-gis-data/)又称数字地图数据仅供 RRC 内部使用。这些条款不能明确授权转换或再分发相关记录，因此本项目仍将 RRC 数据权利标为未解决，且不在仓库中包含 RRC 记录。[数据权利询问邮件草稿](docs/research/rrc-rights-request-draft.md)已准备好但尚未发送。将数据用于已确认权利的试点集或分发转换后的记录前，应先取得针对该数据源的明确许可。

仓库提供一个只读、限范围的 RRC Public GIS Viewer 井点读取器。它只向官方地图服务发送用户选定的 WGS84 边界框，把 GeoJSON 和摘要清单写到仓库以外；每边最多 0.1 度，每次最多 1,000 个点：

```powershell
python -m backend.app.rrc_source --bbox=-101.95,32.01,-101.94,32.02 --output "$env:TEMP\openenergy-rrc\wells.geojson"
```

随后通过 **Add data** 导入生成的 GeoJSON。来源 URL 填 RRC GIS Viewer 页面，权利状态选 **Public record · terms unverified**，并保留生成的 SHA-256 清单。这个地图图层提供来源行 ID、API 值、井号、可靠性代码和点几何；不含运营商、县、许可、产量或所有权字段。它不是批量下载工具；若命中传输上限，应缩小范围。数据条款仍未核实，仓库不会重新分发这些数据。

得州产量按租约上报，可能被修订，且存在报告延迟。当前 MVP 不导入产量，不能把租约数据描述为单井产量。详见 [RRC 产量 FAQ](https://www.rrc.texas.gov/about-us/faqs/oil-gas-faq/production-data-query-system-faqs/) 和 [`docs/research/source-audit.md`](docs/research/source-audit.md)。

代码采用 Apache-2.0 许可。数据集、地图底图和文档的权利分别处理。仓库只提交虚构演示点和公开产品名称引用。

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

应用从 `docs/research/product-catalog.csv` 读取目录，并提供 `/api/v1/assets`、`/api/v1/assets/{id}`、`/api/v1/imports`、`/api/v1/imports/{id}`、`/api/v1/counties`、`/api/v1/datasets`、`/api/v1/summary`、`/api/v1/products` 和 `/api/v1/export`。在资产和导出接口传入 `dataset_id`，即可将查询限定到某个已导入来源快照。地图范围可直接输入 `west,south,east,north` 顺序的 WGS84 坐标，也可拖拽选择。

## 研究边界和验证状态

项目计划、产品证据清单、来源审计和区域筛选基准协议都在 [docs/](docs/)。[人工试点执行说明](docs/research/human-pilot-run-sheet.md)和[空白结果表](docs/research/benchmark-results-template.csv)已就绪，等待权利清晰的数据源和真实操作者。一次限范围 RRC 地图快照已用于 12 个技术区域核验：来源 ID 和字段与按数据集筛选的查询、CSV/GeoJSON 导出完全匹配；浏览器界面输入精确边界框后也返回了预期点位。这不等于人工计时试点，因此不声称节省时间。地图点位导入也不能证明许可、运营商、县或产量覆盖。

请阅读 [`CONTRIBUTING.md`](CONTRIBUTING.md) 了解 clean-room 贡献规则和本地检查。

下一步数据门槛：核实 RRC 数据使用条款；获取并映射适用的县级井/API 文件和每日许可文件；随后按冻结的协议开展人工计时试点，并使用前瞻性留出任务验证。
