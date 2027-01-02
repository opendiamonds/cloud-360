"""staging 日誌收集程式的部署測試。

staging 主機只能經 CI/CD 更新，所以收集程式由 deploy.yml 安裝。它是輔助服務：日誌主機斷線、
設定漏填或映像拉不到，都不得讓已經成功的網站部署變紅並觸發回滾。

受測對象是 workflow、compose 與 shell 腳本，沒有 HTTP 端點與 UI，故規格註解不寫 `@api`／`@ui`。
"""

import tests.helpers  # noqa: F401  必須最先匯入：處理 sys.path

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "deploy/logging/deploy-shipper.sh"
SHIPPER = ROOT / "deploy/logging/shipper"
JOB = "ship-logs"

CONFIG = {
    "LOG_ES_URL": "https://192.0.2.5:9200",
    "LOG_STACK_VERSION": "9.5.9",
    "LOG_ES_CA_FINGERPRINT": "ab" * 32,
    "LOG_SHIPPER_PASSWORD": "unit-test-value",
}


def _jobs() -> dict:
    text = (ROOT / ".github/workflows/deploy.yml").read_text(encoding="utf-8")
    return yaml.safe_load(text)["jobs"]


class WorkflowTest(unittest.TestCase):
    def test_shipper_cannot_fail_or_roll_back_the_site(self):
        """
        @purpose 日誌主機故障時，網站部署仍要算成功，不得觸發回滾
        @given deploy.yml 的全部 job
        @step 檢查送日誌的 job 與其他 job 的依賴
        @pass 它在 deploy 成功後才跑、失敗不影響整體結果、有時間上限，且沒有其他 job 依賴它
        @story 日誌查詢
        """
        jobs = _jobs()
        job = jobs[JOB]
        self.assertEqual(job["needs"], "deploy")
        self.assertIs(job["continue-on-error"], True)
        self.assertLessEqual(job["timeout-minutes"], 5)
        for name, other in jobs.items():
            needs = other.get("needs", [])
            self.assertNotIn(JOB, [needs] if isinstance(needs, str) else needs, name)

    def test_credentials_are_reachable_only_through_the_protected_environment(self):
        """
        @purpose repo 層級的 secret，任何有寫入權限的人在自己的分支改 workflow 就讀得到；環境可限定只有 ut 能用
        @given 送日誌的 job，以及 .github/workflows 的全部檔案
        @step 檢查 environment、開關與每個 LOG_ 設定的引用位置
        @pass job 綁定 staging-logs 環境且預設關閉；連線資訊只來自 secrets；只有執行腳本的那一步拿得到
        @story 日誌查詢
        """
        job = _jobs()[JOB]
        self.assertEqual(job["environment"], "staging-logs")
        # 環境不存在時 GitHub 會自動建立一個沒有任何限制的，所以預設不執行。
        self.assertEqual(job["if"], "vars.LOG_SHIPPING_ENABLED == 'true'")
        self.assertNotIn("env", job)
        envs = [s["env"] for s in job["steps"] if "env" in s]
        self.assertEqual(len(envs), 1)
        self.assertEqual(set(envs[0]), set(CONFIG))
        for name, value in envs[0].items():
            source = "vars" if name == "LOG_STACK_VERSION" else "secrets"
            self.assertEqual(value, "${{ %s.%s }}" % (source, name))
        uses = [
            path.name
            for path in (ROOT / ".github/workflows").iterdir()
            for _ in re.findall(r"secrets\.LOG_", path.read_text(encoding="utf-8"))
        ]
        self.assertEqual(uses, ["deploy.yml"] * 3)

    def test_job_has_minimal_github_access(self):
        """
        @purpose 拿得到憑證的 job 不應同時能改 repo，也不應把 GitHub 權杖留在主機上
        @given 送日誌的 job
        @step 檢查 permissions 與 checkout 參數
        @pass 只有 contents: read；checkout 不保留權杖，且取出的是剛部署的那個 commit
        @story 日誌查詢
        """
        job = _jobs()[JOB]
        self.assertEqual(job["permissions"], {"contents": "read"})
        checkout = job["steps"][0]["with"]
        self.assertIs(checkout["persist-credentials"], False)
        self.assertEqual(checkout["ref"], "${{ needs.deploy.outputs.deployed }}")

    def test_every_action_is_pinned_to_a_commit(self):
        """
        @purpose 版本標籤可被改指到別的程式；部署流程拿得到機密，必須固定到 commit
        @given deploy.yml 全部 job 的 uses
        @step 逐一比對格式
        @pass 每一個都是 40 碼 commit
        @story 日誌查詢
        """
        for name, job in _jobs().items():
            for step in job["steps"]:
                if "uses" in step:
                    self.assertRegex(step["uses"], r"@[0-9a-f]{40}$", name)


class ScriptTest(unittest.TestCase):
    def _run(self, docker_exit: int = 0, **overrides) -> tuple[subprocess.CompletedProcess, str]:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "docker.log"
            docker = Path(tmp) / "docker"
            docker.write_text(f'#!/bin/sh\necho "$*" >> "{log}"\nexit {docker_exit}\n')
            docker.chmod(0o755)
            env = {**os.environ, **CONFIG, **overrides}
            env["PATH"] = f"{tmp}{os.pathsep}{os.environ['PATH']}"
            result = subprocess.run(
                ["bash", str(SCRIPT)], env=env, capture_output=True, text=True
            )
            return result, log.read_text() if log.exists() else ""

    def test_names_the_missing_setting(self):
        """
        @purpose 只填一半時要講明缺哪一個，不得安靜略過
        @given 缺少其中一個必要設定
        @step 逐一清空後執行腳本
        @pass 結束碼非 0、輸出含該設定名稱，且沒有呼叫 docker
        @story 日誌查詢
        """
        for name in ("LOG_ES_URL", "LOG_STACK_VERSION", "LOG_SHIPPER_PASSWORD"):
            with self.subTest(name):
                result, calls = self._run(**{name: ""})
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(name, result.stdout)
                self.assertEqual(calls, "")

    def test_refuses_plain_http(self):
        """
        @purpose 日誌與密碼跨主機傳送時必須加密
        @given LOG_ES_URL 為 http
        @step 執行腳本
        @pass 結束碼非 0、提到 https，且沒有呼叫 docker
        @story 日誌查詢
        """
        result, calls = self._run(LOG_ES_URL="http://192.0.2.5:9200")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("https", result.stdout)
        self.assertEqual(calls, "")

    def test_starts_then_checks_the_connection_without_leaking(self):
        """
        @purpose 容器啟動不代表日誌送得到；也確認密碼不出現在指令與輸出
        @given 設定齊全
        @step 執行腳本
        @pass 依序呼叫 up 與 test output；密碼不在參數與輸出中；ELK 位址只出現在遮蔽指令
        @story 日誌查詢
        """
        result, calls = self._run()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertLess(calls.index(" up "), calls.index("test output"))
        self.assertNotIn(CONFIG["LOG_SHIPPER_PASSWORD"], calls + result.stdout + result.stderr)
        # 部署紀錄是公開的。連線測試會印出主機位址，必須在那之前就要求 GitHub 遮蔽。
        self.assertEqual(result.stdout.splitlines()[0], "::add-mask::192.0.2.5")
        self.assertEqual((calls + result.stdout + result.stderr).count("192.0.2.5"), 1)

    def test_docker_failure_is_reported(self):
        """
        @purpose 步驟設為不擋部署，失敗若不標示就沒有人會知道日誌沒在送
        @given docker 指令失敗
        @step 執行腳本
        @pass 結束碼非 0，且輸出含 ::warning::
        @story 日誌查詢
        """
        result, _ = self._run(docker_exit=1)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("::warning::", result.stdout)


class ShipperConfigTest(unittest.TestCase):
    def setUp(self):
        self.service = yaml.safe_load((SHIPPER / "docker-compose.yml").read_text())["services"][
            "filebeat"
        ]
        self.config = yaml.safe_load((SHIPPER / "filebeat.yml").read_text())

    def test_no_workspace_bind_mount_and_no_docker_socket(self):
        """
        @purpose 掛載 runner 工作目錄的檔案，檔案消失時 Docker 會以 root 建出同名目錄，曾讓每次部署都失敗（#750）
        @given 收集程式的 compose
        @step 檢查每個掛載來源
        @pass 沒有相對路徑，也沒有 docker.sock
        @story 日誌查詢
        """
        for volume in self.service["volumes"]:
            self.assertFalse(volume.startswith("."), volume)
            self.assertNotIn("docker.sock", volume)

    def test_collects_app_containers_but_not_the_database(self):
        """
        @purpose 資料庫的錯誤日誌會帶出 SQL 內容；同一台主機上別的專案也不得被收走
        @given filebeat.yml 的容器名稱篩選，與主系統 compose 的服務清單
        @step 以每個服務的容器名稱比對
        @pass 除了 db 以外的服務都會收，db 與其他專案不收，且主系統有寫入容器名稱
        @story 日誌查詢
        """
        drop = next(p["drop_event"] for p in self.config["processors"] if "drop_event" in p)
        pattern = re.compile(drop["when"]["not"]["regexp"]["docker.attrs.tag"])
        main = yaml.safe_load((ROOT / "deploy/docker-compose.deploy.yml").read_text())
        for name, service in main["services"].items():
            with self.subTest(name):
                self.assertEqual(bool(pattern.match(f"cloud360-{name}-1")), name != "db")
                self.assertEqual(service["logging"]["options"]["tag"], "{{.Name}}")
        self.assertIsNone(pattern.match("other-backend-1"))


if __name__ == "__main__":
    unittest.main()
