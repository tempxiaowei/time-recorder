# -*- coding: utf-8 -*-
"""
时间记录器
- 定时（间隔 / 指定时刻）弹出窗口问「你在做什么？」
- 可切换为记录「问题/想法」
- 按天保存为 JSONL，可随时回顾某年某月某日的全部记录

依赖：仅 Python 标准库（tkinter），无需安装任何第三方包。
"""

import os
import sys
import json
import ctypes
import datetime
import subprocess
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog


# ============================ 基础路径 / 配置 ============================

# BASE_DIR = Path(__file__).resolve().parent

if getattr(sys, "frozen", False):
    # 已打包成 exe：以 exe 所在目录为基准
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    # 直接运行 .py 源码
    BASE_DIR = Path(__file__).resolve().parent
	
DATA_DIR = BASE_DIR / "data"
CONFIG_PATH = BASE_DIR / "config.json"

DEFAULT_CONFIG = {
    "interval_minutes": 30,       # 每隔多少分钟提醒一次（fixed_times 为空时生效）
    "active_start": "09:00",      # 生效时段开始
    "active_end": "22:00",        # 生效时段结束
    "auto_close_seconds": 0,      # 弹窗自动关闭秒数，0 表示不自动关闭
    "fixed_times": [],            # 指定时刻列表，例如 ["09:30","11:00","14:30"]；非空时忽略 interval
}

FONT = ("Microsoft YaHei UI", 10)
FONT_BOLD = ("Microsoft YaHei UI", 10, "bold")
FONT_TITLE = ("Microsoft YaHei UI", 13, "bold")
FONT_INPUT = ("Microsoft YaHei UI", 11)


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg.update(json.load(f))
        except Exception as e:
            print("配置文件读取失败，使用默认配置：", e)
    else:
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
    return cfg


# ============================ 数据存取 ============================

def entry_path(day: datetime.date) -> Path:
    return DATA_DIR / f"{day.strftime('%Y-%m-%d')}.jsonl"


def save_entry(ts: datetime.datetime, kind: str, content: str):
    """kind: 'log' 日志 / 'idea' 想法或问题"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    rec = {
        "ts": ts.isoformat(timespec="seconds"),
        "type": kind,
        "content": content,
    }
    with open(entry_path(ts.date()), "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def load_entries(day: datetime.date):
    p = entry_path(day)
    items = []
    if not p.exists():
        return items
    try:
        with open(p, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    items.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    except Exception:
        pass
    items.sort(key=lambda x: x.get("ts", ""))
    return items


def fmt_time(ts: str) -> str:
    try:
        return datetime.datetime.fromisoformat(ts).strftime("%H:%M")
    except Exception:
        return "--:--"


# ============================ 时间计算 ============================

def parse_hm(s):
    try:
        h, m = str(s).split(":")
        return int(h), int(m)
    except Exception:
        return 0, 0


def compute_next_fire(cfg, now: datetime.datetime) -> datetime.datetime:
    """计算下一次提醒时间"""
    fixed = cfg.get("fixed_times") or []
    if fixed:
        times = sorted(fixed, key=lambda x: parse_hm(x))
        cur = now
        for _ in range(370):
            for hm in times:
                h, m = parse_hm(hm)
                t = cur.replace(hour=h, minute=m, second=0, microsecond=0)
                if t > now:
                    return t
            cur = (cur + datetime.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return now + datetime.timedelta(minutes=30)

    try:
        interval = max(1, int(cfg.get("interval_minutes", 30)))
    except Exception:
        interval = 30
    sh, sm = parse_hm(cfg.get("active_start", "00:00"))
    eh, em = parse_hm(cfg.get("active_end", "23:59"))

    cur = now
    for _ in range(370):
        ds = cur.replace(hour=sh, minute=sm, second=0, microsecond=0)
        de = cur.replace(hour=eh, minute=em, second=0, microsecond=0)
        if de <= ds:
            de = de + datetime.timedelta(days=1)
        t = ds
        while t <= de:
            if t > now:
                return t
            t += datetime.timedelta(minutes=interval)
        cur = (cur + datetime.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return now + datetime.timedelta(minutes=interval)


# ============================ 窗口置顶抢焦点 ============================

def force_foreground(win):
    """尽量把窗口提到最前并抢到键盘焦点"""
    try:
        win.attributes("-topmost", True)
        win.lift()
        win.update_idletasks()
        win.update()
    except tk.TclError:
        return

    if sys.platform != "win32":
        try:
            win.focus_force()
        except Exception:
            pass
        return

    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        fg = user32.GetForegroundWindow()
        cur_tid = kernel32.GetCurrentThreadId()
        fg_tid = user32.GetWindowThreadProcessId(fg, None)
        if fg_tid and fg_tid != cur_tid:
            user32.AttachThreadInput(fg_tid, cur_tid, True)
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
            user32.SetFocus(hwnd)
            user32.AttachThreadInput(fg_tid, cur_tid, False)
        else:
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
            user32.SetFocus(hwnd)
    except Exception:
        pass


# ============================ 记录弹窗 ============================

class PromptWindow:
    def __init__(self, app, kind="log"):
        self.app = app
        self.mode = kind          # log / idea
        self.alive = True

        self.win = tk.Toplevel(app.root)
        self.win.title("你在做什么？")
        self.win.resizable(False, False)
        self.win.attributes("-topmost", True)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        # === 新增：设置弹窗的图标 ===
        try:
            self.win.iconbitmap(app._res_path("app.ico"))
        except Exception:
            pass
        # ==========================

        self._center(580, 330)

        frm = ttk.Frame(self.win, padding=14)
        frm.pack(fill="both", expand=True)

        self.title_var = tk.StringVar()
        self.mode_var = tk.StringVar()
        ttk.Label(frm, textvariable=self.title_var, font=FONT_TITLE).pack(anchor="w")
        ttk.Label(frm, textvariable=self.mode_var, font=("Microsoft YaHei UI", 9),
                  foreground="#888888").pack(anchor="w", pady=(3, 9))

        self.text = tk.Text(frm, height=6, wrap="word", font=FONT_INPUT, undo=True)
        self.text.pack(fill="both", expand=True)

        self.text.bind("<Control-Return>", self._on_ctrl_enter)
        self.win.bind("<Escape>", lambda e: self.close())

        btns = ttk.Frame(frm)
        btns.pack(fill="x", pady=(10, 0))

        self.switch_btn = ttk.Button(btns, text="", command=self.toggle_mode)
        self.switch_btn.pack(side="left")
        ttk.Button(btns, text="关闭 (Esc)", command=self.close).pack(side="right")
        ttk.Button(btns, text="提交 (Ctrl+Enter)", command=self.submit).pack(side="right", padx=(0, 8))

        self._update_texts()

        # 自动关闭（可选）
        self.auto_id = None
        try:
            sec = int(app.cfg.get("auto_close_seconds", 0) or 0)
        except Exception:
            sec = 0
        if sec > 0:
            self.auto_id = self.win.after(sec * 1000, self._auto_close)

        self.win.after(60, self._focus)

    # ---------- 界面 ----------
    def _center(self, w, h):
        self.win.update_idletasks()
        sw = self.win.winfo_screenwidth()
        sh = self.win.winfo_screenheight()
        x = max(0, (sw - w) // 2)
        y = max(0, int(sh * 0.28))
        self.win.geometry(f"{w}x{h}+{x}+{y}")

    def _update_texts(self):
        now = datetime.datetime.now().strftime("%H:%M")
        self.title_var.set(f"你在做什么？   {now}")
        if self.mode == "log":
            self.mode_var.set("当前记录类型：日志")
            self.switch_btn.config(text="记录问题 / 想法")
        else:
            self.mode_var.set("当前记录类型：问题 / 想法")
            self.switch_btn.config(text="改为记录日志")

    def _focus(self):
        try:
            self.win.lift()
            self.win.focus_force()
            self.text.focus_set()
        except Exception:
            pass
        force_foreground(self.win)
        try:
            self.text.focus_set()
        except Exception:
            pass

    def to_front(self):
        if self.alive:
            force_foreground(self.win)
            try:
                self.text.focus_set()
            except Exception:
                pass

    # ---------- 操作 ----------
    def toggle_mode(self):
        self.mode = "idea" if self.mode == "log" else "log"
        self._update_texts()
        try:
            self.text.focus_set()
        except Exception:
            pass

    def _on_ctrl_enter(self, event):
        self.submit()
        return "break"

    def submit(self):
        content = self.text.get("1.0", "end").strip()
        if not content:
            if messagebox.askyesno("内容为空", "没有填写内容，要关闭窗口吗？", parent=self.win):
                self.close(confirm=False)
            return
        save_entry(datetime.datetime.now(), self.mode, content)
        self.close(confirm=False)

    def _auto_close(self):
        if not self.alive:
            return
        content = self.text.get("1.0", "end").strip()
        if content:
            save_entry(datetime.datetime.now(), self.mode, content)
        self.close(confirm=False)

    def close(self, confirm=True):
        if not self.alive:
            return
        if confirm:
            content = self.text.get("1.0", "end").strip()
            if content and not messagebox.askyesno(
                    "放弃内容？", "输入的内容尚未保存，确定关闭吗？", parent=self.win):
                return
        self.alive = False
        try:
            if self.auto_id:
                self.win.after_cancel(self.auto_id)
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass
        if self.app.popup is self:
            self.app.popup = None
        self.app.refresh_labels()


# ============================ 回顾窗口 ============================

class ReviewWindow:
    def __init__(self, app, date=None):
        self.app = app
        self.win = tk.Toplevel(app.root)
        self.win.title("回顾")
        self.win.geometry("740x580")
        self.win.minsize(560, 400)
        # === 新增：设置回顾窗口的图标 ===
        try:
            self.win.iconbitmap(app._res_path("app.ico"))
        except Exception:
            pass
        # ==========================
        self.date_var = tk.StringVar(value=(date or datetime.date.today()).strftime("%Y-%m-%d"))
        self.filter_var = tk.StringVar(value="全部")

        top = ttk.Frame(self.win, padding=10)
        top.pack(fill="x")

        ttk.Button(top, text="◀", width=3, command=lambda: self.shift(-1)).pack(side="left")
        ent = ttk.Entry(top, textvariable=self.date_var, width=13, justify="center")
        ent.pack(side="left", padx=4)
        ent.bind("<Return>", lambda e: self.refresh())
        ttk.Button(top, text="▶", width=3, command=lambda: self.shift(1)).pack(side="left")
        ttk.Button(top, text="今天", command=self.go_today).pack(side="left", padx=(8, 0))

        ttk.Label(top, text="   类型：").pack(side="left")
        cb = ttk.Combobox(top, textvariable=self.filter_var, width=10, state="readonly",
                          values=["全部", "日志", "想法/问题"])
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self.refresh())

        ttk.Button(top, text="刷新", command=self.refresh).pack(side="left", padx=8)
        ttk.Button(top, text="导出TXT", command=self.export).pack(side="right")

        mid = ttk.Frame(self.win, padding=(10, 0, 10, 10))
        mid.pack(fill="both", expand=True)

        self.txt = tk.Text(mid, wrap="word", font=FONT, state="disabled",
                           background="#fbfbfb", relief="flat", padx=10, pady=8)
        sb = ttk.Scrollbar(mid, command=self.txt.yview)
        self.txt.config(yscrollcommand=sb.set)
        self.txt.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        self.txt.tag_configure("head", font=("Microsoft YaHei UI", 11, "bold"), foreground="#1a202c")
        self.txt.tag_configure("time", foreground="#2b6cb0", font=FONT_BOLD)
        self.txt.tag_configure("tag_log", foreground="#2f855a", font=FONT_BOLD)
        self.txt.tag_configure("tag_idea", foreground="#b7791f", font=FONT_BOLD)
        self.txt.tag_configure("content", foreground="#222222", spacing3=6, lmargin1=4, lmargin2=4)
        self.txt.tag_configure("sep", foreground="#d0d0d0")

        self.refresh()

    def _parse_date(self):
        s = self.date_var.get().strip()
        try:
            return datetime.datetime.strptime(s, "%Y-%m-%d").date()
        except ValueError:
            messagebox.showerror("日期格式错误", "请输入 YYYY-MM-DD 格式的日期，例如 2025-01-15",
                                 parent=self.win)
            return None

    def shift(self, days):
        d = self._parse_date()
        if d is None:
            return
        self.date_var.set((d + datetime.timedelta(days=days)).strftime("%Y-%m-%d"))
        self.refresh()

    def go_today(self):
        self.date_var.set(datetime.date.today().strftime("%Y-%m-%d"))
        self.refresh()

    def refresh(self):
        d = self._parse_date()
        if d is None:
            return
        entries = load_entries(d)
        flt = self.filter_var.get()
        if flt == "日志":
            entries = [e for e in entries if e.get("type") == "log"]
        elif flt == "想法/问题":
            entries = [e for e in entries if e.get("type") == "idea"]

        n_log = sum(1 for e in entries if e.get("type") == "log")
        n_idea = len(entries) - n_log

        self.txt.config(state="normal")
        self.txt.delete("1.0", "end")

        header = (f"{d.year} 年 {d.month:02d} 月 {d.day:02d} 日    "
                  f"共 {len(entries)} 条（日志 {n_log} · 想法/问题 {n_idea}）\n")
        self.txt.insert("end", header, "head")
        self.txt.insert("end", "─" * 56 + "\n\n", "sep")

        if not entries:
            self.txt.insert("end", "（当天暂无记录）\n")
        for e in entries:
            t = fmt_time(e.get("ts", ""))
            is_log = e.get("type") == "log"
            self.txt.insert("end", f"[{t}] ", "time")
            self.txt.insert("end", ("日志" if is_log else "想法/问题") + "\n",
                            "tag_log" if is_log else "tag_idea")
            self.txt.insert("end", e.get("content", "") + "\n", "content")
            self.txt.insert("end", "─" * 56 + "\n", "sep")

        self.txt.config(state="disabled")
        self.txt.yview_moveto(0)

    def export(self):
        d = self._parse_date()
        if d is None:
            return
        entries = load_entries(d)
        if not entries:
            messagebox.showinfo("导出", "当天没有记录", parent=self.win)
            return
        path = filedialog.asksaveasfilename(
            parent=self.win, defaultextension=".txt",
            initialfile=f"{d.strftime('%Y-%m-%d')}-记录.txt",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")])
        if not path:
            return
        lines = [f"{d.strftime('%Y-%m-%d')} 记录", "=" * 40, ""]
        for e in entries:
            kind = "日志" if e.get("type") == "log" else "想法/问题"
            lines.append(f"[{fmt_time(e.get('ts', ''))}] {kind}")
            lines.append(e.get("content", ""))
            lines.append("-" * 40)
        try:
            Path(path).write_text("\n".join(lines), encoding="utf-8")
            messagebox.showinfo("导出", "已导出到：\n" + path, parent=self.win)
        except Exception as ex:
            messagebox.showerror("导出失败", str(ex), parent=self.win)


# ============================ 主程序 ============================

class App:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("时间记录器")
        self.root.resizable(False, False)

        # 1. 设置窗口图标
        try:
            self.root.iconbitmap(self._res_path("app.ico"))
        except Exception:
            pass  # 如果找不到图标文件，就跳过，不影响程序运行

        # 2. 原本的初始化代码
        self.cfg = load_config()
        self.running = True
        self.next_fire = None
        self.popup = None

        self._build_panel()
        self._reschedule()
        self._tick()

    # 3. 定义获取路径的方法（注意加了 self）
    def _res_path(self, name):
        # getattr 用于判断是否被打包成了 exe
        base = getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)
        return Path(base) / name

    # ... 下面继续是你原来的 refresh_labels, _reschedule 等方法 ...

    # ---------- 控制面板 ----------
    def _build_panel(self):
        frm = ttk.Frame(self.root, padding=14)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="时间记录器", font=FONT_TITLE).pack(anchor="w")

        self.status_var = tk.StringVar(value="")
        ttk.Label(frm, textvariable=self.status_var, font=FONT).pack(anchor="w", pady=(12, 3))

        self.next_var = tk.StringVar(value="")
        ttk.Label(frm, textvariable=self.next_var, font=FONT).pack(anchor="w")

        self.count_var = tk.StringVar(value="")
        ttk.Label(frm, textvariable=self.count_var, font=FONT,
                  foreground="#777777").pack(anchor="w", pady=(8, 14))

        btns = ttk.Frame(frm)
        btns.pack(fill="x")
        ttk.Button(btns, text="立即记录", command=self.manual_prompt).pack(side="left")
        self.pause_btn = ttk.Button(btns, text="暂停提醒", command=self.toggle_pause)
        self.pause_btn.pack(side="left", padx=6)
        ttk.Button(btns, text="回顾", command=self.open_review).pack(side="left")
        ttk.Button(btns, text="数据文件夹", command=self.open_data_dir).pack(side="left", padx=6)
        ttk.Button(btns, text="退出", command=self.on_close).pack(side="right")

        self.root.geometry("460x235")
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def refresh_labels(self):
        try:
            if self.running:
                self.status_var.set("状态：运行中")
            else:
                self.status_var.set("状态：已暂停")

            if self.running and self.next_fire:
                remain = int((self.next_fire - datetime.datetime.now()).total_seconds())
                remain = max(0, remain)
                m, s = divmod(remain, 60)
                self.next_var.set(f"下次提醒：{self.next_fire.strftime('%H:%M')}（还有 {m} 分 {s:02d} 秒）")
            elif self.running:
                self.next_var.set("下次提醒：计算中…")
            else:
                self.next_var.set("下次提醒：已暂停")

            today = datetime.date.today()
            entries = load_entries(today)
            n_log = sum(1 for e in entries if e.get("type") == "log")
            n_idea = len(entries) - n_log
            self.count_var.set(f"今天已记录 {len(entries)} 条（日志 {n_log} · 想法/问题 {n_idea}）")
        except tk.TclError:
            pass

    # ---------- 调度 ----------
    def _reschedule(self):
        if not self.running:
            self.next_fire = None
            return
        self.next_fire = compute_next_fire(self.cfg, datetime.datetime.now())

    def _tick(self):
        try:
            now = datetime.datetime.now()
            if self.running and self.next_fire and now >= self.next_fire:
                # 先排下一次，避免重复触发
                self.next_fire = compute_next_fire(self.cfg, now + datetime.timedelta(seconds=1))
                if self.popup and self.popup.alive:
                    self.popup.to_front()
                else:
                    self.show_prompt()
            self.refresh_labels()
            self.root.after(2000, self._tick)
        except tk.TclError:
            pass

    # ---------- 动作 ----------
    def show_prompt(self, kind="log"):
        if self.popup and self.popup.alive:
            self.popup.to_front()
            return
        self.popup = PromptWindow(self, kind)
        self.refresh_labels()

    def manual_prompt(self):
        # 手动记录后顺延下一次提醒，避免刚记完又弹
        if self.running:
            self._reschedule()
        self.show_prompt()

    def toggle_pause(self):
        self.running = not self.running
        self.pause_btn.config(text="暂停提醒" if self.running else "恢复提醒")
        if self.running:
            self._reschedule()
        else:
            self.next_fire = None
        self.refresh_labels()

    def open_review(self):
        ReviewWindow(self)

    def open_data_dir(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        try:
            if sys.platform == "win32":
                os.startfile(str(DATA_DIR))
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(DATA_DIR)])
            else:
                subprocess.Popen(["xdg-open", str(DATA_DIR)])
        except Exception as e:
            messagebox.showerror("打开失败", str(e))

    def on_close(self):
        if messagebox.askyesno("退出", "确定要退出时间记录器吗？\n退出后将不再定时提醒。"):
            self.quit()

    def quit(self):
        self.running = False
        if self.popup:
            try:
                self.popup.close(confirm=False)
            except Exception:
                pass
        try:
            self.root.destroy()
        except Exception:
            pass


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    app = App()
    app.root.mainloop()


if __name__ == "__main__":
    main()