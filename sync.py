#!/usr/bin/env python3
"""把兩個 Dashboard 複製到 publish/，再由 build_hub 重新產生 4-Tab「新聞中心」首頁。

用法： python3 publish/sync.py
來源永遠係 dashboard/ 內兩個 HTML（單一真相），publish/ 內嘅副本由本script覆寫；
index.html 由 build_hub.py 用 dashboard/ 嘅資料檔即時產生，唔會喺其他地方另存副本。
"""
__version__ = "1.0.1"

import os
import shutil
import sys
from datetime import datetime, timedelta, timezone

sys.dont_write_bytecode = True  # 唔好喺公開 repo 留 __pycache__

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DASH = os.path.join(ROOT, "dashboard")

HKT = timezone(timedelta(hours=8))

# publish 內檔名, dashboard 內來源檔
ITEMS = [
    ("hardware.html", "network-server-dashboard.html"),
    ("software.html", "software-dashboard.html"),
]


def main() -> None:
    for href, src in ITEMS:
        sp = os.path.join(DASH, src)
        if not os.path.exists(sp):
            raise SystemExit(f"缺少來源檔：{sp}")
        shutil.copy2(sp, os.path.join(HERE, href))

    # 計數機網頁版：由即時資料庫產生 publish/calculator.html
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    try:
        import build_calculator
        build_calculator.build_calculator()
    except Exception as exc:  # noqa: BLE001 - 計數機失敗唔應該阻住 Dashboard 發佈
        print(f"[sync] 警告：build_calculator 產生計數機失敗（{exc}）；calculator.html 維持上一版。",
              file=sys.stderr)

    # 首頁：4-Tab 新聞中心（硬件 × 軟件 × 資安 × EOL/EOS × 業界新聞）
    try:
        import build_hub
        build_hub.build_hub()
    except Exception as exc:  # noqa: BLE001 - 首頁失敗唔應該阻住 Dashboard 發佈
        print(f"[sync] 警告：build_hub 產生首頁失敗（{exc}）；index.html 維持上一版。",
              file=sys.stderr)

    open(os.path.join(HERE, ".nojekyll"), "w").close()
    built = datetime.now(HKT).strftime("%Y-%m-%d %H:%M HKT")
    print(f"已更新 {HERE}（2 個 dashboard 副本、calculator.html、index.html 新聞中心、.nojekyll）— {built}")


if __name__ == "__main__":
    main()
