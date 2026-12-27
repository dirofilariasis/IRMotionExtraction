import json
import tempfile
import unittest
from pathlib import Path
from threading import Lock
from unittest.mock import patch

from VideoDisp import RGBFrame, VideoDisp


class FakeConfig:
    def __init__(self) -> None:
        self.values = {}
        self.saved_values = None

    def set_config_file_path(self, path) -> None:
        self.file_path = Path(path)

    def update_value(self, key, value) -> None:
        self.values[key] = value

    def key_exists(self, key) -> bool:
        return key in self.values

    def load_from_json(self, path) -> None:
        self.values.update(json.loads(Path(path).read_text(encoding="utf-8")))

    def save_to_json(self, path) -> None:
        self.saved_values = (Path(path), self.values.copy())


class FakeOpenCV:
    COLOR_RGB2BGR = "rgb-to-bgr"
    COLOR_GRAY2BGR = "gray-to-bgr"
    COLOR_BGRA2BGR = "bgra-to-bgr"
    COLOR_HSV2BGR = "hsv-to-bgr"
    COLOR_YCrCb2BGR = "ycrcb-to-bgr"
    COLOR_YUV2BGR = "yuv-to-bgr"

    def __init__(self) -> None:
        self.conversion = None

    def cvtColor(self, frame, conversion):
        self.conversion = conversion
        return frame


class FakeFrame:
    shape = (4, 6, 3)

    def copy(self):
        return self


class VideoDispTests(unittest.TestCase):
    def test_missing_config_file_is_created_with_zero_settings(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            instance = object.__new__(VideoDisp)
            instance._config_path = Path(directory) / ".VideoDisp.cfg"
            instance._config = FakeConfig()

            instance._load_settings()

            expected = {
                "disp_brightness": 0,
                "mask_threashold": 0,
                "brightness_boost": 0,
            }
            self.assertEqual(instance._config.values, expected)
            self.assertEqual(
                instance._config.saved_values, (instance._config_path, expected)
            )

    def test_missing_values_in_existing_config_are_defaulted_and_saved(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / ".VideoDisp.cfg"
            config_path.write_text('{"disp_brightness": 12}', encoding="utf-8")
            instance = object.__new__(VideoDisp)
            instance._config_path = config_path
            instance._config = FakeConfig()
            instance._config.values["mask_threashold"] = None

            instance._load_settings()

            expected = {
                "disp_brightness": 12,
                "mask_threashold": 0,
                "brightness_boost": 0,
            }
            self.assertEqual(instance._config.values, expected)
            self.assertEqual(instance._config.saved_values, (config_path, expected))

    def test_tagged_frame_uses_its_color_space_instead_of_method_name(self) -> None:
        instance = object.__new__(VideoDisp)
        instance._state_lock = Lock()
        instance._recording = False
        instance._latest_frame = None
        cv2 = FakeOpenCV()

        with patch.dict("sys.modules", {"cv2": cv2}):
            instance.display_bgr_frame(RGBFrame(FakeFrame()))

        self.assertEqual(cv2.conversion, FakeOpenCV.COLOR_RGB2BGR)
        self.assertIsNotNone(instance._latest_frame)

    def test_recording_api_toggles_state_and_returns_timestamped_mp4_path(self) -> None:
        instance = object.__new__(VideoDisp)
        instance._state_lock = Lock()
        instance._recording = False
        instance._writer = None
        instance._recording_frame_size = None
        instance._recording_path = None

        self.assertFalse(instance.is_recording())

        instance.start_recording()
        recording_path = instance._recording_path

        self.assertTrue(instance.is_recording())
        self.assertIsNotNone(recording_path)
        assert recording_path is not None
        self.assertRegex(
            recording_path.name,
            r"^Video_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-\d{6}\.mp4$",
        )
        self.assertEqual(instance.stop_recording(), recording_path)
        self.assertFalse(instance.is_recording())


if __name__ == "__main__":
    unittest.main()
