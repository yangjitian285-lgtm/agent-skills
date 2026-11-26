"""Local Windows collection runner. Standard library only; no network access."""

from __future__ import annotations

import atexit
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
import weakref
from typing import Callable


class CollectionError(RuntimeError):
    """A collection failure with a message that can be shown in the application."""


class CancelledError(CollectionError):
    """The user stopped the current collection."""


def default_reports_dir() -> Path:
    """Keep reports outside the extracted program so upgrades preserve history."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "PC_Health_App" / "reports"
    return Path(__file__).resolve().parent / "data" / "reports"


SETTINGS = {
    "windowsupdate-history": "ms-settings:windowsupdate-history",
    "windowsdefender": "ms-settings:windowsdefender",
    "storagesense": "ms-settings:storagesense",
}


def open_setting(name: str) -> None:
    """Open one of three fixed Windows settings pages. Never run arbitrary URIs."""
    if name not in SETTINGS:
        raise CollectionError("この設定画面には対応していません。")
    if os.name != "nt":
        raise CollectionError("この操作はWindowsのPCで利用できます。")
    try:
        os.startfile(SETTINGS[name])
    except OSError as exc:
        raise CollectionError(
            "設定画面を開けませんでした。Windowsの「設定」から手動で開いてください。"
        ) from exc


_ACTIVE_RUNNERS: weakref.WeakSet = weakref.WeakSet()


def _shutdown_active_runners() -> None:
    for runner in list(_ACTIVE_RUNNERS):
        runner._cancelled.set()
        runner._terminate_own_process()


atexit.register(_shutdown_active_runners)


class CollectRunner:
    """Run one fresh collection in a background worker supplied by the UI.

    callback receives progress strings from the worker thread; tkinter callers
    should enqueue them for the main thread. Each instance may run only once.
    run() returns (report_dict, absolute_json_path). cancel() is non-blocking.
    """

    def __init__(
        self,
        script_path: str | Path,
        output_root: str | Path | None = None,
        callback: Callable[[str], None] | None = None,
        timeout: float = 300,
    ) -> None:
        self.script_path = Path(script_path).resolve()
        self.output_root = Path(output_root or default_reports_dir()).resolve()
        self.callback = callback
        self.timeout = max(1.0, float(timeout))
        self._cancelled = threading.Event()
        self._lock = threading.Lock()
        self._process: subprocess.Popen | None = None
        self._started = False
        self._completed = False
        self.run_directory: Path | None = None
        _ACTIVE_RUNNERS.add(self)

    def cancel(self) -> None:
        """The running worker notices within 150 ms and stops its process tree."""
        with self._lock:
            if not self._completed:
                self._cancelled.set()

    def _notify(self, value: str) -> None:
        if self.callback is None:
            return
        # Strip terminal controls; the application displays plain text.
        value = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", value)
        value = "".join(c for c in value if c >= " " or c == "\t").strip()
        if value:
            try:
                self.callback(value[:2000])
            except Exception:
                # A closing window must not prevent subprocess cleanup.
                pass

    def _terminate_own_process(self) -> None:
        with self._lock:
            process = self._process
        if process is None or process.poll() is not None:
            return
        if os.name == "nt" and process.pid > 0 and process.pid != os.getpid():
            system_root = os.environ.get("SystemRoot", r"C:\Windows")
            taskkill = Path(system_root) / "System32" / "taskkill.exe"
            try:
                # /T targets only the process we created and its child jobs.
                subprocess.run(
                    [str(taskkill), "/PID", str(process.pid), "/T", "/F"],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    timeout=8,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired):
                pass
        if process.poll() is None:
            try:
                process.kill()
            except OSError:
                pass
        try:
            process.wait(timeout=3)
        except (OSError, subprocess.TimeoutExpired):
            pass

    def _powershell_path(self) -> str:
        system_root = os.environ.get("SystemRoot", r"C:\Windows")
        native_path = Path(system_root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        if native_path.is_file():
            return str(native_path)
        found = shutil.which("powershell.exe")
        if found:
            return found
        raise CollectionError(
            "Windows PowerShellを見つけられませんでした。Windows標準のPowerShell 5.1が必要です。"
        )

    def run(self) -> tuple[dict, Path]:
        with self._lock:
            if self._started:
                raise CollectionError("この調査はすでに実行しました。新しい調査を開始してください。")
            self._started = True
        if self._cancelled.is_set():
            raise CancelledError("調査を中止しました。前回の結果はそのまま残っています。")
        if os.name != "nt":
            raise CollectionError("PCの調査はWindowsで実行してください。保存済みの結果は表示できます。")
        if not self.script_path.is_file():
            raise CollectionError("調査用ファイルが見つかりません。ZIPを「すべて展開」して起動してください。")

        try:
            self.output_root.mkdir(parents=True, exist_ok=True)
            # Never scan a shared reports directory for the latest file.
            # A unique empty folder proves that this result belongs to this run.
            self.run_directory = Path(tempfile.mkdtemp(prefix="check_", dir=self.output_root)).resolve()
        except OSError as exc:
            raise CollectionError(
                "結果の保存先に書き込めませんでした。保存先の空き容量と書き込み権限を確認してください。"
            ) from exc

        command = [
            self._powershell_path(), "-NoLogo", "-NoProfile",
            "-ExecutionPolicy", "Bypass", "-File", str(self.script_path),
            "-NoOpen", "-OutputDirectory", str(self.run_directory),
        ]
        messages: queue.Queue = queue.Queue()
        process = None
        reader = None
        self._notify("調査を準備しています。Windowsの状態を読み取ります。")

        def read_output() -> None:
            try:
                assert process is not None and process.stdout is not None
                while True:
                    raw_line = process.stdout.readline(65536)
                    if not raw_line:
                        break
                    messages.put(raw_line.decode("utf-8", errors="replace"))
            except (OSError, ValueError):
                pass
            finally:
                messages.put(None)

        try:
            if self._cancelled.is_set():
                raise CancelledError("調査を中止しました。前回の結果はそのまま残っています。")
            try:
                process = subprocess.Popen(
                    command,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    cwd=str(self.script_path.parent),
                    shell=False,
                )
            except OSError as exc:
                raise CollectionError(
                    "調査プログラムを開始できませんでした。ZIPを展開した場所から起動し直してください。"
                ) from exc
            with self._lock:
                self._process = process
            reader = threading.Thread(target=read_output, daemon=True, name="pc-check-output")
            reader.start()
            deadline = time.monotonic() + self.timeout
            output_finished = False
            while True:
                if self._cancelled.is_set():
                    raise CancelledError("調査を中止しました。前回の結果はそのまま残っています。")
                if time.monotonic() >= deadline:
                    raise CollectionError(
                        "調査に5分以上かかったため中止しました。PCを再起動して再実行するか、取得済みの結果を確認してください。"
                    )
                try:
                    line = messages.get(timeout=0.15)
                    if line is None:
                        output_finished = True
                    else:
                        self._notify(line)
                except queue.Empty:
                    pass
                if process.poll() is not None and output_finished and messages.empty():
                    break

            if process.returncode != 0:
                raise CollectionError(
                    "今回の調査を完了できませんでした。前回の結果を今回の結果として表示することはありません。PCを再起動して再実行してください。"
                )
            if self._cancelled.is_set():
                raise CancelledError("調査を中止しました。前回の結果はそのまま残っています。")
            candidates = list(self.run_directory.rglob("PC_Report.json"))
            if len(candidates) != 1:
                raise CollectionError(
                    "今回の結果ファイルを確認できませんでした。保存先の空き容量を確認して再実行してください。"
                )
            report_path = candidates[0].resolve()
            try:
                report_path.relative_to(self.run_directory)
                if report_path.stat().st_size > 20 * 1024 * 1024:
                    raise ValueError("report too large")
                report = json.loads(report_path.read_text(encoding="utf-8-sig"))
                if not isinstance(report, dict) or not isinstance(report.get("Sections"), dict):
                    raise ValueError("invalid report schema")
                if not report["Sections"] or not report.get("FinishedAt"):
                    raise ValueError("incomplete report")
            except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
                raise CollectionError(
                    "結果ファイルを正しく読み取れませんでした。今回の調査は成功として扱いません。再実行してください。"
                ) from exc
            if self._cancelled.is_set():
                raise CancelledError("調査を中止しました。前回の結果はそのまま残っています。")
            try:
                # The UI lists only committed collections. Even a JSON written
                # just before cancellation cannot become a successful history item.
                marker = {
                    "report_path": report_path.relative_to(self.run_directory).as_posix(),
                    "finished_at": report["FinishedAt"],
                    "schema_version": 1,
                }
                temporary_marker = self.run_directory / "complete.json.tmp"
                temporary_marker.write_text(
                    json.dumps(marker, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                with self._lock:
                    if self._cancelled.is_set():
                        temporary_marker.unlink(missing_ok=True)
                        raise CancelledError("調査を中止しました。前回の結果はそのまま残っています。")
                    temporary_marker.replace(self.run_directory / "complete.json")
                    self._completed = True
            except OSError as exc:
                raise CollectionError(
                    "調査結果の保存を完了できませんでした。保存先の空き容量と書き込み権限を確認してください。"
                ) from exc
            self._notify("調査が完了しました。状態をわかりやすく整理しています。")
            return report, report_path
        finally:
            self._terminate_own_process()
            if reader is not None:
                reader.join(timeout=0.5)
            if process is not None and process.stdout is not None and (reader is None or not reader.is_alive()):
                try:
                    process.stdout.close()
                except OSError:
                    pass
            with self._lock:
                self._process = None
            _ACTIVE_RUNNERS.discard(self)
