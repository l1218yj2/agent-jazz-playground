from concurrent.futures import ThreadPoolExecutor, as_completed
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json

from adapters import dispatch_agent, list_all_statuses, load_config, save_config, synthesize_results

PORT = 8769
PAGE = Path(__file__).with_name("index.html")
POOL = ThreadPoolExecutor(max_workers=8)
VALID_AGENTS = {"vooy", "instinct", "muse", "dots", "pickle"}


class Room(BaseHTTPRequestHandler):
    def _check_origin(self) -> bool:
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        if host not in (f"localhost:{PORT}", f"127.0.0.1:{PORT}"):
            return False
        if origin is None or origin == "http://" + host or origin == "https://l1218yj2.github.io":
            return True
        return False

    def _send_cors(self) -> None:
        origin = self.headers.get("Origin")
        if origin in ("https://l1218yj2.github.io", f"http://localhost:{PORT}", f"http://127.0.0.1:{PORT}"):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self) -> None:
        if not self._check_origin():
            return self.send_error(403)
        self.send_response(204)
        self._send_cors()
        self.end_headers()

    def _send_json(self, code: int, obj: object) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self._send_cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/":
            body = PAGE.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/api/status":
            self._send_json(200, {"agents": list_all_statuses(), "config": load_config()})
            return
        self.send_error(404)

    def do_POST(self) -> None:
        if not self._check_origin():
            return self.send_error(403)
        if self.headers.get_content_type() != "application/json":
            return self.send_error(400)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 240000:
                return self.send_error(413)
            data = json.loads(self.rfile.read(size))
        except (TypeError, ValueError):
            return self.send_error(400)

        if self.path == "/api/config":
            if not isinstance(data, dict):
                return self.send_error(400)
            cfg = save_config(data)
            self._send_json(200, {"config": cfg, "agents": list_all_statuses()})
            return

        if self.path != "/api/run":
            return self.send_error(404)

        agents = data.get("agents")
        prompt = data.get("prompt")
        mode = data.get("mode", "compare")
        dry_run = bool(data.get("dry_run", True))
        approved_by = str(data.get("approved_by") or "")

        if not (
            isinstance(agents, list)
            and 1 <= len(agents) <= 5
            and all(isinstance(a, str) and a in VALID_AGENTS for a in agents)
            and isinstance(prompt, str)
            and 0 < len(prompt.strip()) <= 6000
            and mode in ("compare", "cue")
        ):
            return self.send_error(400)

        self.send_response(200)
        self._send_cors()
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.end_headers()

        def emit(item: dict) -> None:
            self.wfile.write((json.dumps(item, ensure_ascii=False) + "\n").encode("utf-8"))
            self.wfile.flush()

        futures = {
            POOL.submit(dispatch_agent, aid, prompt.strip(), dry_run=dry_run, approved_by=approved_by): aid
            for aid in dict.fromkeys(agents)
        }
        results = []
        for f in as_completed(futures):
            try:
                res = f.result()
            except Exception as exc:
                aid = futures[f]
                res = {
                    "id": aid,
                    "name": aid,
                    "ok": False,
                    "status": "error",
                    "answer": f"실행 오류: {exc}",
                    "elapsed_sec": 0,
                }
            results.append(res)
            emit(res)

        if mode == "cue" and results:
            summary = synthesize_results(prompt.strip(), results)
            emit({
                "id": "_synthesis",
                "name": "Cue 종합",
                "ok": True,
                "status": "synthesized",
                "answer": summary,
                "elapsed_sec": 0,
            })


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", PORT), Room).serve_forever()
