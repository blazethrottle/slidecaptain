"""팀 슬라이드 검사기를 하위 프로세스로 부른다 (mailbox #396, 2026-12-17 CEO와 CTO 결정).

검사기는 이 저장소에 복사하지 않는다. 버전을 고정한 별도 검사기의 위치를 설정으로 받는다:
`--checker` 옵션, 그다음 환경 변수 SLIDECAPTAIN_SLIDE_CHECK, 그다음 기본값 DEFAULT_CHECKER.
검사기에 더 넘길 인자(예: 비공개 내부 표시 목록의 경로)는 환경 변수 SLIDECAPTAIN_SLIDE_CHECK_ARGS에 적는다.
목록 내용과 경로는 공개 저장소에 넣지 않는다.

검사기 종료 코드: 0 통과, 1 실패, 2 사용과 읽기 오류. 검사기가 없으면 통과로 보지 않는다(status="checker_missing").
이 모듈은 검사 기준을 따로 판정하지 않는다.
"""

import os
import shlex
import subprocess
import sys
from pathlib import Path

DEFAULT_CHECKER = Path("/workspace/design/tools/slide_check/slide_check.py")
TIMEOUT_SECONDS = 300
_STATUS = {0: "passed", 1: "failed"}


def checker_path(option: Path | None) -> Path:
    if option is not None:
        return Path(option)
    env = os.environ.get("SLIDECAPTAIN_SLIDE_CHECK")
    return Path(env) if env else DEFAULT_CHECKER


def run_check(pptx: Path, checker: Path, mode: str = "reading") -> dict:
    extra = shlex.split(os.environ.get("SLIDECAPTAIN_SLIDE_CHECK_ARGS", ""))
    result = {"status": "checker_missing", "checker": str(checker), "mode": mode, "checker_exit_code": None,
              "output": ""}
    if not checker.is_file():
        result["output"] = f"슬라이드 검사기를 찾지 못했습니다: {checker}. 검사기 없이는 통과로 보지 않습니다."
        return result
    command = ([sys.executable, str(checker)] if checker.suffix == ".py" else [str(checker)])
    command += [str(pptx), "--mode", mode, *extra]
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=TIMEOUT_SECONDS,
                              encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        result.update(status="error", output=f"검사기가 {TIMEOUT_SECONDS}초 안에 끝나지 않았습니다")
        return result
    except OSError as exc:
        result.update(status="error", output=f"검사기를 실행하지 못했습니다: {exc}")
        return result
    result.update(status=_STATUS.get(done.returncode, "error"), checker_exit_code=done.returncode,
                  output=(done.stdout + done.stderr).strip()[-8000:])
    return result


REASON = {"passed": "slide_check_passed", "failed": "slide_check_failed", "error": "slide_check_error",
          "checker_missing": "checker_missing"}
