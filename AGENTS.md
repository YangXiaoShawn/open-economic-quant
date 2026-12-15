# AGENTS.md — open-economic-quant

公开的经济与量化研究合集（8 个子项目 + 共享包 `packages/oeq-core`）；技术细节见 README.md 和各子项目目录。

## 工作规则（2026-12-15 起生效，替代 Codex 时期的旧规则）

本节由 Shawn 于 2026-12-15 确认，取代本仓库此前的流程限制（禁止合并、批处理暂停、只许手动触发、不延长样本、不改实现、每 PR ≤10 篇、只认 v3 计数、Plan Mode 等）。如本文件其他地方与本节冲突，以本节为准。总计划见 YangXiaoShawn/enlightenment-os#1，Shawn 待办见 #2。

### 必须遵守（不变）
1. 不编造数字、引文、结果；fail 和有证据的 not_reproducible 都是合格终态。
2. 不放宽容差凑通过；复现 PR 里不修改审查/审计脚本的判定逻辑。
3. 防未来函数和幸存者偏差；回测必须含成本。
4. 不绕付费墙、不用他人账号；版权全文不进 GitHub，数据放 Hugging Face 私有 dataset（ShawnChamberlain）。
5. 不真实下单。实盘阶段只生成交易指令到 `.enlightenment/signals/`，由 Shawn 手动下单。
6. 不在任何文件、提交、issue 里写密钥、令牌、密码。
7. 一个仓库同一时间只由一个 AI 工作。
8. 碰到需要密钥、付费数据、花钱、改仓库设置/Secrets/分支保护的事：停下，给 issue 加 `needs-shawn` 标签，并在 enlightenment-os#2 留言说明。
9. 不 force-push、不改写历史、不删分支或仓库。

### 新的工作方式
1. 自己开的 PR：CI 全绿后可以自己合并（复现类只限新增文件的复现 PR；改共享代码的 PR 先请 Shawn 看）。
2. 每个 PR 最多 50 篇/50 个模块，按批提交即可，不要求每篇一个提交。
3. 每周抽查本周合并内容的 10%，发现问题直接回滚或修复，并在对应 issue 留言。
4. 进度以 `.enlightenment/progress.json` 为唯一来源，每次合并后更新（规范见 enlightenment-os 的 E2）。
5. 数据可以更新到最新日期；实现可以改进，但要保留原版结果用于对照。
6. 校验脚本里非诚信类的检查（目录结构、命名、清单格式等）只给警告，不阻塞。
7. 依赖可按需添加（写进 requirements），不再限于 numpy/scipy/pandas，也不再限 5 分钟。

## 本仓库专属约束（保留）
- 各子项目目录下的 `AGENTS.md` 是该子项目的研究诚信与技术约束（不编造数字、合成数据不算证据、因果措辞分级、防前视、报告失败结果、CryptoFactors 不下实盘单且不在短样本外窗口重拟合冻结权重等），继续有效。
- 本仓库是公开仓库：受限或需授权的数据、私有结果、密钥都不进本仓库。
- `make verify-all` 是合并前的检查；数据/结果文件有意改动后运行 `make update-manifest` 并提交清单。
