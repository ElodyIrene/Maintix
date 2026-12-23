# feedback_control — 模块三「基于多维质量反馈的自适应迭代控制」

回答 **Whether / Next**：候选是否有效？无效时修复、回退、重新定位还是停止？

模块三不生成 Java 代码、不重写排序算法、不新增模型 Provider；只做：行为硬门控 → 冻结 MMI+ 再评价 → 多维质量比较 → 确定性接受/拒绝/停滞 → 自适应会话控制。

## 职责边界

- 研究点一、Agent_Adapter、target_locator、refactor_executor 零改动。
- 每次质量评价复用与 baseline 相同的 `parameter_fingerprint`，绝不 `train`。
- 候选级决策（accepted/rejected/stalled）与会话级决策（continue/stop）分开。
- 编译/测试命令只来自本地配置或已识别 wrapper，绝不来 LLM/源码/feedback。
- 真实 LLM 复用模块二 Provider；未配置不阻塞本模块离线方法。

## 命令

```bash
python -m Research_point2.Refactoring_Agent.feedback_control evaluate \
  --executor-run <executor-run> --baseline-adapter <adapter-before> \
  --baseline-locator <locator-before> --params <frozen-params> --output <feedback-run>

python -m Research_point2.Refactoring_Agent.feedback_control validate-result --result <feedback-run>

python -m Research_point2.Refactoring_Agent.feedback_control iterate \
  --project <java-project> --params <frozen-params> --session-output <session> --provider fake
```

Python API：`from Research_point2.Refactoring_Agent.feedback_control import evaluate_candidate, iterate_session, validate_result`。

## 多维质量反馈

行为门控通过后，比较 baseline 与 candidate 的冻结 MMI+：
1. 项目总 MMI+ `ΔS`；2. 11 项指标 score delta；3. 目标类相对冻结阈值的异常距离进展（复用 `locator_scale.snapshot.json` 尺度，不重估）；4. 非目标指标退化；5. 五维 gain；6. 修改范围事实。

## 决策规则（确定性，非模型）

- 环境失败 → `stop_blocked`（不算候选失败）。
- 编译/测试失败 → `behavior_repair`（预算内）→ 否则 reject。
- 行为通过：`(ΔS>eps 或 目标进展>eps) 且 无实质退化 且 回归/范围在容忍内` → accepted；实质退化/目标反向/超预算 → rejected；无变化 → stalled。
- 会话停止：no targets / target_mmi 达到 / 停滞耐心 / 迭代上限 / 环境阻塞。

## 输出

`manifest.json`、`lineage.json`、`behavior_result.json`、`quality_comparison.json`、`control_decision.json`、`iteration_feedback.json`、`diagnostics.json`、`candidate_adapter/`、`raw/build.log`、`raw/test.log`。

## 配置

见 [config/default.yaml](config/default.yaml)（工程初值，非实验最优，后续需敏感性分析）。构建命令见 [config/build.example.yaml](config/build.example.yaml)。
