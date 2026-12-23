# Research_point2

研究点二的全部新代码。当前只包含工程适配层 `Agent_Adapter`（本次实现）；`Refactoring_Agent` 属后续单独开发，本目录暂不实现其算法。

## 结构

```
Research_point2/
├── Agent_Adapter/          # 本次实现：统一 CLI、调用包装、标准化 JSON、实体/度量匹配、
│   │                       #   类级依赖、配置快照、输入校验、回归检查
│   ├── __init__.py
│   ├── __main__.py         # python -m Research_point2.Agent_Adapter
│   ├── cli.py              # import/source/validate
│   ├── pipeline.py         # source/import 编排、工作区隔离
│   ├── legacy_bridge.py    # 跨目录调用研究点一（子进程 + 只读函数复用）
│   ├── metric_loader.py    # 分层度量读取
│   ├── enre_loader.py      # ENRE 读取
│   ├── entity_normalizer.py
│   ├── dependency_normalizer.py
│   ├── score_exporter.py   # mmi_scores.json（复用旧评分）
│   ├── config_snapshot.py  # 冻结参数快照
│   ├── validator.py        # 数据包校验
│   ├── config/             # metric_metadata.json（可选，需真实来源）
│   ├── schemas/            # 输出 JSON Schema
│   └── README.md
└── tests/
    └── agent_adapter/      # 本次新增测试
```

详见 [Agent_Adapter/README.md](Agent_Adapter/README.md)。

## 边界

- 研究点一产生稳定客观事实；Agent_Adapter 完成工程数据适配；研究点二（Refactoring_Agent）研究算法决策。
- 适配层**禁止**实现 `L_i=w_i(10-s_i)/10` 质量诊断、实体异常贡献 `C_ci`、类关联风险 `N(c)`、重构优先级 `P(c)`、测试奖励或 Top-K 选择逻辑。
