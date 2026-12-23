# refactor_executor — 模块二「目标约束自主规划式重构 Agent」

基于 MMI+ 质量证据的**自主规划式重构 Agent**，在模块一锁定的目标类与授权范围内自主选择重构策略、动态检索、结构化编辑、候选自审，输出待模块三验证的候选 Java 源码。**不调用 MMI+ 评分，不决定接受/回滚/迭代停止。**

## 边界

- 研究点一、Agent_Adapter、target_locator 零改动。
- 模块二只做「检索→规划→编辑→安全自检」，模块三唯一拥有编译/测试/MMI+/迭代控制权。
- 默认只改 candidate 副本内目标 `.java`；跨文件需绑定 task/source/path/operation 的显式审批。
- LLM 只经注册的只读工具与结构化 JSON 动作工作，无 shell/Git/网络/任意写文件权限。

## 命令

```bash
python -m Research_point2.Refactoring_Agent.refactor_executor prepare \
  --locator <locator-run> --adapter <adapter-run> --project <java-project> --output <out>

python -m Research_point2.Refactoring_Agent.refactor_executor execute \
  --locator <locator-run> --adapter <adapter-run> --project <java-project> --output <out> \
  --provider fake --fixture <agent-actions.json>

python -m Research_point2.Refactoring_Agent.refactor_executor execute \
  ... --feedback <iteration_feedback.json> --provider fake --fixture <...>

python -m Research_point2.Refactoring_Agent.refactor_executor validate-result --result <out>
```

Python API：`from Research_point2.Refactoring_Agent.refactor_executor import prepare, execute, validate_result`。

## 输出

`manifest.json`、`selected_task.json`、`strategy_plan.json`、`context_manifest.json`、`iteration_context.json`（反馈轮）、`agent_trace.jsonl`、`edit_proposal.json`、`patch_validation.json`、`candidate_review.json`、`changes.diff`、`candidate_manifest.json`、`diagnostics.json`、`workspace/candidate/`（完整候选副本）、`scope_request.json` / `scope_approval.snapshot.json`（扩权时）。

关键安全事实：`candidate_manifest.validation.compile/tests/mmi_score` 恒为 `not_run`，`acceptance` 恒为 `pending_feedback_control`，由模块三填写真实结论。

## v2.1 关键行为

- 反馈分两类：`behavior_repair`（锁定原任务修复行为）与 `quality_reoptimization`（必须用新 Adapter/Locator）。
- 版本绑定：任务 `target.source_sha256` 与当前 `--project` 目标文件 hash 不一致 → `STALE_LOCATOR_TASK`，要求重跑 Adapter/Locator。
- Workspace Copy 与 LLM Context 分离：构建文件保留在本地候选，凭据/CI 配置永不进入模型上下文（`prompt_excluded_paths`）。

## 模型配置

默认 `UNCONFIGURED`：`prepare` 与 Fake Provider 可离线运行；真实 `execute` 未配置时返回 `MODEL_CONFIG_REQUIRED` / `SOURCE_UPLOAD_NOT_AUTHORIZED`。真实 Provider 仅在用户提供配置后实现（见 `config/model.example.yaml`）。
