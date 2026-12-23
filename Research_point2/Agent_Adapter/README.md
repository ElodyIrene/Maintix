# Agent_Adapter — 研究点二工程适配层

把**冻结的研究点一**（ENRE 静态分析、指标计算、MMI+ 评分）复用为可追溯、机器可读的数据包，供研究点二 `Refactoring_Agent`（后续开发）消费。适配层**不实现**任何新评分/定位/排序算法，不训练参数。

## 设计边界

- 单向依赖：`Research_point2.Agent_Adapter → Research_point1 CLI → metric/score`。
- 研究点一代码默认**零修改**；适配层通过隔离子进程调用 `Research_point1/main.py`，并用同样的 `importlib` 方式只读复用 `MMI_score` 的 `origin_calculate` / `get_construct_res` 提取精确中间值。
- 只导出事实：`entities.json` / `dependencies.json` 等只含原始度量与依赖证据，不含质量损失、异常贡献、风险、排序等研究点二算法。

## 11 项核心指标（来自 `MMI_score/run.py` 与 `calculate_MMI.py`）

| 指标 | 作用域 | 方向（评分） |
|---|---|---|
| CF | project | 越小越好 |
| MHF | project | 越大越好 |
| AHF | project | 越大越好 |
| PF | project | 越大越好 |
| Avg_CCN | project | 越小越好 |
| CBO | class | 越小越好 |
| NOF | class | 越小越好 |
| NOP | class | 越大越好 |
| LCOM | class | 越小越好 |
| DAC | class | 越小越好 |
| MPC | class | 越小越好 |

## 命令

一律在仓库根目录执行：

```bash
python -m Research_point2.Agent_Adapter --help
python -m Research_point2.Agent_Adapter import --help
python -m Research_point2.Agent_Adapter source --help
python -m Research_point2.Agent_Adapter validate --help
```

### import（P0，从已有 JSON）

```bash
python -m Research_point2.Agent_Adapter import \
  --metrics "G:/data/AceQL HTTP_metric.json" \
  --enre    "G:/data/AceQL HTTP_enre.json" \
  --params  "G:/frozen_params" \
  --output  "G:/runs/run-000" \
  --project-name "AceQL HTTP" \
  --project-root "G:/repos/AceQL HTTP" \
  --rp1-root "G:/Maintix/Research_point1"
```

### source（P0，从 Java 源码完整分析）

```bash
python -m Research_point2.Agent_Adapter source \
  --project "G:/repos/my-java-project" \
  --params  "G:/frozen_params" \
  --output  "G:/runs/run-001" \
  --force
```

### validate（P1）

```bash
python -m Research_point2.Agent_Adapter validate --bundle "G:/runs/run-001" --strict
```

### Windows PowerShell 示例（路径含空格）

```powershell
python -m Research_point2.Agent_Adapter import `
  --metrics "C:\Data\AceQL HTTP_metric.json" `
  --enre    "C:\Data\AceQL HTTP_enre.json" `
  --params  "C:\Data\frozen_params" `
  --output  "C:\Data\runs\run-000" `
  --project-name "AceQL HTTP"
```

### 程序调用 API

```python
from Research_point2.Agent_Adapter import analyze_source, analyze_existing

bundle = analyze_existing(
    metrics_path=".../_metric.json",
    enre_path=".../_enre.json",
    param_dir=".../frozen_params",
    output_dir=".../run-000",
    project_name="AceQL HTTP",
)
# bundle 仅表示生成路径/运行状态，不复制整份 ENRE 数据入内存
```

## 输出数据包

```
run-001/
├── manifest.json                 # 版本、路径、hash、流程状态
├── diagnostics.json              # warnings/errors、匹配与校验汇总
├── mmi_scores.json               # 11 核心指标 raw/score/weight/total
├── mmi_config.snapshot.json      # 11 核心指标映射 + 参数元数据 + CSV 校验和
├── project_metrics.json          # 原始项目级度量事实（不评分/不归因）
├── entities.json                 # 类级实体位置与原始类指标
├── dependencies.json             # 类级有向依赖 + 原始 ENRE 证据
└── raw/
    ├── metric.json               # 原始输入不可变副本
    ├── enre.json                 # 原始输入不可变副本
    ├── thresholds.csv / weights.csv / score_table.csv
    └── legacy_score.xlsx         # 旧引擎实际输出
```

## 退出码

| 码 | 含义 |
|---|---|
| 0 | 完成（允许非关键警告） |
| 2 | 参数 / 输入文件 / schema 错误 |
| 3 | ENRE / 指标生成失败 |
| 4 | 旧 MMI+ 评分失败 / 参数缺失 |
| 5 | 严格校验或一致性测试失败 |
| 6 | 输出目录冲突 / 无权限 / 写入失败 |
| 7 | 环境依赖不可用 |
| 1 | 意外内部错误（本适配层扩展） |

## 测试

```bash
# 仓库根目录
python -m unittest discover -s Research_point2/tests -t . -v
```

覆盖：JSON 读取/坏输入、ENRE 端点/父链、实体匹配（未匹配/重复/接口边界）、
依赖归一化（Contain 排除、证据可追溯、自环丢弃）、参数快照（hash 变化）、
评分一致性（JSON 与原 Excel 逐指标对比）、退出码。

## 已知限制

1. **AceQL 样例缺失**：仓库内没有 `AceQL HTTP.json` / `AceQL HTTP-out.json`，无法执行 spec 8.2 的固定样例（379/397/18 等）数字核对；已用结构等价的合成夹具验证通用匹配逻辑。
2. **质量维度标签未提供**：仓库无 5 类质量维度标签或重构建议的可执行来源，`config/metric_metadata.json` 中 `dimension` 与 `refactoring_advice` 保持 `null`，`scope`/`direction` 由评分实现代码核实。
3. **依赖关系方向**：类级依赖白名单 `Call / Import / Inherit / Implement` 取自 `Evaluator_Java/Dependency_Analysis/Relation_Info.py` 构造 `class_dep` 的实际语义；其余关系类型（含 `Define/Contain` 等归属关系）显式排除并在 diagnostics 计数。
