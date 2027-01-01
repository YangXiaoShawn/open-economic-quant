# 2026 年回补登记 · oeq-b01

本批按清单登记 156 份 arXiv 稿件，类型沿用清单。下列统计由 `build_report.py` 生成。

```text
rows=156 working_paper=156
in_scope=109 off_topic=27 unsure=20
verified=156
duplicates=0 also_added=0 to_upload=0 bytes=0
```

逐份核对字节数和 SHA-256，再用随批 arXiv API 记录比对首页完整题名、全部署名及顺序。题名与 API 不同的八篇（三篇首页题名不同，三篇补入副标题，一篇补引号，2612.02245 补全 API 截断的 States）采用 PDF 版本，9 篇带 `journal_ref` 的条目一并记入 `venue_or_series`，首页 DOI、署名和版本差异见 [覆写依据](tools/overrides.json)。六份稿件印有更早的版本年份，按原稿登记。2602.08429、2603.01803、2605.02354、2602.00138、2601.14272 首页未标明确稿期，采用 arXiv 首次提交年。没有身份未核实的条目。

逐篇读摘要，边界案例查正文数据与模型。按本库应用经济、计量和量化金融方向判断，纯数值示例及仅借市场演示的方法多列为待定。以 DOI、arXiv 编号、题名及作者与相近题名核对批内记录、十二月登记、阅读清单和项目书目。用 Python `random.Random(20270101).sample(range(1, 157), 30)` 按清单顺序抽取 30 份，重新打开首页复核题名、作者、年份及主题说明，校正署名细节后全批复查。

本库没有私有全文镜像，全文留在所有者的 Google Drive，`tools/build.py` 因此把随批脚本的 “private mirror only” 改写为 “full text stays on owner's Drive”。全文检索传阅与复制限制后，2606.10658 和 2609.04356 因 IEEE 再分发条款列交负责人。全部条目仅见 [登记表](papers.csv)，不上传、不另入队、不作复现或发表状态认定。

## 重建

在仓库根目录运行，先将 `LIBRARY_DIR` 指向只读 PDF 根目录，保留原始批次清单和 API 记录。

```bash
export UV_CACHE_DIR="$PWD/.cache/uv"
d=docs/intake/backfill_2026-b01
uv run --no-project --with pymupdf python "$d/tools/build.py" .cache/batch/list.jsonl .cache/batch/records.jsonl "$LIBRARY_DIR"
uv run --no-project python3 "$d/build_report.py" .cache/batch/list.jsonl
```
