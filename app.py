"""
Kakeibo Calendar (家計簿カレンダー)
- Window: compact default size, centered on screen
- Layout: title / controls / calendar / monthly totals are centered
- Calendar: show only current-month days; larger cells & fonts
- Add dialog: switching to 収入 auto-selects カテゴリ=給料
- Colors: income=blue, expense=red
"""
from __future__ import annotations
import csv
import uuid
import calendar
from datetime import date, datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox

APP_TITLE = "家計簿カレンダー"
DATA_DIR = Path(__file__).parent / "data"
DATA_FILE = DATA_DIR / "kakeibo.csv"
CSV_HEADERS = ["id", "date", "type", "category", "amount", "memo"]

DEFAULT_CATEGORIES_IN = ["給料", "臨時収入", "お小遣い", "配当", "その他"]
DEFAULT_CATEGORIES_OUT = ["食費", "日用品", "交通", "交際費", "趣味", "美容", "住居", "水道光熱", "通信", "教育", "医療", "その他"]

BG_COLOR = "#e6f4f9"  # pastel blue
CARD_COLOR = "#ffffff"
ACCENT_COLOR = "#b3e5fc"
INCOME_COLOR = "#1e88e5"  # blue
EXPENSE_COLOR = "#e53935"  # red

class KakeiboApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        # --- Window size & center ---
        W, H = 860, 600
        self.geometry(f"{W}x{H}")
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        x, y = int((sw - W) / 2), int((sh - H) / 2)
        self.geometry(f"{W}x{H}+{x}+{y}")
        self.configure(bg=BG_COLOR)

        ensure_storage()
        self.records = load_records()

        self._build_ui()
        self.refresh_calendar()

    def _build_ui(self):
        style = ttk.Style()
        style.configure("TFrame", background=BG_COLOR)
        style.configure("TLabel", background=BG_COLOR)
        style.configure("Card.TFrame", background=CARD_COLOR, relief="ridge", borderwidth=2)
        style.configure("Title.TLabel", background=BG_COLOR, font=("Yu Gothic UI", 18, "bold"))

        # --- Title (centered) ---
        header = ttk.Label(self, text="家計簿カレンダー", style="Title.TLabel", anchor="center")
        header.pack(pady=(8, 2))

        # --- Month controls (centered) ---
        control_frame = ttk.Frame(self)
        control_frame.pack(pady=6)

        self.var_year = tk.IntVar(value=date.today().year)
        self.var_month = tk.IntVar(value=date.today().month)
        btn_prev = ttk.Button(control_frame, text="◀", command=self.prev_month)
        btn_prev.grid(row=0, column=0, padx=6)
        ttk.Label(control_frame, textvariable=self.var_year).grid(row=0, column=1)
        ttk.Label(control_frame, text="年").grid(row=0, column=2)
        ttk.Label(control_frame, textvariable=self.var_month).grid(row=0, column=3)
        ttk.Label(control_frame, text="月").grid(row=0, column=4)
        btn_next = ttk.Button(control_frame, text="▶", command=self.next_month)
        btn_next.grid(row=0, column=5, padx=6)
        ttk.Button(control_frame, text="追加", command=self.open_add_dialog).grid(row=0, column=6, padx=12)

        # --- Calendar container (centered) ---
        self.cal_container = ttk.Frame(self)
        self.cal_container.pack(padx=10, pady=8)

        self.cal_frame = ttk.Frame(self.cal_container, style="TFrame")
        self.cal_frame.grid(row=0, column=0)

        # --- Monthly totals (centered) ---
        self.status_lbl = ttk.Label(self, text="", font=("Yu Gothic UI", 12), anchor="center")
        self.status_lbl.pack(pady=(6, 8))

    def refresh_calendar(self):
        for w in self.cal_frame.winfo_children():
            w.destroy()

        y, m = self.var_year.get(), self.var_month.get()
        cal = calendar.Calendar(firstweekday=0)
        weeks = cal.monthdatescalendar(y, m)

        # Column/row sizes: make bigger cells
        for i in range(7):
            self.cal_frame.grid_columnconfigure(i, minsize=110, uniform="col")
        for r in range(len(weeks) + 1):
            self.cal_frame.grid_rowconfigure(r, minsize=86, uniform="row")

        # Header row
        for i, day_name in enumerate(["月", "火", "水", "木", "金", "土", "日"]):
            lbl = ttk.Label(self.cal_frame, text=day_name, anchor="center", font=("Yu Gothic UI", 11, "bold"))
            lbl.grid(row=0, column=i, padx=3, pady=3, sticky="nsew")

        # Day cells
        for r, week in enumerate(weeks, start=1):
            for c, d in enumerate(week):
                frame = ttk.Frame(self.cal_frame, style="Card.TFrame")
                frame.grid(row=r, column=c, padx=3, pady=3, sticky="nsew")

                # Skip non-current month cells: show as blank frame
                if d.month != m:
                    ttk.Label(frame, text="", background=CARD_COLOR).pack(padx=6, pady=6)
                    continue

                ttk.Label(frame, text=str(d.day), font=("Yu Gothic UI", 11, "bold"), background=CARD_COLOR).pack(anchor="nw", padx=6, pady=(4, 0))

                # Amounts: income (blue) and expense (red) on one line via two labels
                daily = [r for r in self.records if r["date"] == d.isoformat()]
                inc = sum(int(r["amount"]) for r in daily if r["type"] == "収入")
                out = sum(int(r["amount"]) for r in daily if r["type"] == "支出")
                if inc or out:
                    row = ttk.Frame(frame, style="Card.TFrame")
                    row.pack(anchor="w", padx=8, pady=(4, 2))
                    if inc:
                        ttk.Label(row, text=f"+{inc:,}", foreground=INCOME_COLOR, background=CARD_COLOR, font=("Yu Gothic UI", 10, "bold")).pack(side="left")
                    if inc and out:
                        ttk.Label(row, text="  /  ", background=CARD_COLOR).pack(side="left")
                    if out:
                        ttk.Label(row, text=f"-{out:,}", foreground=EXPENSE_COLOR, background=CARD_COLOR, font=("Yu Gothic UI", 10, "bold")).pack(side="left")

        # Monthly totals
        inc_month = sum(int(r["amount"]) for r in self.records if r["type"] == "収入" and r["date"].startswith(f"{y}-{m:02d}"))
        out_month = sum(int(r["amount"]) for r in self.records if r["type"] == "支出" and r["date"].startswith(f"{y}-{m:02d}"))
        bal = inc_month - out_month
        self.status_lbl.configure(text=f"今月の収入: ¥{inc_month:,}    支出: ¥{out_month:,}    残高: ¥{bal:,}")

    def prev_month(self):
        m, y = self.var_month.get(), self.var_year.get()
        if m == 1:
            self.var_month.set(12)
            self.var_year.set(y - 1)
        else:
            self.var_month.set(m - 1)
        self.refresh_calendar()

    def next_month(self):
        m, y = self.var_month.get(), self.var_year.get()
        if m == 12:
            self.var_month.set(1)
            self.var_year.set(y + 1)
        else:
            self.var_month.set(m + 1)
        self.refresh_calendar()

    def open_add_dialog(self):
        win = tk.Toplevel(self)
        win.title("新規追加")
        win.geometry("380x340")
        # Center the dialog relative to main window
        self.update_idletasks()
        x = self.winfo_x() + (self.winfo_width() - 380) // 2
        y = self.winfo_y() + (self.winfo_height() - 340) // 2
        win.geometry(f"380x340+{x}+{y}")
        win.configure(bg=BG_COLOR)

        ttk.Label(win, text="日付 (YYYY-MM-DD)", background=BG_COLOR).pack(pady=(10, 4))
        v_date = tk.StringVar(value=date.today().isoformat())
        ttk.Entry(win, textvariable=v_date).pack()

        ttk.Label(win, text="種別", background=BG_COLOR).pack(pady=(10, 4))
        v_type = tk.StringVar(value="支出")

        v_cat = tk.StringVar()
        cb = ttk.Combobox(win, textvariable=v_cat, values=DEFAULT_CATEGORIES_OUT, state="readonly")

        def sync_cat():
            if v_type.get() == "収入":
                cb["values"] = DEFAULT_CATEGORIES_IN
                cb.set("給料")
            else:
                cb["values"] = DEFAULT_CATEGORIES_OUT
                cb.set(DEFAULT_CATEGORIES_OUT[0])

        ttk.Radiobutton(win, text="支出", variable=v_type, value="支出", command=sync_cat).pack()
        ttk.Radiobutton(win, text="収入", variable=v_type, value="収入", command=sync_cat).pack()

        ttk.Label(win, text="カテゴリ", background=BG_COLOR).pack(pady=(10, 4))
        cb.set(DEFAULT_CATEGORIES_OUT[0])
        cb.pack()

        ttk.Label(win, text="金額 (¥)", background=BG_COLOR).pack(pady=(10, 4))
        v_amt = tk.StringVar()
        ttk.Entry(win, textvariable=v_amt).pack()

        ttk.Label(win, text="メモ", background=BG_COLOR).pack(pady=(10, 4))
        v_memo = tk.StringVar()
        ttk.Entry(win, textvariable=v_memo).pack()

        def add():
            d, t, c, a, m_ = v_date.get().strip(), v_type.get(), v_cat.get().strip(), v_amt.get().strip(), v_memo.get().strip()
            if not valid_date(d):
                messagebox.showerror("エラー", "日付形式が不正です。")
                return
            try:
                amount = int(a)
            except ValueError:
                messagebox.showerror("エラー", "金額は整数で入力してください。")
                return
            rec = {"id": uuid.uuid4().hex, "date": d, "type": t, "category": c or "その他", "amount": str(amount), "memo": m_}
            append_record(rec)
            self.records.append(rec)
            self.refresh_calendar()
            win.destroy()

        ttk.Button(win, text="追加", command=add).pack(pady=12)

# ---------- Storage helpers ----------
def ensure_storage():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not DATA_FILE.exists():
        with open(DATA_FILE, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(CSV_HEADERS)

def load_records() -> list[dict]:
    recs = []
    if not DATA_FILE.exists():
        return recs
    with open(DATA_FILE, newline="", encoding="utf-8") as f:
        r = csv.DictReader(f)
        for row in r:
            if set(row.keys()) >= set(CSV_HEADERS):
                recs.append({k: row[k] for k in CSV_HEADERS})
    return recs

def append_record(rec: dict):
    with open(DATA_FILE, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_HEADERS)
        w.writerow(rec)

def valid_date(s: str) -> bool:
    try:
        datetime.strptime(s, "%Y-%m-%d")
        return True
    except Exception:
        return False

if __name__ == "__main__":
    app = KakeiboApp()
    app.mainloop()