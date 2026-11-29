#!/usr/bin/env python3
"""把三個 Dashboard 複製到 publish/ 並重新產生入口首頁 index.html。

用法： python3 publish/sync.py
來源永遠係 dashboard/ 內三個 HTML（單一真相），publish/ 內嘅副本由本script覆寫。
"""
import html
import os
import shutil
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DASH = os.path.join(ROOT, "dashboard")

HKT = timezone(timedelta(hours=8))

ITEMS = [
    ("hardware.html", "network-server-dashboard.html",
     "企業 IT 硬件", "最新消息 × 規格 × 生命週期 × 對比 × 市場版圖",
     "Gartner · Forrester · IDC｜每日 08:30 更新"),
    ("software.html", "software-dashboard.html",
     "企業軟件", "最新消息 × 規格 × 生命週期（EOL/EOS） × 市場版圖",
     "5+5 版本與授權｜每日 08:30 更新"),
    ("black-friday.html", "black-friday-dashboard.html",
     "2026 Black Friday", "香港格價對比 × 跨區價差 × 值得買建議",
     "每日 10:00 / 20:00 更新"),
]

INDEX = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<title>Sesame Dashboard 入口</title>
<style>
:root{{--bg:#f4f5f7;--card:#fff;--ink:#171a21;--ink2:#3b4250;--muted:#6b7280;
--line:#e3e6eb;--blue:#1d4ed8;--shadow:0 1px 2px rgba(16,24,40,.06),0 4px 12px rgba(16,24,40,.05);--radius:12px}}
*{{box-sizing:border-box}}
body{{margin:0;padding:32px 20px 56px;background:var(--bg);color:var(--ink);
font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans TC","PingFang HK","Microsoft JhengHei",Arial,sans-serif;
font-size:14px;line-height:1.55}}
.wrap{{max-width:960px;margin:0 auto}}
h1{{font-size:22px;margin:0 0 6px}}
.sub{{color:var(--muted);margin:0 0 26px;font-size:13px}}
.grid{{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(260px,1fr))}}
a.card{{display:block;background:var(--card);border:1px solid var(--line);border-radius:var(--radius);
padding:18px 18px 16px;text-decoration:none;color:inherit;box-shadow:var(--shadow);transition:transform .12s ease,border-color .12s ease}}
a.card:hover{{transform:translateY(-2px);border-color:#c7d2e5}}
.tag{{display:inline-block;font-size:11px;font-weight:600;letter-spacing:.02em;color:var(--blue);
background:#e8eefc;border-radius:999px;padding:2px 9px;margin-bottom:10px}}
.t{{font-size:16px;font-weight:700;margin:0 0 4px}}
.d{{color:var(--ink2);margin:0 0 10px;font-size:13px}}
.m{{color:var(--muted);font-size:12px;margin:0}}
footer{{color:var(--muted);font-size:12px;margin-top:28px;text-align:center}}
</style>
</head>
<body>
<div class="wrap">
  <h1>Sesame Dashboard 入口</h1>
  <p class="sub">企業 IT 硬件 · 企業軟件 · 2026 Black Friday 格價 — 由每日排程自動更新</p>
  <div class="grid">
{cards}
  </div>
  <footer>頁面產生時間：{built}</footer>
</div>
</body>
</html>
"""

CARD = """    <a class="card" href="{href}">
      <span class="tag">{tag}</span>
      <p class="t">{title}</p>
      <p class="d">{desc}</p>
      <p class="m">{meta}</p>
    </a>"""


def main() -> None:
    cards = []
    for href, src, title, desc, meta in ITEMS:
        sp = os.path.join(DASH, src)
        if not os.path.exists(sp):
            raise SystemExit(f"缺少來源檔：{sp}")
        shutil.copy2(sp, os.path.join(HERE, href))
        mtime = datetime.fromtimestamp(os.path.getmtime(sp), HKT).strftime("%Y-%m-%d %H:%M")
        size = os.path.getsize(sp) / 1048576
        cards.append(CARD.format(
            href=html.escape(href), tag="Dashboard", title=html.escape(title),
            desc=html.escape(desc), meta=f"{html.escape(meta)} · 資料檔 {mtime} · {size:.1f} MB",
        ))

    built = datetime.now(HKT).strftime("%Y-%m-%d %H:%M HKT")
    with open(os.path.join(HERE, "index.html"), "w", encoding="utf-8") as f:
        f.write(INDEX.format(cards="\n".join(cards), built=built))

    open(os.path.join(HERE, ".nojekyll"), "w").close()
    print(f"已更新 {HERE}（index.html、3 個 dashboard 副本、.nojekyll）— {built}")


if __name__ == "__main__":
    main()
