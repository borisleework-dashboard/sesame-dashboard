# Dashboard

兩個自帶資料、無外部依賴的單頁 Dashboard，加上一個 4-Tab 新聞中心首頁，透過 GitHub Pages 發佈：

- `index.html` — **Sesame Dashboard · 新聞中心**（由 `build_hub.py` 產生，勿手改）
  - 🏠 主頁：全局搜尋（產品／CVE／KB／CISA KEV／EOL／新聞）＋ 1日／1星期／1個月 時間範圍切換 ＋ 可摺疊三欄速覽（資安・EOL/EOS・業界新聞）＋ 雙 Dashboard 入口；頂部只有更新時間與「🔄 檢查更新」
  - 🛡️ 資安中心：硬件庫 68 ＋ 軟件庫 45 ＋ 庫外補充 20；紅／黃／綠燈（7 日內高風險，可點燈篩選）、嚴重度分色、CVE／KB／KEV 標記、完整時間線
  - ⏳ EOL / EOS：硬件 440 款與軟件 131 家族的已 EOL／EOS Announced／90 日內到期（105 項）
  - 📰 業界新聞：併購 M&A／授權與定價／品牌與策略／重大發布
- `hardware.html` — 企業 IT 硬件：最新消息 × 規格 × 生命週期（EOL／EOS）× 對比 × 市場版圖
- `software.html` — 企業軟件：最新消息 × 規格 × 生命週期 × 5+5 版本與授權 × 市場版圖

網址：https://borisleework-dashboard.github.io/sesame-dashboard/

## 更新方式

```bash
python3 publish/sync.py          # 複製兩個 Dashboard → 產生 index.html（新聞中心）
publish/publish.sh --push        # 再跑一次 sync，commit 並推送 GitHub Pages
```

`sync.py` 會呼叫 `build_hub.build_hub()`；首頁資料直接讀 `dashboard/` 的
`data-*.json`、`whats-new-hw.json`、`security-hw.json`、`software-data.json`、
`software-build/security_data.py`，唔會另存副本。庫外補充（庫外重要產品資安事件與
主流品牌業界新聞）放 `dashboard/hub-extra.json`，檔案唔存在時 `build_hub.py` 會自動
建立空嘅標準結構（欄位說明寫在檔內 `meta.field_schema`）。

內容由本機每日排程更新後推送，資料來源為各廠商官方網站、Datasheet、Release Notes、
EOL／EOS 公告，以及 Gartner／Forrester／IDC 公開報告。
