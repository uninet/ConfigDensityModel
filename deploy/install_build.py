#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""原子安装并切换一个白名单站点制品。

流程（全程持发布锁，与回滚共用同一把锁）：
  1. 制品解包到暂存目录，校验白名单、manifest、build-info；
  2. 原子移动到 web-builds/<build_id>，拒绝重复 build_id；
  3. 安装共享 /assets（同名不同内容立即失败）；
  4. 隔离 Nginx 候选 root + 随机本地端口跑 smoke；
  5. 渲染版本化 Nginx server 配置（写死本版 root/CSP/重定向）；
  6. 临时链接 + 原子 rename 切换 active.conf；nginx -t 失败即恢复旧链接；
  7. reload 后跑线上 smoke，失败自动切回旧配置并复验。
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import deploylib
import smoke as smoke_mod
import unpack_artifact
import verify_artifact


def unpack_to_staging(artifact: Path, staging: Path) -> None:
    artifact = artifact.resolve()
    if artifact.is_dir():
        shutil.copytree(artifact, staging, dirs_exist_ok=True)
    elif artifact.is_file():
        unpack_artifact.extract(artifact, staging)
    else:
        raise SystemExit(f"❌ 制品不存在：{artifact}")


def derive_smoke_url(args, build_info: dict) -> str:
    if args.smoke_url:
        return args.smoke_url
    listen = (args.listen or "").strip()
    if listen.startswith("listen ") and listen.endswith(";"):
        addr = listen[len("listen "):-1].split()[0]
        if addr.startswith("127.0.0.1:"):
            return f"http://{addr}"
    if args.tls_cert:
        return f"https://{args.server_name}"
    return ""


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Valuemoto 原子发布安装器")
    parser.add_argument("--artifact", required=True, help="白名单制品目录或 tar.gz")
    parser.add_argument("--root", required=True, help="部署根目录，如 /srv/valuemoto")
    parser.add_argument("--nginx-dir", required=True, help="Nginx 版本化配置目录，如 /etc/valuemoto/nginx")
    parser.add_argument("--nginx-bin", default="nginx")
    parser.add_argument("--mime-types", default="/etc/nginx/mime.types")
    parser.add_argument("--reload-cmd", default="nginx -s reload")
    parser.add_argument("--start-cmd", default="")
    parser.add_argument("--lock", default="")
    parser.add_argument("--keep", type=int, default=5)
    parser.add_argument("--actor", default=os.environ.get("GITHUB_ACTOR") or os.environ.get("USER", "unknown"))
    parser.add_argument("--smoke-url", default="")
    parser.add_argument("--no-smoke", action="store_true", help="仅本地排障：跳过切换前后 smoke")
    deploylib.add_render_args(parser)
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    nginx_dir = Path(args.nginx_dir).resolve()
    build_root = root / "web-builds"
    assets_root = root / "assets"
    sites_dir = nginx_dir / "sites"
    active = nginx_dir / "active.conf"
    lock_path = Path(args.lock).resolve() if args.lock else root / "deploy.lock"

    build_root.mkdir(parents=True, exist_ok=True)
    sites_dir.mkdir(parents=True, exist_ok=True)
    lock_fd = deploylib.acquire_lock(lock_path)
    started = time.time()
    record = {"action": "install", "actor": args.actor, "started_at": deploylib.now_iso()}
    staging = None
    new_build_dir = None
    site_conf_path = None
    activated = False
    previous_id = deploylib.active_build_id(active)
    had_active_link = active.exists() or active.is_symlink()
    smoke_url = ""
    record["previous_build_id"] = previous_id
    logged = False

    def fail(message: str, rollback: bool = False) -> int:
        nonlocal logged
        restore_errors = []
        if rollback and activated:
            main_conf = nginx_dir / "nginx.conf"
            if previous_id:
                ok, err = deploylib.safe_nginx_restore(
                    active,
                    previous_id,
                    args.nginx_bin,
                    main_conf,
                    args.reload_cmd,
                    args.start_cmd,
                    smoke_url=smoke_url if not args.no_smoke else "",
                    insecure=bool(args.tls_cert),
                )
                if not ok:
                    restore_errors.append(err)
            elif not had_active_link:
                # 首发失败（此前无 active.conf）：恢复空指针前先检查 nginx.conf 是否引用 active.conf。
                try:
                    main_text = main_conf.read_text(encoding="utf-8")
                except OSError:
                    main_text = ""
                if "active.conf" in main_text:
                    placeholder = sites_dir / "inactive.placeholder.conf"
                    try:
                        if not placeholder.exists():
                            placeholder.write_text("# first-release failed; no active site\n", encoding="utf-8")
                        deploylib.atomic_symlink(active, "sites/inactive.placeholder.conf")
                        test = deploylib.nginx_test(args.nginx_bin, main_conf)
                        if test.returncode != 0:
                            restore_errors.append("首发失败回退占位配置后 nginx -t 仍未通过")
                        else:
                            reloaded, reload_proc = deploylib.reload_nginx(args.reload_cmd, args.start_cmd)
                            if not reloaded:
                                detail = reload_proc.stderr.decode("utf-8", "replace")[-300:]
                                restore_errors.append(f"首发失败回退后 reload 失败：{detail}")
                    except Exception as exc:  # noqa: BLE001
                        restore_errors.append(f"首发失败回退占位配置异常：{exc!r}")
                else:
                    try:
                        deploylib.restore_link(active, None)
                        test = deploylib.nginx_test(args.nginx_bin, main_conf)
                        if test.returncode == 0:
                            deploylib.reload_nginx(args.reload_cmd, args.start_cmd)
                    except Exception as exc:  # noqa: BLE001
                        restore_errors.append(f"首发失败移除活动链接异常：{exc!r}")
        record["restore_failed"] = bool(restore_errors)
        if restore_errors:
            record["restore_error"] = "; ".join(restore_errors)
        if new_build_dir is not None and new_build_dir.is_dir():
            shutil.rmtree(new_build_dir, ignore_errors=True)
        record.update({"status": "failed", "error": message, "finished_at": deploylib.now_iso()})
        record["seconds"] = round(time.time() - started, 3)
        deploylib.append_log(root, record)
        logged = True
        if site_conf_path is not None and site_conf_path.is_file():
            if deploylib.active_build_id(active) != site_conf_path.stem and site_conf_path.stem != "inactive.placeholder":
                site_conf_path.unlink(missing_ok=True)
        for err in restore_errors:
            print(f"❌ install_build 自动恢复失败：{err}", file=sys.stderr)
        print(f"❌ install_build: {message}", file=sys.stderr)
        return 1

    try:
        staging = Path(tempfile.mkdtemp(prefix=".staging-", dir=str(build_root)))
        unpack_to_staging(Path(args.artifact), staging)
        errors = verify_artifact.verify(staging)
        if errors:
            for error in errors[:20]:
                print(f"❌ install_build: {error}", file=sys.stderr)
            return fail("制品校验失败")

        info = __import__("json").loads((staging / "build-info.json").read_text(encoding="utf-8"))
        build_id = str(info["build_id"])
        smoke_url = derive_smoke_url(args, info)
        if not args.no_smoke and not smoke_url:
            return fail("无法推导线上 smoke URL，请显式传入 --smoke-url")
        record.update({
            "build_id": build_id,
            "release_id": info.get("release_id"),
            "model_version": info.get("model_version"),
            "deploy_commit": info.get("deploy_commit"),
        })
        target = build_root / build_id
        if target.exists():
            return fail(f"build_id 已存在，拒绝覆盖：{build_id}")
        if not deploylib.BUILD_ID_RE.fullmatch(build_id):
            return fail(f"非法 build_id：{build_id!r}")
        os.rename(staging, target)
        staging = None
        new_build_dir = target

        try:
            deploylib.install_assets(target, assets_root)
        except SystemExit as exc:
            return fail(str(exc))

        if not args.no_smoke:
            candidate_errors = deploylib.candidate_smoke(
                target, assets_root, args.nginx_bin, args.mime_types
            )
            if candidate_errors:
                for error in candidate_errors[:20]:
                    print(f"❌ candidate smoke: {error}", file=sys.stderr)
                return fail("候选 smoke 失败，未切流")
            record["candidate_smoke"] = "pass"

        site_conf = sites_dir / f"{build_id}.conf"
        if site_conf.exists():
            return fail(f"版本化 Nginx 配置已存在：{site_conf}")
        site_conf_path = site_conf
        site_conf_tmp = sites_dir / f".{build_id}.conf.tmp.{os.getpid()}"
        try:
            site_conf_tmp.write_text(
                deploylib.production_rendering(args, target, assets_root), encoding="utf-8"
            )
            os.replace(site_conf_tmp, site_conf)
        finally:
            site_conf_tmp.unlink(missing_ok=True)
        record["site_conf"] = str(site_conf)

        deploylib.atomic_symlink(active, f"sites/{build_id}.conf")
        activated = True
        test = deploylib.nginx_test(args.nginx_bin, nginx_dir / "nginx.conf")
        if test.returncode != 0:
            detail = test.stderr.decode("utf-8", "replace")[-1000:]
            return fail(f"nginx -t 失败：{detail}", rollback=True)

        reloaded, reload_proc = deploylib.reload_nginx(args.reload_cmd, args.start_cmd)
        if not reloaded:
            detail = reload_proc.stderr.decode("utf-8", "replace")[-1000:]
            return fail(f"Nginx reload 失败：{detail}", rollback=True)
        record["reloaded"] = True

        if not args.no_smoke:
            if not deploylib.wait_for_build_id(smoke_url, build_id, insecure=bool(args.tls_cert)):
                return fail("reload 后新版本未生效，已自动回滚", rollback=True)
            online_errors = smoke_mod.run_smoke(smoke_url, target, expect_hsts=bool(args.tls_cert))
            if online_errors:
                for error in online_errors[:20]:
                    print(f"❌ online smoke: {error}", file=sys.stderr)
                result = fail("切换后线上 smoke 失败，已自动回滚", rollback=True)
                if previous_id and not record.get("restore_failed"):
                    prev_dir = build_root / previous_id
                    if prev_dir.is_dir():
                        recheck = smoke_mod.run_smoke(
                            smoke_url, prev_dir, expect_hsts=bool(args.tls_cert)
                        )
                        print(
                            "✅ 回滚后复验通过" if not recheck else f"❌ 回滚后复验失败：{recheck[:3]}",
                            file=sys.stderr,
                        )
                return result
            record["online_smoke"] = "pass"

        if previous_id:
            tmp_previous = root / f".previous.tmp.{os.getpid()}"
            tmp_previous.write_text(previous_id + "\n", encoding="utf-8")
            os.replace(tmp_previous, root / "previous")
        protected = {build_id}
        if previous_id:
            protected.add(previous_id)
        record["pruned"] = deploylib.prune(root, args.keep, protected)
        record.update({"status": "success", "finished_at": deploylib.now_iso()})
        record["seconds"] = round(time.time() - started, 3)
        deploylib.append_log(root, record)
        print(f"✅ 已发布 {build_id}（release {info.get('release_id')}，模型 {info.get('model_version')}）")
        return 0
    except SystemExit as exc:
        if logged:
            raise
        return fail(f"发布过程中止（已按当前状态清理并尝试恢复）：{exc}", rollback=activated)
    except Exception as exc:  # noqa: BLE001 - 超时/IO 异常也必须进入回滚链
        if logged:
            raise
        return fail(f"发布执行异常（已按当前状态清理并尝试恢复）：{exc!r}", rollback=activated)
    finally:
        if staging is not None:
            shutil.rmtree(staging, ignore_errors=True)
        try:
            os.close(lock_fd)
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())
