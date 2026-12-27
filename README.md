# 臺北市 YouBike 2.0 排程收集與查詢系統

定時收集臺北市 YouBike 2.0 站點快照並存入 SQLite 資料庫（`ubikeV2.db`），搭配 Tkinter 桌面查詢與視覺化工具檢視即時與歷史變化。

## 專案檔案與版本控管清單

### 納入 Git 版控
- `.gitignore` — 排除 SQLite 資料庫、匯出 CSV、日誌與暫存檔
- `README.md` — 專案說明與使用方式
- `requirements.txt` — Python 相依套件清單（`matplotlib`）
- `schema.sql` — `ubikeV2.db` 的資料表結構（不含資料）
- `run_ubike.bat` — 排程抓取啟動批次檔（呼叫 `get_ubike.py`）
- `run_viewer.bat` — 啟動 Tkinter 桌面查詢／視覺化工具
- `ubike_viewer.py` — Tkinter 桌面查詢與視覺化主程式
- `docs/images/` — README 畫面截圖（`tab-query.png`、`tab-trend.png`、`tab-area.png`）

> **待補齊**：`run_ubike.bat` 會呼叫 `get_ubike.py`，目前目錄中尚未包含該程式，補回後一併納入版控即可。

### 不納入 Git 版控（已於 `.gitignore` 排除）
- `ubikeV2.db`（及 `-wal` / `-shm` / `-journal`）— 檔案體積大且持續成長，請另外以雲端硬碟或 NAS 定期備份
- `*.csv`、`*.log` — 匯出檔與執行日誌
- `__pycache__/`、`.venv/`、`venv/`、`.env` 等本機環境與暫存檔

## 安裝與執行桌面查詢系統

1. 安裝相依套件（`tkinter`、`sqlite3` 為 Python 內建）：
   ```powershell
   pip install -r requirements.txt
   ```
2. 啟動桌面工具（擇一）：
   - 雙擊 `run_viewer.bat`
   - 或執行：
     ```powershell
     python ubike_viewer.py
     ```

## 畫面預覽

### 1. 站點查詢
依快照時間、行政區、狀態與關鍵字即時篩選，顯示 KPI 摘要、欄位排序與無車／滿位自動標色，並支援匯出 CSV 與雙擊跳轉趨勢圖。

![站點查詢畫面](docs/images/tab-query.png)

### 2. 站點時間趨勢
顯示單一站點的可借車輛、可還空位、總車柱數與可借率 (%) 隨時間變化，並支援時間範圍篩選與圖表縮放／儲存 PNG。

![站點時間趨勢畫面](docs/images/tab-trend.png)

### 3. 區域統計圖表
總覽各行政區可借 vs 可還總量、整體可借率 (%) 與全市／指定區域的總量時間趨勢。

![區域統計圖表畫面](docs/images/tab-area.png)

## 桌面系統功能

1. **站點查詢**
   - 依快照時間、行政區、狀態（無車／滿位／可借或可還 ≤ 2）與關鍵字（站號／站名／地址）即時篩選
   - 顯示 KPI 摘要卡片（站點數、總車柱、可借、可還、無車／滿位站數）
   - 點擊欄位標題可進行升／降冪排序；無車（紅底）與滿位（黃底）自動標色
   - 支援匯出篩選結果為 CSV（UTF-8 with BOM，Excel 可直接正確開啟中文）
   - 雙擊任一站點列（或按「查看此站趨勢」）會自動跳至時間趨勢圖
2. **站點時間趨勢**
   - 可依區域切換站點與時間範圍（全部／最近 1、3、6、24 小時）
   - 繪製可借車輛、可還空位、總車柱數折線圖，以及可借率 (%) 變化圖
   - 內建 Matplotlib 工具列（縮放、平移、儲存 PNG）
3. **區域統計圖表**
   - 各區域可借 vs 可還水平堆疊長條圖
   - 各區域整體可借率 (%) 與站點數
   - 全市或單一區域的總可借／可還時間趨勢圖

> 桌面工具預設以 **SQLite 唯讀模式（`mode=ro`）** 開啟 `ubikeV2.db`，不會修改或鎖住資料庫，可與排程抓取安全並行。

## 資料庫結構

詳見 [schema.sql](schema.sql)。主要資料表 `taipei` 以 `(mday, updateTime, sno)` 作為複合主鍵。
