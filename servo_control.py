import queue
import threading
import time
import tkinter as tk
from datetime import datetime
from tkinter import scrolledtext, ttk

import serial
import serial.tools.list_ports


class ServoControlApp:
    BAUD_RATE = 9600
    SLIDER_THROTTLE_MS = 50
    QUICK_ANGLES = (0, 45, 90, 180)

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Управление сервоприводом Arduino (ПР №6)")
        self.root.geometry("760x580")
        self.root.minsize(660, 500)

        self.serial_conn: serial.Serial | None = None
        self.is_connected = False
        self.stop_event = threading.Event()
        self.reader_thread: threading.Thread | None = None
        self.log_queue: queue.Queue[tuple[str, str]] = queue.Queue()

        self.last_sent_angle: int | None = None
        self.last_send_time = 0.0
        self.pending_after_id: str | None = None

        self.port_var = tk.StringVar()
        self.angle_var = tk.IntVar(value=90)

        self._configure_styles()
        self._build_ui()
        self.refresh_ports()
        self._poll_log_queue()

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        available = style.theme_names()
        if "clam" in available:
            style.theme_use("clam")

        style.configure("Header.TLabelframe.Label", font=("Segoe UI", 10, "bold"))
        style.configure("Angle.TLabel", font=("Segoe UI", 22, "bold"), foreground="#1D4ED8")
        style.configure("Quick.TButton", font=("Segoe UI", 10, "bold"), padding=(12, 8))
        style.configure("Action.TButton", font=("Segoe UI", 10), padding=(10, 5))

    def _build_ui(self) -> None:
        container = ttk.Frame(self.root, padding=14)
        container.pack(fill=tk.BOTH, expand=True)

        # 1. Строка подключения к Arduino
        conn_frame = ttk.LabelFrame(
            container, text="Подключение к Arduino", style="Header.TLabelframe", padding=10
        )
        conn_frame.pack(fill=tk.X, pady=(0, 10))

        ttk.Label(conn_frame, text="COM-порт:").pack(side=tk.LEFT, padx=(0, 6))

        self.port_combo = ttk.Combobox(
            conn_frame, textvariable=self.port_var, state="readonly", width=26
        )
        self.port_combo.pack(side=tk.LEFT, padx=(0, 8))

        self.refresh_btn = ttk.Button(
            conn_frame, text="Обновить", style="Action.TButton", command=self.refresh_ports
        )
        self.refresh_btn.pack(side=tk.LEFT, padx=(0, 8))

        self.connect_btn = ttk.Button(
            conn_frame, text="Подключить", style="Action.TButton", command=self.toggle_connection
        )
        self.connect_btn.pack(side=tk.LEFT, padx=(0, 14))

        status_box = ttk.Frame(conn_frame)
        status_box.pack(side=tk.RIGHT)

        self.status_canvas = tk.Canvas(
            status_box, width=14, height=14, highlightthickness=0, bd=0
        )
        self.status_dot = self.status_canvas.create_oval(2, 2, 12, 12, fill="#DC2626", outline="")
        self.status_canvas.pack(side=tk.LEFT, padx=(0, 6))

        self.status_label = ttk.Label(
            status_box, text="Отключено", font=("Segoe UI", 10, "bold"), foreground="#DC2626"
        )
        self.status_label.pack(side=tk.LEFT)

        # 2. Управление сервоприводом
        ctrl_frame = ttk.LabelFrame(
            container, text="Управление сервоприводом (0° – 180°)", style="Header.TLabelframe", padding=12
        )
        ctrl_frame.pack(fill=tk.X, pady=(0, 10))

        angle_row = ttk.Frame(ctrl_frame)
        angle_row.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(angle_row, text="Текущий угол:", font=("Segoe UI", 11)).pack(side=tk.LEFT)
        self.angle_value_label = ttk.Label(angle_row, text="90°", style="Angle.TLabel")
        self.angle_value_label.pack(side=tk.LEFT, padx=(10, 0))

        slider_row = ttk.Frame(ctrl_frame)
        slider_row.pack(fill=tk.X, pady=(4, 10))

        ttk.Label(slider_row, text="0°", width=4, anchor=tk.W).pack(side=tk.LEFT)
        self.slider = ttk.Scale(
            slider_row,
            from_=0,
            to=180,
            orient=tk.HORIZONTAL,
            variable=self.angle_var,
            command=self.on_slider_move,
        )
        self.slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)
        self.slider.bind("<ButtonRelease-1>", self.on_slider_release)
        ttk.Label(slider_row, text="180°", width=5, anchor=tk.E).pack(side=tk.LEFT)

        quick_row = ttk.Frame(ctrl_frame)
        quick_row.pack(fill=tk.X)

        self.quick_buttons: list[ttk.Button] = []
        for angle in self.QUICK_ANGLES:
            btn = ttk.Button(
                quick_row,
                text=f"{angle}°",
                style="Quick.TButton",
                command=lambda a=angle: self.set_angle_quick(a),
            )
            btn.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=4)
            self.quick_buttons.append(btn)

        # 3. Терминал логов
        log_frame = ttk.LabelFrame(
            container, text="Терминал логов", style="Header.TLabelframe", padding=10
        )
        log_frame.pack(fill=tk.BOTH, expand=True)

        log_toolbar = ttk.Frame(log_frame)
        log_toolbar.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(
            log_toolbar,
            text="Отправленные команды, ответы Arduino, статус подключения и ошибки",
            foreground="#475569",
        ).pack(side=tk.LEFT)

        ttk.Button(log_toolbar, text="Очистить лог", command=self.clear_log).pack(side=tk.RIGHT)

        self.log_text = scrolledtext.ScrolledText(
            log_frame,
            state=tk.DISABLED,
            wrap=tk.WORD,
            font=("Consolas", 10),
            bg="#0F172A",
            fg="#E2E8F0",
            insertbackground="#E2E8F0",
            padx=8,
            pady=8,
        )
        self.log_text.pack(fill=tk.BOTH, expand=True)

        self.log_text.tag_config("tx", foreground="#38BDF8")
        self.log_text.tag_config("rx", foreground="#4ADE80")
        self.log_text.tag_config("info", foreground="#FACC15")
        self.log_text.tag_config("error", foreground="#F87171")

        self._set_controls_state(False)

    def _set_controls_state(self, enabled: bool) -> None:
        state = tk.NORMAL if enabled else tk.DISABLED
        self.slider.configure(state=state)
        for btn in self.quick_buttons:
            btn.configure(state=state)

    def _update_status_indicator(self, connected: bool) -> None:
        if connected:
            self.status_canvas.itemconfig(self.status_dot, fill="#16A34A")
            self.status_label.configure(text="Подключено", foreground="#16A34A")
            self.connect_btn.configure(text="Отключить")
            self.port_combo.configure(state=tk.DISABLED)
            self.refresh_btn.configure(state=tk.DISABLED)
        else:
            self.status_canvas.itemconfig(self.status_dot, fill="#DC2626")
            self.status_label.configure(text="Отключено", foreground="#DC2626")
            self.connect_btn.configure(text="Подключить")
            self.port_combo.configure(state="readonly")
            self.refresh_btn.configure(state=tk.NORMAL)

    def log_message(self, message: str, tag: str = "info") -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_queue.put((f"[{timestamp}] {message}\n", tag))

    def _poll_log_queue(self) -> None:
        try:
            while True:
                line, tag = self.log_queue.get_nowait()
                self.log_text.configure(state=tk.NORMAL)
                self.log_text.insert(tk.END, line, tag)
                self.log_text.see(tk.END)
                self.log_text.configure(state=tk.DISABLED)
        except queue.Empty:
            pass
        self.root.after(50, self._poll_log_queue)

    def clear_log(self) -> None:
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.delete("1.0", tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def refresh_ports(self) -> None:
        ports = serial.tools.list_ports.comports()
        port_items = [f"{p.device} — {p.description}" for p in ports]
        self.port_combo["values"] = port_items

        if port_items:
            current = self.port_var.get()
            if current not in port_items:
                self.port_combo.current(0)
            self.log_message(f"Найдено COM-портов: {len(port_items)}", "info")
        else:
            self.port_var.set("")
            self.log_message("COM-порты не обнаружены. Подключите Arduino и нажмите «Обновить».", "info")

    def _get_selected_device(self) -> str:
        selected = self.port_var.get().strip()
        if not selected:
            return ""
        return selected.split(" — ")[0].strip()

    def toggle_connection(self) -> None:
        if self.is_connected:
            self.disconnect()
        else:
            self.connect()

    def connect(self) -> None:
        port_name = self._get_selected_device()
        if not port_name:
            self.log_message("Ошибка: выберите COM-порт для подключения.", "error")
            return

        try:
            self.serial_conn = serial.Serial(
                port=port_name,
                baudrate=self.BAUD_RATE,
                timeout=0.2,
                write_timeout=1.0,
            )
        except serial.SerialException as exc:
            self.log_message(f"Ошибка подключения к {port_name}: {exc}", "error")
            self.serial_conn = None
            return

        self.is_connected = True
        self.last_sent_angle = None
        self.stop_event.clear()

        self._update_status_indicator(True)
        self._set_controls_state(True)
        self.log_message(
            f"Подключено к {port_name} ({self.BAUD_RATE} бод). Ожидание инициализации Arduino...",
            "info",
        )

        self.reader_thread = threading.Thread(target=self._serial_reader_loop, daemon=True)
        self.reader_thread.start()

    def disconnect(self, reason: str | None = None) -> None:
        if not self.is_connected and self.serial_conn is None:
            return

        self.stop_event.set()
        self.is_connected = False

        if self.pending_after_id is not None:
            try:
                self.root.after_cancel(self.pending_after_id)
            except tk.TclError:
                pass
            self.pending_after_id = None

        conn = self.serial_conn
        self.serial_conn = None
        if conn is not None:
            try:
                if conn.is_open:
                    conn.close()
            except serial.SerialException as exc:
                self.log_message(f"Ошибка при закрытии порта: {exc}", "error")

        self._update_status_indicator(False)
        self._set_controls_state(False)
        if reason:
            self.log_message(f"Соединение разорвано: {reason}", "error")
        else:
            self.log_message("Отключено от Arduino.", "info")

    def _serial_reader_loop(self) -> None:
        while not self.stop_event.is_set():
            conn = self.serial_conn
            if conn is None or not conn.is_open:
                break
            try:
                raw_line = conn.readline()
                if raw_line:
                    decoded = raw_line.decode("utf-8", errors="replace").strip()
                    if decoded:
                        self.log_message(f"RX <- {decoded}", "rx")
            except serial.SerialException as exc:
                self.root.after(0, lambda err=str(exc): self.disconnect(err))
                break
            except Exception as exc:
                self.log_message(f"Ошибка чтения порта: {exc}", "error")
                break

    def send_angle(self, angle: int, force: bool = False) -> None:
        angle = max(0, min(180, int(angle)))
        if not self.is_connected or self.serial_conn is None or not self.serial_conn.is_open:
            return
        if not force and angle == self.last_sent_angle:
            return

        payload = f"{angle}\n".encode("ascii")
        try:
            self.serial_conn.write(payload)
            self.serial_conn.flush()
            self.last_sent_angle = angle
            self.last_send_time = time.monotonic()
            self.log_message(f"TX -> {angle}°", "tx")
        except serial.SerialException as exc:
            self.log_message(f"Ошибка отправки команды: {exc}", "error")
            self.disconnect(str(exc))

    def on_slider_move(self, value: str) -> None:
        angle = int(round(float(value)))
        self.angle_value_label.configure(text=f"{angle}°")

        if not self.is_connected:
            return

        elapsed_ms = (time.monotonic() - self.last_send_time) * 1000.0
        if elapsed_ms >= self.SLIDER_THROTTLE_MS:
            self.send_angle(angle)
        else:
            if self.pending_after_id is not None:
                self.root.after_cancel(self.pending_after_id)
            delay = max(1, int(self.SLIDER_THROTTLE_MS - elapsed_ms))
            self.pending_after_id = self.root.after(delay, self._flush_pending_slider)

    def _flush_pending_slider(self) -> None:
        self.pending_after_id = None
        self.send_angle(self.angle_var.get())

    def on_slider_release(self, _event: tk.Event) -> None:
        if self.pending_after_id is not None:
            self.root.after_cancel(self.pending_after_id)
            self.pending_after_id = None
        angle = self.angle_var.get()
        self.angle_value_label.configure(text=f"{angle}°")
        self.send_angle(angle)

    def set_angle_quick(self, angle: int) -> None:
        self.angle_var.set(angle)
        self.angle_value_label.configure(text=f"{angle}°")
        self.send_angle(angle, force=True)

    def on_close(self) -> None:
        self.disconnect()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    ServoControlApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
