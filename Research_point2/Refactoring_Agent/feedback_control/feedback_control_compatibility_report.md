# 模块三接口核验表与兼容性报告

> 依据 `Maintix_RP2_Module3_Feedback_Control_Design_v1.md` §0 逐项核实三个上游模块的真实字段。

## 1. 上游真实字段核验

| 模块三需要 | 实际来源 | 状态 |
|---|---|---|
| executor `status / task_id / candidate_id` | `refactor_executor/manifest.json` + `candidate_manifest.json` | ✅ |
| executor `source.adapter_source_fingerprint` | `manifest.json.source` | ✅（v2.1） |
| executor `workspace/candidate/` + `changes.diff` | `refactor_executor` 输出 | ✅ |
| baseline adapter `project.source_fingerprint / parameter_fingerprint` | `Agent_Adapter/manifest.json` + `mmi_config.snapshot.json` | ✅（v3.1） |
| baseline adapter `mmi_scores.json / entities.json` | `Agent_Adapter` | ✅ |
| baseline locator `refactoring_tasks.json / locator_scale.snapshot.json / metric_registry.snapshot.json` | `target_locator` | ✅（v1.1） |
| 任务 `target.source_sha256 / metric_evidence` | `refactoring_tasks.json` | ✅（v1.1） |
| 冻结参数三表指纹 | `Agent_Adapter.config_snapshot` 同算法（本模块 `_util.params_fingerprint`） | ✅ 一致 |

## 2. 六类跨模块主键

`run_id / source_fingerprint / parameter_fingerprint / task_id / candidate_id / iteration_index` 已在 `lineage.py` 贯通：executor 任务必须能在 baseline locator 中命中同 `task_id`，baseline adapter `parameter_fingerprint` 必须等于 `--params` 实际指纹；不一致分别返回 `LINEAGE_MISMATCH` / `MMI_PARAMETER_MISMATCH`。

## 3. 模型配置状态

模块三不新增 Provider：`evaluate`、控制策略、Fake 闭环全部离线可跑；完整真实 session 复用模块二 Provider（待用户配置，见 `todo_list.md`）。

## 4. 构建命令安全

`command_runner.py` 使用 `shell=False` + argv 白名单（来自 `build.yaml` 或已识别 wrapper），不接受 LLM/源码/feedback 提供的任意命令；不执行 `clean/publish/deploy`。
