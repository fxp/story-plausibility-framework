"""叙事合理性验证 Web App 后端（Flask）。

设计要点：
    - 每个用户在浏览器里填写自己的 LLM API 配置，随请求发送到本机后端，
      仅在本次请求内用于调用 LLM；**不写入磁盘、不写日志、不跨请求存储**。
    - 分析可能耗时（整本书要多次调用 LLM），因此走后台线程 + 任务轮询，
      前端通过 /api/job/<id> 获取进度与结果。

启动：
    python webapp/app.py            # 默认 http://127.0.0.1:8000
"""
from __future__ import annotations

import os
import sys
import threading
import traceback
import uuid

# 让 webapp 能 import 到上层包
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from flask import Flask, jsonify, request, send_from_directory  # noqa: E402

from narrative_framework.llm_extractor import LLMConfig  # noqa: E402
from narrative_framework.report import run_analysis, test_llm  # noqa: E402

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
app = Flask(__name__, static_folder=STATIC_DIR, static_url_path="/static")

# 任务表：job_id -> {status, progress, total, result, error, mode}
_JOBS: dict[str, dict] = {}
_LOCK = threading.Lock()


def _config_from(data: dict) -> LLMConfig:
    llm = data.get("llm", {}) if isinstance(data, dict) else {}
    base_url = (llm.get("base_url") or "").strip()
    model = (llm.get("model") or "").strip()
    api_key = (llm.get("api_key") or "").strip()
    if not (base_url and model and api_key):
        raise ValueError("请填写 LLM 的 base_url、model、api_key")
    extra = llm.get("extra")
    if isinstance(extra, str) and extra.strip():
        import json
        extra = json.loads(extra)
    return LLMConfig(
        base_url=base_url, model=model, api_key=api_key,
        reasoning_effort=(llm.get("reasoning_effort") or None),
        extra=extra if isinstance(extra, dict) else None,
    )


# ---------------------------------------------------------------------------
# 路由
# ---------------------------------------------------------------------------

@app.get("/")
def index():
    return send_from_directory(STATIC_DIR, "index.html")


@app.get("/api/health")
def health():
    return jsonify({"ok": True})


@app.post("/api/test")
def api_test():
    """测试 LLM 配置连通性（一次极小调用）。"""
    try:
        cfg = _config_from(request.get_json(force=True))
        reply = test_llm(cfg)
        return jsonify({"ok": True, "reply": reply})
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": f"{type(e).__name__}: {e}"}), 400


def _run_job(job_id: str, text: str, cfg: LLMConfig, mode: str,
             max_chars: int, title: str) -> None:
    job = _JOBS[job_id]

    def on_progress(done: int, total: int) -> None:
        with _LOCK:
            job["progress"] = done
            job["total"] = total

    try:
        result = run_analysis(text, config=cfg, mode=mode, max_chars=max_chars,
                              title=title, on_progress=on_progress)
        with _LOCK:
            job["status"] = "done"
            job["result"] = result
    except Exception as e:  # noqa: BLE001
        with _LOCK:
            job["status"] = "error"
            job["error"] = f"{type(e).__name__}: {e}"
            job["trace"] = traceback.format_exc()[-2000:]


@app.post("/api/analyze")
def api_analyze():
    try:
        data = request.get_json(force=True)
        cfg = _config_from(data)
        text = (data.get("text") or "").strip()
        if not text:
            return jsonify({"ok": False, "error": "请输入文本"}), 400
        mode = data.get("mode") or "auto"
        if mode not in ("auto", "single", "stateful"):
            mode = "auto"
        max_chars = int(data.get("max_chars") or 8000)
        title = (data.get("title") or "未命名").strip() or "未命名"
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": f"{type(e).__name__}: {e}"}), 400

    job_id = uuid.uuid4().hex[:12]
    with _LOCK:
        _JOBS[job_id] = {"status": "running", "progress": 0, "total": 0,
                         "result": None, "error": None, "mode": mode}
    threading.Thread(target=_run_job, args=(job_id, text, cfg, mode, max_chars, title),
                     daemon=True).start()
    return jsonify({"ok": True, "job_id": job_id, "mode": mode})


@app.get("/api/job/<job_id>")
def api_job(job_id: str):
    with _LOCK:
        job = _JOBS.get(job_id)
        if not job:
            return jsonify({"ok": False, "error": "任务不存在"}), 404
        return jsonify({
            "ok": True, "status": job["status"], "progress": job["progress"],
            "total": job["total"], "result": job["result"], "error": job["error"],
        })


if __name__ == "__main__":
    host = os.environ.get("WEBAPP_HOST", "127.0.0.1")
    port = int(os.environ.get("WEBAPP_PORT", "8000"))
    print(f"叙事合理性验证 Web App -> http://{host}:{port}")
    app.run(host=host, port=port, debug=False, threaded=True)