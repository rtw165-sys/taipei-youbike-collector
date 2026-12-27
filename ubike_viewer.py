"""臺北市 YouBike 2.0 桌面查詢與視覺化系統 (Tkinter + SQLite + Matplotlib)."""

from __future__ import annotations

import csv
import ctypes
import sqlite3
import tkinter as tk
from datetime import datetime, timedelta
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any

import matplotlib
matplotlib.use("TkAgg")
import matplotlib.dates as mdates
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure

# 設定中文字型與負號顯示
matplotlib.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "Noto Sans TC", "sans-serif"]
matplotlib.rcParams["axes.unicode_minus"] = False

APP_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = APP_DIR / "ubikeV2.db"
SNA_PREFIX = "YouBike2.0_"

# 配色常數
COLOR_PRIMARY = "#0f766e"      # 深青綠（可借車輛）
COLOR_PRIMARY_LIGHT = "#ccfbf1"
COLOR_RETURN = "#2563eb"       # 藍色（可還空位）
COLOR_CAPACITY = "#64748b"     # 灰藍（總車柱數）
COLOR_WARN = "#d97706"         # 琥珀橘（滿位）
COLOR_WARN_BG = "#fef3c7"
COLOR_DANGER = "#dc2626"       # 紅色（無車）
COLOR_DANGER_BG = "#fee2e2"
COLOR_BG = "#f1f5f9"
COLOR_CARD_BG = "#ffffff"
COLOR_TEXT = "#0f172a"
COLOR_MUTED = "#475569"

AREA_ALL = "全部區域"
STATUS_ALL = "全部狀態"
STATUS_NO_RENT = "可借為 0（無車）"
STATUS_NO_RETURN = "可還為 0（滿位）"
STATUS_LOW_RENT = "可借 ≤ 2"
STATUS_LOW_RETURN = "可還 ≤ 2"

RANGE_OPTIONS = {
    "全部時間": None,
    "最近 1 小時": timedelta(hours=1),
    "最近 3 小時": timedelta(hours=3),
    "最近 6 小時": timedelta(hours=6),
    "最近 24 小時": timedelta(hours=24),
}


def clean_station_name(name: str | None) -> str:
    if not name:
        return ""
    return name.removeprefix(SNA_PREFIX)


def parse_dt(value: str) -> datetime:
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return datetime.fromisoformat(value)


def calc_ratio(part: int, total: int) -> float:
    if not total or total <= 0:
        return 0.0
    return (part / total) * 100.0


class UbikeDatabase:
    """唯讀存取 YouBike 2.0 SQLite 資料庫。"""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path.resolve()
        self.conn: sqlite3.Connection | None = None
        self.meta: dict[str, Any] = {}
        self.areas: list[str] = []
        self.snapshots: list[str] = []
        self.open()

    def open(self) -> None:
        self.close()
        if not self.db_path.exists():
            raise FileNotFoundError(f"找不到資料庫檔案：\n{self.db_path}")

        uri = f"{self.db_path.as_uri()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        conn.row_factory = sqlite3.Row

        has_table = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='taipei'"
        ).fetchone()
        if not has_table:
            conn.close()
            raise ValueError("資料庫中找不到 `taipei` 資料表。")

        self.conn = conn
        self._load_metadata()

    def close(self) -> None:
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def _require_conn(self) -> sqlite3.Connection:
        if self.conn is None:
            raise RuntimeError("資料庫尚未開啟。")
        return self.conn

    def _load_metadata(self) -> None:
        conn = self._require_conn()
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_rows,
                COUNT(DISTINCT sno) AS station_count,
                COUNT(DISTINCT updateTime) AS snapshot_count,
                COUNT(DISTINCT sarea) AS area_count,
                MIN(updateTime) AS min_time,
                MAX(updateTime) AS max_time
            FROM taipei
            """
        ).fetchone()
        self.meta = dict(row) if row else {}

        area_rows = conn.execute(
            """
            SELECT sarea, COUNT(DISTINCT sno) AS cnt
            FROM taipei
            GROUP BY sarea
            ORDER BY cnt DESC, sarea ASC
            """
        ).fetchall()
        self.areas = [r["sarea"] for r in area_rows]

        snap_rows = conn.execute(
            "SELECT DISTINCT updateTime FROM taipei ORDER BY updateTime DESC"
        ).fetchall()
        self.snapshots = [r["updateTime"] for r in snap_rows]

    def query_snapshot(self, update_time: str, sarea: str | None = None) -> list[dict[str, Any]]:
        conn = self._require_conn()
        if sarea and sarea != AREA_ALL:
            rows = conn.execute(
                """
                SELECT sno, sarea, sna, ar, latitude, longitude, act,
                       Quantity, available_rent_bikes, available_return_bikes,
                       mday, updateTime
                FROM taipei
                WHERE updateTime = ? AND sarea = ?
                ORDER BY sno ASC
                """,
                (update_time, sarea),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT sno, sarea, sna, ar, latitude, longitude, act,
                       Quantity, available_rent_bikes, available_return_bikes,
                       mday, updateTime
                FROM taipei
                WHERE updateTime = ?
                ORDER BY sarea ASC, sno ASC
                """,
                (update_time,),
            ).fetchall()
        return [dict(r) for r in rows]

    def list_stations(self, sarea: str | None = None) -> list[dict[str, Any]]:
        conn = self._require_conn()
        latest = self.snapshots[0] if self.snapshots else None
        if not latest:
            return []
        if sarea and sarea != AREA_ALL:
            rows = conn.execute(
                """
                SELECT sno, sarea, sna, ar, latitude, longitude, Quantity
                FROM taipei
                WHERE updateTime = ? AND sarea = ?
                ORDER BY sno ASC
                """,
                (latest, sarea),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT sno, sarea, sna, ar, latitude, longitude, Quantity
                FROM taipei
                WHERE updateTime = ?
                ORDER BY sarea ASC, sno ASC
                """,
                (latest,),
            ).fetchall()
        return [dict(r) for r in rows]

    def query_station_series(self, sno: str, start_time: str | None = None) -> list[dict[str, Any]]:
        conn = self._require_conn()
        if start_time:
            rows = conn.execute(
                """
                SELECT updateTime, mday, sno, sarea, sna, ar, latitude, longitude,
                       Quantity, available_rent_bikes, available_return_bikes
                FROM taipei
                WHERE sno = ? AND updateTime >= ?
                ORDER BY updateTime ASC
                """,
                (sno, start_time),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT updateTime, mday, sno, sarea, sna, ar, latitude, longitude,
                       Quantity, available_rent_bikes, available_return_bikes
                FROM taipei
                WHERE sno = ?
                ORDER BY updateTime ASC
                """,
                (sno,),
            ).fetchall()
        return [dict(r) for r in rows]

    def query_area_summary(self, update_time: str) -> list[dict[str, Any]]:
        conn = self._require_conn()
        rows = conn.execute(
            """
            SELECT
                sarea,
                COUNT(*) AS station_count,
                SUM(Quantity) AS total_capacity,
                SUM(available_rent_bikes) AS total_rent,
                SUM(available_return_bikes) AS total_return,
                SUM(CASE WHEN available_rent_bikes = 0 THEN 1 ELSE 0 END) AS zero_rent,
                SUM(CASE WHEN available_return_bikes = 0 THEN 1 ELSE 0 END) AS zero_return
            FROM taipei
            WHERE updateTime = ?
            GROUP BY sarea
            ORDER BY total_capacity DESC, sarea ASC
            """,
            (update_time,),
        ).fetchall()
        return [dict(r) for r in rows]

    def query_total_trend(self, sarea: str | None = None) -> list[dict[str, Any]]:
        conn = self._require_conn()
        if sarea and sarea != AREA_ALL:
            rows = conn.execute(
                """
                SELECT
                    updateTime,
                    SUM(Quantity) AS total_capacity,
                    SUM(available_rent_bikes) AS total_rent,
                    SUM(available_return_bikes) AS total_return
                FROM taipei
                WHERE sarea = ?
                GROUP BY updateTime
                ORDER BY updateTime ASC
                """,
                (sarea,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT
                    updateTime,
                    SUM(Quantity) AS total_capacity,
                    SUM(available_rent_bikes) AS total_rent,
                    SUM(available_return_bikes) AS total_return
                FROM taipei
                GROUP BY updateTime
                ORDER BY updateTime ASC
                """
            ).fetchall()
        return [dict(r) for r in rows]


class UbikeViewerApp:
    """Tkinter 桌面查詢與視覺化主程式。"""

    def __init__(self, root: tk.Tk, db_path: Path) -> None:
        self.root = root
        self.root.title("臺北市 YouBike 2.0 查詢與視覺化系統")
        self.root.geometry("1280x820")
        self.root.minsize(1020, 680)
        self.root.configure(bg=COLOR_BG)

        self.db_path = db_path
        self.db: UbikeDatabase | None = None

        # 快取資料與排序狀態
        self._snapshot_cache_key: str | None = None
        self._snapshot_rows: list[dict[str, Any]] = []
        self._filtered_rows: list[dict[str, Any]] = []
        self._sort_col: str = "sno"
        self._sort_reverse: bool = False
        self._station_lookup: dict[str, str] = {}
        self._selected_sno: str | None = None

        self._setup_styles()
        self._build_layout()
        self._load_database(self.db_path, silent_if_missing=False)

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _setup_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        default_font = ("Microsoft JhengHei", 10)
        style.configure(".", font=default_font, background=COLOR_BG, foreground=COLOR_TEXT)
        style.configure("TFrame", background=COLOR_BG)
        style.configure("Card.TFrame", background=COLOR_CARD_BG, relief="flat")
        style.configure("Header.TFrame", background="#0f172a")
        style.configure(
            "HeaderTitle.TLabel",
            background="#0f172a",
            foreground="#f8fafc",
            font=("Microsoft JhengHei", 14, "bold"),
        )
        style.configure(
            "HeaderSub.TLabel",
            background="#0f172a",
            foreground="#cbd5e1",
            font=("Microsoft JhengHei", 9),
        )
        style.configure(
            "CardTitle.TLabel",
            background=COLOR_CARD_BG,
            foreground=COLOR_MUTED,
            font=("Microsoft JhengHei", 9),
        )
        style.configure(
            "CardValue.TLabel",
            background=COLOR_CARD_BG,
            foreground=COLOR_TEXT,
            font=("Microsoft JhengHei", 14, "bold"),
        )
        style.configure("FilterLabel.TLabel", background=COLOR_CARD_BG, foreground=COLOR_TEXT)
        style.configure(
            "Primary.TButton",
            background=COLOR_PRIMARY,
            foreground="#ffffff",
            font=("Microsoft JhengHei", 9, "bold"),
            padding=(10, 5),
        )
        style.map(
            "Primary.TButton",
            background=[("active", "#115e59"), ("disabled", "#94a3b8")],
        )
        style.configure("TButton", padding=(8, 4))
        style.configure("TNotebook", background=COLOR_BG, borderwidth=0)
        style.configure("TNotebook.Tab", padding=(14, 7), font=("Microsoft JhengHei", 10, "bold"))
        style.map(
            "TNotebook.Tab",
            background=[("selected", COLOR_CARD_BG), ("!selected", "#e2e8f0")],
            foreground=[("selected", COLOR_PRIMARY), ("!selected", COLOR_MUTED)],
        )
        style.configure(
            "Treeview",
            background="#ffffff",
            fieldbackground="#ffffff",
            foreground=COLOR_TEXT,
            rowheight=26,
            font=("Microsoft JhengHei", 9),
        )
        style.configure(
            "Treeview.Heading",
            background="#e2e8f0",
            foreground=COLOR_TEXT,
            font=("Microsoft JhengHei", 9, "bold"),
            padding=(4, 5),
        )
        style.map(
            "Treeview",
            background=[("selected", "#bae6fd")],
            foreground=[("selected", "#0f172a")],
        )
        style.configure("Status.TLabel", background="#e2e8f0", foreground=COLOR_MUTED, padding=(10, 4))

    def _build_layout(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        # Header
        header = ttk.Frame(self.root, style="Header.TFrame", padding=(16, 12))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)

        title_box = ttk.Frame(header, style="Header.TFrame")
        title_box.grid(row=0, column=0, sticky="w")
        ttk.Label(title_box, text="臺北市 YouBike 2.0 查詢與視覺化系統", style="HeaderTitle.TLabel").pack(anchor="w")
        self.header_sub_var = tk.StringVar(value="尚未載入資料庫")
        ttk.Label(title_box, textvariable=self.header_sub_var, style="HeaderSub.TLabel").pack(anchor="w", pady=(2, 0))

        btn_box = ttk.Frame(header, style="Header.TFrame")
        btn_box.grid(row=0, column=1, sticky="e")
        ttk.Button(btn_box, text="選擇資料庫...", command=self._choose_db).pack(side="left", padx=(0, 8))
        ttk.Button(btn_box, text="重新整理資料", style="Primary.TButton", command=self._refresh_db).pack(side="left")

        # Main Notebook
        self.notebook = ttk.Notebook(self.root)
        self.notebook.grid(row=1, column=0, sticky="nsew", padx=12, pady=(10, 6))

        self.tab_query = ttk.Frame(self.notebook, padding=10)
        self.tab_trend = ttk.Frame(self.notebook, padding=10)
        self.tab_area = ttk.Frame(self.notebook, padding=10)

        self.notebook.add(self.tab_query, text="  站點查詢  ")
        self.notebook.add(self.tab_trend, text="  站點時間趨勢  ")
        self.notebook.add(self.tab_area, text="  區域統計圖表  ")

        self._build_query_tab()
        self._build_trend_tab()
        self._build_area_tab()

        # Status Bar
        self.status_var = tk.StringVar(value="準備就緒")
        status_bar = ttk.Label(self.root, textvariable=self.status_var, style="Status.TLabel", anchor="w")
        status_bar.grid(row=2, column=0, sticky="ew")

    # ------------------------------------------------------------------
    # Tab 1: 站點查詢
    # ------------------------------------------------------------------
    def _build_query_tab(self) -> None:
        self.tab_query.columnconfigure(0, weight=1)
        self.tab_query.rowconfigure(2, weight=1)

        # Filter panel
        filter_card = ttk.Frame(self.tab_query, style="Card.TFrame", padding=(12, 10))
        filter_card.grid(row=0, column=0, sticky="ew", pady=(0, 10))

        self.q_snapshot_var = tk.StringVar()
        self.q_area_var = tk.StringVar(value=AREA_ALL)
        self.q_status_var = tk.StringVar(value=STATUS_ALL)
        self.q_keyword_var = tk.StringVar()

        ttk.Label(filter_card, text="快照時間：", style="FilterLabel.TLabel").grid(row=0, column=0, sticky="w")
        self.q_snapshot_cb = ttk.Combobox(filter_card, textvariable=self.q_snapshot_var, state="readonly", width=21)
        self.q_snapshot_cb.grid(row=0, column=1, padx=(4, 14), sticky="w")
        self.q_snapshot_cb.bind("<<ComboboxSelected>>", lambda _e: self._apply_query_filters(reload_snapshot=True))

        ttk.Label(filter_card, text="區域：", style="FilterLabel.TLabel").grid(row=0, column=2, sticky="w")
        self.q_area_cb = ttk.Combobox(filter_card, textvariable=self.q_area_var, state="readonly", width=15)
        self.q_area_cb.grid(row=0, column=3, padx=(4, 14), sticky="w")
        self.q_area_cb.bind("<<ComboboxSelected>>", lambda _e: self._apply_query_filters())

        ttk.Label(filter_card, text="狀態：", style="FilterLabel.TLabel").grid(row=0, column=4, sticky="w")
        self.q_status_cb = ttk.Combobox(
            filter_card,
            textvariable=self.q_status_var,
            state="readonly",
            width=18,
            values=[STATUS_ALL, STATUS_NO_RENT, STATUS_NO_RETURN, STATUS_LOW_RENT, STATUS_LOW_RETURN],
        )
        self.q_status_cb.grid(row=0, column=5, padx=(4, 14), sticky="w")
        self.q_status_cb.bind("<<ComboboxSelected>>", lambda _e: self._apply_query_filters())

        ttk.Label(filter_card, text="關鍵字：", style="FilterLabel.TLabel").grid(row=1, column=0, sticky="w", pady=(8, 0))
        keyword_entry = ttk.Entry(filter_card, textvariable=self.q_keyword_var, width=32)
        keyword_entry.grid(row=1, column=1, columnspan=2, padx=(4, 8), pady=(8, 0), sticky="ew")
        keyword_entry.bind("<Return>", lambda _e: self._apply_query_filters())
        self.q_keyword_var.trace_add("write", lambda *_: self._apply_query_filters())

        action_box = ttk.Frame(filter_card, style="Card.TFrame")
        action_box.grid(row=1, column=3, columnspan=3, pady=(8, 0), sticky="e")
        ttk.Button(action_box, text="清除篩選", command=self._reset_query_filters).pack(side="left", padx=(0, 8))
        ttk.Button(action_box, text="查看此站趨勢", style="Primary.TButton", command=self._open_selected_trend).pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(action_box, text="匯出 CSV", command=self._export_csv).pack(side="left")

        filter_card.columnconfigure(6, weight=1)

        # KPI Summary Cards
        kpi_frame = ttk.Frame(self.tab_query)
        kpi_frame.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        self.kpi_vars: dict[str, tk.StringVar] = {}
        kpi_defs = [
            ("stations", "符合站點數", COLOR_TEXT),
            ("capacity", "總車柱數", COLOR_CAPACITY),
            ("rent", "可借車輛總數", COLOR_PRIMARY),
            ("ret", "可還空位總數", COLOR_RETURN),
            ("zero_rent", "無車站點數", COLOR_DANGER),
            ("zero_ret", "滿位站點數", COLOR_WARN),
        ]
        for idx, (key, label, color) in enumerate(kpi_defs):
            kpi_frame.columnconfigure(idx, weight=1, uniform="kpi")
            card = ttk.Frame(kpi_frame, style="Card.TFrame", padding=(12, 8))
            card.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 8, 0))
            ttk.Label(card, text=label, style="CardTitle.TLabel").pack(anchor="w")
            var = tk.StringVar(value="-")
            self.kpi_vars[key] = var
            lbl = ttk.Label(card, textvariable=var, style="CardValue.TLabel")
            lbl.configure(foreground=color)
            lbl.pack(anchor="w", pady=(2, 0))

        # Treeview Table
        table_card = ttk.Frame(self.tab_query, style="Card.TFrame", padding=6)
        table_card.grid(row=2, column=0, sticky="nsew")
        table_card.columnconfigure(0, weight=1)
        table_card.rowconfigure(0, weight=1)

        self.table_cols = [
            ("sno", "站號", 95, "center"),
            ("sarea", "區域", 100, "center"),
            ("sna_clean", "站名", 240, "w"),
            ("ar", "地址", 240, "w"),
            ("Quantity", "總車柱", 75, "e"),
            ("available_rent_bikes", "可借", 70, "e"),
            ("available_return_bikes", "可還", 70, "e"),
            ("rent_ratio", "可借率%", 80, "e"),
            ("mday", "站點更新時間", 150, "center"),
        ]
        col_ids = [c[0] for c in self.table_cols]
        self.tree = ttk.Treeview(table_card, columns=col_ids, show="headings", selectmode="browse")
        for col_id, heading, width, anchor in self.table_cols:
            self.tree.heading(col_id, text=heading, command=lambda c=col_id: self._sort_table(c))
            self.tree.column(col_id, width=width, minwidth=60, anchor=anchor)

        self.tree.tag_configure("no_rent", background=COLOR_DANGER_BG)
        self.tree.tag_configure("no_return", background=COLOR_WARN_BG)
        self.tree.tag_configure("odd", background="#f8fafc")

        vsb = ttk.Scrollbar(table_card, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(table_card, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        self.tree.bind("<Double-1>", lambda _e: self._open_selected_trend())

    # ------------------------------------------------------------------
    # Tab 2: 站點時間趨勢
    # ------------------------------------------------------------------
    def _build_trend_tab(self) -> None:
        self.tab_trend.columnconfigure(0, weight=1)
        self.tab_trend.rowconfigure(2, weight=1)

        ctrl = ttk.Frame(self.tab_trend, style="Card.TFrame", padding=(12, 10))
        ctrl.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        self.t_area_var = tk.StringVar(value=AREA_ALL)
        self.t_station_var = tk.StringVar()
        self.t_range_var = tk.StringVar(value="全部時間")

        ttk.Label(ctrl, text="區域：", style="FilterLabel.TLabel").grid(row=0, column=0, sticky="w")
        self.t_area_cb = ttk.Combobox(ctrl, textvariable=self.t_area_var, state="readonly", width=15)
        self.t_area_cb.grid(row=0, column=1, padx=(4, 14), sticky="w")
        self.t_area_cb.bind("<<ComboboxSelected>>", lambda _e: self._refresh_trend_station_list())

        ttk.Label(ctrl, text="站點：", style="FilterLabel.TLabel").grid(row=0, column=2, sticky="w")
        self.t_station_cb = ttk.Combobox(ctrl, textvariable=self.t_station_var, state="readonly", width=40)
        self.t_station_cb.grid(row=0, column=3, padx=(4, 14), sticky="ew")
        self.t_station_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_trend_station_selected())

        ttk.Label(ctrl, text="時間範圍：", style="FilterLabel.TLabel").grid(row=0, column=4, sticky="w")
        self.t_range_cb = ttk.Combobox(
            ctrl,
            textvariable=self.t_range_var,
            state="readonly",
            width=14,
            values=list(RANGE_OPTIONS.keys()),
        )
        self.t_range_cb.grid(row=0, column=5, padx=(4, 0), sticky="w")
        self.t_range_cb.bind("<<ComboboxSelected>>", lambda _e: self._render_trend_chart())

        ctrl.columnconfigure(3, weight=1)

        # Station summary strip
        self.trend_info_var = tk.StringVar(value="請選擇站點以檢視時間趨勢。")
        info_card = ttk.Frame(self.tab_trend, style="Card.TFrame", padding=(12, 8))
        info_card.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(info_card, textvariable=self.trend_info_var, style="FilterLabel.TLabel").pack(anchor="w")

        # Matplotlib Figure
        chart_card = ttk.Frame(self.tab_trend, style="Card.TFrame", padding=6)
        chart_card.grid(row=2, column=0, sticky="nsew")
        chart_card.columnconfigure(0, weight=1)
        chart_card.rowconfigure(0, weight=1)

        self.trend_fig = Figure(figsize=(9, 5.2), dpi=100, facecolor="#ffffff")
        self.trend_canvas = FigureCanvasTkAgg(self.trend_fig, master=chart_card)
        self.trend_canvas.get_tk_widget().grid(row=0, column=0, sticky="nsew")

        toolbar_frame = ttk.Frame(chart_card, style="Card.TFrame")
        toolbar_frame.grid(row=1, column=0, sticky="ew")
        self.trend_toolbar = NavigationToolbar2Tk(self.trend_canvas, toolbar_frame)
        self.trend_toolbar.update()

    # ------------------------------------------------------------------
    # Tab 3: 區域統計圖表
    # ------------------------------------------------------------------
    def _build_area_tab(self) -> None:
        self.tab_area.columnconfigure(0, weight=1)
        self.tab_area.rowconfigure(1, weight=1)

        ctrl = ttk.Frame(self.tab_area, style="Card.TFrame", padding=(12, 10))
        ctrl.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        self.a_snapshot_var = tk.StringVar()
        self.a_trend_area_var = tk.StringVar(value=AREA_ALL)

        ttk.Label(ctrl, text="快照時間（長條圖）：", style="FilterLabel.TLabel").grid(row=0, column=0, sticky="w")
        self.a_snapshot_cb = ttk.Combobox(ctrl, textvariable=self.a_snapshot_var, state="readonly", width=21)
        self.a_snapshot_cb.grid(row=0, column=1, padx=(4, 16), sticky="w")
        self.a_snapshot_cb.bind("<<ComboboxSelected>>", lambda _e: self._render_area_chart())

        ttk.Label(ctrl, text="趨勢圖區域：", style="FilterLabel.TLabel").grid(row=0, column=2, sticky="w")
        self.a_trend_area_cb = ttk.Combobox(ctrl, textvariable=self.a_trend_area_var, state="readonly", width=16)
        self.a_trend_area_cb.grid(row=0, column=3, padx=(4, 16), sticky="w")
        self.a_trend_area_cb.bind("<<ComboboxSelected>>", lambda _e: self._render_area_chart())

        ttk.Button(ctrl, text="更新圖表", style="Primary.TButton", command=self._render_area_chart).grid(
            row=0, column=4, sticky="w"
        )
        ctrl.columnconfigure(5, weight=1)

        chart_card = ttk.Frame(self.tab_area, style="Card.TFrame", padding=6)
        chart_card.grid(row=1, column=0, sticky="nsew")
        chart_card.columnconfigure(0, weight=1)
        chart_card.rowconfigure(0, weight=1)

        self.area_fig = Figure(figsize=(10, 6), dpi=100, facecolor="#ffffff")
        self.area_canvas = FigureCanvasTkAgg(self.area_fig, master=chart_card)
        self.area_canvas.get_tk_widget().grid(row=0, column=0, sticky="nsew")

        toolbar_frame = ttk.Frame(chart_card, style="Card.TFrame")
        toolbar_frame.grid(row=1, column=0, sticky="ew")
        self.area_toolbar = NavigationToolbar2Tk(self.area_canvas, toolbar_frame)
        self.area_toolbar.update()

    # ------------------------------------------------------------------
    # Database loading & refreshing
    # ------------------------------------------------------------------
    def _choose_db(self) -> None:
        selected = filedialog.askopenfilename(
            title="選擇 YouBike SQLite 資料庫",
            initialdir=str(self.db_path.parent if self.db_path else APP_DIR),
            filetypes=[("SQLite 資料庫", "*.db *.sqlite *.sqlite3"), ("所有檔案", "*.*")],
        )
        if selected:
            self._load_database(Path(selected), silent_if_missing=False)

    def _refresh_db(self) -> None:
        self._load_database(self.db_path, silent_if_missing=False)

    def _load_database(self, path: Path, silent_if_missing: bool = False) -> None:
        try:
            new_db = UbikeDatabase(path)
        except Exception as exc:
            if not silent_if_missing:
                messagebox.showerror("載入資料庫失敗", str(exc))
            self.header_sub_var.set(f"未載入：{path.name}")
            self.status_var.set(f"載入失敗：{exc}")
            return

        if self.db is not None:
            self.db.close()
        self.db = new_db
        self.db_path = new_db.db_path
        self._snapshot_cache_key = None

        meta = new_db.meta
        total_rows = meta.get("total_rows", 0) or 0
        station_count = meta.get("station_count", 0) or 0
        snapshot_count = meta.get("snapshot_count", 0) or 0
        min_time = meta.get("min_time") or "-"
        max_time = meta.get("max_time") or "-"

        self.header_sub_var.set(
            f"檔案：{self.db_path.name}（唯讀模式） ｜ 總筆數：{total_rows:,} ｜ "
            f"站點：{station_count:,} ｜ 快照：{snapshot_count:,} ｜ 時間範圍：{min_time} ~ {max_time}"
        )

        area_values = [AREA_ALL] + new_db.areas
        self.q_area_cb["values"] = area_values
        if self.q_area_var.get() not in area_values:
            self.q_area_var.set(AREA_ALL)

        self.t_area_cb["values"] = area_values
        if self.t_area_var.get() not in area_values:
            self.t_area_var.set(AREA_ALL)

        self.a_trend_area_cb["values"] = area_values
        if self.a_trend_area_var.get() not in area_values:
            self.a_trend_area_var.set(AREA_ALL)

        self.q_snapshot_cb["values"] = new_db.snapshots
        self.a_snapshot_cb["values"] = new_db.snapshots
        if new_db.snapshots:
            latest = new_db.snapshots[0]
            if self.q_snapshot_var.get() not in new_db.snapshots:
                self.q_snapshot_var.set(latest)
            if self.a_snapshot_var.get() not in new_db.snapshots:
                self.a_snapshot_var.set(latest)

        self._apply_query_filters(reload_snapshot=True)
        self._refresh_trend_station_list(preserve_sno=self._selected_sno)
        self._render_area_chart()
        self.status_var.set(f"已載入 {self.db_path.name}（{total_rows:,} 筆資料）")

    # ------------------------------------------------------------------
    # Query tab logic
    # ------------------------------------------------------------------
    def _reset_query_filters(self) -> None:
        self.q_area_var.set(AREA_ALL)
        self.q_status_var.set(STATUS_ALL)
        self.q_keyword_var.set("")
        if self.db and self.db.snapshots:
            self.q_snapshot_var.set(self.db.snapshots[0])
        self._apply_query_filters(reload_snapshot=True)

    def _apply_query_filters(self, reload_snapshot: bool = False) -> None:
        if self.db is None:
            return
        snapshot = self.q_snapshot_var.get()
        if not snapshot:
            return

        if reload_snapshot or self._snapshot_cache_key != snapshot:
            rows = self.db.query_snapshot(snapshot)
            for r in rows:
                r["sna_clean"] = clean_station_name(r.get("sna"))
                r["rent_ratio"] = round(calc_ratio(r["available_rent_bikes"], r["Quantity"]), 1)
            self._snapshot_rows = rows
            self._snapshot_cache_key = snapshot

        area = self.q_area_var.get()
        status = self.q_status_var.get()
        keyword = self.q_keyword_var.get().strip().lower()

        filtered: list[dict[str, Any]] = []
        for r in self._snapshot_rows:
            if area != AREA_ALL and r["sarea"] != area:
                continue
            if status == STATUS_NO_RENT and r["available_rent_bikes"] != 0:
                continue
            if status == STATUS_NO_RETURN and r["available_return_bikes"] != 0:
                continue
            if status == STATUS_LOW_RENT and r["available_rent_bikes"] > 2:
                continue
            if status == STATUS_LOW_RETURN and r["available_return_bikes"] > 2:
                continue
            if keyword:
                haystack = f"{r['sno']} {r['sna_clean']} {r['sarea']} {r['ar']}".lower()
                if keyword not in haystack:
                    continue
            filtered.append(r)

        self._filtered_rows = filtered
        self._sort_filtered_rows()
        self._populate_tree()
        self._update_kpis()

    def _sort_table(self, col_id: str) -> None:
        if self._sort_col == col_id:
            self._sort_reverse = not self._sort_reverse
        else:
            self._sort_col = col_id
            self._sort_reverse = col_id in ("Quantity", "available_rent_bikes", "available_return_bikes", "rent_ratio")
        self._sort_filtered_rows()
        self._populate_tree()

    def _sort_filtered_rows(self) -> None:
        col = self._sort_col
        numeric_cols = {"Quantity", "available_rent_bikes", "available_return_bikes", "rent_ratio"}
        if col in numeric_cols:
            key_fn = lambda r: (r.get(col) is None, r.get(col) or 0)
        else:
            key_fn = lambda r: str(r.get(col) or "")
        self._filtered_rows.sort(key=key_fn, reverse=self._sort_reverse)

        for col_id, heading, _, _ in self.table_cols:
            arrow = ""
            if col_id == self._sort_col:
                arrow = " ▼" if self._sort_reverse else " ▲"
            self.tree.heading(col_id, text=f"{heading}{arrow}")

    def _populate_tree(self) -> None:
        self.tree.delete(*self.tree.get_children())
        for idx, r in enumerate(self._filtered_rows):
            tags = []
            if r["available_rent_bikes"] == 0:
                tags.append("no_rent")
            elif r["available_return_bikes"] == 0:
                tags.append("no_return")
            elif idx % 2 == 1:
                tags.append("odd")

            self.tree.insert(
                "",
                "end",
                iid=r["sno"],
                values=(
                    r["sno"],
                    r["sarea"],
                    r["sna_clean"],
                    r["ar"],
                    r["Quantity"],
                    r["available_rent_bikes"],
                    r["available_return_bikes"],
                    f"{r['rent_ratio']:.1f}%",
                    r["mday"],
                ),
                tags=tuple(tags),
            )

    def _update_kpis(self) -> None:
        rows = self._filtered_rows
        stations = len(rows)
        capacity = sum(r["Quantity"] for r in rows)
        rent = sum(r["available_rent_bikes"] for r in rows)
        ret = sum(r["available_return_bikes"] for r in rows)
        zero_rent = sum(1 for r in rows if r["available_rent_bikes"] == 0)
        zero_ret = sum(1 for r in rows if r["available_return_bikes"] == 0)

        self.kpi_vars["stations"].set(f"{stations:,}")
        self.kpi_vars["capacity"].set(f"{capacity:,}")
        self.kpi_vars["rent"].set(f"{rent:,}")
        self.kpi_vars["ret"].set(f"{ret:,}")
        self.kpi_vars["zero_rent"].set(f"{zero_rent:,}")
        self.kpi_vars["zero_ret"].set(f"{zero_ret:,}")

        self.status_var.set(
            f"快照 {self.q_snapshot_var.get()} ｜ 顯示 {stations:,} / {len(self._snapshot_rows):,} 個站點"
        )

    def _export_csv(self) -> None:
        if not self._filtered_rows:
            messagebox.showinfo("匯出 CSV", "目前沒有可匯出的資料。")
            return
        snap_tag = self.q_snapshot_var.get().replace(":", "").replace(" ", "_")
        out_path = filedialog.asksaveasfilename(
            title="匯出查詢結果為 CSV",
            defaultextension=".csv",
            initialfile=f"ubike_{snap_tag}.csv",
            filetypes=[("CSV 檔案", "*.csv"), ("所有檔案", "*.*")],
        )
        if not out_path:
            return
        try:
            with open(out_path, "w", encoding="utf-8-sig", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(
                    ["站號", "區域", "站名", "地址", "總車柱", "可借", "可還", "可借率(%)", "站點更新時間", "快照時間"]
                )
                for r in self._filtered_rows:
                    writer.writerow(
                        [
                            r["sno"],
                            r["sarea"],
                            r["sna_clean"],
                            r["ar"],
                            r["Quantity"],
                            r["available_rent_bikes"],
                            r["available_return_bikes"],
                            f"{r['rent_ratio']:.1f}",
                            r["mday"],
                            r["updateTime"],
                        ]
                    )
            messagebox.showinfo("匯出完成", f"已匯出 {len(self._filtered_rows):,} 筆資料至：\n{out_path}")
        except Exception as exc:
            messagebox.showerror("匯出失敗", str(exc))

    def _open_selected_trend(self) -> None:
        selected = self.tree.selection()
        if not selected:
            messagebox.showinfo("查看趨勢", "請先在表格中點選一個站點（或雙擊該列）。")
            return
        sno = selected[0]
        row = next((r for r in self._filtered_rows if r["sno"] == sno), None)
        if row:
            self.t_area_var.set(row["sarea"])
        self._refresh_trend_station_list(preserve_sno=sno)
        self.notebook.select(self.tab_trend)

    # ------------------------------------------------------------------
    # Trend tab logic
    # ------------------------------------------------------------------
    def _refresh_trend_station_list(self, preserve_sno: str | None = None) -> None:
        if self.db is None:
            return
        stations = self.db.list_stations(self.t_area_var.get())
        self._station_lookup = {}
        labels = []
        selected_label = None

        for st in stations:
            label = f"{st['sno']} | {clean_station_name(st['sna'])}（{st['sarea']}）"
            self._station_lookup[label] = st["sno"]
            labels.append(label)
            if preserve_sno and st["sno"] == preserve_sno:
                selected_label = label

        self.t_station_cb["values"] = labels
        if selected_label:
            self.t_station_var.set(selected_label)
            self._selected_sno = preserve_sno
        elif labels:
            self.t_station_var.set(labels[0])
            self._selected_sno = self._station_lookup[labels[0]]
        else:
            self.t_station_var.set("")
            self._selected_sno = None

        self._render_trend_chart()

    def _on_trend_station_selected(self) -> None:
        label = self.t_station_var.get()
        self._selected_sno = self._station_lookup.get(label)
        self._render_trend_chart()

    def _render_trend_chart(self) -> None:
        self.trend_fig.clear()
        if self.db is None or not self._selected_sno:
            ax = self.trend_fig.add_subplot(111)
            ax.text(0.5, 0.5, "尚無站點資料", ha="center", va="center", fontsize=12, color=COLOR_MUTED)
            ax.axis("off")
            self.trend_canvas.draw_idle()
            return

        delta = RANGE_OPTIONS.get(self.t_range_var.get())
        start_time = None
        if delta is not None and self.db.meta.get("max_time"):
            max_dt = parse_dt(self.db.meta["max_time"])
            start_time = (max_dt - delta).strftime("%Y-%m-%d %H:%M:%S")

        rows = self.db.query_station_series(self._selected_sno, start_time=start_time)
        if not rows:
            ax = self.trend_fig.add_subplot(111)
            ax.text(0.5, 0.5, "此時間範圍內無資料", ha="center", va="center", fontsize=12, color=COLOR_MUTED)
            ax.axis("off")
            self.trend_info_var.set("此時間範圍內無資料。")
            self.trend_canvas.draw_idle()
            return

        times = [parse_dt(r["updateTime"]) for r in rows]
        rent = [r["available_rent_bikes"] for r in rows]
        ret = [r["available_return_bikes"] for r in rows]
        qty = [r["Quantity"] for r in rows]
        ratios = [calc_ratio(a, q) for a, q in zip(rent, qty)]

        last = rows[-1]
        zero_rent_cnt = sum(1 for v in rent if v == 0)
        zero_ret_cnt = sum(1 for v in ret if v == 0)
        avg_rent = sum(rent) / len(rent)
        avg_ret = sum(ret) / len(ret)
        station_title = clean_station_name(last["sna"])

        self.trend_info_var.set(
            f"站點：{station_title}（{last['sno']}）｜ 區域：{last['sarea']} ｜ 地址：{last['ar']} ｜ "
            f"總車柱：{last['Quantity']} ｜ 資料點：{len(rows)} 筆\n"
            f"可借：最小 {min(rent)} / 平均 {avg_rent:.1f} / 最大 {max(rent)}（無車 {zero_rent_cnt} 次）  ｜  "
            f"可還：最小 {min(ret)} / 平均 {avg_ret:.1f} / 最大 {max(ret)}（滿位 {zero_ret_cnt} 次）"
        )

        gs = self.trend_fig.add_gridspec(2, 1, height_ratios=[2.4, 1.0], hspace=0.32)
        ax1 = self.trend_fig.add_subplot(gs[0])
        ax2 = self.trend_fig.add_subplot(gs[1], sharex=ax1)

        ax1.plot(times, rent, color=COLOR_PRIMARY, linewidth=2.2, marker="o", markersize=3, label="可借車輛")
        ax1.plot(times, ret, color=COLOR_RETURN, linewidth=2.0, marker="s", markersize=2.5, label="可還空位")
        ax1.plot(times, qty, color=COLOR_CAPACITY, linewidth=1.3, linestyle="--", label="總車柱數")
        ax1.set_title(f"{station_title}（{last['sno']}）車輛數變化", fontsize=12, fontweight="bold", pad=22)
        ax1.set_ylabel("數量（輛 / 位）")
        ax1.grid(True, linestyle=":", alpha=0.6)
        ax1.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=3, frameon=False, fontsize=9)
        ax1.set_ylim(bottom=-0.5)

        ax2.fill_between(times, ratios, color=COLOR_PRIMARY, alpha=0.2)
        ax2.plot(times, ratios, color=COLOR_PRIMARY, linewidth=1.6)
        ax2.set_ylabel("可借率 (%)")
        ax2.set_ylim(-2, 105)
        ax2.grid(True, linestyle=":", alpha=0.6)
        ax2.set_xlabel("快照時間", labelpad=6)

        ax2.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d %H:%M"))
        self.trend_fig.autofmt_xdate(rotation=15)
        self.trend_fig.subplots_adjust(left=0.07, right=0.97, top=0.87, bottom=0.20)
        self.trend_canvas.draw_idle()

    # ------------------------------------------------------------------
    # Area tab logic
    # ------------------------------------------------------------------
    def _render_area_chart(self) -> None:
        self.area_fig.clear()
        if self.db is None:
            return
        snapshot = self.a_snapshot_var.get()
        if not snapshot:
            return

        summary = self.db.query_area_summary(snapshot)
        trend_area = self.a_trend_area_var.get()
        trend = self.db.query_total_trend(trend_area)

        if not summary:
            ax = self.area_fig.add_subplot(111)
            ax.text(0.5, 0.5, "無區域統計資料", ha="center", va="center", fontsize=12, color=COLOR_MUTED)
            ax.axis("off")
            self.area_canvas.draw_idle()
            return

        gs = self.area_fig.add_gridspec(2, 2, height_ratios=[1.55, 1.0], hspace=0.42, wspace=0.30)
        ax_bar = self.area_fig.add_subplot(gs[0, 0])
        ax_ratio = self.area_fig.add_subplot(gs[0, 1])
        ax_line = self.area_fig.add_subplot(gs[1, :])

        # 反轉讓總容量最大排在最上方
        summary_rev = list(reversed(summary))
        names = [r["sarea"] for r in summary_rev]
        rents = [r["total_rent"] for r in summary_rev]
        rets = [r["total_return"] for r in summary_rev]
        caps = [r["total_capacity"] for r in summary_rev]
        ratios = [calc_ratio(r["total_rent"], r["total_capacity"]) for r in summary_rev]
        st_counts = [r["station_count"] for r in summary_rev]

        y = list(range(len(names)))
        ax_bar.barh(y, rents, color=COLOR_PRIMARY, label="可借車輛")
        ax_bar.barh(y, rets, left=rents, color=COLOR_RETURN, alpha=0.85, label="可還空位")
        ax_bar.set_yticks(y)
        ax_bar.set_yticklabels(names, fontsize=9)
        ax_bar.set_title(f"各區域可借 vs 可還（{snapshot}）", fontsize=11, fontweight="bold")
        ax_bar.set_xlabel("車輛／空位總數")
        ax_bar.grid(axis="x", linestyle=":", alpha=0.6)
        ax_bar.legend(loc="lower right", frameon=True, fontsize=8.5)

        colors = [COLOR_PRIMARY if rt >= 40 else (COLOR_WARN if rt >= 25 else COLOR_DANGER) for rt in ratios]
        bars = ax_ratio.barh(y, ratios, color=colors)
        ax_ratio.set_yticks(y)
        ax_ratio.set_yticklabels([f"{n} ({c}站)" for n, c in zip(names, st_counts)], fontsize=8.5)
        ax_ratio.set_title("各區域整體可借率 (%)", fontsize=11, fontweight="bold")
        ax_ratio.set_xlabel("可借車輛 / 總車柱 (%)")
        ax_ratio.set_xlim(0, max(max(ratios, default=0) * 1.18, 60))
        ax_ratio.grid(axis="x", linestyle=":", alpha=0.6)
        for bar, rt in zip(bars, ratios):
            ax_ratio.text(
                bar.get_width() + 1.0,
                bar.get_y() + bar.get_height() / 2,
                f"{rt:.1f}%",
                va="center",
                fontsize=8,
                color=COLOR_TEXT,
            )

        # Bottom line chart: overall or selected area trend
        if trend:
            t_times = [parse_dt(r["updateTime"]) for r in trend]
            t_rent = [r["total_rent"] for r in trend]
            t_ret = [r["total_return"] for r in trend]
            ax_line.plot(t_times, t_rent, color=COLOR_PRIMARY, linewidth=2.0, label="總可借車輛")
            ax_line.plot(t_times, t_ret, color=COLOR_RETURN, linewidth=2.0, label="總可還空位")
            ax_line.set_title(f"{trend_area} 總可借／可還時間趨勢", fontsize=11, fontweight="bold")
            ax_line.set_ylabel("總數量")
            ax_line.grid(True, linestyle=":", alpha=0.6)
            ax_line.legend(loc="center right", frameon=True, fontsize=8.5)
            ax_line.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d %H:%M"))
            for tick in ax_line.get_xticklabels():
                tick.set_rotation(15)
                tick.set_ha("right")

        self.area_fig.subplots_adjust(left=0.105, right=0.97, top=0.92, bottom=0.11)
        self.area_canvas.draw_idle()

    def _on_close(self) -> None:
        if self.db is not None:
            self.db.close()
        self.root.destroy()


def enable_windows_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def main() -> None:
    enable_windows_dpi_awareness()
    root = tk.Tk()
    UbikeViewerApp(root, DEFAULT_DB_PATH)
    root.mainloop()


if __name__ == "__main__":
    main()
