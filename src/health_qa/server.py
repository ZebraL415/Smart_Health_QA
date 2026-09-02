from __future__ import annotations

import argparse
import errno
import json
import mimetypes
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse
from urllib.error import URLError
from urllib.request import urlopen

from .application import HealthQAApplication


MAX_BODY_BYTES = 16 * 1024


def existing_health_qa_url(host: str, port: int) -> str | None:
    """若目标端口已经是本系统，返回可直接打开的地址。"""

    if host not in {"127.0.0.1", "localhost", "::1"}:
        return None
    display_host = "127.0.0.1" if host in {"localhost", "::1"} else host
    url = f"http://{display_host}:{port}"
    try:
        with urlopen(f"{url}/api/health", timeout=0.8) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (OSError, URLError, ValueError, json.JSONDecodeError):
        return None
    if payload.get("ok") is True and str(payload.get("app_name", "")).startswith("坐得健康"):
        return url
    return None


class HealthQARequestHandler(BaseHTTPRequestHandler):
    server_version = "HealthQA/3.2.0"

    @property
    def app(self) -> HealthQAApplication:
        return self.server.app  # type: ignore[attr-defined]

    @property
    def web_root(self) -> Path:
        return self.server.web_root  # type: ignore[attr-defined]

    def log_message(self, format_string: str, *args: Any) -> None:
        print(f"[HTTP] {self.address_string()} - {format_string % args}")

    def _security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'",
        )

    def _json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._security_headers()
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        content_length = int(self.headers.get("Content-Length", "0"))
        if content_length <= 0 or content_length > MAX_BODY_BYTES:
            raise ValueError("请求体为空或过大")
        content_type = self.headers.get("Content-Type", "")
        if "application/json" not in content_type:
            raise ValueError("仅支持 application/json")
        return json.loads(self.rfile.read(content_length).decode("utf-8"))

    def _serve_static(self, request_path: str) -> None:
        relative = "index.html" if request_path == "/" else unquote(request_path.lstrip("/"))
        candidate = (self.web_root / relative).resolve()
        try:
            candidate.relative_to(self.web_root.resolve())
        except ValueError:
            self._json({"error": "无效路径"}, HTTPStatus.BAD_REQUEST)
            return
        if not candidate.is_file():
            self._json({"error": "资源不存在"}, HTTPStatus.NOT_FOUND)
            return
        body = candidate.read_bytes()
        content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in {"application/javascript", "application/json"}:
            content_type += "; charset=utf-8"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache" if candidate.name == "index.html" else "public, max-age=300")
        self._security_headers()
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            self._json({"ok": True, **self.app.stats()})
            return
        if parsed.path == "/api/stats":
            self._json(self.app.stats())
            return
        if parsed.path == "/api/sources":
            self._json({"items": self.app.source_items()})
            return
        if parsed.path == "/api/knowledge":
            query = parse_qs(parsed.query)
            try:
                page = int(query.get("page", ["1"])[0])
                page_size = int(query.get("page_size", query.get("limit", ["24"]))[0])
            except ValueError:
                page, page_size = 1, 24
            self._json(
                self.app.knowledge_page(
                    search=query.get("search", [""])[0],
                    concept_id=query.get("concept", [""])[0],
                    source_id=query.get("source", [""])[0],
                    page=page,
                    page_size=page_size,
                )
            )
            return
        if parsed.path == "/api/ontology":
            self._json(self.app.ontology_overview())
            return
        if parsed.path == "/api/system":
            self._json({"stats": self.app.stats(), "validation": self.app.validation})
            return
        if parsed.path == "/api/conversations":
            query = parse_qs(parsed.query)
            try:
                limit = int(query.get("limit", ["50"])[0])
            except ValueError:
                limit = 50
            self._json({"items": self.app.conversations(limit)})
            return
        if parsed.path.startswith("/api/enhancements/"):
            task_id = unquote(parsed.path.removeprefix("/api/enhancements/"))
            try:
                self._json(self.app.enhancement(task_id))
            except ValueError as exc:
                self._json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
            return
        if parsed.path.startswith("/api/conversations/"):
            conversation_id = unquote(parsed.path.removeprefix("/api/conversations/"))
            try:
                self._json(self.app.conversation(conversation_id))
            except ValueError as exc:
                self._json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
            return
        if parsed.path == "/api/history":
            query = parse_qs(parsed.query)
            try:
                limit = int(query.get("limit", ["20"])[0])
            except ValueError:
                limit = 20
            self._json({"items": self.app.store.history(limit)})
            return
        self._serve_static(parsed.path)

    def do_POST(self) -> None:  # noqa: N802
        try:
            data = self._read_json()
            parsed = urlparse(self.path)
            if parsed.path == "/api/query":
                query = data.get("query")
                conversation_id = data.get("conversation_id", "")
                progressive_llm = data.get("progressive_llm", False)
                if not isinstance(query, str):
                    raise ValueError("query 必须是字符串")
                if not isinstance(conversation_id, str):
                    raise ValueError("conversation_id 必须是字符串")
                if not isinstance(progressive_llm, bool):
                    raise ValueError("progressive_llm 必须是布尔值")
                self._json(
                    self.app.ask(
                        query,
                        conversation_id,
                        progressive_llm=progressive_llm,
                    )
                )
                return
            if parsed.path == "/api/conversations":
                self._json(self.app.create_conversation(), HTTPStatus.CREATED)
                return
            if parsed.path == "/api/features":
                self._json({"ok": True, "features": self.app.update_features(data)})
                return
            if parsed.path == "/api/llm/config":
                if self.client_address[0] not in {"127.0.0.1", "::1"}:
                    self._json({"error": "LLM 凭据只允许在本机设置"}, HTTPStatus.FORBIDDEN)
                    return
                self._json({"ok": True, **self.app.update_llm_configuration(data)})
                return
            if parsed.path == "/api/feedback":
                request_id = data.get("request_id")
                rating = data.get("rating")
                comment = data.get("comment", "")
                if not isinstance(request_id, str) or not isinstance(rating, str) or not isinstance(comment, str):
                    raise ValueError("反馈字段格式错误")
                self._json(self.app.feedback(request_id, rating, comment))
                return
            self._json({"error": "接口不存在"}, HTTPStatus.NOT_FOUND)
        except (ValueError, json.JSONDecodeError) as exc:
            self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:  # pragma: no cover - 最外层服务保护
            print(f"[ERROR] {type(exc).__name__}: {exc}")
            self._json({"error": "服务器处理失败"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_DELETE(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/conversations/"):
            conversation_id = unquote(parsed.path.removeprefix("/api/conversations/"))
            try:
                self._json(self.app.delete_conversation(conversation_id))
            except ValueError as exc:
                self._json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
            return
        self._json({"error": "接口不存在"}, HTTPStatus.NOT_FOUND)


class HealthQAServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], app: HealthQAApplication, web_root: Path) -> None:
        self.app = app
        self.web_root = web_root
        super().__init__(address, HealthQARequestHandler)

    def server_close(self) -> None:
        self.app.close()
        super().server_close()


def create_server(
    project_root: Path,
    host: str,
    port: int,
    enable_ontology: bool = True,
    enable_llm: bool | None = None,
) -> HealthQAServer:
    app = HealthQAApplication(
        project_root,
        enable_ontology=enable_ontology,
        enable_llm=enable_llm,
    )
    return HealthQAServer((host, port), app, project_root / "web")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="坐得健康 · 智能问答实验系统")
    parser.add_argument("--host", default=None, help="监听地址，默认 127.0.0.1")
    parser.add_argument("--port", type=int, default=None, help="监听端口，默认 8765")
    parser.add_argument("--no-browser", action="store_true", help="启动后不自动打开浏览器")
    parser.add_argument("--no-ontology", action="store_true", help="禁用 OWL，测试基线降级模式")
    parser.add_argument("--no-llm", action="store_true", help="禁用所有 LLM Provider，使用确定性本地模板")
    parser.add_argument("--validate", action="store_true", help="只执行数据校验")
    parser.add_argument("--cli", action="store_true", help="使用命令行问答，不启动浏览器界面")
    return parser


def run(project_root: Path, argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    application = HealthQAApplication(
        project_root,
        enable_ontology=not args.no_ontology,
        enable_llm=False if args.no_llm else None,
    )
    if args.validate:
        print(json.dumps(application.validation, ensure_ascii=False, indent=2))
        return 0 if application.validation["ok"] else 1
    if args.cli:
        print(f"{application.settings['app_name']}（命令行保底模式）")
        print("输入 q / quit / 退出 结束。")
        conversation_id = application.create_conversation()["conversation_id"]
        while True:
            try:
                query = input("\n请输入问题：").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n再见！")
                return 0
            if query.lower() in {"q", "quit", "退出"}:
                print("再见！")
                return 0
            payload = application.ask(query, conversation_id)
            print(f"\n[{payload['title']}]\n{payload['message']}")
            generated = payload.get("generated_answer")
            if generated:
                summary = generated["summary"]
                print("\nAI 基于本地知识整理：")
                print(f"{summary['text']}  [{', '.join(summary['evidence_ids'])}]")
                for index, point in enumerate(generated.get("points", []), start=1):
                    print(f"{index}. {point['text']}  [{', '.join(point['evidence_ids'])}]")
                print("\n原始知识依据：")
            if payload.get("primary"):
                primary = payload["primary"]
                print(f"\n核心建议：{primary['answer']}")
                print(f"依据：{primary['record_id']} / {primary['source_id']}")
                for index, item in enumerate(payload.get("related", []), start=1):
                    print(f"补充 {index}：{item['answer']}（{item['record_id']} / {item['source_id']}）")
            for notice in payload.get("safety", []):
                print(f"提示：{notice}")

    server_settings = application.settings["server"]
    host = args.host or server_settings["host"]
    port = args.port if args.port is not None else int(server_settings["port"])
    already_running = existing_health_qa_url(host, port)
    if already_running:
        print("=" * 68)
        print("检测到本系统已经在运行，本次不重复启动。")
        print(f"本地地址：{already_running}")
        print("如需完全停止，请回到原启动窗口按 Ctrl+C。")
        print("=" * 68)
        if not args.no_browser and server_settings.get("open_browser", True):
            webbrowser.open(already_running)
        return 0
    try:
        server = HealthQAServer((host, port), application, project_root / "web")
    except OSError as exc:
        if exc.errno != errno.EADDRINUSE:
            print(f"启动失败：无法监听 {host}:{port}（{exc}）")
            return 2
        if args.port is not None:
            print(f"启动失败：端口 {port} 已被其他程序占用。请更换 --port 后重试。")
            return 2
        print(f"提示：默认端口 {port} 已被其他程序占用，正在自动选择可用端口。")
        try:
            server = HealthQAServer((host, 0), application, project_root / "web")
        except OSError as fallback_exc:
            print(f"启动失败：无法创建本地服务（{fallback_exc}）")
            return 2
    url = f"http://{host}:{server.server_address[1]}"
    print("=" * 68)
    print(f"{application.settings['app_name']} v{application.settings['version']}")
    print(f"运行模式：{'本体增强' if application.ontology else '基线检索'}")
    print(f"本地地址：{url}")
    print("按 Ctrl+C 停止服务。")
    print("=" * 68)
    if not args.no_browser and server_settings.get("open_browser", True):
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止。")
    finally:
        server.server_close()
    return 0
