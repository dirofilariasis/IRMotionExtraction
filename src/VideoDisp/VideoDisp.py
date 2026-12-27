from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from threading import Event, Lock, Thread
from typing import Any, Optional

from ConfigDb import ConfigDb


class FrameColorSpace(Enum):
    BGR = "BGR"
    RGB = "RGB"
    GRAYSCALE = "Grayscale"
    BGRA = "BGRA"
    HSV = "HSV"
    YCRCB = "YCrCb"
    YUV = "YUV"


@dataclass(frozen=True)
class VideoFrame:
    pixels: object
    color_space: FrameColorSpace


class BGRFrame(VideoFrame):
    def __init__(self, pixels: object) -> None:
        super().__init__(pixels, FrameColorSpace.BGR)


class RGBFrame(VideoFrame):
    def __init__(self, pixels: object) -> None:
        super().__init__(pixels, FrameColorSpace.RGB)


class GrayscaleFrame(VideoFrame):
    def __init__(self, pixels: object) -> None:
        super().__init__(pixels, FrameColorSpace.GRAYSCALE)


class BGRAFrame(VideoFrame):
    def __init__(self, pixels: object) -> None:
        super().__init__(pixels, FrameColorSpace.BGRA)


class HSVFrame(VideoFrame):
    def __init__(self, pixels: object) -> None:
        super().__init__(pixels, FrameColorSpace.HSV)


class YCrCbFrame(VideoFrame):
    def __init__(self, pixels: object) -> None:
        super().__init__(pixels, FrameColorSpace.YCRCB)


class YUVFrame(VideoFrame):
    def __init__(self, pixels: object) -> None:
        super().__init__(pixels, FrameColorSpace.YUV)


class VideoDisp:
    """Fullscreen video display and MP4 recorder."""

    _instance: Optional[VideoDisp] = None
    _instance_lock = Lock()
    _setting_limits = {
        "disp_brightness": (0, 255),
        "mask_threashold": (0, 255),
        "brightness_boost": (0, 255),
    }

    def __new__(cls) -> VideoDisp:
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
            return cls._instance

    def __init__(self) -> None:
        with self._instance_lock:
            if getattr(self, "_initialized", False):
                return
            self._initialize()

    def _initialize(self) -> None:
        self._state_lock = Lock()
        self._recording = False
        self._writer: Any = None
        self._recording_path: Optional[Path] = None
        self._recording_frame_size: Optional[tuple[int, int]] = None
        self._latest_frame: Any = None
        self._photo_image: Any = None
        self._gui_thread: Optional[Thread] = None
        self._start_lock = Lock()
        self._loop_started = Event()
        self._startup_error: Optional[Exception] = None

        self._config_path = Path.home() / ".VideoDisp.cfg"
        self._config = ConfigDb.get_instance()
        self._load_settings()
        self._settings = {
            name: self._read_setting(name) for name in self._setting_limits
        }

        import tkinter as tk

        self._tk = tk
        screen_probe = tk.Tk()
        screen_probe.withdraw()
        try:
            self._screen_width = screen_probe.winfo_screenwidth()
            self._screen_height = screen_probe.winfo_screenheight()
        finally:
            screen_probe.destroy()
        self._root: Any = None
        self._initialized = True

    @classmethod
    def get_ref(cls) -> VideoDisp:
        return cls()

    def _load_settings(self) -> None:
        if self._config_path.is_file():
            self._config.load_from_json(self._config_path)
        else:
            self._config.set_config_file_path(self._config_path)
            for key in self._setting_limits:
                self._config.update_value(key, 0)
            self._config.save_to_json(self._config_path)
            return

        missing_settings = []
        for key in self._setting_limits:
            if (
                not self._config.key_exists(key)
                or self._config.values.get(key) is None
            ):
                self._config.update_value(key, 0)
                missing_settings.append(key)
        if missing_settings:
            self._config.save_to_json(self._config_path)

    def _read_setting(self, name: str) -> int:
        value = self._config.values[name]
        minimum, maximum = self._setting_limits[name]
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Configuration value {name!r} must be an integer")
        if not minimum <= value <= maximum:
            raise ValueError(
                f"Configuration value {name!r} must be between "
                f"{minimum} and {maximum}"
            )
        return value

    def _build_ui(self) -> None:
        tk = self._tk
        self._main_frame = tk.Frame(self._root, bg="black")
        self._main_frame.pack(fill=tk.BOTH, expand=True)

        header = tk.Frame(self._main_frame, height=30)
        header.pack(fill=tk.X)
        header.pack_propagate(False)
        tk.Label(header, text="VideoDisp", anchor=tk.W).pack(
            side=tk.LEFT, fill=tk.Y, padx=8
        )
        self._minimize_button = tk.Button(
            header, text="−", width=3, command=self._minimize
        )
        self._minimize_button.pack(side=tk.RIGHT, padx=4, pady=2)

        body = tk.Frame(self._main_frame, bg="black")
        body.pack(fill=tk.BOTH, expand=True)
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)

        self._video_label = tk.Label(body, bg="black")
        self._video_label.grid(row=0, column=0, sticky="nsew")

        controls = tk.Frame(body, width=205, padx=4, pady=4)
        controls.grid(row=0, column=1, sticky="ns")
        controls.grid_propagate(False)
        for column in range(3):
            controls.grid_columnconfigure(column, weight=1)

        slider_names = (
            ("disp_brightness", "Display\nbrightness"),
            ("mask_threashold", "Mask\nthreshold"),
            ("brightness_boost", "Brightness\nboost"),
        )
        self._sliders = {}
        for column, (name, label) in enumerate(slider_names):
            minimum, maximum = self._setting_limits[name]
            tk.Label(controls, text=label, justify=tk.CENTER).grid(
                row=0, column=column, sticky="ew"
            )
            scale = tk.Scale(
                controls,
                from_=maximum,
                to=minimum,
                orient=tk.VERTICAL,
                resolution=1,
                showvalue=True,
                width=12,
                length=max(150, self._screen_height - 235),
                command=lambda value, setting=name: self._setting_changed(
                    setting, value
                ),
            )
            scale.set(self._settings[name])
            scale.grid(row=1, column=column, sticky="ns")
            self._sliders[name] = scale

        self._save_button = tk.Button(
            controls, text="Save", command=self.save_config
        )
        self._save_button.grid(row=2, column=0, columnspan=3, sticky="ew", pady=4)
        self._record_button = tk.Button(
            controls, text="Record", command=self._toggle_recording
        )
        self._record_button.grid(row=3, column=0, columnspan=3, sticky="ew", pady=2)

    def _setting_changed(self, name: str, value: str) -> None:
        setting_value = int(float(value))
        with self._state_lock:
            self._settings[name] = setting_value
        self._config.update_value(name, setting_value)

    def save_config(self) -> None:
        with self._state_lock:
            current_settings = self._settings.copy()
        for key, value in current_settings.items():
            self._config.update_value(key, value)
        self._config.save_to_json(self._config_path)

    def get_values(self) -> dict[str, int | bool]:
        with self._state_lock:
            return {**self._settings, "is_recording": self._recording}

    def get_disp_brightness(self) -> int:
        with self._state_lock:
            return self._settings["disp_brightness"]

    def get_mask_threshold(self) -> int:
        with self._state_lock:
            return self._settings["mask_threashold"]

    def get_brightness_boost(self) -> int:
        with self._state_lock:
            return self._settings["brightness_boost"]

    def is_recording(self) -> bool:
        with self._state_lock:
            return self._recording

    def start_recording(self) -> None:
        with self._state_lock:
            if self._recording:
                return
            timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S-%f")
            self._recording_path = Path.cwd() / f"Video_{timestamp}.mp4"
            self._recording_frame_size = None
            self._writer = None
            self._recording = True

    def stop_recording(self) -> Optional[Path]:
        with self._state_lock:
            if self._writer is not None:
                self._writer.release()
                self._writer = None
            self._recording = False
            self._recording_frame_size = None
            return self._recording_path if self._recording_path else None

    def _toggle_recording(self) -> None:
        if self.is_recording():
            self.stop_recording()
        else:
            self.start_recording()
        self._update_record_button()

    def _update_record_button(self) -> None:
        self._record_button.configure(
            text="Pause" if self.is_recording() else "Record"
        )

    def _submit_frame(self, frame: object, expected_color: FrameColorSpace) -> None:
        import cv2

        if isinstance(frame, VideoFrame):
            expected_color = frame.color_space
            frame = frame.pixels
        if not hasattr(frame, "shape") or len(frame.shape) not in (2, 3):
            raise TypeError("A video frame must be a two-dimensional image array")
        if frame.shape[0] <= 0 or frame.shape[1] <= 0:
            raise ValueError("A video frame cannot have an empty dimension")
        channel_count = 1 if len(frame.shape) == 2 else frame.shape[2]
        expected_channels = (
            1 if expected_color is FrameColorSpace.GRAYSCALE
            else 4 if expected_color is FrameColorSpace.BGRA
            else 3
        )
        if channel_count != expected_channels:
            raise ValueError(
                f"{expected_color.value} frames must have "
                f"{expected_channels} channel(s), got {channel_count}"
            )

        bgr_frame = self._convert_to_bgr(frame, expected_color, cv2)
        with self._state_lock:
            if self._recording:
                self._write_recording_frame(bgr_frame, cv2)
            self._latest_frame = bgr_frame.copy()

    @staticmethod
    def _convert_to_bgr(frame: Any, color: FrameColorSpace, cv2: Any) -> Any:
        conversions = {
            FrameColorSpace.BGR: None,
            FrameColorSpace.RGB: cv2.COLOR_RGB2BGR,
            FrameColorSpace.GRAYSCALE: cv2.COLOR_GRAY2BGR,
            FrameColorSpace.BGRA: cv2.COLOR_BGRA2BGR,
            FrameColorSpace.HSV: cv2.COLOR_HSV2BGR,
            FrameColorSpace.YCRCB: cv2.COLOR_YCrCb2BGR,
            FrameColorSpace.YUV: cv2.COLOR_YUV2BGR,
        }
        conversion = conversions[color]
        return frame if conversion is None else cv2.cvtColor(frame, conversion)

    def _write_recording_frame(self, frame: Any, cv2: Any) -> None:
        height, width = frame.shape[:2]
        if self._writer is None:
            frame_size = (width, height)
            writer = cv2.VideoWriter(
                str(self._recording_path),
                cv2.VideoWriter_fourcc(*"mp4v"),
                30.0,
                frame_size,
                True,
            )
            if not writer.isOpened():
                writer.release()
                self._recording = False
                raise RuntimeError(
                    f"Could not open MP4 writer for {self._recording_path}"
                )
            self._writer = writer
            self._recording_frame_size = frame_size

        if self._recording_frame_size != (width, height):
            frame = cv2.resize(frame, self._recording_frame_size)
        self._writer.write(frame)

    def display_bgr_frame(self, frame: object) -> None:
        self._submit_frame(frame, FrameColorSpace.BGR)

    def display_rgb_frame(self, frame: object) -> None:
        self._submit_frame(frame, FrameColorSpace.RGB)

    def display_grayscale_frame(self, frame: object) -> None:
        self._submit_frame(frame, FrameColorSpace.GRAYSCALE)

    def display_bgra_frame(self, frame: object) -> None:
        self._submit_frame(frame, FrameColorSpace.BGRA)

    def display_hsv_frame(self, frame: object) -> None:
        self._submit_frame(frame, FrameColorSpace.HSV)

    def display_ycrcb_frame(self, frame: object) -> None:
        self._submit_frame(frame, FrameColorSpace.YCRCB)

    def display_yuv_frame(self, frame: object) -> None:
        self._submit_frame(frame, FrameColorSpace.YUV)

    def _poll_frames(self) -> None:
        with self._state_lock:
            frame = self._latest_frame
            self._latest_frame = None
        self._update_record_button()

        if frame is not None:
            self._render_frame(frame)
        self._root.after(30, self._poll_frames)

    def _render_frame(self, frame: Any) -> None:
        import cv2

        width = self._video_label.winfo_width()
        height = self._video_label.winfo_height()
        if width <= 1 or height <= 1:
            with self._state_lock:
                self._latest_frame = frame
            return

        frame_height, frame_width = frame.shape[:2]
        scale = min(width / frame_width, height / frame_height)
        display_size = (
            max(1, int(frame_width * scale)),
            max(1, int(frame_height * scale)),
        )
        resized = cv2.resize(frame, display_size)
        encoded, image_data = cv2.imencode(".png", resized)
        if not encoded:
            raise RuntimeError("OpenCV could not encode a frame for display")
        image = self._tk.PhotoImage(
            data=base64.b64encode(image_data).decode("ascii"), format="png"
        )
        self._photo_image = image
        self._video_label.configure(image=image)

    def _minimize(self) -> None:
        self._main_frame.pack_forget()
        self._root.attributes("-fullscreen", False)
        self._root.overrideredirect(True)
        self._root.geometry("68x48+8+8")
        self._icon_frame = self._tk.Frame(self._root)
        self._icon_frame.pack(fill=self._tk.BOTH, expand=True)
        icon = self._tk.Label(self._icon_frame, text="VD", relief=self._tk.RAISED)
        icon.pack(fill=self._tk.BOTH, expand=True)
        icon.bind("<Double-Button-1>", self._restore)
        self._icon_frame.bind("<Double-Button-1>", self._restore)

    def _restore(self, _event: Any = None) -> None:
        self._icon_frame.destroy()
        self._root.overrideredirect(False)
        self._root.geometry(f"{self._screen_width}x{self._screen_height}+0+0")
        self._root.attributes("-fullscreen", True)
        self._main_frame.pack(fill=self._tk.BOTH, expand=True)
        if _event is not None:
            self._root.focus_force()

    def _close(self) -> None:
        self.stop_recording()
        self._root.destroy()

    def _run_event_loop(self) -> None:
        try:
            self._root = self._tk.Tk()
            self._root.geometry(
                f"{self._screen_width}x{self._screen_height}+0+0"
            )
            self._root.attributes("-fullscreen", True)
            self._root.title("VideoDisp")
            self._root.protocol("WM_DELETE_WINDOW", self._close)
            self._build_ui()
            self._root.after(30, self._poll_frames)
            self._root.after(0, self._loop_started.set)
        except Exception as error:
            self._startup_error = error
            self._loop_started.set()
            if self._root is not None:
                self._root.destroy()
            return
        try:
            self._root.mainloop()
        except Exception as error:
            if not self._loop_started.is_set():
                self._startup_error = error
                self._loop_started.set()
            raise

    def Start(self) -> None:
        with self._start_lock:
            if self._gui_thread is not None and self._gui_thread.is_alive():
                return
            self._loop_started.clear()
            self._startup_error = None
            self._gui_thread = Thread(
                target=self._run_event_loop, name="VideoDisp-Tk", daemon=True
            )
            self._gui_thread.start()
            if not self._loop_started.wait(timeout=5):
                raise RuntimeError("VideoDisp Tkinter event loop did not start")
            if self._startup_error is not None:
                raise RuntimeError(
                    "VideoDisp could not initialize its Tkinter panel"
                ) from self._startup_error

