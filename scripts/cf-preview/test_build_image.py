"""Runs the `run:` scripts of _build-image.yml against a stub `docker`: platform planning, Docker client config
isolation and the manifest assertion. The runner / fork rules live in check-workflows.py (check_build_image)."""
import json
import os
import subprocess
import tempfile
import unittest

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
with open(os.path.join(ROOT, ".github/workflows/_build-image.yml")) as f:
    WF = yaml.safe_load(f)
JOB = WF["jobs"]["build"]
STEPS = JOB["steps"]


def by_id(sid):
    return next(st for st in STEPS if st.get("id") == sid)


STUB = """#!/usr/bin/env bash
echo "$*" >> "$STUB_LOG"
case "$*" in
  *"--raw"*) cat "$STUB_RAW" ;;
  *".Image"*) cat "$STUB_IMAGE" ;;
esac
"""


class Scripts(unittest.TestCase):
    def run_step(self, sid, env, raw=None, image=None):
        with tempfile.TemporaryDirectory() as tmp:
            paths = {k: os.path.join(tmp, k) for k in ("out", "env", "log", "raw", "image", "docker")}
            for key, body in (("out", ""), ("env", ""), ("log", ""), ("raw", json.dumps(raw)), ("image", json.dumps(image)), ("docker", STUB)):
                with open(paths[key], "w") as f:
                    f.write(body)
            os.chmod(paths["docker"], 0o755)
            run_env = {"PATH": tmp + os.pathsep + os.environ["PATH"], "HOME": tmp, "RUNNER_TEMP": tmp, "GITHUB_OUTPUT": paths["out"], "GITHUB_ENV": paths["env"],
                       "STUB_LOG": paths["log"], "STUB_RAW": paths["raw"], "STUB_IMAGE": paths["image"], **env}
            p = subprocess.run(["bash", "-eo", "pipefail", "-c", by_id(sid)["run"]], cwd=tmp, env=run_env, capture_output=True, text=True, timeout=30)
            read = lambda k: dict(line.split("=", 1) for line in open(paths[k]).read().splitlines() if "=" in line)  # noqa: E731
            return p, read("out"), read("env")

    def plan(self, **env):
        base = {"IMAGE": "ghcr.io/o/app", "PLATFORMS": "linux/amd64", "PUSH": "true", "TRUSTED": "true", "REGISTRY_URL": ""}
        return self.run_step("plan", {**base, **env})

    def test_qemu_only_for_non_amd64_platforms(self):
        for platforms, qemu in (("linux/amd64", ""), ("linux/amd64/v3", ""), ("linux/amd64,linux/arm64", "arm64"), ("linux/arm64", "arm64"), ("linux/amd64, linux/arm/v7,\nlinux/arm64", "arm,arm64")):
            with self.subTest(platforms=platforms):
                p, out, _ = self.plan(PLATFORMS=platforms)
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertEqual(out["qemu"], qemu)
        step = next(st for st in STEPS if str(st.get("uses", "")).startswith("docker/setup-qemu-action@"))
        self.assertEqual(step["if"], "steps.plan.outputs.qemu != ''")
        self.assertEqual(step["with"]["platforms"], "${{ steps.plan.outputs.qemu }}")

    def test_image_name_resolution(self):
        for env, want, host in (
            ({"IMAGE": "ghcr.io/o/app"}, "ghcr.io/o/app", "ghcr.io"),
            ({"IMAGE": "ghcr.io/Firstsun-Dev/App"}, "ghcr.io/firstsun-dev/app", "ghcr.io"),
            ({"IMAGE": "o/app", "REGISTRY_URL": "harbor.example/"}, "harbor.example/o/app", "harbor.example"),
            ({"IMAGE": "registry.example/o/app", "REGISTRY_URL": "harbor.example"}, "registry.example/o/app", "registry.example"),
        ):
            with self.subTest(env=env):
                p, out, _ = self.plan(**env)
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertEqual((out["image"], out["registry"]), (want, host))

    def test_plan_refuses_unusable_input(self):
        for env, needle in (({"IMAGE": "o/app"}, "registry host"), ({"IMAGE": "ghcr.io/o/app:v1"}, "tag"), ({"PLATFORMS": " "}, "platforms")):
            with self.subTest(env=env):
                p, _, _ = self.plan(**env)
                self.assertNotEqual(p.returncode, 0)
                self.assertIn(needle, p.stdout + p.stderr)
        # a fork build never pushes, so a hostless name is fine there
        p, out, _ = self.plan(IMAGE="o/app", TRUSTED="false")
        self.assertEqual((p.returncode, out["push"]), (0, "false"), p.stderr)

    def test_registry_mirror_config(self):
        script = by_id("plan")["run"]
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "out")
            env = {"PATH": os.environ["PATH"], "IMAGE": "o/app", "PLATFORMS": "linux/amd64", "PUSH": "true", "TRUSTED": "true", "REGISTRY_URL": "harbor.example", "GITHUB_OUTPUT": out}
            subprocess.run(["bash", "-eo", "pipefail", "-c", script], env=env, capture_output=True, check=True)
            with open(out) as f:
                self.assertIn('buildkitd<<EOT\n[registry."ghcr.io"]\n  mirrors = ["harbor.example/ghcr-cache"]\nEOT\n', f.read())

    def test_docker_config_is_private_and_removed(self):
        first_docker = next(i for i, st in enumerate(STEPS) if str(st.get("uses", "")).startswith("docker/"))
        self.assertLess(STEPS.index(by_id("docker-config")), first_docker)
        p, _, env = self.run_step("docker-config", {})
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("/docker-config", env["DOCKER_CONFIG"])
        cleanup = by_id("cleanup")
        self.assertEqual(cleanup["if"], "always()")
        self.assertEqual(STEPS[-1], cleanup)
        with tempfile.TemporaryDirectory() as tmp:
            cfg = os.path.join(tmp, "docker-config")
            os.mkdir(cfg)
            p, _, _ = self.run_step("cleanup", {"DOCKER_CONFIG": cfg, "BUILDER": "b1"})
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertFalse(os.path.exists(cfg))
        # the builder is removed here, so the actions' post hooks must not try again against a deleted config
        self.assertIs(next(st for st in STEPS if str(st.get("uses", "")).startswith("docker/setup-buildx-action@"))["with"]["cleanup"], False)
        for st in STEPS:
            if str(st.get("uses", "")).startswith("docker/login-action@"):
                self.assertIs(st["with"]["logout"], False)

    def assert_manifest(self, platforms, raw, image=None):
        p, _, _ = self.run_step("assert", {"REF": "ghcr.io/o/app@sha256:1", "PLATFORMS": platforms}, raw=raw, image=image)
        return p

    def test_manifest_assertion(self):
        def index(*entries):
            return {"manifests": [{"platform": dict(zip(("os", "architecture", "variant"), e.split("/")))} for e in entries]}

        both = index("linux/amd64", "linux/arm64/v8")
        for platforms, raw, image in (("linux/amd64,linux/arm64", both, None), ("linux/amd64", {"config": {}}, {"os": "linux", "architecture": "amd64"}),
                                      ("linux/arm/v7", index("linux/arm/v7"), None)):
            with self.subTest(ok=platforms):
                p = self.assert_manifest(platforms, raw, image)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        for platforms, raw, image, missing in (("linux/amd64,linux/arm64", index("linux/amd64"), None, "linux/arm64"),
                                               ("linux/arm64", {"config": {}}, {"os": "linux", "architecture": "amd64"}, "linux/arm64"),
                                               ("linux/arm/v6", index("linux/arm/v7"), None, "linux/arm/v6")):
            with self.subTest(missing=missing):
                p = self.assert_manifest(platforms, raw, image)
                self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
                self.assertIn(f"missing platform {missing}", p.stdout)
        self.assertEqual(by_id("assert")["if"], "steps.plan.outputs.push == 'true'")


if __name__ == "__main__":
    unittest.main()
