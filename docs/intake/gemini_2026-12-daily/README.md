# Gemini 每日目录第二轮入库登记（`open-economic-quant`，2026-12-16 至 2026-12-29）

## 1. 仓库入口路径与已知文献判定调研（先读核查结论）

本仓库此前没有第一轮（December supplement）入库登记。经检查仓库自身文件，结论如下：

1. **论文记录位置、schema 及校验是否接受新增行**
   - 根级 [`README.md`](../../../README.md)（Counting rules 节）与 [`.enlightenment/progress.json`](../../../.enlightenment/progress.json) 明确说明：本仓库没有复现台账（`counts.replication.catalogued = 0`），不把原创研究计为复现，也没有受校验的结构化论文数据库或待办队列（CSV/JSONL/YAML）。
   - 仓库内与外部论文相关的文件有三类：
     - [`literature_inbox/2026-12-16.md`](../../../literature_inbox/2026-12-16.md)（提交 `2ed414e` / PR #6 新增）：自由格式的按日 Markdown 阅读清单，目前列出 4 篇 2026-12-16 的 arXiv 预印本（包含标题、`Authors`、`Link`、`Summary`、`Relation to this project`、`Suggested action`）。经核查 [`Makefile`](../../../Makefile)、[`scripts/verify_monorepo.py`](../../../scripts/verify_monorepo.py)、[`scripts/sync_ecosystem.py`](../../../scripts/sync_ecosystem.py)、[`tools/write_enlightenment.py`](../../../tools/write_enlightenment.py)、`tests/test_*.py` 以及 [`.github/workflows/ci.yml`](../../../.github/workflows/ci.yml)，没有任何脚本或测试读取、解析或校验 `literature_inbox/`。
     - [`EMFactorTiming/paper/references.bib`](../../../EMFactorTiming/paper/references.bib)：仅用于 `EMFactorTiming` 论文草稿的 17 条经典已发表文献 BibTeX 引用，并非仓库级论文入口。
     - 子项目文档与代码中的零散引用（如 [`PolymarketFactors/README.md`](../../../PolymarketFactors/README.md) 引用 `arXiv:2606.04217`，[`RealEstate/src/lockin/benchmark.py`](../../../RealEstate/src/lockin/benchmark.py) 与 [`RealEstate/reports/benchmark_comparison.md`](../../../RealEstate/reports/benchmark_comparison.md) 的文献基准，[`TariffIncidence/reports/replication_protocol.md`](../../../TariffIncidence/reports/replication_protocol.md)）。
   - **结论**：`open-economic-quant` 当前**不存在**“具备固定 schema 且被仓库自身校验接受”的可工作入口路径（working entry path）。按工单第 2、3 节要求，不新建入口路径、不修改 `literature_inbox/` 或受保护校验文件，仅完成本登记目录；`papers.csv` 的 `also_added_to` 列全部留空（0 条）。
2. **仓库如何判定一篇论文是否已存在**
   - 仓库没有内置的自动查重脚本或文献 ID 索引。实际判定只能比对上述已提交文件中的文献标识与标题，核心是 [`literature_inbox/2026-12-16.md`](../../../literature_inbox/2026-12-16.md)（含 4 篇 2026-12-16 的 arXiv 链接与标题）以及 [`EMFactorTiming/paper/references.bib`](../../../EMFactorTiming/paper/references.bib)（17 条 BibTeX 标题）。
   - 本目录生成脚本 [`tools/build_register.py`](tools/build_register.py) 按 DOI、arXiv ID、OpenAlex ID 与规范化标题（不要求年份相同）扫描 `literature_inbox/*.md`、`EMFactorTiming/paper/references.bib` 及批次内副本，检出 4 篇已存在于 `literature_inbox/2026-12-16.md` 的论文（`2612.23034`、`2612.23048`、`2612.23017`、`2612.23296`），已在 `duplicate_of` 列标明对应条目；批次内无重复。

## 2. 本批次是什么

本批次登记 2026 年 12 月 Gemini 定时任务写入所有者 Google Drive 每日目录（2026-12-16 至 2026-12-29）且经路由分配给 `open-economic-quant` 的全部 **27** 份 PDF（第二轮）。其中部分 PDF 同时路由至其他研究库，属预期行为。本仓库没有私有 Hugging Face 全文镜像，因此 `hf_dataset`、`hf_path` 留空，[`upload_plan.jsonl`](upload_plan.jsonl) 为空文件，所有 `rights_note` 均以 `; full text stays on the owner's Drive` 结尾。

## 3. 统计汇总（与 `build_report.py` 重算结果一致）

- 清单文件数 / `papers.csv` 行数：**27 / 27**
- 按文献类型（`kind`）：
  - `working_paper`：**26**
  - `paper`：**1**（`2612.31595`，Crossref 与 OpenAlex 确认已发表期刊 DOI `10.1504/ijcast.2026.10081325`，暂存 PDF 为其 arXiv v1 预印本）
- 按主题匹配（`scope_fit`，对照根级与八个子项目 `AGENTS.md`）：
  - `in_scope`：**24**
  - `off_topic`：**2**
  - `unsure`：**1**
- 按身份核验状态（`identity_status`）：
  - `verified`：**27**
  - `unverified`：**0**
- 按来源目录（`source_folder`）：
  - `daily/01_量化金融与资产定价`：**18**
  - `daily/02_经济学与宏观预测`：**4**
  - `daily/03_AI与金融大模型`：**5**
- 重复条目（`duplicate_of` 非空）：**4**（均已在 `literature_inbox/2026-12-16.md` 记录：`2612.23034`、`2612.23048`、`2612.23017`、`2612.23296`；批次内重复 0）
- 同步写入仓库入口路径（`also_added_to` 非空）：**0**
- 计划上传至私有镜像（`upload_plan.jsonl`）：**0** 行（空文件）

### 与路由判断不一致的条目（经阅读摘要重新评估）

| arXiv ID | 判定 | 说明 |
|---|---|---|
| `2612.28362` | `off_topic` | 在 Intent2Tx 上微调 5 个开源大模型研究隐蔽后门（诱导、破坏、篡改金额）与防御及稳定币偏好偏差，属于 AI/LLM 代理安全（`cs.AI`/`cs.CR`），不属于本仓库的实证经济学与量化金融研究，且本仓库明确不运行自动实盘交易代理。 |
| `2612.45145` | `off_topic` | 对 Bitcoin Taproot 无签名脚本路径复用漏洞进行全节点普查、主网扫币实验并开发漏洞审计器，属于区块链密码学/协议安全审计，不属于应用经济、计量或量化交易/微观结构研究。 |
| `2612.45046` | `unsure` | 从组织经济学与机制设计角度综述区块链订单流、数据市场与去中心化 AI 中的控制权集中问题；概念上接近加密市场结构，但属纯理论综述、无实证数据或计量/量化模型，与本仓库八项实证研究系统的贴合度处于边界。 |

## 4. 身份核验方法与人工覆写说明

1. **本地文件完整性**：对清单中的 27 份暂存 PDF 逐一校验文件字节数、MD5 并重算 SHA-256，27/27 全部一致，无缺漏或未下载文件。
2. **在线记录核验**：全部 27 篇均有 arXiv ID，均通过共享缓存目录 `_api_cache/` 核验了 arXiv API 元数据、arXiv `/abs/<id>` 落地页（获取确切许可协议与备注，限速 1 次/3 秒）、OpenAlex Works API（获取 OpenAlex ID 与 DOI，限速 ≤4 次/秒），并对 OpenAlex 返回的非 arXiv DOI（`10.1504/ijcast.2026.10081325` 与 `10.2139/ssrn.7440501`）通过 Crossref API 复核。
3. **首页人工与脚本交叉比对**：不使用 PDF 内嵌 `Author` 属性；将在线记录的标题与全部作者姓名逐一对照 PDF 首页正文，确认全部 27 篇均达到 `verified` 标准。
4. **特殊记录说明**（均按键值 `sha256` 记入 [`tools/overrides.json`](tools/overrides.json)，未按行号硬编码）：
   - `2612.23017`（*W3alpha*）：路由记录曾提示文件字节数小于 arXiv 当前 PDF（1,269,513 字节 vs 9.27 MB），核验暂存文件为完整 32 页 PDF，首页标题（其中 `alpha` 以希腊字母 `α` 排版）、全部 10 位作者及摘要与 `arXiv:2612.23017` 一致。
   - `2612.23296`（*A Prediction Market Model with Continuous-Time Forecasts*）：PDF 首页带有 `arXiv:2612.23296v1 [q-fin.MF] 14 Dec 2026` 水印，作者栏自左向右为 `Dmitry Shatilovich`（标注 1,3）与 `Aleksandra Tokaeva`（标注 2,3）；arXiv 与 OpenAlex 元数据顺序相反，但两位作者姓名拼写完全一致。本登记按 PDF 首页顺序列示，并在 `overrides.json` 记录原因。
   - `2612.31595`（*RNAD*）：Crossref 确认发表于 *International Journal of Complexity in Applied Science and Technology*（DOI `10.1504/ijcast.2026.10081325`），暂存 PDF 为 arXiv v1 预印本，故 `kind` 记为 `paper` 并在 `venue_or_series` 同时注明期刊与 arXiv 类别。

## 5. 随机抽样复核结果（第 6 节自查）

按工单第 6 节要求，抽取 `min(30, 27) = 27` 行（即全量 27 行按随机顺序重排，脚本 [`tools/audit_sample.py`](tools/audit_sample.py)，种子 `20261231`），重新打开每份暂存 PDF 的第 1 页，核对标题、全部作者（含顺序）、年份与页数：

- **结果**：**27/27 全部通过，0 处错误**。
- 抽样顺序与结果：`2612.42882` (32p), `2612.30286` (59p), `2612.43403` (15p), `2612.45145` (10p), `2612.43433` (5p), `2612.23034` (34p), `2612.35511` (34p), `2612.45046` (20p), `2612.23048` (12p), `2612.31416` (18p), `2612.28243` (18p), `2612.26164` (15p), `2612.39882` (21p), `2612.43535` (27p), `2612.35567` (56p), `2612.25730` (29p), `2612.40535` (28p), `2612.31595` (34p), `2612.23296` (13p), `2612.31824` (33p), `2612.32135` (20p), `2612.34649` (31p), `2612.39067` (27p), `2612.41768` (32p), `2612.28362` (40p), `2612.39489` (23p), `2612.23017` (32p) — 全部标题、作者姓名及顺序、年份（2026，且 27/27 首页均有 `2026` 印记）与页数均与 `papers.csv` 一致。

## 6. 尚未完成事项

- **未上传全文**：本仓库没有私有 Hugging Face 全文镜像，`upload_plan.jsonl` 为空文件，PDF 全文保留在所有者 Google Drive（本地暂存目录不在 git 仓库中）。
- **未执行远程写入**：未执行 `git push`、未创建 PR、未写入 Google Drive 或 Hugging Face。
- **未写入仓库阅读清单或工作队列**：因仓库无受校验的论文入口 schema，未改动 `literature_inbox/2026-12-16.md`，也未新建入口路径。
- 后续人工抽检与合并由审阅流程处理。

## 7. 如何重算统计与重建登记

仅使用 Python 标准库即可校验 `papers.csv` 并重算全部统计：

```bash
python3 docs/intake/gemini_2026-12-daily/build_report.py
```

如需对照原始 JSONL 清单核对 SHA-256 集合与行数：

```bash
python3 docs/intake/gemini_2026-12-daily/build_report.py --list <path-to-open-economic-quant.jsonl>
```

如需从原始清单、本地暂存 PDF 与共享 API 缓存重新生成 `papers.csv` 和 `upload_plan.jsonl`（需安装 `pymupdf` 或 `pypdf`）：

```bash
python3 docs/intake/gemini_2026-12-daily/tools/build_register.py \
  --list <path-to-open-economic-quant.jsonl> \
  --cache-dir <path-to-_api_cache>
```

如需重跑 PDF 首页随机复核：

```bash
python3 docs/intake/gemini_2026-12-daily/tools/audit_sample.py \
  --list <path-to-open-economic-quant.jsonl> \
  --sample-size 30 \
  --seed 20261231
```
