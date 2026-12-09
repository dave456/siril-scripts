#
# Narrow band mixer for dual narrow band images (Ha + OIII)
#
# SPDX-License-Identifier: GPL-3.0
# Author: Dave Lindner (c) 2026 lindner234 <AT> gmail
#

import sirilpy as s
s.ensure_installed("PyQt6")
s.ensure_installed("astropy")
s.ensure_installed("numpy")

import os
import sys
import numpy as np

from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QFileDialog, QMessageBox, QGroupBox, QSlider
)
from PyQt6.QtCore import Qt
from astropy.io import fits


class NbMixerWindow(QWidget):
    def __init__(self):
        """ Constructor for our UI class """
        super().__init__()
        self.setWindowTitle(f"Dual Narrow Band Mixer")
        self.setFixedWidth(500)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)

        # Siril connection
        self.siril = s.SirilInterface()
        try:
            self.siril.connect()
        except s.SirilConnectionError:
            QMessageBox.critical(self, "Error", "Failed to connect to Siril")
            self.close()
            return

        try:
            self.siril.cmd("requires", "1.3.6")
        except s.CommandError:
            QMessageBox.critical(self, "Error", "Siril version requirement not met")
            self.siril.disconnect()
            self.close()
            return
        
        # initialize some member variables
        self.ha_file = ""
        self.oiii_file = ""
        # percentage of each component in each output channel (may exceed 100)
        self.mix = {
            "red": {"ha": 100, "oiii": 0},
            "green": {"ha": 50, "oiii": 50},
            "blue": {"ha": 0, "oiii": 100},
        }
        # normalization parameters
        self.reject_low = 0.05
        self.reject_high = 0.95
        self.strength = 1.0
        
        self.create_widgets()


    def create_widgets(self):
        layout = QVBoxLayout()
        self.setLayout(layout)

        # ui constants
        LABEL_WIDTH = 20
        VALUE_LABEL_WIDTH = 70
        MAX_PERCENT = 200

        # create a box for our columns
        comps_box = QGroupBox(" Components ")
        comps_box.setLayout(QVBoxLayout())
    
        # add HA row
        ha_row = QHBoxLayout()
        ha_label = QLabel("Ha:")
        ha_label.setFixedWidth(LABEL_WIDTH)
        ha_row.addWidget(ha_label)
        self.ha_line = QLineEdit()
        ha_row.addWidget(self.ha_line, 1)
        ha_btn = QPushButton("Select")
        ha_btn.clicked.connect(lambda: self.on_select_file("ha_file", self.ha_line))
        ha_row.addWidget(ha_btn)
        ha_row.setContentsMargins(0, 0, 0, 0)
        ha_row.setSpacing(6)
        comps_box.layout().addLayout(ha_row)

        # add OIII row
        oiii_row = QHBoxLayout()
        oiii_label = QLabel("OIII:")
        oiii_label.setFixedWidth(LABEL_WIDTH)
        oiii_row.addWidget(oiii_label)
        self.oiii_line = QLineEdit()
        oiii_row.addWidget(self.oiii_line, 1)
        oiii_btn = QPushButton("Select")
        oiii_btn.clicked.connect(lambda: self.on_select_file("oiii_file", self.oiii_line))
        oiii_row.addWidget(oiii_btn)
        oiii_row.setContentsMargins(0, 0, 0, 0)
        oiii_row.setSpacing(6)
        comps_box.layout().addLayout(oiii_row)

        layout.addWidget(comps_box)
        layout.addSpacing(10)

        # Add Normalization component
        norm_box = QGroupBox(" Normalization ")
        norm_box.setLayout(QVBoxLayout())

        # reject_low slider
        reject_low_row = QHBoxLayout()
        reject_low_name_label = QLabel("Reject Low:")
        reject_low_name_label.setFixedWidth(80)
        reject_low_row.addWidget(reject_low_name_label)
        reject_low_slider = QSlider(Qt.Orientation.Horizontal)
        reject_low_slider.setRange(0, 100)
        reject_low_slider.setValue(int(self.reject_low * 100))
        reject_low_slider.valueChanged.connect(self.on_reject_low_changed)
        reject_low_row.addWidget(reject_low_slider, 1)
        self.reject_low_value_label = QLabel(f"{self.reject_low:.2f}")
        self.reject_low_value_label.setFixedWidth(40)
        reject_low_row.addWidget(self.reject_low_value_label)
        norm_box.layout().addLayout(reject_low_row)

        # reject_high slider
        reject_high_row = QHBoxLayout()
        reject_high_name_label = QLabel("Reject High:")
        reject_high_name_label.setFixedWidth(80)
        reject_high_row.addWidget(reject_high_name_label)
        reject_high_slider = QSlider(Qt.Orientation.Horizontal)
        reject_high_slider.setRange(0, 100)
        reject_high_slider.setValue(int(self.reject_high * 100))
        reject_high_slider.valueChanged.connect(self.on_reject_high_changed)
        reject_high_row.addWidget(reject_high_slider, 1)
        self.reject_high_value_label = QLabel(f"{self.reject_high:.2f}")
        self.reject_high_value_label.setFixedWidth(40)
        reject_high_row.addWidget(self.reject_high_value_label)
        norm_box.layout().addLayout(reject_high_row)

        # strength slider
        strength_row = QHBoxLayout()
        strength_name_label = QLabel("Strength:")
        strength_name_label.setFixedWidth(80)
        strength_row.addWidget(strength_name_label)
        strength_slider = QSlider(Qt.Orientation.Horizontal)
        strength_slider.setRange(0, 200)
        strength_slider.setValue(int(self.strength * 100))
        strength_slider.valueChanged.connect(self.on_strength_changed)
        strength_row.addWidget(strength_slider, 1)
        self.strength_value_label = QLabel(f"{self.strength * 100:.0f}%")
        self.strength_value_label.setFixedWidth(40)
        strength_row.addWidget(self.strength_value_label)
        norm_box.layout().addLayout(strength_row)

        layout.addWidget(norm_box)
        layout.addSpacing(10)

        # Add Blender component
        blender_box = QGroupBox(" Mixer ")
        blender_box.setLayout(QVBoxLayout())

        # one Ha slider and one OIII slider per output channel
        for channel in ("red", "green", "blue"):
            box = QGroupBox(f"{channel.capitalize()}  ")
            box.setLayout(QVBoxLayout())
            box.setFlat(True)
            blender_box.layout().addWidget(box)

            for comp, comp_name in (("ha", "Ha"), ("oiii", "OIII")):
                row = QHBoxLayout()
                name_label = QLabel(f"{comp_name}:")
                name_label.setFixedWidth(40)
                row.addWidget(name_label)
                slider = QSlider(Qt.Orientation.Horizontal)
                slider.setRange(0, MAX_PERCENT)
                slider.setValue(self.mix[channel][comp])
                value_label = QLabel(f"{self.mix[channel][comp]}%")
                value_label.setFixedWidth(50)
                slider.valueChanged.connect(
                    lambda value, c=channel, k=comp, n=comp_name, lbl=value_label:
                        self.on_slider_changed(c, k, n, lbl, value))
                row.addWidget(slider, 1)
                row.addWidget(value_label)
                box.layout().addLayout(row)

        layout.addWidget(blender_box)
        layout.addSpacing(10)

        # Blend button
        blend_btn = QPushButton("Blend")
        blend_btn.clicked.connect(self.on_blend)
        blend_btn.setFixedWidth(80)
        layout.addWidget(blend_btn, alignment=Qt.AlignmentFlag.AlignCenter)
    
    
    def on_select_file(self, file_attr: str, lineedit: QLineEdit):
        """ File selection button callback """
        path, _ = QFileDialog.getOpenFileName(self, "Select file", "", "FITS files (*.fits *.fit *.fts *.fits.gz *.fit.gz *.fz *.fz2);;All files (*)")
        if path:
            lineedit.setText(os.path.basename(path))
            setattr(self, file_attr, path)

    def on_slider_changed(self, channel, comp, comp_name, label, value):
        """ Any mixer slider changed """
        self.mix[channel][comp] = value
        label.setText(f"{value}%")

    def on_reject_low_changed(self, value):
        """ Reject low slider changed """
        self.reject_low = value / 100.0
        self.reject_low_value_label.setText(f"{self.reject_low:.2f}")

    def on_reject_high_changed(self, value):
        """ Reject high slider changed """
        self.reject_high = value / 100.0
        self.reject_high_value_label.setText(f"{self.reject_high:.2f}")

    def on_strength_changed(self, value):
        """ Strength slider changed """
        self.strength = value / 100.0
        self.strength_value_label.setText(f"{self.strength * 100:.0f}%")

    def normalize_oiii(self, ha_data: np.ndarray, oiii_data: np.ndarray, 
                      reject_low: float = 0.05, reject_high: float = 0.92,
                      strength: float = 1.0) -> np.ndarray:
        """ 
        Normalize OIII data to match Ha median level while minimizing noise amplification.
        
        Uses percentiles within the valid data range (reject_low to reject_high) to calculate
        the scaling factor, avoiding noisy data at the extremes.
        
        Args:
            ha_data: Ha channel data
            oiii_data: OIII channel data  
            reject_low: Lower percentile threshold (default 0.05 = 5th percentile)
            reject_high: Upper percentile threshold (default 0.92 = 92nd percentile)
            strength: Normalization strength multiplier (default 1.0 = 100%)
                     0.0 = no normalization, 1.0 = full normalization, >1.0 = over-normalize
        
        Returns:
            Normalized OIII data
        """
        # Calculate percentile bounds for valid data range
        ha_low = np.percentile(ha_data, reject_low * 100)
        ha_high = np.percentile(ha_data, reject_high * 100)
        oiii_low = np.percentile(oiii_data, reject_low * 100)
        oiii_high = np.percentile(oiii_data, reject_high * 100)
        
        # Mask data within valid range
        ha_mask = (ha_data >= ha_low) & (ha_data <= ha_high)
        oiii_mask = (oiii_data >= oiii_low) & (oiii_data <= oiii_high)
        combined_mask = ha_mask & oiii_mask
        
        # Calculate median of valid data
        if np.any(combined_mask):
            ha_median = np.median(ha_data[combined_mask])
            oiii_median = np.median(oiii_data[combined_mask])
        else:
            ha_median = np.median(ha_data)
            oiii_median = np.median(oiii_data)
        
        # Avoid division by zero
        if oiii_median == 0:
            return oiii_data
        
        # Calculate base scale factor
        scale_factor = ha_median / oiii_median
        
        # Apply strength modifier (interpolate between 1.0 and scale_factor)
        adjusted_scale = 1.0 + (scale_factor - 1.0) * strength
        
        # Scale OIII to match Ha median level
        normalized_oiii = oiii_data * adjusted_scale
        
        # Clip to [0, 1] range if needed
        if np.any(normalized_oiii > 1.0) or np.any(normalized_oiii < 0):
            normalized_oiii = np.clip(normalized_oiii, 0, 1)
        
        return normalized_oiii


    def get_unique_filename(self, base_name: str) -> str:
        """ Generate a unique filename by appending a number if the file exists """
        if not os.path.exists(base_name):
            return base_name
        
        # Split filename and extension
        name, ext = os.path.splitext(base_name)
        counter = 2
        while os.path.exists(f"{name}-{counter}{ext}"):
            counter += 1
        return f"{name}-{counter}{ext}"
    
    def on_blend(self):
        """ Blend button callback """
        if not self.ha_file or not self.oiii_file:
            QMessageBox.warning(self, "Warning", "Please select both Ha and OIII files")
            return

        try:
            # Load images
            ha_data = fits.getdata(self.ha_file)
            oiii_data = fits.getdata(self.oiii_file)

            # Normalize OIII to match Ha median level using UI-controlled parameters
            oiii_data = self.normalize_oiii(ha_data, oiii_data, self.reject_low, self.reject_high, self.strength)

            # Create RGB channels
            channels = [(self.mix[c]["ha"] / 100) * ha_data + (self.mix[c]["oiii"] / 100) * oiii_data
                        for c in ("red", "green", "blue")]

            # Ensure output shape (3, height, width) as Siril expects planes-first format
            combined_data = np.array(channels, dtype=np.float32)

            # Clip values to the range [0, 1] to avoid pixels greater than 1.0, this will
            # likely make the image uglier at these points, but should be obvious and force
            # the user to adjust the mixer accordingly.
            np.minimum(combined_data, 1.0, out=combined_data)

            # grab the fits header from the Ha file
            with fits.open(self.ha_file) as hdul:
                header = hdul[0].header
            r, g, b = self.mix["red"], self.mix["green"], self.mix["blue"]
            header.add_history(f"NarrowBandMixer (Ha/OII) mix: R({r['ha']}%/{r['oiii']}%), "
                               f"G({g['ha']}%/{g['oiii']}%), B({b['ha']}%/{b['oiii']}%)")

            #out_name = self.get_unique_filename("NB-Blended.fits")
            out_name = "Unsaved-NB-Blended.fits"
            hdu = fits.PrimaryHDU(combined_data, header=header)
            hdu.writeto(out_name, overwrite=True)

            # Load into Siril
            self.siril.cmd("load", out_name)

        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to blend images: {str(e)}")

        finally:
            if os.path.exists(out_name):
                os.remove(out_name)

def main():
    app = QApplication(sys.argv)
    win = NbMixerWindow()
    win.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
