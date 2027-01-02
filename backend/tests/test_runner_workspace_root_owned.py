"""self-hosted runner 工作目錄被 Docker 以 root 身分佔用的回歸測試。

症狀：2026-12-11 起每一次部署都在 `actions/checkout` 本身失敗，rollback job 也一樣：

    warning: unable to unlink 'schema_rbac.sql': 是個目錄
    error: unable to create file deploy/.env.example: 拒絕不符權限的操作
    fatal: cannot create directory at 'deploy/initdb': 拒絕不符權限的操作

根因：#750／#756 那段期間工作目錄只展開了 sparse 路徑，`schema_rbac.sql` 與
`deploy/cloudflared/config.yml` 不在磁碟上；docker compose 綁定掛載一個不存在的來源時，
dockerd 會以 root 建出**同名目錄**。runner 帳號刪不掉 root 的檔案，checkout 就此失敗，而 #766
加的 sparse 修復步驟排在 checkout 之後，永遠輪不到它執行。

既有自動化層為何沒抓到：CI 跑在 GitHub 代管 runner，每次都是全新工作目錄，不會有前一次
留下、而且擁有者不是自己的檔案；#766 的測試只模擬了 git 設定殘留，沒有模擬檔案擁有權。

本檔兩組測試：
- 結構鎖：deploy 與 rollback 兩個 job 的第一步都是回收步驟，且緊接在 checkout 之前。
- 行為測試：在暫存 git repo 執行該步驟的 `run:`。以替身 `id` 讓檔案「看起來」不屬於 runner、
  以替身 `docker` 在本機執行容器內那段 sh（`chown` 只記錄），斷言只刪掉「被建成目錄的已追蹤檔案」。

受測對象是 workflow 檔與檔案系統狀態、沒有 HTTP 端點與 UI，故規格註解不寫 `@api`／`@ui`。
"""

import tests.helpers  # noqa: F401  必須最先匯入：處理 sys.path

import os
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DEPLOY_WF = REPO_ROOT / ".github" / "workflows" / "deploy.yml"
RECLAIM_STEP = "Reclaim workspace paths that Docker created as root"
CHECKOUT = "actions/checkout@11d5960a326750d5838078e36cf38b85af677262"  # v4

# 替身 docker：解析 -v 與 -e，把容器內的 sh 在本機跑一次。/w、/bogus 換成主機路徑，
# chown 換成只寫紀錄（非 root 無法真的 chown），並留下「容器跑過」的標記給替身 id 讀。
FAKE_DOCKER = textwrap.dedent(
    """\
    #!/usr/bin/env python3
    import os, subprocess, sys
    args = sys.argv[1:]
    assert args[0] == "run", args
    mounts, env, i = {}, {}, 1
    while i < len(args):
        a = args[i]
        if a == "-v":
            src, dst = args[i + 1].split(":")[:2]
            mounts[dst] = src
            i += 2
        elif a == "-e":
            k, v = args[i + 1].split("=", 1)
            env[k] = v
            i += 2
        elif a.startswith("-"):
            i += 1
        else:
            break
    image, script = args[i], args[-1]
    log = os.environ["FAKE_LOG"]
    with open(log, "a") as f:
        f.write("image=" + image + "\\n")
        for k, v in env.items():
            f.write("env " + k + "=" + v + "\\n")
    script = script.replace("/bogus", mounts["/bogus"]).replace("/w/", mounts["/w"] + "/").replace(" /w", " " + mounts["/w"])
    prelude = 'chown() { echo "chown $*" >> "' + log + '"; }\\n'
    rc = subprocess.call(["sh", "-euc", prelude + script], env={**os.environ, **env})
    open(os.environ["FAKE_RAN"], "w").close()
    sys.exit(rc)
    """
)

# 替身 id：容器跑過之前回一個不存在的 uid（工作目錄全部「不屬於 runner」），
# 跑過之後回真實 uid（模擬 chown 已生效）。FAKE_STUCK 時永遠回假 uid（模擬 chown 沒生效）。
# `-g` 永遠回真實值。
FAKE_ID = textwrap.dedent(
    """\
    #!/bin/sh
    if [ "$1" = "-u" ] && [ -n "$FAKE_STUCK" ]; then echo 4242424; exit 0; fi
    if [ "$1" = "-u" ] && [ ! -e "$FAKE_RAN" ] && [ -n "$FAKE_FOREIGN" ]; then echo 4242424; exit 0; fi
    exec /usr/bin/id "$@"
    """
)


def _steps(job: str) -> list:
    workflow = yaml.safe_load(DEPLOY_WF.read_text(encoding="utf-8"))
    return workflow["jobs"][job]["steps"]


def _reclaim_script() -> str:
    return next(s["run"] for s in _steps("deploy") if s.get("name") == RECLAIM_STEP)


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


class WorkflowShapeTest(unittest.TestCase):
    def test_reclaim_runs_before_checkout_in_both_self_hosted_jobs(self):
        """
        @purpose 回收步驟若排在 checkout 之後就永遠不會執行，因為 checkout 本身就是失敗點
        @given deploy.yml 的 deploy 與 rollback 兩個 job
        @step 取出每個 job 的步驟清單
        @pass 第一步是回收步驟，第二步是 actions/checkout，兩個 job 的 run 內容逐字相同
        @story #750
        """
        scripts = []
        for job in ("deploy", "rollback"):
            steps = _steps(job)
            self.assertEqual(steps[0].get("name"), RECLAIM_STEP, job)
            self.assertEqual(steps[1].get("uses"), CHECKOUT, job)
            scripts.append(steps[0]["run"])
        self.assertEqual(scripts[0], scripts[1])

    def test_reclaim_only_deletes_inside_the_container_from_a_computed_list(self):
        """
        @purpose 防止回收步驟退化成對整個工作目錄 rm -rf，那會連 .git 與未追蹤的狀態一起刪掉
        @given 回收步驟的 run 內容
        @step 檢查容器內的 sh 片段
        @pass 刪除只來自 /bogus 清單；工作目錄本身只做 chown
        @story #750
        """
        script = _reclaim_script()
        self.assertIn('rm -rf "/w/${f}"', script)
        self.assertNotIn("rm -rf /w ", script)
        self.assertNotIn('rm -rf "/w"', script)
        self.assertIn('chown -R "${UID_GID}" /w', script)


@unittest.skipUnless(shutil.which("git") and Path("/usr/bin/id").exists(), "需要 git 與 /usr/bin/id")
class ReclaimBehaviourTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.ws = self.tmp / "ws"
        self.bin = self.tmp / "bin"
        self.runner_temp = self.tmp / "runner-temp"
        for d in (self.ws, self.bin, self.runner_temp):
            d.mkdir()
        (self.ws / "deploy" / "cloudflared").mkdir(parents=True)
        (self.ws / "schema_rbac.sql").write_text("-- schema\n")
        (self.ws / "deploy" / "cloudflared" / "config.yml").write_text("tunnel: x\n")
        (self.ws / "deploy" / "render-env.sh").write_text("#!/bin/sh\n")
        _git(self.ws, "init", "-q")
        _git(self.ws, "add", "-A")
        _git(self.ws, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init")
        for name, body in (("docker", FAKE_DOCKER), ("id", FAKE_ID)):
            path = self.bin / name
            path.write_text(body)
            path.chmod(0o755)
        self.log = self.tmp / "docker.log"
        self.ran = self.tmp / "docker.ran"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _run(self, *, foreign: bool, stuck: bool = False) -> subprocess.CompletedProcess:
        env = {
            **os.environ,
            "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
            "GITHUB_WORKSPACE": str(self.ws),
            "RUNNER_TEMP": str(self.runner_temp),
            "FAKE_LOG": str(self.log),
            "FAKE_RAN": str(self.ran),
            "FAKE_FOREIGN": "1" if foreign else "",
            "FAKE_STUCK": "1" if stuck else "",
        }
        return subprocess.run(
            ["bash", "-c", _reclaim_script()], env=env, capture_output=True, text=True
        )

    def _make_docker_leftovers(self):
        """重現 dockerd 綁定掛載缺檔來源的結果：已追蹤的檔案變成目錄。"""
        for rel in ("schema_rbac.sql", "deploy/cloudflared/config.yml"):
            path = self.ws / rel
            path.unlink()
            path.mkdir()

    def test_clean_workspace_does_not_start_a_container(self):
        """
        @purpose 正常部署不應每次都多拉一個映像、多跑一個 root 容器
        @given 工作目錄所有檔案都屬於 runner 帳號
        @step 執行回收步驟
        @pass 結束碼 0，且替身 docker 從未被呼叫
        @story #750
        """
        result = self._run(foreign=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.log.exists())

    def test_tracked_files_turned_into_directories_are_removed_and_nothing_else(self):
        """
        @purpose 重現 2026-12-11 的失敗狀態，確認回收後 checkout 能把檔案寫回去
        @given schema_rbac.sql 與 deploy/cloudflared/config.yml 被 Docker 建成目錄，且整個工作目錄不屬於 runner
        @step 執行回收步驟
        @pass 這兩個目錄被刪除；其他已追蹤檔案、未追蹤目錄與 .git 保留；chown 目標為 `id -u`:`id -g` 與整個工作目錄
        @story #750
        """
        self._make_docker_leftovers()
        (self.ws / "node_modules").mkdir()  # 未追蹤的目錄不得被刪
        result = self._run(foreign=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((self.ws / "schema_rbac.sql").exists())
        self.assertFalse((self.ws / "deploy" / "cloudflared" / "config.yml").exists())
        self.assertTrue((self.ws / "deploy" / "render-env.sh").is_file())
        self.assertTrue((self.ws / "node_modules").is_dir())
        self.assertTrue((self.ws / ".git").is_dir())
        log = self.log.read_text()
        self.assertIn("image=alpine:3.20", log)
        # chown 給的是 `id -u`／`id -g` 當下回報的 runner 身分（此處 uid 為替身值）
        self.assertIn(f"env UID_GID=4242424:{os.getgid()}", log)
        self.assertIn(f"chown -R 4242424:{os.getgid()} {self.ws}", log)
        # 被刪掉之後，git 能把兩個檔案還原成檔案（checkout 下一步要做的事）
        _git(self.ws, "checkout", "--", ".")
        self.assertTrue((self.ws / "schema_rbac.sql").is_file())
        self.assertTrue((self.ws / "deploy" / "cloudflared" / "config.yml").is_file())

    def test_fails_loudly_when_ownership_was_not_restored(self):
        """
        @purpose 回收若沒生效（例如 docker 不可用），要在這一步明確失敗，而不是讓 checkout 給出離根因更遠的錯誤
        @given 工作目錄不屬於 runner，且容器執行後擁有權仍未改變
        @step 執行回收步驟
        @pass 結束碼非 0，輸出含 still not owned by the runner user
        @story #750
        """
        self._make_docker_leftovers()
        result = self._run(foreign=True, stuck=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("still not owned by the runner user", result.stderr)


if __name__ == "__main__":
    unittest.main()
