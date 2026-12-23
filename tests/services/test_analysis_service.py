import unittest
from unittest.mock import patch, MagicMock
from PIL import Image
import numpy as np
import os

from src.services.analysis_service import AnalysisService

class TestAnalysisService(unittest.TestCase):
    """Unit tests for the AnalysisService."""

    def setUp(self):
        """Set up the test case."""
        self.service = AnalysisService()
        # Create a dummy image for testing
        self.test_image = Image.new("L", (100, 100), color=128)
        self.test_image_path = "test_image.jpg"
        self.test_image.save(self.test_image_path)

    def tearDown(self):
        """Tear down the test case."""
        if os.path.exists(self.test_image_path):
            os.remove(self.test_image_path)

    @patch("src.services.analysis_service.merge_images")
    def test_merge_images_success(self, mock_merge_images):
        """Test successful image merging."""
        mock_merge_images.return_value = self.test_image

        with patch("PIL.Image.open", MagicMock(return_value=self.test_image)):
            result = self.service.merge_images([self.test_image_path, self.test_image_path])

        self.assertEqual(result, self.test_image)
        self.assertEqual(mock_merge_images.call_count, 1)

    def test_merge_images_empty_list(self):
        """Test merging with an empty list of paths."""
        with self.assertRaises(ValueError):
            self.service.merge_images([])

    def test_merge_images_file_not_found(self):
        """Test merging with a non-existent file."""
        with self.assertRaises(FileNotFoundError):
            self.service.merge_images(["non_existent_file.jpg"])

    @patch("src.services.analysis_service.detect_laser_isocenter")
    def test_detect_laser_isocenter_success(self, mock_detect):
        """Test successful laser isocenter detection."""
        mock_detect.return_value = (50.0, 50.0)

        x, y = self.service.detect_laser_isocenter(self.test_image_path)

        self.assertEqual((x, y), (50.0, 50.0))
        mock_detect.assert_called_once()

    @patch("src.services.analysis_service.detect_dr_center")
    def test_detect_dr_center_success(self, mock_detect):
        """Test successful DR center detection."""
        mock_detect.return_value = (50, 50)

        x, y = self.service.detect_dr_center(self.test_image_path)

        self.assertEqual((x, y), (50, 50))
        mock_detect.assert_called_once()

    @patch("src.services.analysis_service._load_starshot_class")
    def test_analyze_starshot_success(self, mock_load_starshot):
        """Test the full Starshot analysis workflow."""
        # Mocking pylinac's Starshot class and its methods
        mock_results_data = MagicMock()
        mock_results_data.passed = True
        mock_results_data.tolerance_mm = 0.5
        mock_results_data.circle_diameter_mm = 0.8
        mock_results_data.circle_center_x_y = (50, 50)

        mock_star_instance = MagicMock()
        mock_star_instance.results_data.return_value = mock_results_data
        mock_starshot = MagicMock(return_value=mock_star_instance)
        mock_load_starshot.return_value = mock_starshot

        merged_image = Image.new("RGB", (100, 100))
        laser_coords = (51.0, 51.0)
        dr_coords = (49, 49)

        results = self.service.analyze_starshot(merged_image, laser_coords, dr_coords)

        self.assertTrue(results["passed"])
        self.assertAlmostEqual(results["circle_radius_mm"], 0.4)
        self.assertIn("analyzed_image_path", results)

        # Clean up the temporary file created by the service
        if os.path.exists(results["analyzed_image_path"]):
            os.remove(results["analyzed_image_path"])

    @patch("src.services.analysis_service._load_starshot_class")
    def test_analyze_starshot_offset_tolerance(self, mock_load_starshot):
        """Laser and DR distances must each be below 1 mm (7.72 px)."""
        data = mock_load_starshot.return_value.return_value.results_data.return_value
        data.passed = True
        data.circle_diameter_mm = 0.2
        data.circle_center_x_y = (50, 50)

        for laser, dr, laser_ok, dr_ok in (
            ((57.0, 50.0), (50, 57), True, True),
            ((58.0, 50.0), (50, 50), False, True),
            ((50.0, 50.0), (50, 42), True, False),
            ((56.0, 56.0), (50, 50), False, True),  # each axis < 1 mm, distance > 1 mm
        ):
            with self.subTest(laser=laser, dr=dr):
                results = self.service.analyze_starshot(Image.new("RGB", (100, 100)), laser, dr)
                os.remove(results["analyzed_image_path"])
                self.assertEqual(results["laser_passed"], laser_ok)
                self.assertEqual(results["dr_passed"], dr_ok)
                self.assertEqual(results["passed"], laser_ok and dr_ok)

    @patch("src.services.analysis_service._load_starshot_class")
    def test_analyze_starshot_input_is_lossless(self, mock_load_starshot):
        """pylinac must receive the merged pixels unchanged, including RGBA input."""
        pixels = np.random.default_rng(0).integers(0, 256, (40, 40, 4), dtype=np.uint8)
        seen = {}

        def fake_starshot(path, **_kwargs):
            seen["path"] = path
            with Image.open(path) as img:
                seen["pixels"] = np.array(img)
            raise RuntimeError("stop here")

        mock_load_starshot.return_value = fake_starshot
        with self.assertRaisesRegex(RuntimeError, "stop here"):
            self.service.analyze_starshot(Image.fromarray(pixels), (0.0, 0.0), (0, 0))

        np.testing.assert_array_equal(seen["pixels"], pixels)
        self.assertFalse(os.path.exists(seen["path"]))

    def test_detect_laser_isocenter_uses_green_signal(self):
        """A brighter white line must not distract from the green laser cross."""
        pixels = np.zeros((400, 400, 3), dtype=np.uint8)
        pixels[:, 178:183, 1] = 200
        pixels[218:223, :, 1] = 200
        pixels[:, 300:310] = 255
        path = "test_laser.png"
        Image.fromarray(pixels).save(path)
        self.addCleanup(os.remove, path)

        x, y = self.service.detect_laser_isocenter(path)
        self.assertAlmostEqual(x, 180, delta=1)
        self.assertAlmostEqual(y, 220, delta=1)

    @patch("src.services.analysis_service._load_starshot_class")
    def test_analyze_starshot_requires_pylinac(self, mock_load_starshot):
        """Test that missing pylinac only fails at analysis time."""
        mock_load_starshot.side_effect = RuntimeError(
            "Final Starshot analysis requires the optional 'pylinac' dependency."
        )

        with self.assertRaises(RuntimeError):
            self.service.analyze_starshot(Image.new("RGB", (100, 100)), (0.0, 0.0), (0, 0))

if __name__ == "__main__":
    unittest.main()
