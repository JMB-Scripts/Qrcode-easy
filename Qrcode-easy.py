import sys
import io
import qrcode
from qrcode.image.styledpil import StyledPilImage
from qrcode.image.styles.moduledrawers.pil import (
    SquareModuleDrawer,
    GappedSquareModuleDrawer,
    CircleModuleDrawer,
    RoundedModuleDrawer,
    VerticalBarsDrawer,
    HorizontalBarsDrawer,
)
from qrcode.image.styles.colormasks import (
    SolidFillColorMask,
    RadialGradiantColorMask,
    SquareGradiantColorMask,
    HorizontalGradiantColorMask,
    VerticalGradiantColorMask,
)
from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLabel, QLineEdit, QPushButton, QComboBox, QFileDialog,
    QMessageBox, QColorDialog, QGroupBox, QSlider
)
from PyQt5.QtGui import QPixmap, QColor
from PyQt5.QtCore import Qt, QTimer


# QR versions that place a structural alignment target in the dead center of the grid
CENTER_ALIGNMENT_VERSIONS = set(range(7, 14))  # Versions 7 through 13


class QRCodeGeneratorApp(QWidget):
    """
    QR Code Generator v5 (Styled, Live Preview & Readability Guard)
    """

    def __init__(self):
        super().__init__()
        # Default colors (RGB)
        self.primary_color = QColor("#1f4e78")    # Deep blue
        self.secondary_color = QColor("#21918c")  # Teal / Viridis
        self.bg_color = QColor("#ffffff")         # White
        self.logo_path = None
        self.current_pil_image = None
        self.last_qr_version = None
        self.last_warnings = []

        # Debounce for expensive preview rebuilds (slider drags, typing)
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(150)
        self._preview_timer.timeout.connect(self.update_preview)

        self.initUI()
        self.update_preview()

    def initUI(self):
        self.setWindowTitle("Qrcode-easy-v5")
        self.setMinimumSize(760, 480)

        root_layout = QHBoxLayout()

        # --- LEFT COLUMN: SETTINGS ---
        controls_layout = QVBoxLayout()

        # 1. Content & Filename
        data_group = QGroupBox("Content")
        data_form = QFormLayout()

        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("https://...")
        self.url_input.setText("")
        self.url_input.textChanged.connect(self.update_preview)
        data_form.addRow("URL / Text:", self.url_input)

        data_group.setLayout(data_form)
        controls_layout.addWidget(data_group)

        # 2. Shape & Style
        style_group = QGroupBox("Shape and Colors")
        style_form = QFormLayout()

        self.shape_selector = QComboBox()
        self.shape_selector.addItems([
            "Rounded Squares",
            "Circles (Dots)",
            "Gapped Squares",
            "Vertical Bars",
            "Horizontal Bars",
            "Classic Squares"
        ])
        self.shape_selector.currentIndexChanged.connect(self.update_preview)
        style_form.addRow("Module Shape:", self.shape_selector)

        self.gradient_selector = QComboBox()
        self.gradient_selector.addItems([
            "Radial Gradient",
            "Horizontal Gradient",
            "Vertical Gradient",
            "Square Gradient",
            "Solid Color"
        ])
        self.gradient_selector.currentIndexChanged.connect(self.on_gradient_changed)
        style_form.addRow("Color Mode:", self.gradient_selector)

        # Color picker buttons
        colors_btn_layout = QHBoxLayout()

        self.btn_primary = QPushButton("Color 1")
        self.btn_primary.clicked.connect(lambda: self.pick_color("primary"))

        self.btn_secondary = QPushButton("Color 2")
        self.btn_secondary.clicked.connect(lambda: self.pick_color("secondary"))

        self.btn_bg = QPushButton("Background")
        self.btn_bg.clicked.connect(lambda: self.pick_color("bg"))

        colors_btn_layout.addWidget(self.btn_primary)
        colors_btn_layout.addWidget(self.btn_secondary)
        colors_btn_layout.addWidget(self.btn_bg)
        style_form.addRow("Palette:", colors_btn_layout)

        self.update_color_buttons()
        style_group.setLayout(style_form)
        controls_layout.addWidget(style_group)

        # 3. Center Logo
        logo_group = QGroupBox("Center Logo (Optional)")
        logo_outer = QVBoxLayout()
        logo_layout = QHBoxLayout()

        self.logo_label = QLabel("No logo")
        self.logo_label.setStyleSheet("color: gray; font-style: italic;")

        btn_load_logo = QPushButton("Browse...")
        btn_load_logo.setToolTip("Supported formats: PNG, JPG, JPEG, WEBP")
        btn_load_logo.clicked.connect(self.select_logo)

        btn_clear_logo = QPushButton("✕")
        btn_clear_logo.setFixedWidth(30)
        btn_clear_logo.setToolTip("Remove logo")
        btn_clear_logo.clicked.connect(self.clear_logo)

        logo_layout.addWidget(self.logo_label, stretch=1)
        logo_layout.addWidget(btn_load_logo)
        logo_layout.addWidget(btn_clear_logo)

        # Logo size slider (10% to 30%, default 18%)
        size_layout = QHBoxLayout()
        size_title = QLabel("Logo Size:")
        self.logo_size_slider = QSlider(Qt.Horizontal)
        self.logo_size_slider.setRange(10, 30)
        self.logo_size_slider.setValue(18)
        self.logo_size_slider.setEnabled(False)
        self.logo_size_slider.valueChanged.connect(self.on_logo_size_changed)

        self.logo_size_value_label = QLabel("18 %")
        self.logo_size_value_label.setFixedWidth(40)
        self.logo_size_value_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        size_layout.addWidget(size_title)
        size_layout.addWidget(self.logo_size_slider, stretch=1)
        size_layout.addWidget(self.logo_size_value_label)

        logo_hint = QLabel("Tip: Keeping size ≤ 18 % avoids covering the center alignment marker on long URLs.")
        logo_hint.setStyleSheet("color: gray; font-size: 8pt; font-style: italic;")
        logo_hint.setWordWrap(True)

        logo_outer.addLayout(logo_layout)
        logo_outer.addLayout(size_layout)
        logo_outer.addWidget(logo_hint)
        logo_group.setLayout(logo_outer)
        controls_layout.addWidget(logo_group)

        controls_layout.addStretch()

        # Action buttons
        action_layout = QHBoxLayout()
        save_button = QPushButton("Save PNG")
        save_button.setStyleSheet("font-weight: bold; padding: 6px;")
        save_button.clicked.connect(self.save_qr_code)

        quit_button = QPushButton("Quit")
        quit_button.clicked.connect(self.close)

        action_layout.addWidget(save_button)
        action_layout.addWidget(quit_button)
        controls_layout.addLayout(action_layout)

        # --- RIGHT COLUMN: PREVIEW & DIAGNOSTICS ---
        preview_group = QGroupBox("Live Preview & Diagnostics")
        preview_layout = QVBoxLayout()

        self.preview_label = QLabel()
        self.preview_label.setAlignment(Qt.AlignCenter)
        self.preview_label.setMinimumSize(320, 320)
        self.preview_label.setStyleSheet(
            "background-color: #2b2b2b; border: 1px solid #555; border-radius: 6px;"
        )

        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.status_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.status_label.setStyleSheet(
            "padding: 8px; border-radius: 5px; font-size: 9pt;"
        )

        preview_layout.addWidget(self.preview_label, stretch=1)
        preview_layout.addWidget(self.status_label)
        preview_group.setLayout(preview_layout)

        root_layout.addLayout(controls_layout, stretch=1)
        root_layout.addWidget(preview_group, stretch=1)
        self.setLayout(root_layout)

    def _relative_luminance(self, qcolor):
        """Calculate WCAG relative luminance (0.0 = black, 1.0 = white)."""
        channels = []
        for c in (qcolor.redF(), qcolor.greenF(), qcolor.blueF()):
            if c <= 0.03928:
                channels.append(c / 12.92)
            else:
                channels.append(((c + 0.055) / 1.055) ** 2.4)
        return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]

    def _contrast_ratio(self, c1, c2):
        """Calculate WCAG contrast ratio (1:1 to 21:1)."""
        l1 = self._relative_luminance(c1)
        l2 = self._relative_luminance(c2)
        lighter, darker = max(l1, l2), min(l1, l2)
        return (lighter + 0.05) / (darker + 0.05)

    def update_color_buttons(self):
        """Update button backgrounds and auto-adjust label text contrast."""
        for btn, color in [
            (self.btn_primary, self.primary_color),
            (self.btn_secondary, self.secondary_color),
            (self.btn_bg, self.bg_color),
        ]:
            luminance = (0.299 * color.red() + 0.587 * color.green() + 0.114 * color.blue())
            text_color = "#000000" if luminance > 140 else "#ffffff"
            btn.setStyleSheet(
                f"background-color: {color.name()}; color: {text_color}; "
                f"border: 1px solid #888; padding: 4px; border-radius: 4px;"
            )

    def pick_color(self, target):
        initial = {
            "primary": self.primary_color,
            "secondary": self.secondary_color,
            "bg": self.bg_color
        }[target]

        color = QColorDialog.getColor(initial, self, "Select a Color")
        if color.isValid():
            if target == "primary":
                self.primary_color = color
            elif target == "secondary":
                self.secondary_color = color
            else:
                self.bg_color = color
            self.update_color_buttons()
            self.update_preview()

    def on_gradient_changed(self):
        is_solid = (self.gradient_selector.currentText() == "Solid Color")
        self.btn_secondary.setEnabled(not is_solid)
        self.update_preview()

    def on_logo_size_changed(self, value):
        self.logo_size_value_label.setText(f"{value} %")
        self._preview_timer.start()

    def select_logo(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select a Logo", "", "Images (*.png *.jpg *.jpeg *.webp)"
        )
        if path:
            self.logo_path = path
            short_name = path.split("/")[-1].split("\\")[-1]
            self.logo_label.setText(short_name)
            self.logo_label.setStyleSheet("color: palette(text); font-style: normal;")
            self.logo_size_slider.setEnabled(True)
            self.update_preview()

    def clear_logo(self):
        self.logo_path = None
        self.logo_label.setText("No logo")
        self.logo_label.setStyleSheet("color: gray; font-style: italic;")
        self.logo_size_slider.setEnabled(False)
        self.update_preview()

    def _qcolor_to_rgb(self, qcolor):
        return (qcolor.red(), qcolor.green(), qcolor.blue())

    def evaluate_readability(self, version, ratio_pct):
        """Check for common scanning pitfalls (center alignment obstruction, low contrast)."""
        warnings = []
        has_center_target = version in CENTER_ALIGNMENT_VERSIONS

        if self.logo_path and has_center_target and ratio_pct > 18:
            warnings.append(
                f"Logo too large ({ratio_pct} %) for a Version {version} grid: "
                f"it covers the center alignment marker. Reduce to ≤ 18 % or shorten the URL."
            )
        elif self.logo_path and ratio_pct > 25:
            warnings.append(
                f"Large logo ({ratio_pct} %): may exceed Error Correction H (30 %) recovery capacity."
            )

        is_solid = (self.gradient_selector.currentText() == "Solid Color")
        cr1 = self._contrast_ratio(self.primary_color, self.bg_color)
        cr2 = cr1 if is_solid else self._contrast_ratio(self.secondary_color, self.bg_color)
        min_cr = min(cr1, cr2)

        if min_cr < 3.0:
            warnings.append(
                f"Low contrast ({min_cr:.1f}:1) between modules and background: "
                f"darken the foreground colors for reliable scanning."
            )

        return warnings

    def update_status_banner(self, version, warnings):
        grid_size = 17 + 4 * version
        header = f"<b>Grid:</b> Version {version} ({grid_size}×{grid_size} modules)"

        if not warnings:
            self.status_label.setStyleSheet(
                "background-color: #1e3a2f; color: #b7f0d4; "
                "border: 1px solid #2e6b52; padding: 8px; border-radius: 5px; font-size: 9pt;"
            )
            self.status_label.setText(f"{header}<br>✅ Optimal scan readability.")
        else:
            self.status_label.setStyleSheet(
                "background-color: #4a2518; color: #ffd4c4; "
                "border: 1px solid #a84325; padding: 8px; border-radius: 5px; font-size: 9pt;"
            )
            details = "<br>".join(f"⚠️ {w}" for w in warnings)
            self.status_label.setText(f"{header}<br>{details}")

    def build_qr_image(self):
        url = self.url_input.text().strip() or "https://example.com"

        shape_map = {
            "Rounded Squares": RoundedModuleDrawer(),
            "Circles (Dots)": CircleModuleDrawer(),
            "Gapped Squares": GappedSquareModuleDrawer(),
            "Vertical Bars": VerticalBarsDrawer(),
            "Horizontal Bars": HorizontalBarsDrawer(),
            "Classic Squares": SquareModuleDrawer(),
        }
        drawer = shape_map[self.shape_selector.currentText()]

        c1 = self._qcolor_to_rgb(self.primary_color)
        c2 = self._qcolor_to_rgb(self.secondary_color)
        bg = self._qcolor_to_rgb(self.bg_color)

        grad_type = self.gradient_selector.currentText()
        if grad_type == "Solid Color":
            mask = SolidFillColorMask(back_color=bg, front_color=c1)
        elif grad_type == "Radial Gradient":
            mask = RadialGradiantColorMask(back_color=bg, center_color=c1, edge_color=c2)
        elif grad_type == "Horizontal Gradient":
            mask = HorizontalGradiantColorMask(back_color=bg, left_color=c1, right_color=c2)
        elif grad_type == "Vertical Gradient":
            mask = VerticalGradiantColorMask(back_color=bg, top_color=c1, bottom_color=c2)
        else:
            mask = SquareGradiantColorMask(back_color=bg, center_color=c1, edge_color=c2)

        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_H,
            box_size=12,
            border=3,
        )
        qr.add_data(url)
        qr.make(fit=True)

        ratio_pct = self.logo_size_slider.value()
        img = qr.make_image(
            image_factory=StyledPilImage,
            module_drawer=drawer,
            color_mask=mask,
            embeded_image_path=self.logo_path,
            embeded_image_ratio=ratio_pct / 100.0
        )

        self.last_qr_version = qr.version
        self.last_warnings = self.evaluate_readability(qr.version, ratio_pct)
        self.update_status_banner(qr.version, self.last_warnings)
        return img

    def update_preview(self):
        try:
            pil_img = self.build_qr_image()
            self.current_pil_image = pil_img

            buf = io.BytesIO()
            pil_img.save(buf, format="PNG")
            pixmap = QPixmap()
            pixmap.loadFromData(buf.getvalue())

            scaled = pixmap.scaled(
                300, 300, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            self.preview_label.setPixmap(scaled)
        except Exception as e:
            self.preview_label.setText(f"Preview error:\n{e}")

    def save_qr_code(self):
        if not self.url_input.text().strip():
            QMessageBox.warning(self, "Missing Input", "Please enter a URL or text.")
            return

        if self.last_warnings:
            reply = QMessageBox.warning(
                self,
                "Scanning Risk Detected",
                "\n\n".join(self.last_warnings) + "\n\nSave anyway?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )
            if reply == QMessageBox.No:
                return

        output_filename = "my-qrcode.png"

        save_path, _ = QFileDialog.getSaveFileName(
            self, "Save QR Code", output_filename, "PNG Images (*.png)"
        )

        if save_path and self.current_pil_image:
            try:
                self.current_pil_image.save(save_path)
                QMessageBox.information(self, "Success", f"QR code saved:\n{save_path}")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Could not save file:\n{e}")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = QRCodeGeneratorApp()
    window.show()
    sys.exit(app.exec_())