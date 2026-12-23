# target_locator — 模块一「质量异常贡献与结构关联驱动的重构目标定位」

消费 `Agent_Adapter` v3 数据包，输出五维质量诊断、类级阈值异常归因、依赖结构特征、联合排序和 Top-K 重构任务 JSON。**不修改**研究点一代码/评分，**不重训**参数。

## 四级算法

1. **质量维度诊断**：`q_i=(10-s_i)/10`、`L_i=w_i*q_i`，五维 `D_d/W_d/A_d/D_share_d`，不额外施加维度权重。
2. **类级异常归因**：仅对 6 个类级核心指标，按研究点一原比较符（`lower_is_better`→`>`，`higher_is_better`→`<`）标记 `h_ci`，用固定尺度归一异常幅度 `e_ci`，`q_ci=h_ci*(1+ln(1+e_ci))`，`C_ci=L_i*q_ci/Σq`。项目级 5 项**不进入**类级归因。
3. **依赖结构特征**：去重可信有向图 → `N`(邻域平均损失)、`H`(入向被依赖数)、`R`(LOC/公开类风险代理)。
4. **联合排序**：`P(c)=0.60·normQ+0.30·normN−0.10·normR`（v1.1：`H` 仅解释性暴露，默认权重 0），确定性并列规则。

## 命令

```bash
python -m Research_point2.Refactoring_Agent.target_locator locate \
  --bundle /path/to/adapter-run-001 \
  --output /path/to/locator-run-001 \
  --config Research_point2/Refactoring_Agent/target_locator/config/default.yaml \
  --top-k 10
```

参数：`--strict`（关键缺失/覆盖率/阈值一致性失败）、`--explain`（写 `explanation.txt`）、`--min-coverage`、`--force`、`--scale-snapshot`（复用上次尺度快照）、`--project-mapping off`（v1 仅 off）。

Python API：

```python
from Research_point2.Refactoring_Agent.target_locator import locate
result = locate(bundle_dir="...", output_dir="...", top_k=10)
```

## 输出

```
locator-run-001/
├── manifest.json               # 定位版本、上游指纹、配置 hash、有效权重、退化模式
├── quality_diagnosis.json      # 11 指标损失 + 5 维质量缺口
├── class_attribution.json      # 类×核心类级指标：异常标记/幅度/归因
├── graph_features.json         # 候选类的 N/H/R 原值+归一化+可用性
├── ranked_targets.json         # 所有候选完整排名
├── refactoring_tasks.json      # Top-K 结构化任务（带指标证据）
├── locator_scale.snapshot.json # 冻结归一尺度
└── diagnostics.json
```

## 退化与门控

- 依赖图不可信/缺失 → `N/H` 关闭，正向系数重归一为和 1（`quality_only`）。
- `is_public` 未导出 → `R` 退化为仅 `LOC`（`loc_only`）。
- `class_metric_coverage < 0.80` → 非 strict 标 `low_confidence`，strict 失败。
- 无合格候选 → `status=no_eligible_targets`，不虚构任务。

## 已知限制（详见 compatibility_report.md）

1. `mmi_config.snapshot.json` 的 `quality_dimension` 为 null，维度由 `Agent_Adapter/config/metric_metadata.json` 合并。
2. `entities.json` 已导出 `modifiers/is_public`；仅当 ENRE `modifiers` 缺失时 `R` 才退化为 LOC-only。
3. 归一尺度优先级：训练分布 P90–P10（`class_attribution.training_metric_dir`）→ 当前类值 P90–P10 → `max(|τ|,1)`；跨迭代用 `--scale-snapshot` 复用上次快照。
4. `refactoring_advice` 已从 `Refactoring_Agent/重构建议.md` 填入（11/11 直接命中），并随任务 `metric_evidence` 输出；同时存储 `result_indication`（定性指引，不改评分方向）。
5. 项目级指标局部归因插件（`ProjectMetricAttributor`）v1 不实现（`--project-mapping off`）。
