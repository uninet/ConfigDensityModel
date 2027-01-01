#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""原子回滚到指定历史 build（不重新构建，持与发布同一把锁）。"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import deploylib
import verify_artifact


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Valuemoto 原子回滚")
    parser.add_argument("--root", required=True)
    parser.add_argument("--nginx-dir", required=True)
    parser.add_argument("--build-id", default="", help="目标 build_id；缺省读取 previous 文件")
    parser.add_argument("--nginx-bin", default="nginx")
    parser.add_argument("--reload-cmd", default="nginx -s reload")
    parser.add_argument("--start-cmd", default="")
    parser.add_argument("--lock", default="")
    parser.add_argument("--smoke-url", default="")
    parser.add_argument("--smoke-insecure", action="store_true")
    parser.add_argument("--actor", default=os.environ.get("GITHUB_ACTOR") or os.environ.get("USER", "unknown"))
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    nginx_dir = Path(args.nginx_dir).resolve()
    build_root = root / "web-builds"
    active = nginx_dir / "active.conf"
    lock_path = Path(args.lock).resolve() if args.lock else root / "deploy.lock"
    lock_fd = deploylib.acquire_lock(lock_path)
    started = time.time()
    record = {"action": "rollback", "actor": args.actor, "started_at": deploylib.now_iso()}
    current_id = deploylib.active_build_id(active)
    record["from_build_id"] = current_id
    logged = False

    def fail(message: str, restore: bool = False) -> int:
        nonlocal logged
        restore_errors = []
        if restore:
            ok, restore_err = deploylib.safe_nginx_restore(
                active,
                current_id,
                args.nginx_bin,
                nginx_dir / "nginx.conf",
                args.reload_cmd,
                args.start_cmd,
                smoke_url=args.smoke_url if current_id else "",
                insecure=args.smoke_insecure,
            )
            if not ok:
                restore_errors.append(restore_err)
                record["restore_failed"] = True
                record["restore_error"] = restore_err
        record.update({"status": "failed", "error": message, "finished_at": deploylib.now_iso()})
        record["seconds"] = round(time.time() - started, 3)
        deploylib.append_log(root, record)
        logged = True
        for err in restore_errors:
            print(f"❌ rollback 恢复原版本失败：{err}", file=sys.stderr)
        print(f"❌ rollback: {message}", file=sys.stderr)
        return 1

    try:
        target_id = args.build_id
        if not target_id:
            previous_file = root / "previous"
            if not previous_file.is_file():
                return fail("未提供 --build-id 且缺少 previous 记录")
            target_id = previous_file.read_text(encoding="utf-8").strip()
        if not target_id or target_id == current_id:
            return fail(f"目标 build 与当前活动版本相同或为空：{target_id!r}")
        if not deploylib.BUILD_ID_RE.fullmatch(target_id):
            return fail(f"非法 build_id（仅允许字母数字与 ._-，最长 128）：{target_id!r}")

        build_root_resolved = build_root.resolve()
        target = build_root / target_id
        if target.is_symlink() or not target.is_dir():
            return fail(f"目标构建目录不存在或为符号链接：{target}")
        resolved_target = target.resolve()
        if resolved_target.parent != build_root_resolved:
            return fail(f"目标构建路径越界（必须直接位于 {build_root_resolved} 下）：{target_id}")
        errors = verify_artifact.verify(target)
        if errors:
            return fail("目标构建校验失败：" + "; ".join(errors[:5]))
        site_conf = nginx_dir / "sites" / f"{target_id}.conf"
        if site_conf.is_symlink() or not site_conf.is_file():
            return fail(f"目标版本化 Nginx 配置缺失或为符号链接：{site_conf}")
        if not current_id:
            return fail("当前无活动版本（active.conf 未就绪），拒绝执行回滚，请用 install_build 首发")

        record.update({"build_id": target_id})
        deploylib.atomic_symlink(active, f"sites/{target_id}.conf")
        test = deploylib.nginx_test(args.nginx_bin, nginx_dir / "nginx.conf")
        if test.returncode != 0:
            detail = test.stderr.decode("utf-8", "replace")[-1000:]
            return fail(f"nginx -t 失败：{detail}", restore=True)
        reloaded, reload_proc = deploylib.reload_nginx(args.reload_cmd, args.start_cmd)
        if not reloaded:
            detail = reload_proc.stderr.decode("utf-8", "replace")[-1000:]
            return fail(f"Nginx reload 失败：{detail}", restore=True)

        if args.smoke_url:
            import smoke as smoke_mod

            if not deploylib.wait_for_build_id(
                args.smoke_url, target_id, insecure=args.smoke_insecure
            ):
                return fail("回滚后目标版本未生效，已恢复原版本", restore=True)
            smoke_errors = smoke_mod.run_smoke(
                args.smoke_url, target, expect_hsts=args.smoke_url.startswith("https://"),
                insecure=args.smoke_insecure,
            )
            if smoke_errors:
                for error in smoke_errors[:20]:
                    print(f"❌ rollback smoke: {error}", file=sys.stderr)
                return fail("回滚后 smoke 失败，已恢复原版本", restore=True)
            record["smoke"] = "pass"

        if current_id:
            tmp_previous = root / f".previous.tmp.{os.getpid()}"
            tmp_previous.write_text(current_id + "\n", encoding="utf-8")
            os.replace(tmp_previous, root / "previous")
        record.update({"status": "success", "finished_at": deploylib.now_iso()})
        record["seconds"] = round(time.time() - started, 3)
        deploylib.append_log(root, record)
        logged = True
        print(f"✅ 已回滚到 {target_id}（原 {current_id}）")
        return 0
    except SystemExit as exc:
        if logged:
            raise
        return fail(str(exc) or f"SystemExit({exc.code})")
    except Exception as exc:  # noqa: BLE001
        if logged:
            raise
        return fail(f"回滚执行异常（已尝试恢复）：{exc!r}", restore=bool(current_id and deploylib.active_build_id(active) != current_id))
    finally:
        try:
            os.close(lock_fd)
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())
