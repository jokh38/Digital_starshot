"""Tests for ApplicationController state handling, using a mocked window."""
import unittest
from unittest.mock import MagicMock, patch

import numpy as np
from PIL import Image

import app


class TestApplicationController(unittest.TestCase):
    """Stale data must never survive a failed or changed input."""

    def setUp(self):
        with patch("app.ConfigService"):
            self.controller = app.ApplicationController(MagicMock())
        self.root = self.controller.root
        self.controller.analysis_service = MagicMock()

    def logged(self):
        return " ".join(call.args[0] for call in self.root.log.call_args_list)

    def test_failed_detection_discards_old_coordinates(self):
        service = self.controller.analysis_service
        service.detect_laser_isocenter.side_effect = ValueError("weak")
        service.detect_dr_center.side_effect = ValueError("weak")
        for action, name in (
            ("load_laser_file", "laser_coords"), ("capture_laser", "laser_coords"),
            ("load_dr_file", "dr_coords"), ("capture_dr", "dr_coords"),
        ):
            with self.subTest(action=action):
                setattr(self.controller, name, (1.0, 2.0))
                self.root.clear_results.reset_mock()
                with patch("app.filedialog.askopenfilename", return_value="x.jpg"), \
                        patch.object(self.controller, "capture_image", return_value="x.jpg"):
                    getattr(self.controller, action)()
                self.assertIsNone(getattr(self.controller, name))
                self.root.clear_results.assert_called_once()

    def test_failed_merge_discards_old_image(self):
        self.controller.merged_image = Image.new("L", (5, 5))
        self.controller.analysis_service.merge_images.side_effect = ValueError("size")
        with patch("app.filedialog.askopenfilenames", return_value=("a.jpg",)):
            self.controller.merge_images()
        self.assertIsNone(self.controller.merged_image)
        self.root.clear_results.assert_called_once()

    def test_failed_analysis_clears_results(self):
        self.controller.merged_image = Image.new("L", (5, 5))
        self.controller.laser_coords = self.controller.dr_coords = (1, 1)
        self.controller.analysis_service.analyze_starshot.side_effect = RuntimeError("no lines")
        with self.assertLogs(level="ERROR"):
            self.controller.analyze()
        self.root.clear_results.assert_called_once()
        self.root.update_results.assert_not_called()

    def test_unwritable_path_is_not_reported_as_saved(self):
        frame = np.zeros((9, 9, 3), dtype=np.uint8)
        self.assertFalse(self.controller._save_frame("/nonexistent/x.jpg", frame, "DR"))
        self.assertIn("Error saving", self.logged())
        self.assertNotIn("Saved", self.logged())

    def test_connection_state_follows_received_frames(self):
        with patch("app.VideoStreamService") as stream_class:
            self.controller.connect_camera()
        self.assertNotIn("connected", self.logged().lower())

        stream = stream_class.return_value
        stream.is_alive.return_value = True
        for online, expected in ((False, "connecting"), (True, "connected"), (False, "connecting")):
            stream.is_camera_online.return_value = online
            self.assertEqual(self.controller.refresh_connection_state(), expected)
        stream.is_alive.return_value = False
        self.assertEqual(self.controller.refresh_connection_state(), "disconnected")
        self.assertIn("Reconnecting", self.logged())

    def test_capture_can_be_stopped_while_offline(self):
        stream = self.controller.video_stream = MagicMock()
        stream.is_camera_online.return_value = False
        stream.is_calculation_enabled.return_value = True
        stream.get_brightest_frame.return_value = None
        self.controller.toggle_starline_capture()
        stream.disable_calculation.assert_called_once()


if __name__ == "__main__":
    unittest.main()
