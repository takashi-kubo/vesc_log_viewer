import os
import csv
import tkinter as tk
from tkinter import filedialog, ttk

import matplotlib

matplotlib.use("TkAgg")

import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from mpl_toolkits.mplot3d import Axes3D  # registers 3D projection


LAT_COLUMN = "gnss_lat"
LON_COLUMN = "gnss_lon"


def parse_number(value):
    if value is None:
        return None

    text = str(value).strip()
    if not text:
        return None

    text = text.replace("\u00a0", "")
    if "," in text and "." not in text:
        text = text.replace(",", ".")
    else:
        text = text.replace(",", "")

    try:
        return float(text)
    except ValueError:
        return None


def read_semicolon_log(file_path):
    encodings = ("utf-8-sig", "cp932", "utf-16")
    last_error = None

    for encoding in encodings:
        try:
            with open(file_path, "r", encoding=encoding, newline="") as log_file:
                rows = list(csv.reader(log_file, delimiter=";"))
        except (UnicodeDecodeError, UnicodeError) as error:
            last_error = error
            continue
        except OSError as error:
            raise RuntimeError(f"ファイルを読み込めません: {error}") from error

        if not rows:
            raise RuntimeError("ログファイルが空です。")

        titles = [title.strip() for title in rows[0]]
        if titles:
            titles[0] = titles[0].lstrip("\ufeff")

        data = []
        for row in rows[1:]:
            if not row or all(not str(cell).strip() for cell in row):
                continue

            record = {}
            for index, title in enumerate(titles):
                if not title:
                    continue
                record[title] = parse_number(row[index]) if index < len(row) else None
            data.append(record)

        return titles, data

    raise RuntimeError(f"テキストエンコーディングを判定できません: {last_error}")


class LogViewer(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("VESC-Logs 3Dビューア")
        self.geometry("1280x820")

        self.files = []
        self.logs = {}

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._close)

    def _build_ui(self):
        control = ttk.Frame(self, padding=8)
        control.pack(fill="x")

        ttk.Button(control, text="開く", command=self.open_files).pack(side="left")
        ttk.Button(control, text="追加", command=self.add_files).pack(side="left", padx=(6, 12))
        ttk.Button(control, text="クリア", command=self.clear_files).pack(side="left")

        ttk.Label(control, text="Z軸:").pack(side="left", padx=(16, 6))
        self.z_var = tk.StringVar()
        self.z_combo = ttk.Combobox(
            control,
            textvariable=self.z_var,
            state="readonly",
            width=28,
        )
        self.z_combo.pack(side="left")
        self.z_combo.bind("<<ComboboxSelected>>", lambda _event: self.refresh_plot())

        self.status_var = tk.StringVar(value="ログファイルを開いてください")
        ttk.Label(control, textvariable=self.status_var).pack(side="right")

        file_panel = ttk.Frame(self, padding=(8, 0, 8, 8))
        file_panel.pack(fill="x")
        ttk.Label(file_panel, text="読み込みファイル:").pack(side="left")
        self.file_list_var = tk.StringVar(value="なし")
        ttk.Label(file_panel, textvariable=self.file_list_var).pack(
            side="left", padx=(6, 0)
        )

        plot_frame = ttk.Frame(self)
        plot_frame.pack(fill="both", expand=True)

        self.figure = plt.Figure(figsize=(10, 7), dpi=100)
        self.ax = self.figure.add_subplot(111, projection="3d")
        self.ax.mouse_init(rotate_btn=[], pan_btn=[], zoom_btn=3)
        self.ax.view_init(elev=30, azim=-60)
        self.canvas = FigureCanvasTkAgg(self.figure, master=plot_frame)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

        toolbar = NavigationToolbar2Tk(self.canvas, plot_frame)
        toolbar.update()

        self._z_rotation_active = False
        self._z_rotation_last_x = None
        self._z_rotation_last_y = None
        self.canvas.mpl_connect("button_press_event", self._on_z_rotation_press)
        self.canvas.mpl_connect("button_release_event", self._on_z_rotation_release)
        self.canvas.mpl_connect("motion_notify_event", self._on_z_rotation_move)

    def _on_z_rotation_press(self, event):
        if event.button == 1 and event.inaxes == self.ax:
            self._z_rotation_active = True
            self._z_rotation_last_x = event.x
            self._z_rotation_last_y = event.y

    def _on_z_rotation_release(self, event):
        if event.button == 1:
            self._z_rotation_active = False
            self._z_rotation_last_x = None
            self._z_rotation_last_y = None

    def _on_z_rotation_move(self, event):
        if not self._z_rotation_active or event.x is None or event.y is None:
            return
        if event.inaxes != self.ax or self._z_rotation_last_x is None:
            return
        if self.ax.get_navigate_mode() is not None:
            return

        dx = event.x - self._z_rotation_last_x
        dy = event.y - self._z_rotation_last_y
        self._z_rotation_last_x = event.x
        self._z_rotation_last_y = event.y
        if dx == 0 and dy == 0:
            return

        azim = self.ax.azim + dx * 0.25
        elev = max(-89, min(89, self.ax.elev - dy * 0.25))
        self.ax.view_init(elev=elev, azim=azim)
        self.canvas.draw_idle()

    def open_files(self):
        paths = filedialog.askopenfilenames(
            title="ログファイルを選択",
            filetypes=[("テキストログ", "*.txt *.csv *.log"), ("すべてのファイル", "*.*")],
        )
        if not paths:
            return

        self.clear_files()
        self.load_files(paths)

    def add_files(self):
        paths = filedialog.askopenfilenames(
            title="追加するログファイルを選択",
            filetypes=[("テキストログ", "*.txt *.csv *.log"), ("すべてのファイル", "*.*")],
        )
        if paths:
            self.load_files(paths)

    def clear_files(self):
        self.files = []
        self.logs = {}
        self.file_list_var.set("なし")
        self.status_var.set("ログファイルを開いてください")
        self.z_combo["values"] = ()
        self.z_var.set("")
        self.ax.clear()
        self.canvas.draw_idle()

    def load_files(self, paths):
        errors = []

        for path in paths:
            normalized = os.path.normcase(os.path.abspath(path))
            if normalized in [os.path.normcase(os.path.abspath(p)) for p in self.files]:
                continue

            try:
                titles, data = read_semicolon_log(path)
            except RuntimeError as error:
                errors.append(f"{os.path.basename(path)}: {error}")
                continue

            if LAT_COLUMN not in titles or LON_COLUMN not in titles:
                errors.append(
                    f"{os.path.basename(path)}: "
                    f"{LAT_COLUMN} または {LON_COLUMN} が見つかりません"
                )
                continue

            self.files.append(path)
            self.logs[path] = (titles, data)

        if self.files:
            common_titles = set(self.logs[self.files[0]][0])
            for path in self.files[1:]:
                common_titles &= set(self.logs[path][0])

            z_options = sorted(
                title
                for title in common_titles
                if title and title not in (LAT_COLUMN, LON_COLUMN)
            )
            self.z_combo["values"] = z_options

            if z_options:
                if self.z_var.get() not in z_options:
                    preferred = next(
                        (title for title in z_options if "speed" in title.lower()),
                        z_options[0],
                    )
                    self.z_var.set(preferred)

            names = [os.path.basename(path) for path in self.files]
            self.file_list_var.set(", ".join(names))

            status = f"{len(self.files)}ファイル読み込み済み"
            if errors:
                status += " / " + " / ".join(errors)
            self.status_var.set(status)
        else:
            self.status_var.set(" / ".join(errors) if errors else "読み込めるファイルがありません")

        self.refresh_plot()

    def refresh_plot(self):
        self.ax.clear()
        z_title = self.z_var.get()
        if not z_title:
            self.ax.set_title("Z軸を選択してください")
            self.canvas.draw_idle()
            return

        for path in self.files:
            _titles, data = self.logs[path]
            xs = []
            ys = []
            zs = []

            for record in data:
                x = record.get(LAT_COLUMN)
                y = record.get(LON_COLUMN)
                z = record.get(z_title)
                if (
                    x is not None
                    and y is not None
                    and z is not None
                    and x != 0
                    and y != 0
                ):
                    xs.append(x)
                    ys.append(y)
                    zs.append(z)

            if xs:
                self.ax.plot(
                    xs,
                    ys,
                    zs,
                    linewidth=1.5,
                    marker=".",
                    markersize=2,
                    label=os.path.basename(path),
                )

        self.ax.set_xlabel(LAT_COLUMN)
        self.ax.invert_xaxis()
        self.ax.set_ylabel(LON_COLUMN)
        self.ax.set_zlabel(z_title)
        # self.ax.set_title("GNSSログ 3D表示")
        if len(self.files) > 1:
            self.ax.legend(loc="upper left")

        self.figure.tight_layout()
        self.canvas.draw_idle()

    def _close(self):
        plt.close(self.figure)
        self.destroy()


if __name__ == "__main__":
    app = LogViewer()
    app.mainloop()