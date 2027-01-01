# 新车定期更新器运维与数据源说明

## 1. 作用与非目标
- 自动从公开信息源发现新上市或本站未收录的新能源汽车车系（纯电/插混/增程；纯燃油与未上市 `specstatus!=20` 版本自动跳过并记录 `skipped_series`），解析在售版本公开配置，复用本站锁定的 `autofill.score_items`（经 `expand_autohome.parse_spec`）完成 30 项打分，并生成全新只读 `releases/<release_id>`。
- **只改新增**：快照中已有车型的 `p0 / k / items / dims` 与生产权重 `v3.7.yaml` 完全不动；非空快照按非 golden release 走 `publish.py --verify` + `reconcile.py` 全字段重算与基线冻结校验（见 `scoring/tests/test_non_golden_reconcile.py`）。
- **不绕过登录/验证码**：仅使用公开 RSS、公开 HTML（`__NEXT_DATA__` / 静态品牌列表）与公开参数 JSON。
- 自动输出的是「单一数据源公开配置」，未经双源交叉核验；30 项打分由确定性规则函数给出，不等同于编辑实测评价。

## 2. 数据源
| 源 | 用途 | 频率/注意 |
|---|---|---|
| Bing News RSS（`新车 正式上市`） | 新闻标题与链接中的车系名抽取 | 公开 RSS，无需 API Key |
| Google News RSS（`新车 上市 售价 when:7d`） | 交叉补充上市新闻标题 | 公开 RSS |
| 汽车之家新车频道 `__NEXT_DATA__` | 补充最新新车/预发布车系 `seriesId` | 未上市车系 `specstatus!=20` 自动跳过 |
| 汽车之家品牌目录 `As_LeftListNew` | 命中 RSS 的品牌车系完整 ID（默认仅拉 RSS 提及品牌；`--full-directory` 全量） | gb18030 编码 |
| 公开参数接口 `getParamConf?mode=1&seriesid=...` | 在售版本（`specstatus=20`）全部参数项 | 原始 JSON 固化在 `data/sources/autohome/<date>/<series_id>.json` |

## 3. 命令
在 `app-live`（仓库根目录）执行：

```bash
# 1. 只读扫描候选（最常用，不写 lock / release / registry）

python3.11 scoring/updater/car_updater.py --discover-only

# 2. 干跑（拉取在售配置并按规则打分，不产 release、不修改 lock/registry）
python3.11 scoring/updater/car_updater.py --dry-run --limit 3

# 3. 正式导入（最多 N 个新车系；生成新 release、合并 seed/参数、重建前端模型与英文词典）
python3.11 scoring/updater/car_updater.py --limit 3 --date "$(date +%F)"

# 4. 完全离线测试（CI/本地开发不依赖外网）
python3.11 -m unittest scoring.tests.test_car_updater -v
```

幂等保护：`data/updater/registry.json` 记录已导入车系；无新增车系时不生成空 release、不改 `web/release-lock.json`。同一日期重名候选自动生成 `production-<N>-<date>` 或 `production-<N>-<date>-r2` 新目录，绝不覆盖旧 release 目录。

## 4. 本地定时调度示例（需用户自行启用）
### macOS launchd（每天 09:20 做只读发现）
`~/Library/LaunchAgents/com.valuemoto.car-updater.plist`：
```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.valuemoto.car-updater</string>
  <key>ProgramArguments</key><array>
    <string>/opt/homebrew/bin/python3.11</string>
    <string>/Users/yelon/Documents/Valuemoto/app-live/scoring/updater/car_updater.py</string>
    <string>--discover-only</string>
  </array>
  <key>WorkingDirectory</key><string>/Users/yelon/Documents/Valuemoto/app-live</string>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>9</integer><key>Minute</key><integer>20</integer></dict>
  <key>StandardOutPath</key><string>/tmp/valuemoto-updater.log</string>
  <key>StandardErrorPath</key><string>/tmp/valuemoto-updater.err</string>
</dict></plist>
```
加载：`launchctl load ~/Library/LaunchAgents/com.valuemoto.car-updater.plist`

### Linux cron（每天早上 8:30 导入最多 2 个新车系到本地分支，不 push）
```cron
30 8 * * * cd /path/to/app-live && git checkout -B auto/car-update $(git rev-parse origin/main) && /usr/bin/python3.11 scoring/updater/car_updater.py --limit 2 >> /var/log/valuemoto-updater.log 2>&1
```

## 5. GitHub Actions 模板
`.github/workflows/car-update.yml` 默认 `permissions: contents: read`，提供手动 `workflow_dispatch`（`discover-only` / `dry-run`）与每周 cron 发现任务。**不会直接 push `main`、不会部署生产**。若要把“生成新快照分支并提 PR”放到线上自动执行，需用户明确授权并把 workflow 权限改为 `contents: write` / `pull-requests: write`，再用 `gh pr create` 提交草案 PR 走 `verify.yml` 全套门禁后人工合并。

## 6. 已知边界与回滚
- 英文车系名：拉丁名直接复用；中文名优先品牌英译 + 型号汉字音译/拼音映射，全部生成 ASCII slug 并检查唯一性。
- 新车频道中来自 news 命中但 `brand` 未知的条目，会在拉取 `getParamConf` 后从 `bread.brandname`（即响应中的 `result.bread.brandname` 字段）回填。
- 若导入的新快照前端构建未通过：更新器内 `generate_site_model.py` 抛错即失败退出，可用 `git restore` 回退未提交 seed/lock 改动（已生成的新 `releases/<new_id>` 为独立新目录，不影响既有生产 release）。

## 7. 2027-01-01 真实联网导入与幂等实测
- 运行 `python3.11 scoring/updater/car_updater.py --limit 3 --date 2027-01-01`：发现 80 条新闻、53 个目录车系，命中 8 个本站未收录车系。
- 其中 EMIRA（Lotus）、凯美瑞、RAV4荣放为纯燃油版本，被新能源规则过滤并记入 `skipped_series`；成功导入 **一汽-大众 ID.AURA L5（series_id 8832）** 的 3 个纯电版本（11.49 / 12.49 / 13.99 万元）。
- 生成全新不可变目录 `releases/production-399-2027-01-01/`（399 款 / 94 车系 / 383 款 30 项逐项分），原始证据固化在 `data/sources/autohome/2027-01-01/8832.json`，`registry.json` 记录 `imported_series_ids=["8832"]`。
- 幂等验证：立即再次执行同一命令输出 `summary="no_new_models"`，`web/release-lock.json` 保持 `production-399-2027-01-01` 不变。
- 英文同步：导入流程自动重建 `web/src/data` 与 `i18n-en.json`；英文词典对新增标签/参数值提供覆盖表与零中文兜底，保证英文参数页不出现未翻译汉字。
