import tkinter as tk
from tkinter import filedialog, messagebox
import logging
import cv2
import os
from PIL import Image
import numpy as np
from typing import Optional

from src.services.video_stream_service import VideoStreamService
from src.services.config_service import ConfigService, StarshotConfig
from src.services.analysis_service import AnalysisService
from src.ui.main_window import MainWindow
from src.ui.config_editor import ConfigEditor

class ApplicationController:
    """The main controller for the Starshot Analyzer application."""

    def __init__(self, root: MainWindow):
        self.root = root
        self.config_service = ConfigService(config_file="config.ini")
        self.analysis_service = AnalysisService()
        self.config: StarshotConfig = self.config_service.load_config()

        self.video_stream: Optional[VideoStreamService] = None
        self.laser_coords: Optional[tuple] = None
        self.dr_coords: Optional[tuple] = None
        self.merged_image: Optional[Image.Image] = None
        self._is_closing = False
        self._connection_state = "disconnected"

    def run(self):
        """Run the application's main loop."""
        self.root.mainloop()

    def log(self, message: str):
        """Log a message to the UI and the log file."""
        self.root.log(message)
        logging.info(message)

    def on_closing(self):
        """Handle the window closing event."""
        if self._is_closing:
            return

        if messagebox.askokcancel("Exit", "Are you sure you want to exit?"):
            self._is_closing = True
            self.root.begin_shutdown()

            if self.video_stream:
                self.video_stream.stop()
                self.video_stream = None

            try:
                self.root.quit()
            finally:
                self.root.destroy()

    def connect_camera(self):
        """Connect to the video stream."""
        if self.video_stream and self.video_stream.is_alive():
            self.log("Already connected.")
            return

        stream_url = f'http://{self.config.network.ip_address_app}:8000/stream.mjpg'
        self.video_stream = VideoStreamService(video_source=stream_url, callback=self.on_frame_received)
        self.video_stream.start()

        self._connection_state = "connecting"
        self.log(f"Connecting to {self.config.network.ip_address_app}...")

    def refresh_connection_state(self) -> str:
        """Return "connected", "connecting" or "disconnected", logging any change."""
        if self.video_stream is None or not self.video_stream.is_alive():
            state = "disconnected"
        elif self.video_stream.is_camera_online():
            state = "connected"
        else:
            state = "connecting"

        if state != self._connection_state:
            self._connection_state = state
            self.log({
                "connected": "Camera connected.",
                "connecting": "Camera connection lost. Reconnecting...",
                "disconnected": "Camera not reachable. Disconnected.",
            }[state])
        return state

    def on_frame_received(self, frame: np.ndarray):
        """Callback for the video stream service."""
        if self._is_closing:
            return

        cfg = self.config.crop
        cropped_frame = frame[cfg.crop_y : cfg.crop_y + cfg.crop_h, cfg.crop_x : cfg.crop_x + cfg.crop_w]

        rgb_img = cv2.cvtColor(cropped_frame, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(rgb_img)

        def update_stream_image():
            if self._is_closing or not self.root.winfo_exists():
                return
            self.root.update_image_label(self.root.lbl_stream, self.root.frame_streaming, pil_img)

        self.root.after(0, update_stream_image)

    def _save_frame(self, filepath: str, frame: np.ndarray, description: str) -> bool:
        """Write a frame to disk and log whether it was really saved."""
        try:
            saved = cv2.imwrite(filepath, frame)
        except cv2.error as e:
            self.log(f"Error saving {description} image: {e}")
            return False

        if saved:
            self.log(f"Saved {description} image to {filepath}")
        else:
            self.log(f"Error saving {description} image: could not write {filepath}")
        return saved

    def capture_image(self, image_type: str) -> Optional[str]:
        """Capture the current frame and save it to a file."""
        if not (self.video_stream and self.video_stream.is_camera_online()):
            self.log("Camera not connected.")
            return None

        frame = self.video_stream.get_current_frame()
        if frame is None:
            self.log("Failed to get frame.")
            return None

        filename = f"{image_type}_{self.root.cmb_angle.get()}.jpg"
        filepath = filedialog.asksaveasfilename(
            defaultextension=".jpg",
            initialfile=filename,
            filetypes=[("JPEG files", "*.jpg")],
        )
        if filepath and self._save_frame(filepath, frame, image_type):
            return filepath
        return None

    def capture_laser(self):
        """Capture and process the laser image."""
        filepath = self.capture_image("Laser")
        if filepath:
            self.laser_coords = None
            self.root.clear_results()
            try:
                self.laser_coords = self.analysis_service.detect_laser_isocenter(filepath)
                self.log(f"Laser isocenter detected at: {self.laser_coords[0]:.2f}, {self.laser_coords[1]:.2f}")
            except Exception as e:
                self.log(f"Laser detection failed: {e}")

    def capture_dr(self):
        """Capture and process the DR image."""
        filepath = self.capture_image("DR")
        if filepath:
            self.dr_coords = None
            self.root.clear_results()
            try:
                self.dr_coords = self.analysis_service.detect_dr_center(filepath)
                self.log(f"DR center detected at: {self.dr_coords}")
            except Exception as e:
                self.log(f"DR detection failed: {e}")

    def load_laser_file(self):
        """Load an existing Laser image file from disk for analysis."""
        filepath = filedialog.askopenfilename(
            title="Select Laser Image",
            filetypes=[("JPEG files", "*.jpg"), ("PNG files", "*.png"), ("All files", "*.*")]
        )
        if filepath:
            self.laser_coords = None
            self.root.clear_results()
            try:
                self.laser_coords = self.analysis_service.detect_laser_isocenter(filepath)
                self.log(f"Loaded Laser isocenter from file: {self.laser_coords[0]:.2f}, {self.laser_coords[1]:.2f}")
            except Exception as e:
                self.log(f"File Laser detection failed: {e}")

    def load_dr_file(self):
        """Load an existing DR image file from disk for analysis."""
        filepath = filedialog.askopenfilename(
            title="Select DR Image",
            filetypes=[("JPEG files", "*.jpg"), ("PNG files", "*.png"), ("All files", "*.*")]
        )
        if filepath:
            self.dr_coords = None
            self.root.clear_results()
            try:
                self.dr_coords = self.analysis_service.detect_dr_center(filepath)
                self.log(f"Loaded DR center from file: {self.dr_coords}")
            except Exception as e:
                self.log(f"File DR detection failed: {e}")

    def toggle_starline_capture(self):
        """Toggle the starline capture mode."""
        capturing = self.video_stream is not None and self.video_stream.is_calculation_enabled()
        # Stopping must stay possible after the camera drops out mid-capture.
        if not capturing and not (self.video_stream and self.video_stream.is_camera_online()):
            self.log("Camera not connected.")
            return

        if not capturing:
            self.video_stream.enable_calculation()
            self.video_stream.reset_calculation()
            self.root.btn_capture.config(text="Stop Capture")
            self.log("Starline capture started...")
        else:
            self.video_stream.disable_calculation()
            self.root.btn_capture.config(text="Capture Starline")
            brightest_frame = self.video_stream.get_brightest_frame()

            if brightest_frame is not None:
                filename = f"Starline_{self.root.cmb_angle.get()}.jpg"
                filepath = filedialog.asksaveasfilename(
                    defaultextension=".jpg",
                    initialfile=filename,
                    filetypes=[("JPEG files", "*.jpg")],
                )
                if filepath:
                    self._save_frame(filepath, brightest_frame, "starline")
            else:
                self.log("No brightest frame captured.")

    def merge_images(self):
        """Merge selected starline images."""
        filepaths = filedialog.askopenfilenames(
            title="Select Starline Images",
            filetypes=[("JPEG files", "*.jpg"), ("All files", "*.*")],
        )
        if not filepaths:
            return

        self.merged_image = None
        self.root.clear_image_label(self.root.lbl_starshot)
        self.root.clear_results()
        try:
            self.merged_image = self.analysis_service.merge_images(list(filepaths))
            self.root.update_image_label(self.root.lbl_starshot, self.root.frame_starshot, self.merged_image)
            self.log(f"Merged {len(filepaths)} images.")
        except Exception as e:
            self.log(f"Failed to merge images: {e}")

    def analyze(self):
        """Run the final Starshot analysis."""
        self.root.clear_results()
        if self.merged_image is None:
            self.log("No merged image available for analysis.")
            return
        if self.laser_coords is None:
            self.log("Laser isocenter has not been determined.")
            return
        if self.dr_coords is None:
            self.log("DR center has not been determined.")
            return

        try:
            results = self.analysis_service.analyze_starshot(
                self.merged_image, self.laser_coords, self.dr_coords
            )

            verdicts = ", ".join(
                f"{name} {'PASS' if results[key] else 'FAIL'}"
                for name, key in (
                    ("Wobble", "wobble_passed"), ("Laser", "laser_passed"), ("DR", "dr_passed")
                )
            )
            self.root.update_results(
                f"{results['circle_radius_mm']:.2f} mm",
                f"({results['laser_offset_mm'][0]:.2f}, {results['laser_offset_mm'][1]:.2f}) mm",
                f"({results['dr_offset_mm'][0]:.2f}, {results['dr_offset_mm'][1]:.2f}) mm",
                results['passed'],
                verdicts,
            )

            self.log(f"Analysis complete. Passed: {results['passed']} ({verdicts})")
            self.log(
                f"Min radius: {results['circle_radius_mm']:.2f} mm "
                f"(diameter {results['circle_diameter_mm']:.2f} mm)"
            )
            self.log(f"Rad center: ({results['radiation_center'][0]:.2f}, {results['radiation_center'][1]:.2f})")

            analyzed_img = Image.open(results['analyzed_image_path'])
            self.root.update_image_label(self.root.lbl_analyzed, self.root.frame_analyzed, analyzed_img)
            os.remove(results['analyzed_image_path'])

        except Exception as e:
            self.log(f"Analysis failed: {e}")
            logging.error(f"Analysis failed: {e}", exc_info=True)

    def edit_config(self):
        """Open the configuration editor window."""
        ConfigEditor(self.root, self, self.config_service, self.log)

    def on_config_saved(self):
        """Callback for when the configuration is saved."""
        self.config = self.config_service.load_config()
        self.log("Configuration reloaded.")

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler("starshot_analyzer.log"),
            logging.StreamHandler()
        ]
    )

    # Create the main window and controller, then link them
    root = MainWindow()
    app = ApplicationController(root)
    root.set_controller(app)
    app.run()
