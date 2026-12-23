# 模块二接口核验表与兼容性报告

> 依据 `Maintix_RP2_Module2_Autonomous_Refactoring_Agent_Design_v2.md` §1.2 逐项核实。

## 1. 上游真实字段核验

| 字段（文档示例名） | 实际键名 | 来源 | 说明 |
|---|---|---|---|
| 任务 ID | `refactoring_tasks.json.tasks[].task_id`（形如 `locator-0001`） | target_locator/task_exporter.py | 与文档一致 |
| 目标类 FQN | `tasks[].target.qualified_name` | 同上 | — |
| 实体 ID | `tasks[].target.entity_id`（`class:<FQN>`） | 同上 | — |
| 源码相对路径 | `tasks[].target.relative_file` | 同上 | ⚠️ 任务用 `relative_file`，entities 用 `source.relative_path`，模块二已做映射 |
| 起止行号 | `tasks[].target.start_line / end_line` | 同上 | 可空 |
| 可执行标记 | `tasks[].target.executable` | 同上 | 决定默认任务选择 |
| 指标证据 | `tasks[].metric_evidence[]`（含 `metric_id/raw_value/threshold/threshold_comparator/abnormal/normalized_excess/metric_loss/attributed_loss/result_indication/refactoring_advice`） | 同上 | 模块二只读复用 |
| 关联类 | `tasks[].related_classes[].entity_id` | 同上 | 用于可信读集合 |
| locator 状态 | `manifest.json.status`（`success/success_with_warnings/low_confidence/quality_only/no_eligible_targets`） | target_locator/locator.py | 门控依据 |
| MMI 参数指纹 | `manifest.json.source_parameter_fingerprint` | 同上 | 追溯 |
| 实体→路径映射 | `entities.json.entities[].source.relative_path` | Agent_Adapter | 用于 related_classes→文件 |
| 依赖边 | `dependencies.json.edges[]`（`source/target/relation_type/direction_verified`） | Agent_Adapter | 可信邻居读取 |

**结论**：所有模块二必需字段均存在；仅「任务 `relative_file` vs 实体 `relative_path`」键名不同，已通过 `task_loader`/`_related_paths` 适配，未篡改上游输出。

## 2. 模型配置状态

| 项 | 状态 |
|---|---|
| `provider.kind` | `UNCONFIGURED`（默认，未接入真实模型） |
| Fake Provider | ✅ 已实现，离线可跑首轮/反馈轮 E2E |
| 真实 Provider（selected_provider） | ⏸️ 待用户提供配置后实现 |
| 未配置/未授权时行为 | 返回 `MODEL_CONFIG_REQUIRED` / `SOURCE_UPLOAD_NOT_AUTHORIZED` |

## 3. 已有 refactor_executor 实现

本目录为 v2.0 全新实现（v1.0 无存量代码可复用），遵循 v2.0 目录结构。
