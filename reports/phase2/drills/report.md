# Valuemoto 阶段二发布与容灾演练报告（本地真实 Nginx）

- 演练时间：2026-12-31T17:42:56+00:00 ~ 2026-12-31T17:43:18+00:00
- 总体结论：**PASS**（7/7 通过）
- Git HEAD：`70beef65af604de3bb94ead7206b93cccd81ef5b`；deploy/ 未提交变更文件数：1
- 演练性质：本机临时沙箱中运行真实 `nginx` 与仓库 `install_build.py` / `rollback.py` / `smoke.py` / `verify_artifact.py`，非模拟控制流。

## 1. 场景结果

| 编号 | 场景 | 结果 | 前 build_id | 后 build_id | 耗时(s) |
| --- | --- | --- | --- | --- | ---: |
| D1 | 正常发布与切流（真实 Nginx 主实例） | **PASS** | `None` | `drill-A-A1-738976` | 0.851 |
| D2 | 坏制品阻断（篡改/内容损坏/路径穿越与 symlink） | **PASS** | `drill-A-A1-738976` | `drill-A-A1-738976` | 1.618 |
| D3 | 错误 Nginx 配置阻断与自动恢复 | **PASS** | `drill-A-A1-738976` | `drill-A-A1-738976` | 1.165 |
| D4 | 切换后回滚（手动回滚 + 线上 smoke 失败自动回滚） | **PASS** | `drill-A-A1-738976` | `drill-A-A1-738976` | 2.808 |
| D5 | 并发发布串行化（flock 临界区重叠实测） | **PASS** | `drill-A-A1-738976` | `drill-D-D7-738983` | 6.069 |
| D6 | 历史构建保留与 30 天孤儿资产清理保护 | **PASS** | `drill-D-D7-738983` | `drill-PRUNE-NEXT-PRUNE` | 6.151 |
| D7 | 备份与灾难恢复演练（RPO/RTO 实测） | **PASS** | `drill-PRUNE-NEXT-PRUNE` | `drill-PRUNE-NEXT-PRUNE` | 2.281 |

## 2. 逐场景证据明细

### D1 正常发布与切流（真实 Nginx 主实例） — PASS

```json
{
  "build_id": "drill-A-A1-738976",
  "active_conf_target": "sites/drill-A-A1-738976.conf",
  "assertions": [
    "首页与代表页 200",
    "/market 301 到 /rankings/ 且保留 query",
    "未知路径与 /api/* 真 404 noindex no-store",
    "CSP/安全头/缓存头/gzip 通过",
    "全量 smoke.run_smoke 通过"
  ]
}
```

### D2 坏制品阻断（篡改/内容损坏/路径穿越与 symlink） — PASS

```json
{
  "a_tampered_bytes": {
    "rc": 1,
    "cleaned": true,
    "stderr_tail": "❌ install_build: 文件摘要不符：build-info.json\n❌ install_build: 文件摘要不符：site/build-info.json\n❌ install_build: 文件摘要不符：site/robots.txt\n❌ install_build: 制品校验失败"
  },
  "b1_home_model_version_stripped": {
    "rc": 1,
    "rejected_before_switch": true,
    "stderr_tail": "❌ candidate smoke: / HTML 未包含模型版本 v3.7\n❌ install_build: 候选 smoke 失败，未切流"
  },
  "b2_robots_allow_all": {
    "rc": 1,
    "active_after": "drill-A-A1-738976",
    "stderr_tail": "❌ candidate smoke: /robots.txt 内容不合规\n❌ install_build: 候选 smoke 失败，未切流"
  },
  "c_archive_attacks": {
    "path_traversal_rc": 1,
    "symlink_rc": 1,
    "no_escape_written": true
  }
}
```

### D3 错误 Nginx 配置阻断与自动恢复 — PASS

```json
{
  "production_nginx_t_failure": {
    "rc": 1,
    "restored_to": "drill-A-A1-738976",
    "failed_dir_cleaned": true
  },
  "candidate_smoke_syntax_failure": {
    "rc": 1,
    "active_still": "drill-A-A1-738976"
  }
}
```

### D4 切换后回滚（手动回滚 + 线上 smoke 失败自动回滚） — PASS

```json
{
  "manual_rollback": "drill-B-B4-738980 -> drill-A-A1-738976 通过（previous=drill-B-B4-738980）",
  "auto_rollback": "切换后线上 smoke 失败（代理令 /robots.txt 返回 500）后，自动从 drill-A2-auto-A2-auto5-738981 切回 drill-A-A1-738976 并复验通过",
  "auto_rc": 1,
  "before_scenario_active": "drill-A-A1-738976"
}
```

### D5 并发发布串行化（flock 临界区重叠实测） — PASS

```json
{
  "both_rc": [
    0,
    0
  ],
  "winner_build_id": "drill-D-D7-738983",
  "distinct_pids_observed": 2,
  "critical_intervals_recorded": 2,
  "critical_section_overlaps": 0,
  "deploy_log_records": 13
}
```

### D6 历史构建保留与 30 天孤儿资产清理保护 — PASS

```json
{
  "keep_param": 3,
  "retained_after_6_installs": 3,
  "retained_dirs": [
    "drill-RET4-RET411-738991",
    "drill-RET5-RET512-738992",
    "drill-RET6-RET613-738993"
  ],
  "oldest_retained_rollback_target": "drill-RET4-RET411-738991",
  "orphan_asset_30d_rule": "verified (>31d unreferenced removed; fresh preserved)"
}
```

### D7 备份与灾难恢复演练（RPO/RTO 实测） — PASS

```json
{
  "scope": "本地单节点模拟备份/恢复（非腾讯云跨地域/跨账号对象存储异地备份）",
  "restored_build_id": "drill-PRUNE-NEXT-PRUNE-NEXT14-738994",
  "entries_verified": 2052,
  "hash_mismatches": 0,
  "rto_seconds_measured": 0.735,
  "rto_target_seconds": 3600,
  "rpo_window_after_backup_seconds": 0.001,
  "rpo_target_seconds": 86400,
  "rto_pass": true,
  "rpo_pass": true
}
```

## 3. 演练发现的缺口与观察

本次演练范围内未发现额外未拦截缺陷；全部硬准出断言通过。

## 4. 本地演练无法替代的腾讯云生产上线项

- 腾讯云生产机专用 SSH 部署用户、authorized_keys 强制命令 + restrict 选项、禁止密码/shell/端口转发与防火墙规则实测
- GitHub production Environment 审批保护、DEPLOY_SSH_KEY / ROLLBACK_SSH_KEY / DEPLOY_KNOWN_HOSTS 真实下发与轮换测试
- 腾讯云 COS 跨地域/跨账号私有备份桶、KMS 独立托管密钥、备份保留策略（30 日 + 12 月）与 25 小时未备份告警
- 真实 TLS 证书自动续期（30/14/7/1 天告警）、HSTS 子域确认与腾讯云监控/外部 HTTPS 探针联通
