# -*- coding: utf-8 -*-
"""
B站标题爆款预测 —— 网页 + Python 实时计算服务

浏览器里每改一次输入（标题/历史互动/时长/标签…），网页就 POST 到本服务，
由 Python 现算 score / 判断依据 / 风险提示 再返回页面显示。
页面本身不做任何分数计算，只有“连不上服务”的兜底。

启动：双击本目录下的 serve_demo.bat（Windows），或
      python serve_demo.py
默认地址：http://127.0.0.1:8765/
"""
import json
import pathlib
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import predict_demo  # noqa: E402  （纯 Python 打分引擎，参数已内嵌）

HTML_PATH = HERE / "results" / "demo_estimator_py.html"
if not HTML_PATH.exists():
    HTML_PATH = HERE / "标题爆款预测" / "results" / "demo_estimator_py.html"
HOST = "127.0.0.1"
PORT = 8765

# 与网页原来的 riskGroup / riskText 文案逐字一致
RISK = {
    "小号组": ("≤1,334.5",
              "账号体量偏小。测试集里小号组误报率 91.7%——模型容易把小号选题判成“会爆”，这个高分务必人工复核，不要直接下结论。"),
    "中号组": ("1,402.5–20,056",
              "账号体量中等。测试集里中号组误报率 40.8%、漏报率 40.0%，模型表现居中；请结合内容质量与账号近况一起判断。"),
    "大号组": ("≥24,101",
              "账号体量偏大。测试集里大号组 7 条正例全部漏报（召回为 0）——模型容易低估大号，且分数不宜跨账号比较。如果内容本身够强，请不要因为低分放弃。"),
}

CALLS = 0


def risk_of(hist: float):
    q1, q2 = predict_demo.P["account_terciles"]
    if hist <= q1:
        g = "小号组"
    elif hist <= q2:
        g = "中号组"
    else:
        g = "大号组"
    rng, text = RISK[g]
    return g, rng, text


def predict(payload: dict):
    """把网页传来的 8 个字段交给 Python 引擎实时计算。"""
    title = str(payload.get("title", "")).strip()

    def fnum(key, default, lo=1.0):
        try:
            v = float(payload.get(key, default))
            if v != v:  # NaN
                v = default
            return max(lo, v)
        except (TypeError, ValueError):
            return default

    hist = fnum("hist", 30000, 1.0)
    hour = float(payload.get("hour", 18))
    dur = fnum("dur", 180, 1.0)
    cat = str(payload.get("cat", "182"))
    track = str(payload.get("track", "影视解说"))
    audience = str(payload.get("audience", "影迷剧粉"))
    emotion = str(payload.get("emotion", "好奇"))

    t0 = time.perf_counter()
    score, s, contrib = predict_demo.compute(title, hist, hour, dur, cat, track, audience, emotion)
    elapsed = (time.perf_counter() - t0) * 1000.0

    hit = score >= predict_demo.TH
    g, rng, risk_text = risk_of(hist)
    return dict(
        ok=True,
        score=round(score, 4),
        s=round(s, 6),
        hit=bool(hit),
        threshold=predict_demo.TH,
        contrib=[{"label": lbl, "val": val} for lbl, val in contrib],
        risk_group=g,
        risk_range=rng,
        risk_text=risk_text,
        elapsed_ms=round(elapsed, 3),
        engine="Python %d.%d.%d · context_lr" % sys.version_info[:3],
        time=time.strftime("%H:%M:%S"),
    )


class Handler(BaseHTTPRequestHandler):
    server_version = "DemoPython/1.0"

    def log_message(self, fmt, *args):
        # 每次请求都打到控制台，方便老师看到“真的在调用 Python”
        sys.stderr.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), fmt % args))

    def _write(self, code, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            try:
                body = HTML_PATH.read_bytes()
            except FileNotFoundError:
                self._write(404, b"html not found", "text/plain; charset=utf-8")
                return
            self._write(200, body, "text/html; charset=utf-8")
        elif path == "/api/health":
            self._write(200, json.dumps({"ok": True, "engine": "python"}).encode("utf-8"),
                        "application/json; charset=utf-8")
        else:
            self._write(404, b"not found", "text/plain; charset=utf-8")

    def do_POST(self):
        global CALLS
        if self.path.split("?")[0] != "/api/predict":
            self._write(404, b"not found", "text/plain; charset=utf-8")
            return
        try:
            n = int(self.headers.get("Content-Length", "0") or "0")
            raw = self.rfile.read(n) if n else b"{}"
            payload = json.loads(raw.decode("utf-8") or "{}")
            res = predict(payload)
            CALLS += 1
            res["call_id"] = CALLS
            # 控制台上留一行“Python 在算”的实时记录
            print("[%s] #%d Python 实时计算  score=%.4f  hit=%s  title=%s" % (
                time.strftime("%H:%M:%S"), CALLS, res["score"], res["hit"],
                str(payload.get("title", ""))[:30]))
            sys.stdout.flush()
            self._write(200, json.dumps(res, ensure_ascii=False).encode("utf-8"),
                        "application/json; charset=utf-8")
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("predict error: %r\n" % (e,))
            self._write(400, json.dumps({"ok": False, "error": str(e)}).encode("utf-8"),
                        "application/json; charset=utf-8")


def main():
    global PORT
    if not HTML_PATH.exists():
        print("找不到页面文件：%s" % HTML_PATH)
        sys.exit(1)

    httpd = None
    for port in range(PORT, PORT + 20):
        try:
            httpd = ThreadingHTTPServer((HOST, port), Handler)
            PORT = port
            break
        except OSError:
            continue
    if httpd is None:
        print("端口 8765-8784 都被占用，启动失败")
        sys.exit(1)

    url = "http://%s:%d/" % (HOST, PORT)
    print("=" * 58)
    print("B站标题爆款预测 · 网页 + Python 实时计算 服务已启动")
    print("地址：%s" % url)
    print("页面每改一次输入，都会发到这里的 Python 现算一次。")
    print("关闭窗口（或 Ctrl+C）即可停止。")
    print("=" * 58)
    sys.stdout.flush()

    import os
    if os.environ.get("SERVE_NO_BROWSER") != "1":
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
