# scoring/ · 计算工具

> 报告中「权重合计 100% 经脚本验算」的脚本本体。本目录为开源版相对原素材的最大增量。

## 文件清单

| 文件 | 说明 |
|---|---|
| `score.py` | 打分主脚本：项分→维度分→当量→密度→R 全流水线 |
| `weights/v3.0~v3.4.yaml` | 各版本机器可读权重表（v3.4 为主用；历史版仅供复现） |
| `k-rules.yaml` | K 系数条款机器可读化（在用条款与挂账项分列） |
| `cars.example.yaml` | 打分输入示例：单车 26 项参数卡 |
| `verification/v3.4-top50-inputs.yaml` | v3.4 终榜 50 款真实输入（含报告 expected 值） |

## 用法

```bash
pip install -r requirements.txt

# 单车打分
python score.py --input cars.example.yaml

# v3.4 终榜复算验证（50 款，与 reports/v3.4/index.html 同源对齐）
python score.py --input verification/v3.4-top50-inputs.yaml --verify

# 历史口径复现（如 v3.1）
python score.py --input my.yaml --weights weights/v3.1.yaml
```

## 复算声明与对齐结果

- **同源验证**：`verification/v3.4-top50-inputs.yaml` 的七维分、当量、密度、R 直接取自 v3.4 终榜报告主榜 50 行（推荐席 47 ＋ 门槛外 3）；
- **对齐结果**：50 款全量复算，当量 / 密度 / R 与报告值偏差均在容差内（密度 ≤ 0.001、R ≤ 0.01，差异来源为报告两位小数舍入），**0 失败**；
- 公式链：`当量 = Σ(维度分×维度权重)÷100` → `密度 = 当量÷P0×K总` → `R = 密度÷0.27`，与 [docs/model-spec.md](../docs/model-spec.md) 完全一致；
- K 总来自报告口径（如 MG4 K1b×0.95），条款明细见 [k-rules.yaml](k-rules.yaml)。

## 设计约定

- **零重依赖**：仅 PyYAML；
- 权重表加载时强制校验「合计 100%」；
- 输入支持 `items`（26 项逐项分）或 `dims`（七维分）两种粒度，互斥；
- `expected` 字段用于对齐校验，`--verify` 模式任一超容差即退出码 1（可接入 CI）。
