#!/usr/bin/env python3
"""CF 隧道面板掉线监视（panel.btppone.hidns.vip / eooce cloudflare-tunnel-panel）。

每次运行：
  1. 登录面板（POST /api/login，密码从 secret 读），拿 cf_tunnel_sid cookie
  2. POST /api/list 拉全部隧道的 up/down 状态
  3. 和 state.json 对比，只推「新掉线 up->down」和「恢复 down->up」
  4. 历史遗留的 down（基线里就 down 的）不刷

由 cron-job.org 外部腿触发 workflow_dispatch（本账号 GA 原生 schedule 不 fire）。
无参数 = 正常巡检；手动 source=manual 时推一条当前汇总。

secrets:
  TUNNEL_PW     面板访问密码
  TG_BOT_TOKEN  Telegram bot token
  TG_CHAT_ID    目标 chat
  TG_THREAD_ID  可选，话题 id
"""
import json
import os
import sys
import urllib.request

BASE = "https://panel.btppone.hidns.vip"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36")
HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "state.json")
SOURCE = (os.environ.get("INPUT_SOURCE") or sys.argv[-1] or "cron").strip()


def api(path, body, cookie=None):
    headers = {"Content-Type": "application/json", "User-Agent": UA}
    if cookie:
        headers["Cookie"] = cookie
    req = urllib.request.Request(
        BASE + path, data=json.dumps(body).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read().decode("utf-8", "ignore")
        return r.headers.get("Set-Cookie"), raw


def login():
    pw = os.environ.get("TUNNEL_PW", "").strip()
    if not pw:
        raise RuntimeError("TUNNEL_PW secret missing")
    set_cookie, _ = api("/api/login", {"password": pw})
    if not set_cookie or "cf_tunnel_sid=" not in set_cookie:
        raise RuntimeError("login failed (no session cookie)")
    return "cf_tunnel_sid=" + set_cookie.split("cf_tunnel_sid=", 1)[1].split(";", 1)[0]


def fetch(cookie):
    _, raw = api("/api/list", {}, cookie=cookie)
    data = json.loads(raw)
    return {t["id"]: {"name": t.get("name", ""), "up": bool(t.get("up")),
                      "status": t.get("status", "")} for t in data.get("tunnels", [])}


def notify(text):
    tok = os.environ.get("TG_BOT_TOKEN", "").strip()
    chat = os.environ.get("TG_CHAT_ID", "").strip()
    if not tok or not chat:
        print("[warn] TG creds missing, skip notify")
        return
    payload = {"chat_id": chat, "text": text, "disable_web_page_preview": True}
    th = os.environ.get("TG_THREAD_ID", "").strip()
    if th:
        payload["message_thread_id"] = int(th)
    req = urllib.request.Request(
        "https://api.telegram.org/bot%s/sendMessage" % tok,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            print("tg", r.status)
    except Exception as e:
        print("tg fail", e)


def main():
    cur = fetch(login())
    prev = {}
    if os.path.exists(STATE):
        try:
            prev = json.load(open(STATE)).get("tunnels", {})
        except Exception:
            pass

    down = [v["name"] for v in cur.values() if not v["up"]]
    up = [v["name"] for v in cur.values() if v["up"]]
    summary = {"total": len(cur), "up": len(up), "down": len(down)}
    print(json.dumps(summary, ensure_ascii=False))

    msgs = []
    if not prev:
        # 首次运行：写基线，不刷历史 down
        msgs.append("隧道监视已启动：共 %d 条，healthy %d / down %d。历史掉线不逐条刷，之后只报新变化。" %
                    (len(cur), len(up), len(down)))
    else:
        new_down, recovered = [], []
        for tid, v in cur.items():
            old = prev.get(tid)
            if old is None:
                continue  # 新隧道不报
            if old["up"] and not v["up"]:
                new_down.append(v["name"])
            elif not old["up"] and v["up"]:
                recovered.append(v["name"])
        if new_down:
            msgs.append("⚠️ 隧道新掉线（%d）：\n%s" % (len(new_down), "\n".join("· " + n for n in new_down)))
        if recovered:
            msgs.append("✅ 隧道恢复（%d）：\n%s" % (len(recovered), "\n".join("· " + n for n in recovered)))

    if SOURCE == "manual":
        msgs.append("当前汇总：healthy %d / down %d。掉线名单：\n%s" %
                    (len(up), len(down), "\n".join("· " + n for n in sorted(down)) or "(无)"))

    for m in msgs:
        notify(m)

    json.dump({"tunnels": cur, "summary": summary}, open(STATE, "w"),
              ensure_ascii=False, indent=1)
    print("state saved")


if __name__ == "__main__":
    main()
