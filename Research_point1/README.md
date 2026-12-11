# Reaserch_point1

Java 项目度量与 **MMI（Maintainability Model Index，可维护性模型指数）** 评分工具链。

整条流水线分三步：先对 Java 项目抽取依赖并计算度量指标，再用一批项目搭建 MMI 训练集（生成阈值 / 权重 / 打分表），最后读取训练好的参数计算每个项目的指标得分与总 MMI 分数。

## 目录结构

```
Reaserch_point1/
├── main.py            # 统一入口（metric / train / score）
├── Evaluator_Java/    # 指标度量工具
│   ├── run.py         # 指标计算入口
│   ├── Metric_Achievement/  # 类级/方法级/模块级/项目级指标实现
│   ├── Dependency_Analysis/ # ENRE 依赖关系解析
│   └── tool/          # enre_java.jar、cloc.exe
└── MMI_score/         # MMI 评分工具
    ├── run.py         # 训练/计算入口
    ├── Data_Deal/     # 指标数据整合
    ├── Get_Threshold/ # Alves 阈值
    ├── Get_Weight/    # AHP 权重
    └── Get_Score/     # Sigmoid 打分表
```

## 功能说明

### 1. 只计算指标（metric）

对 Java 项目调用 `enre_java.jar` 抽取实体依赖，再计算各类度量指标。

- 每个项目生成两个文件：
  - `<项目名>_enre.json` —— 依赖抽取结果
  - `<项目名>_metric.json` —— 度量指标结果（含 `LOC`、`Avg_CCN`、`PC`、`MHF`、`AHF`、`MIF`、`AIF`、`CF`、`PF`、`NOH` 及模块/类/方法级指标）
- 支持单项目与批量两种模式。

### 2. 搭建 MMI 训练集（train）

读取一批项目的 `*_metric.json`，生成 MMI 评分所需的三张参数表：

- `thresholds.csv` —— 类级指标阈值（Alves）
- `weights.csv` —— 各指标权重（AHP）
- `score_table.csv` —— 各指标 0~10 分打分表（Sigmoid）
- （另产生中间文件 `res_data.xlsx`）

### 3. 计算 MMI 分数（score）

读取三张参数表，对输入项目逐个计算各指标的原始分数与总 MMI 分数，输出 Excel。

- 单项目：`输出路径/<项目名>/<项目名>_MMI.xlsx`（仅一行）
- 批量：`输出路径/total_MMI.xlsx`（每个项目一行）

## 环境依赖

- Python 3.13（需已安装 `lizard`、`scipy`、`networkx`、`numpy`、`pandas`、`xlsxwriter`）
- Java（`java` 需在 PATH 中，用于运行 `enre_java.jar`）
- `cloc.exe`、`enre_java.jar` 已内置在 `Evaluator_Java/tool/` 下

## 使用方法

所有命令都在项目根目录 `Reaserch_point1/` 下执行：

```bash
cd Reaserch_point1
```

### 1. 只计算指标

```bash
# 单项目：输入为单个项目目录
python main.py metric single <项目目录> <输出目录>

# 批量：输入为包含多个项目文件夹的根目录
python main.py metric batch <项目根目录> <输出目录>
```

示例：

```bash
python main.py metric single G:/repos/vaadin G:/output
python main.py metric batch  G:/repos G:/output
```

### 2. 搭建 MMI 训练集

```bash
python main.py train <输入路径> <参数输出路径>
```

- `<输入路径>`：包含多个项目 `<项目名>_metric.json` 的目录（即 `metric` 的输出目录）
- `<参数输出路径>`：三张参数 csv 的保存目录

示例：

```bash
python main.py train G:/output G:/score_params
```

### 3. 计算 MMI 分数

```bash
python main.py score <输入路径> <结果输出路径> <参数路径>
```

- `<输入路径>`：包含多个项目 `<项目名>_metric.json` 的目录
- `<参数路径>`：`thresholds.csv` / `weights.csv` / `score_table.csv` 所在目录（即 `train` 的输出目录）

示例：

```bash
python main.py score G:/output G:/mmi_result G:/score_params
```

## 输入格式说明

`metric` 的输入是 Java 项目源码目录；`train` / `score` 的输入是 `metric` 的输出目录，结构为：

```
输入路径/
├── 项目名1/
│   ├── 项目名1_enre.json
│   └── 项目名1_metric.json
├── 项目名2/
│   ├── 项目名2_enre.json
│   └── 项目名2_metric.json
└── ...
```

其中度量指标文件以 `_metric.json` 后缀识别。
