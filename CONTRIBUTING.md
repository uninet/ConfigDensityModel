# 贡献指南（CONTRIBUTING）

感谢关注「配置密度模型」！本项目的公信力建立在**口径透明 + 证据可查**之上，因此贡献有一条铁律：

> **禁止拍脑袋出分。一切数据必须带证据；推定必须标 △。**

## 四条贡献路径

### ① 数据纠错
发现某车某项配置打分或参数与事实不符？

- 必须附 **A 级证据**：官方配置表 / 工信部申报 / 权威媒体实测的截图或链接；
- 使用 [数据纠错模板](.github/ISSUE_TEMPLATE/data-correction.md)：车型 / 字段 / 正确值 / 证据链接四要素；
- 维护者确认后修正底稿 → 重算密度 → 在 CHANGELOG 记录。

### ② 打分申诉
认为某车的 K 系数（折扣）触发/解除有误？

- 写明 **K 条款号**（K1a / K1b / K2a / K2b / K2c / K3 / K4a / K4b，见 [docs/k-coefficients.md](docs/k-coefficients.md)）；
- 使用 [打分申诉模板](.github/ISSUE_TEMPLATE/score-appeal.md)：车款 / 条款号 / 申诉理由 / 解除证据；
- 例：宣传功能已兑现 → 附兑现证据 → K1a 撤销 → 密度上调。

### ③ 新车入池提案
- 准入条件：**懂车帝热销榜在售 + 官方配置表可查**（燃油车不在打分模型范围）；
- 使用 [新车入池模板](.github/ISSUE_TEMPLATE/new-car-proposal.md)：销量口径 / 配置表可查性 / 建议版本；
- 入池后按全流程打分（智驾门槛按 [docs/gate-and-veto.md](docs/gate-and-veto.md) 只作标注，不改分、不改排序）。

### ④ 权重与口径调整提案
- 必须给出 **三源依据**（消费者调研 × 权威评测体系 × 用户画像，参照 [docs/weighting-basis.md](docs/weighting-basis.md)）；
- 必须附 **敏感性自检**：权重腾挪守恒（合计 100%）+ 扰动后前排稳定性说明，格式参照 [docs/model-spec.md](docs/model-spec.md) 第 7 节。

## 处理流程

```
Issue 提交（用模板） → 维护者确认口径 → PR（附证据底稿入 data/evidence/）
→ scoring/engine/score.py 重算 → 复核发布（CHANGELOG 记录 + 版本号）
```

## 贡献者必读

- [docs/scoring-rules.md](docs/scoring-rules.md)：锚点制、证据分级 A-B-C、△推定规则、缺证据不赋分；
- PR 中的证据底稿请按 `data/evidence/README.md` 的命名规范归档；
- 新数据必须带「数据时点 + 来源」文件头；
- 提 PR 请使用 [PR 模板](.github/PULL_REQUEST_TEMPLATE.md)（变更类型勾选 + 证据要求 + 自检清单），CI 将自动跑打分复算与站点链接自检。

## 安全与敏感问题

安全漏洞、隐私或敏感数据争议**请勿走公开 Issue / PR**，报告渠道与处理流程见 [SECURITY.md](SECURITY.md)；常规数据纠错仍走上方公开模板。

## 行为准则

参与社区请遵守 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)。
