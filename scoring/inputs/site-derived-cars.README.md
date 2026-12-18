# site-derived-cars.csv — 派生整表（机器/直接读取通道）

由 [`site-batch-inputs.yaml`](site-batch-inputs.yaml)（v3.8 定版，340 款，expected 340/340）**纯派生**生成，无新增事实。
用途：外部复核与多轮对话验证时免解析 YAML、免逐段截断读取——每行一款车，整表一次取数。

## 列定义（71 列）

| 列 | 来源 | 说明 |
| --- | --- | --- |
| `name` | cars[].name | 车款全名（车系+版本） |
| `energy` / `sale_status` | **空，待人工标注** | 对应 v4.0-r3 人工队列（energy 动力类型 / 在售状态）；标注后回填本表与 YAML |
| `p0` / `k` / `gate` / `rank` | cars[]. 同名字段 | 官方指导价 P0（v3.8 价格口径）、K 系数、门槛标记、定版名次 |
| `item_A1 … item_F4` | cars[].items | 30 项二级指标得分（顺序 A/S/D/C/T/P/F 与权重表一致） |
| `ev_A1 … ev_F4` | cars[].ev | 30 项证据等级（A/B/C/△） |
| `equivalent` / `density` / `r` | cars[].expected | 当量 / 配置密度 / R 指数（v3.8 定版值，340/340 齐全） |
| `note` | cars[].note | 该款定版与修正沿革 |

## 再生成

本表是 YAML 的视图而非独立事实源，修改事实请改 YAML 后重新派生：

```python
# 列序固定：name,energy,sale_status,p0,k,gate,rank, item_*(30), ev_*(30), equivalent,density,r,note
import yaml, csv
d = yaml.safe_load(open('scoring/inputs/site-batch-inputs.yaml', encoding='utf-8'))
ITEMS = list(d['cars'][0]['items'])
# …（完整脚本见 commit 历史 / 同目录生成脚本）
```

规模：340 行 × 71 列；编码 UTF-8 with BOM（Excel 直开），CRLF 缺省。
