"""Real external personal-agent adapters for Agent Room (합석 v2).

Supports 5 external personal AI agents:
- vooy (부이): claw Android emulator (app-capture-play) via scripts/comms/vooy_ask.py
- Instinct: WhatsApp via saved chat ID (whatsapp:821028857488/16508702892@s.whatsapp.net)
- Muse (뮤즈): WhatsApp chat ID or claw Android emulator app
- dots (닷츠): Dotmail address or ChatGPT web session
- Pickle (피클): claw Android emulator app or verified HTTPS app URL
"""
from __future__ import annotations

import json
import shlex
import subprocess
import time
from pathlib import Path
from typing import Any

CONFIG_PATH = Path(__file__).with_name("config.json")

DEFAULT_CONFIG: dict[str, Any] = {
    "claw_host": "claw",
    "vooy": {
        "script": "~/jake-second-brain/scripts/comms/vooy_ask.py",
        "avd": "app-capture-play",
    },
    "instinct": {
        "channel": "whatsapp",
        "chat_id": "whatsapp:821028857488/16508702892@s.whatsapp.net",
    },
    "muse": {
        "channel": "whatsapp",
        "chat_id": "",
        "android_package": "",
    },
    "dots": {
        "channel": "dotmail",
        "dotmail": "",
        "web_url": "https://chatgpt.com/",
    },
    "pickle": {
        "channel": "app",
        "android_package": "",
        "app_url": "",
    },
}


def load_config() -> dict[str, Any]:
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if CONFIG_PATH.exists():
        try:
            saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            for k, v in saved.items():
                if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                    cfg[k].update(v)
                else:
                    cfg[k] = v
        except (OSError, ValueError):
            pass
    return cfg


def save_config(patch: dict[str, Any]) -> dict[str, Any]:
    cfg = load_config()
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k].update(v)
        else:
            cfg[k] = v
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return cfg


def _ssh(host: str, cmd: str, timeout: int = 12, stdin_text: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["ssh", "-o", "ConnectTimeout=4", "-o", "BatchMode=yes", host, cmd],
        input=stdin_text,
        text=True,
        capture_output=True,
        timeout=timeout,
    )


def check_vooy(cfg: dict[str, Any]) -> dict[str, Any]:
    host = cfg["claw_host"]
    script = cfg["vooy"]["script"]
    try:
        res = _ssh(host, f"python3 {script} status", timeout=10)
        if res.returncode == 0 and res.stdout.strip():
            data = json.loads(res.stdout.strip())
            booted = bool(data.get("emulator"))
            return {
                "id": "vooy",
                "name": "vooy (부이)",
                "channel": "claw Android 에뮬레이터",
                "ready": True,
                "state": "connected" if booted else "standby",
                "detail": f"AVD {data.get('avd', 'app-capture-play')} · " + ("부팅됨" if booted else "대기 중 (호출 시 자동 부팅)"),
                "setup_hint": "",
            }
        err = (res.stderr or res.stdout).strip()[:160]
        return {
            "id": "vooy",
            "name": "vooy (부이)",
            "channel": "claw Android 에뮬레이터",
            "ready": False,
            "state": "error",
            "detail": f"claw 응답 오류: {err or '상태 확인 실패'}",
            "setup_hint": "claw SSH 연결과 ~/jake-second-brain/scripts/comms/vooy_ask.py를 확인하세요.",
        }
    except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
        return {
            "id": "vooy",
            "name": "vooy (부이)",
            "channel": "claw Android 에뮬레이터",
            "ready": False,
            "state": "error",
            "detail": f"claw 연결 실패: {exc}",
            "setup_hint": "claw(jake-m1)가 켜져 있고 SSH 접속이 가능한지 확인하세요.",
        }


def check_instinct(cfg: dict[str, Any]) -> dict[str, Any]:
    chat_id = (cfg["instinct"].get("chat_id") or "").strip()
    if chat_id:
        return {
            "id": "instinct",
            "name": "Instinct",
            "channel": "WhatsApp (Archetype 메신저)",
            "ready": True,
            "state": "connected",
            "detail": f"채팅 연결됨 · {chat_id.split('/')[-1]}",
            "setup_hint": "",
        }
    return {
        "id": "instinct",
        "name": "Instinct",
        "channel": "WhatsApp",
        "ready": False,
        "state": "needs_setup",
        "detail": "WhatsApp 채팅 ID 미설정",
        "setup_hint": "설정에서 Instinct WhatsApp 채팅 ID를 입력하세요.",
    }


def check_muse(cfg: dict[str, Any]) -> dict[str, Any]:
    chat_id = (cfg["muse"].get("chat_id") or "").strip()
    pkg = (cfg["muse"].get("android_package") or "").strip()
    if chat_id:
        return {
            "id": "muse",
            "name": "Muse (뮤즈)",
            "channel": "WhatsApp (Archetype 메신저)",
            "ready": True,
            "state": "connected",
            "detail": f"WhatsApp 연결됨 · {chat_id}",
            "setup_hint": "",
        }
    if pkg:
        return {
            "id": "muse",
            "name": "Muse (뮤즈)",
            "channel": "claw Android 에뮬레이터",
            "ready": True,
            "state": "standby",
            "detail": f"Android 패키지 등록됨 · {pkg}",
            "setup_hint": "",
        }
    return {
        "id": "muse",
        "name": "Muse (뮤즈)",
        "channel": "WhatsApp / Android",
        "ready": False,
        "state": "needs_setup",
        "detail": "채팅 ID 또는 Android 패키지 미지정",
        "setup_hint": "내 에이전트에서 Muse WhatsApp 채팅을 연결하거나 설정에 채팅 ID를 입력하세요.",
    }


def check_dots(cfg: dict[str, Any]) -> dict[str, Any]:
    dotmail = (cfg["dots"].get("dotmail") or "").strip()
    if dotmail:
        return {
            "id": "dots",
            "name": "dots (닷츠)",
            "channel": "Dotmail (전용 이메일)",
            "ready": True,
            "state": "connected",
            "detail": f"Dotmail 등록됨 · {dotmail}",
            "setup_hint": "",
        }
    return {
        "id": "dots",
        "name": "dots (닷츠)",
        "channel": "Dotmail / ChatGPT 웹",
        "ready": False,
        "state": "needs_setup",
        "detail": "Dotmail 주소 미등록 (ChatGPT 웹 로그인 필요)",
        "setup_hint": "설정에서 Dotmail 주소를 입력하면 이메일로 자동 송수신됩니다.",
    }


def check_pickle(cfg: dict[str, Any]) -> dict[str, Any]:
    pkg = (cfg["pickle"].get("android_package") or "").strip()
    url = (cfg["pickle"].get("app_url") or "").strip()
    if pkg:
        return {
            "id": "pickle",
            "name": "Pickle (피클)",
            "channel": "claw Android 에뮬레이터",
            "ready": True,
            "state": "standby",
            "detail": f"Android 패키지 등록됨 · {pkg}",
            "setup_hint": "",
        }
    if url:
        return {
            "id": "pickle",
            "name": "Pickle (피클)",
            "channel": "웹 앱",
            "ready": True,
            "state": "standby",
            "detail": f"앱 URL 등록됨 · {url}",
            "setup_hint": "",
        }
    return {
        "id": "pickle",
        "name": "Pickle (피클)",
        "channel": "앱 전용 (Android / iPhone 미러링)",
        "ready": False,
        "state": "needs_setup",
        "detail": "Android 패키지·앱 URL 미등록 (iOS 전용 시 미러링 필요)",
        "setup_hint": "claw Play Store에 Pickle Android 앱을 설치하거나 설정에 패키지명/URL을 등록하세요.",
    }


def list_all_statuses() -> list[dict[str, Any]]:
    cfg = load_config()
    return [
        check_vooy(cfg),
        check_instinct(cfg),
        check_muse(cfg),
        check_dots(cfg),
        check_pickle(cfg),
    ]


def dispatch_agent(agent_id: str, prompt: str, *, dry_run: bool, approved_by: str) -> dict[str, Any]:
    cfg = load_config()
    started = time.time()

    if agent_id == "vooy":
        host = cfg["claw_host"]
        script = cfg["vooy"]["script"]
        if dry_run:
            cmd = f"python3 {script} ask --file -"
        else:
            if not approved_by.strip():
                return {
                    "id": "vooy",
                    "name": "vooy (부이)",
                    "ok": False,
                    "status": "blocked",
                    "answer": "실제 발송에는 승인 메모(approved_by)가 필요합니다.",
                    "elapsed_sec": round(time.time() - started, 1),
                }
            cmd = f"python3 {script} ask --file - --send --approved-by {shlex.quote(approved_by.strip())} --wait 300"
        try:
            res = _ssh(host, cmd, timeout=330, stdin_text=prompt)
            out = (res.stdout or "").strip()
            err = (res.stderr or "").strip()
            if res.returncode == 0 and out:
                return {
                    "id": "vooy",
                    "name": "vooy (부이)",
                    "ok": True,
                    "status": "dry_run" if dry_run else "replied",
                    "answer": out,
                    "elapsed_sec": round(time.time() - started, 1),
                }
            return {
                "id": "vooy",
                "name": "vooy (부이)",
                "ok": False,
                "status": "error",
                "answer": f"vooy 실행 실패 (code {res.returncode}): {(err or out)[:500]}",
                "elapsed_sec": round(time.time() - started, 1),
            }
        except subprocess.TimeoutExpired:
            return {
                "id": "vooy",
                "name": "vooy (부이)",
                "ok": False,
                "status": "timeout",
                "answer": "vooy 응답 대기 시간이 초과되었습니다. claw에서 `vooy_ask.py read`로 후속 응답을 확인하세요.",
                "elapsed_sec": round(time.time() - started, 1),
            }

    if agent_id == "instinct":
        chat_id = (cfg["instinct"].get("chat_id") or "").strip()
        if not chat_id:
            return {
                "id": "instinct",
                "name": "Instinct",
                "ok": False,
                "status": "needs_setup",
                "answer": "Instinct WhatsApp 채팅 ID가 설정되지 않았습니다.",
                "elapsed_sec": round(time.time() - started, 1),
            }
        if dry_run:
            return {
                "id": "instinct",
                "name": "Instinct",
                "ok": True,
                "status": "dry_run",
                "answer": f"[드라이런] WhatsApp 발송 준비 완료\n대상: {chat_id}\n내용:\n{prompt}",
                "elapsed_sec": round(time.time() - started, 1),
            }
        return {
            "id": "instinct",
            "name": "Instinct",
            "ok": True,
            "status": "approval_required",
            "answer": (
                f"WhatsApp 발송은 Archetype Needs you 1회 승인 경로를 따릅니다.\n"
                f"대상: {chat_id}\n"
                f"Archetype 대화창에 아래 요청을 전달하면 즉시 발송·응답 수집됩니다:\n"
                f"\"Instinct({chat_id})에게 다음 내용을 보내고 답장을 읽어줘: {prompt}\""
            ),
            "elapsed_sec": round(time.time() - started, 1),
        }

    if agent_id == "muse":
        chat_id = (cfg["muse"].get("chat_id") or "").strip()
        if not chat_id:
            return {
                "id": "muse",
                "name": "Muse (뮤즈)",
                "ok": False,
                "status": "needs_setup",
                "answer": "Muse WhatsApp 채팅 ID가 아직 등록되지 않았습니다. 우측 상단 [연결 설정]에서 채팅 ID를 입력해 주세요.",
                "elapsed_sec": round(time.time() - started, 1),
            }
        if dry_run:
            return {
                "id": "muse",
                "name": "Muse (뮤즈)",
                "ok": True,
                "status": "dry_run",
                "answer": f"[드라이런] Muse WhatsApp 발송 준비 완료\n대상: {chat_id}\n내용:\n{prompt}",
                "elapsed_sec": round(time.time() - started, 1),
            }
        return {
            "id": "muse",
            "name": "Muse (뮤즈)",
            "ok": True,
            "status": "approval_required",
            "answer": (
                f"Muse WhatsApp 발송은 Archetype Needs you 1회 승인 경로를 따릅니다.\n"
                f"대상: {chat_id}\n"
                f"지시문: {prompt}"
            ),
            "elapsed_sec": round(time.time() - started, 1),
        }

    if agent_id == "dots":
        dotmail = (cfg["dots"].get("dotmail") or "").strip()
        if not dotmail:
            return {
                "id": "dots",
                "name": "dots (닷츠)",
                "ok": False,
                "status": "needs_setup",
                "answer": "dots Dotmail 주소가 아직 등록되지 않았습니다. 우측 상단 [연결 설정]에서 Dotmail 주소를 입력해 주세요.",
                "elapsed_sec": round(time.time() - started, 1),
            }
        if dry_run:
            return {
                "id": "dots",
                "name": "dots (닷츠)",
                "ok": True,
                "status": "dry_run",
                "answer": f"[드라이런] Dotmail 발송 준비 완료\n수신: {dotmail}\n내용:\n{prompt}",
                "elapsed_sec": round(time.time() - started, 1),
            }
        return {
            "id": "dots",
            "name": "dots (닷츠)",
            "ok": True,
            "status": "approval_required",
            "answer": (
                f"Dotmail 발송은 Archetype 메일 승인 경로를 따릅니다.\n"
                f"수신: {dotmail}\n"
                f"내용: {prompt}"
            ),
            "elapsed_sec": round(time.time() - started, 1),
        }

    if agent_id == "pickle":
        pkg = (cfg["pickle"].get("android_package") or "").strip()
        url = (cfg["pickle"].get("app_url") or "").strip()
        if not pkg and not url:
            return {
                "id": "pickle",
                "name": "Pickle (피클)",
                "ok": False,
                "status": "needs_setup",
                "answer": "Pickle은 앱 전용입니다. [연결 설정]에서 claw Android 패키지명 또는 확인된 웹 URL을 등록해 주세요.",
                "elapsed_sec": round(time.time() - started, 1),
            }
        return {
            "id": "pickle",
            "name": "Pickle (피클)",
            "ok": True,
            "status": "dry_run" if dry_run else "approval_required",
            "answer": f"Pickle 대상({pkg or url}) 준비 완료.\n내용: {prompt}",
            "elapsed_sec": round(time.time() - started, 1),
        }

    return {
        "id": agent_id,
        "name": agent_id,
        "ok": False,
        "status": "error",
        "answer": f"알 수 없는 에이전트: {agent_id}",
        "elapsed_sec": round(time.time() - started, 1),
    }


def synthesize_results(prompt: str, results: list[dict[str, Any]]) -> str:
    """Summarize and compare real external agent outputs in Cue mode."""
    replied = [r for r in results if r.get("ok") and r.get("answer")]
    if not replied:
        return "종합할 에이전트 응답이 없습니다."
    try:
        payload = json.dumps(
            {
                "요청": prompt,
                "에이전트 응답": [
                    {"에이전트": r["name"], "상태": r["status"], "응답": r["answer"]}
                    for r in replied
                ],
            },
            ensure_ascii=False,
        )
        res = subprocess.run(
            [
                "claude",
                "-p",
                "--model",
                "haiku",
                "--tools",
                "",
                "--strict-mcp-config",
                "--disable-slash-commands",
                "--setting-sources",
                "",
                "--no-session-persistence",
                "--system-prompt",
                "당신은 여러 외부 개인 에이전트(vooy, Instinct, Muse, dots, Pickle)의 실제 응답을 비교·종합하는 편집자입니다. "
                "합의점, 차이점, 추가 확인이 필요한 항목을 간결한 한국어로 정리하세요. 실제 수행되지 않은 행동은 수행했다고 쓰지 마세요.",
            ],
            input=payload,
            text=True,
            capture_output=True,
            timeout=90,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    lines = ["## 종합 요약 (로컬 집계)"]
    for r in replied:
        lines.append(f"- **{r['name']}** ({r['status']}): {r['answer'][:200]}")
    return "\n".join(lines)
