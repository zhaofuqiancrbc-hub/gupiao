# v1.1 跨字段校验报告

- 状态：候选复验；未获质检 PASS 前不可发布。
- 结构校验：两个 Schema 均通过 JSON 解析。
- 正例：`tests/fixtures/top20_positive.json` 为合成数据，不代表真实证券、价格或收益预测。
- 负例目录：`tests/fixtures/negative_cases.json` 覆盖 QA-A-001—009、QA-F-001—006。
- 跨字段校验器：`scripts/validate_release.ps1` 强制候选数量/shortfall/原因一致、反证不少于2、分数范围、硬过滤、固定免责声明；反馈仅 `matured + approved` 可训练。
- JSON Schema 强制：完整 manifest、source lineage、周期模型/双校准/置信方法版本、硬过滤明细、市场属性、组合风险、冻结预测、标签窗口、执行成本、五类归因、记录与代码哈希。
- 时间口径：事件、发布、可得、采集时间分列；上游信息置信度不得映射为收益概率。
- Git 限制：以 SHA-256 文件与代码制品哈希替代；不得留空。
