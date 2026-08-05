# 分析评分交付 v1.1 独立复验报告

复验日期：2026-08-04（America/Bogota）  
复验角色：复核质检 Agent  
发布闸门：**REJECT（S1）**  
范围：QA-A-001—009、QA-F-001—006

## 1. 结论

v1.1 在字段设计上有明显进步，提交的两个 Schema 哈希与声明一致，但机器门禁、正负例和 Schema 实际验证没有成立，不能进入基线。

决定性反例：`tests/fixtures/top20_positive.json` 被 `scripts/validate_release.ps1` 报告为 `valid=true`，但该文件不满足 `top20_output.schema.json`：

- 两个 `counter_evidence` 均为空对象，缺少 evidence 的全部必填字段；
- 八个 `hard_filter_checks` 均只有 `check_id`，缺 `rule_version/checked_at/pass/evidence_refs`。

这证明当前 validator 没有执行 JSON Schema 校验，能够放行结构无效的发布包。

`tests/fixtures/negative_cases.json` 只是 15 条 mutation 描述，不是 15 个可执行负例。将该文件误传给 validator 会产生类型比较异常和重复伪错误，不能证明 QA-A/F 门禁有效。未提供 feedback 正例。

## 2. 原 finding 复验

| Finding | 状态 | 复验意见 |
|---|---|---|
| QA-A-001 | 部分修复 | maxItems 与部分跨字段规则已加；未要求 requested_count=20，未严格约束非 shortfall 时数量，测试仅一个场景 |
| QA-A-002 | Schema 已加、测试失败 | minItems=2 已加；所谓正例的反证对象结构无效，且未被 validator 发现 |
| QA-A-003 | 部分修复 | lineage 字段已加；未验证 `available_time <= as_of_time`、四时点先后关系；fact evidence 可使用空 source_refs |
| QA-A-004 | 部分修复 | 周期模型与双校准版本已加；未校验 snapshot horizon 与模型适配周期的一致性 |
| QA-A-005 | 部分修复 | manifest 字段已加；哈希仅 minLength=16，未限制 SHA-256 格式，也未验证内容与哈希匹配 |
| QA-A-006 | 未通过 | checks 数量不少于8不等于必需检查集合完整；未限制唯一 check_id；单项 `pass=false` 仍可与总 pass=true 共存；validator 不检查单项 |
| QA-A-007 | 部分修复 | 字段存在，但 portfolio risk 仅 required 字段名，没有 type/properties/数值口径；model_applicability 未强制 in_scope=true |
| QA-A-008 | 部分修复 | 50/5/95 已固定；未做 horizon/model/calibrator 一致性校验 |
| QA-A-009 | Schema 修复 | 固定免责声明已实现；需纳入真实 Schema 测试 |
| QA-F-001 | 部分修复 | frozen_prediction 只有 required 名称，无 type/properties/范围，任意值可通过 Schema |
| QA-F-002 | 部分修复 | execution 同样无字段类型、空值及状态条件约束；无法保证净=毛-费用-滑点口径 |
| QA-F-003 | 部分修复 | primary/secondary/evidence 已加，但缺枚举/结构约束；`error_class` 可与 `primary_error_class` 矛盾 |
| QA-F-004 | 部分修复 | label_window 字段名已加，无日期格式/顺序/T+N交易日一致性校验 |
| QA-F-005 | 部分修复 | 哈希字段存在但格式和内容未验证；source_refs 仍过宽；无真实反馈正例 |
| QA-F-006 | 部分修复 | PowerShell 有两条 eligibility 规则，但 Schema 无 if/then，且无可执行正负例覆盖 |

## 3. 退回修改要求

1. validator 必须先执行 Draft 2020-12 JSON Schema 验证，结构失败立即非零退出；再执行跨字段与哈希内容校验。
2. 修复合成 Top20 正例，使其真实通过 Schema；新增完整 feedback 正例。
3. 将 15 个 finding 各制作至少一个独立 JSON 负例文件，测试必须逐文件断言非零退出及预期 finding code；不能只写 mutation 文本。
4. 增加测试 runner，最终以失败数决定进程退出码，并输出用例数、通过数、失败数、Schema 版本和文件哈希。
5. 强制 PIT：所有 source `available_time <= snapshot.as_of_time`；发布/事件/采集时点按明确定义校验，不合法时退回。
6. 对所有 object 补齐 `type/object`、`additionalProperties:false`、properties、类型/范围/枚举；尤其 portfolio risk、frozen prediction、label window、execution、hard filter check、model applicability。
7. hard filters 使用必需 check_id 集合而非只计数量，要求唯一、全部 pass、证据非空、规则版本和时间有效。
8. 校验 horizon 与 direction model、两个 calibrator、标签 T+N 的适配关系；校验 feedback 引用的冻结预测与原 snapshot 哈希一致。
9. 哈希按 `^[A-Fa-f0-9]{64}$` 校验，并实际重算文件/制品/记录哈希；说明 canonical JSON 规则，避免自引用 hash 歧义。
10. 增加 Top20 组合风险的单位、阈值版本、行业/风格暴露、有效持股数、容量参与率/退出天数、事件窗和压力测试状态；越界须映射到闸门结果。
11. feedback 条件规则：仅 `label_status=matured AND review_status=approved` 可 training_eligible=true；其他组合强制 false；主因、次因及证据一致。
12. validator 遇到类型错误或脚本异常必须 fail-closed，不得继续生成可能误导的 finding 或 `valid=true`。

## 4. 事实、推断与置信度

- 事实：两个 Schema SHA-256 与提交声明一致；当前自定义 validator 会放行不满足 Schema 的“正例”；负例文件不是可执行数据实例。
- 推断：若直接接入发布流水线，结构缺失、PIT 穿越或相互矛盾的门禁记录可能被放行，属于实质性发布风险。
- 模型结果：无股票评分或收益预测。
- 质检置信度：高。

本报告不构成投资建议，不承诺收益。
