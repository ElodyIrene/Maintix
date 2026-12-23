# target_locator 接口兼容与缺失字段报告

> 依据 `Maintix_RP2_Module1_Target_Locator_Design_v1.md` §0.1 / §13 阶段 A 逐项核对。
> 字段状态：`exists`（适配层已提供）/ `derived`（定位层由真实来源推导）/ `unavailable`（缺，已按文档降级）。

## 1. Agent_Adapter 输出字段核对

| 需求字段 | 状态 | 实际来源 |
|---|---|---|
| mmi_scores.json: `metric_id, scope, score, weight, original_metric_value, project_feature_value` | exists | `Agent_Adapter/score_exporter.py` |
| mmi_scores.json: 类级 `threshold, threshold_comparator, abnormal_class_count, class_denominator` | exists | `score_exporter.py`（比较符由 `calculate_MMI.py` 的 `Metric_RES` 逐项导出） |
| mmi_config.snapshot.json: `direction, threshold, weight, parameter_fingerprint` | exists | `Agent_Adapter/config_snapshot.py` + 冻结 CSV |
| mmi_config.snapshot.json: `quality_dimension` | **unavailable（null）** | 维度标签在 `Agent_Adapter/config/metric_metadata.json`，由 `metric_registry.py` 合并 |
| entities.json: `qualified_name, entity_id, metrics, source` | exists | `Agent_Adapter/entity_normalizer.py` |
| entities.json: `modifiers` / `is_public` | exists | `Agent_Adapter/entity_normalizer.py`（由 ENRE `modifiers` 导出，`is_public` 缺失时定位层退化为 LOC-only） |
| dependencies.json: 有向边、`direction_verified`、`graph_status` | exists | `Agent_Adapter/dependency_normalizer.py`（白名单 Call/Import/Inherit/Implement） |
| 类级异常比较符 | exists（derived） | `mmi_scores.json` 的 `threshold_comparator`，逐项来自原 `Metric_RES` 的严格 `<`/`>` |
| 类级分母 `N_i` | exists | `mmi_scores.json` 的 `class_denominator`（原实现统计的类总数） |
| MMI+ 总分精度 | exists | 全精度 float；`consistency_delta` 实测 ≈0（权重和=1、无额外归一化） |
| 11 指标质量维度标签 | derived | `metric_metadata.json`（由 `度量指标.xlsx` 前向填充，5 维全覆盖） |
| 11 指标重构建议 | exists | `metric_metadata.json`（来自 `Refactoring_Agent/重构建议.md`，11/11 直接命中） |
| 指标“结果指向”定性指引 | exists | `metric_metadata.json.result_indication`（来自 `重构建议.md`，与评分 direction 分开存储，不覆盖评分语义） |

## 2. 定位层如何处理缺失

| 缺失 | 降级策略 | 代码位置 |
|---|---|---|
| `quality_dimension` null | 从 `metric_metadata.json` 合并；仍缺则 `METADATA_MISSING` 且五维诊断不完整 | `metric_registry.py` |
| `is_public` 缺失 | 仅当 ENRE `modifiers` 缺失时 `R_raw = log1p(LOC)`（权重重归一），`feature_availability.R = loc_only` | `graph_features.py` |
| 尺度优先级 | ① 训练分布 P90–P10（`training_metric_dir` 配置）→ ② `current_baseline` → ③ `max(abs(τ),1)`；上次 `locator_scale.snapshot.json` 通过 `--scale-snapshot` 复用、优先于三者 | `class_attribution.py` |
| 依赖图 partial/不可信 | `N/H` 关闭，正向系数重归一，`quality_only` | `graph_features.py` + `ranker.py` |
| `refactoring_advice` null（历史） | 现已在任务 `metric_evidence` 输出真实建议文本；仅当知识库缺失才为 null | `metric_registry.py` + `task_exporter.py` |
| 项目级指标局部归因 | v1 不实现，`--project-mapping off` 强制；5 项目级指标仅进入诊断 | `locator.py` |

## 3. 一致性核验（真实 AceQL 数据）

在真实 `AceQL HTTP` 数据包上：379 度量类 / 397 ENRE 类 / 18 未匹配；11 指标、5 维诊断齐全；`class_attribution` 的异常类计数与 `mmi_scores.json` 的 `abnormal_class_count` 逐项一致；任务 `executable=true`（真实 project-root + verified 路径）。
