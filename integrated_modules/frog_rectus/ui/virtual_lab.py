"""Responsive virtual organ bath experiment with complete recording."""

from ..qt_compat import (
    Signal, Qt, QTimer, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QLabel, QComboBox, QGroupBox, QSplitter, QTextEdit,
    QMessageBox, QScrollArea, QSizePolicy,
)
from ..simulation import (
    DRUG_LIBRARY, ExperimentState, get_agonists, get_antagonists,
    get_potentiators, dose_to_display, response_height_mm,
    generate_contraction_curve, generate_wash_curve,
)
from .concentration_input import ConcentrationInput
from .organ_bath import OrganBathWidget
from .live_graph import LiveGraphWidget
from .style import (
    TEXT_SECONDARY, BORDER, INSTITUTION_TEXT, INSTITUTION_LABEL_STYLE,
)


class VirtualLabScreen(QWidget):
    go_back = Signal()

    # Short forms keep the kymograph captions readable when several responses
    # are compressed into one view. The experiment log keeps the full names.
    SHORT_NAMES = {
        "Acetylcholine": "ACh",
        "Carbachol": "CCh",
        "Succinylcholine": "SCh",
        "Nicotine": "Nic",
        "d-Tubocurarine": "dTC",
        "Physostigmine": "Physo",
    }

    @classmethod
    def short_name(cls, name):
        return cls.SHORT_NAMES.get(name, name)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.state = ExperimentState()
        self.record_count = 0
        self._anim_queue = []
        self._anim_index = 0
        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._play_animation)
        self.setup_ui()

    def setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 9, 12, 12)
        root.setSpacing(8)

        top = QGridLayout()
        back_button = QPushButton("Back to home")
        back_button.setProperty("secondary", True)
        back_button.setMaximumWidth(150)
        back_button.clicked.connect(self.go_back.emit)
        top.addWidget(back_button, 0, 0, 2, 1)

        title = QLabel("Virtual Experiment Lab")
        title.setProperty("heading", True)
        title.setWordWrap(True)
        top.addWidget(title, 0, 1)
        institution = QLabel(INSTITUTION_TEXT)
        institution.setStyleSheet(INSTITUTION_LABEL_STYLE)
        institution.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        top.addWidget(institution, 0, 2)
        self.status_label = QLabel("Ready. Add a drug after tissue equilibration.")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(
            f"color: {TEXT_SECONDARY}; font-style: italic; padding: 2px 6px;"
        )
        top.addWidget(self.status_label, 1, 1)
        top.setColumnStretch(1, 1)
        root.addLayout(top)

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setChildrenCollapsible(False)

        left_content = QWidget()
        left_content.setMinimumWidth(292)
        left_layout = QVBoxLayout(left_content)
        left_layout.setContentsMargins(4, 4, 7, 7)
        left_layout.setSpacing(8)

        drug_group = QGroupBox("Agonist and final bath concentration")
        drug_layout = QGridLayout(drug_group)
        drug_layout.setContentsMargins(8, 6, 8, 6)
        drug_layout.setVerticalSpacing(5)
        drug_layout.addWidget(QLabel("Agonist"), 0, 0)
        self.agonist_combo = QComboBox()
        self.agonist_combo.addItems(list(get_agonists().keys()))
        self.agonist_combo.currentTextChanged.connect(self._update_material_note)
        drug_layout.addWidget(self.agonist_combo, 0, 1)
        drug_layout.addWidget(QLabel("Concentration"), 1, 0)
        self.dose_input = ConcentrationInput("1", "µM", include_mass_units=True)
        drug_layout.addWidget(self.dose_input, 1, 1)
        self.material_note = QLabel("")
        self.material_note.setWordWrap(True)
        self.material_note.setMinimumHeight(28)
        self.material_note.setStyleSheet(
            "color: #455A64; background: #EAF4FF; padding: 4px 6px; "
            "border-radius: 4px; font-size: 10px;"
        )
        drug_layout.addWidget(self.material_note, 2, 0, 1, 2)
        left_layout.addWidget(drug_group)

        # One pre-incubation panel for both kinds of pretreatment. They are
        # alternatives in the usual practical and are applied one after the
        # other only for the reversal demonstration, so a single selector is
        # both shorter on screen and closer to how the experiment is run.
        pre_group = QGroupBox("Pre-incubation (pretreatment)")
        pre_layout = QGridLayout(pre_group)
        pre_layout.setContentsMargins(8, 6, 8, 6)
        pre_layout.setVerticalSpacing(5)
        pre_layout.addWidget(QLabel("Agent"), 0, 0)
        self.pre_combo = QComboBox()
        self.pre_combo.addItem("None", None)
        for name in get_potentiators():
            self.pre_combo.addItem(f"{name} - LEFT shift", name)
        for name in get_antagonists():
            self.pre_combo.addItem(f"{name} - RIGHT shift", name)
        self.pre_combo.setToolTip(
            "Physostigmine inhibits cholinesterase. It is not an agonist and "
            "gives no contracture by itself. By protecting the added "
            "acetylcholine from hydrolysis it shifts the ACh curve to the "
            "LEFT. Carbachol and nicotine are not esterase substrates, so "
            "they are not potentiated.\n\n"
            "d-Tubocurarine competitively blocks nicotinic Nm receptors and "
            "shifts the ACh curve to the RIGHT. Emax is still reachable. "
            "Atropine is muscarinic and is not used in this preparation."
        )
        self.pre_combo.currentIndexChanged.connect(self._update_pre_hint)
        pre_layout.addWidget(self.pre_combo, 0, 1)
        pre_layout.addWidget(QLabel("Concentration"), 1, 0)
        self.pre_input = ConcentrationInput("100", "nM",
                                            include_mass_units=False)
        pre_layout.addWidget(self.pre_input, 1, 1)
        self.add_pre_button = QPushButton("Apply")
        self.add_pre_button.setProperty("secondary", True)
        self.add_pre_button.clicked.connect(self.apply_pretreatment)
        pre_layout.addWidget(self.add_pre_button, 2, 0)
        self.clear_pre_button = QPushButton("Clear bath")
        self.clear_pre_button.setProperty("secondary", True)
        self.clear_pre_button.setToolTip(
            "Remove every pretreatment. Use Full reset for a fresh control "
            "series with an empty recording."
        )
        self.clear_pre_button.clicked.connect(self.clear_pretreatments)
        pre_layout.addWidget(self.clear_pre_button, 2, 1)
        self.pre_status = QLabel("")
        self.pre_status.setWordWrap(True)
        self.pre_status.setMinimumHeight(40)
        self.pre_status.setStyleSheet(
            "color: #37474F; background: #F1F6FA; border-radius: 4px; "
            "padding: 4px 6px; font-size: 10px;"
        )
        pre_layout.addWidget(self.pre_status, 3, 0, 1, 2)
        left_layout.addWidget(pre_group)

        action_group = QGroupBox("Experiment actions")
        action_layout = QGridLayout(action_group)
        action_layout.setContentsMargins(8, 6, 8, 6)
        action_layout.setVerticalSpacing(5)
        self.add_drug_button = QPushButton("Add agonist to bath")
        self.add_drug_button.setProperty("success", True)
        self.add_drug_button.clicked.connect(self.add_drug)
        action_layout.addWidget(self.add_drug_button, 0, 0, 1, 2)
        self.wash_button = QPushButton("Wash tissue")
        self.wash_button.clicked.connect(self.wash_tissue)
        action_layout.addWidget(self.wash_button, 1, 0, 1, 2)
        save_button = QPushButton("Save PNG")
        save_button.setProperty("secondary", True)
        save_button.setToolTip(
            "Save the complete trace with dose, response and measured height."
        )
        save_button.clicked.connect(self._export_graph)
        action_layout.addWidget(save_button, 2, 0)
        self.reset_button = QPushButton("Full reset")
        self.reset_button.setProperty("danger", True)
        self.reset_button.clicked.connect(self.full_reset)
        action_layout.addWidget(self.reset_button, 2, 1)
        left_layout.addWidget(action_group)

        log_group = QGroupBox("Experiment log")
        log_layout = QVBoxLayout(log_group)
        log_layout.setContentsMargins(8, 6, 8, 6)
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMinimumHeight(60)
        # The log grows into whatever height is left over, but its own size
        # hint must not push the controls above it off screen on a small
        # laptop display, so the hint is ignored and min/max decide.
        self.log_text.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Ignored)
        self.log_text.setStyleSheet(
            f"background: #F8FBFE; border: 1px solid {BORDER}; "
            "font-family: Consolas, 'Courier New', monospace; font-size: 10px;"
        )
        log_layout.addWidget(self.log_text)
        # The log takes the leftover height instead of a spacer, so the
        # controls above it stay at the top and never need scrolling.
        left_layout.addWidget(log_group, 1)

        self.left_scroll = QScrollArea()
        self.left_scroll.setWidgetResizable(True)
        self.left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.left_scroll.setWidget(left_content)
        self.left_scroll.setMinimumWidth(306)
        self.splitter.addWidget(self.left_scroll)

        self.organ_bath = OrganBathWidget()
        self.splitter.addWidget(self.organ_bath)

        self.graph = LiveGraphWidget()
        self.graph.export_requested.connect(self._export_graph)
        self.splitter.addWidget(self.graph)

        self.splitter.setStretchFactor(0, 2)
        self.splitter.setStretchFactor(1, 2)
        self.splitter.setStretchFactor(2, 4)
        self.splitter.setSizes([310, 310, 650])
        root.addWidget(self.splitter, 1)

        self._update_material_note(self.agonist_combo.currentText())
        self._update_pre_hint()
        self.log("Experiment started. Tissue is mounted in aerated Frog Ringer solution.")
        self.log("The displayed EC50 is a simulator calibration, not a universal constant.")

    def _update_material_note(self, drug_name):
        drug = DRUG_LIBRARY.get(drug_name)
        if not drug:
            return
        if drug_name == "Acetylcholine":
            material = "Mass units use acetylcholine chloride MW 181.66 g/mol."
        else:
            material = f"Mass units use {drug.material_name} MW {drug.molecular_weight:g} g/mol."
        self.material_note.setText(
            "Enter the final organ bath concentration. This screen does not "
            "treat the entry as a stock concentration. " + material
        )

    def log(self, message):
        self.log_text.append("• " + str(message))
        bar = self.log_text.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _selected_agonist_molar(self):
        name = self.agonist_combo.currentText()
        drug = DRUG_LIBRARY[name]
        return name, drug, self.dose_input.molar(drug.molecular_weight)

    def add_drug(self):
        if self._anim_timer.isActive():
            self.status_label.setText("Please wait for the present recording to finish.")
            return
        if not self.state.is_washed:
            QMessageBox.information(
                self, "Wash required",
                "Wash the tissue before adding the next agonist dose. "
                "This keeps the practical sequence scientifically clear."
            )
            return
        try:
            drug_name, drug, dose_molar = self._selected_agonist_molar()
        except (ValueError, OverflowError) as exc:
            QMessageBox.warning(self, "Invalid concentration", str(exc))
            return

        self.state.add_drug(drug_name, dose_molar)
        response = self.state.current_response
        height = response_height_mm(response)
        dose_text = dose_to_display(dose_molar)
        self.record_count += 1
        record_label = f"R{self.record_count}"

        self.organ_bath.set_drug(drug_name, drug.color)
        self.graph.add_marker(
            f"{record_label} {self.short_name(drug_name)} {dose_text}", drug.color)
        pretreatments = []
        if self.state.potentiator_name and self.state.potentiator_conc > 0:
            pretreatments.append(
                f"{self.state.potentiator_name} "
                f"{dose_to_display(self.state.potentiator_conc)}"
            )
        if self.state.antagonist_name and self.state.antagonist_conc > 0:
            pretreatments.append(
                f"{self.state.antagonist_name} "
                f"{dose_to_display(self.state.antagonist_conc)}"
            )
        note = "Final bath concentration"
        if pretreatments:
            note += "; after " + " and ".join(pretreatments)
        self.graph.add_measurement(
            record_label, f"{drug_name} {dose_text}", response, height, note
        )
        self.graph.export_notes = (
            "Educational Hill model. ACh EC50 is calibrated to 3 µM for this "
            "simulator. Species, bath composition, temperature and contact time "
            "can change a real tissue response. Height is above the 5 mm baseline."
        )
        self.log(
            f"{record_label}: {drug_name} {dose_text}; response {response:.2f} %; "
            f"height {height:.2f} mm."
        )
        self.status_label.setText(
            f"Recording {record_label}: {drug_name} {dose_text}, response {response:.2f} %"
        )
        self._start_animation(generate_contraction_curve(response, 54))

    def _update_pre_hint(self):
        """Describe the selected pretreatment and what is already in the bath."""
        name = self.pre_combo.currentData()
        parts = []
        if name:
            drug = DRUG_LIBRARY[name]
            if drug.potentiates_frog_rectus_ach:
                parts.append(
                    "AntiChE. No contracture alone; protects ACh, "
                    "so the curve moves LEFT."
                )
            else:
                parts.append(
                    "Competes at the Nm receptor, so the curve moves "
                    "RIGHT. Emax still reachable."
                )
        in_bath = []
        if self.state.potentiator_name and self.state.potentiator_conc > 0:
            in_bath.append(
                f"{self.state.potentiator_name} "
                f"{dose_to_display(self.state.potentiator_conc)}"
            )
        if self.state.antagonist_name and self.state.antagonist_conc > 0:
            in_bath.append(
                f"{self.state.antagonist_name} "
                f"{dose_to_display(self.state.antagonist_conc)}"
            )
        parts.append("In bath: " + (", ".join(in_bath) if in_bath
                                    else "no pretreatment"))
        self.pre_status.setText("  ".join(parts))

    def apply_pretreatment(self):
        """Pre-incubate with the selected blocker or anticholinesterase."""
        name = self.pre_combo.currentData()
        if not name:
            self.clear_pretreatments()
            return
        drug = DRUG_LIBRARY[name]
        try:
            concentration = self.pre_input.molar()
            if drug.potentiates_frog_rectus_ach:
                self.state.add_potentiator(name, concentration)
            else:
                self.state.add_antagonist(name, concentration)
        except (ValueError, OverflowError) as exc:
            QMessageBox.warning(self, "Invalid concentration", str(exc))
            return
        dose_text = dose_to_display(concentration)
        self.graph.add_marker(
            f"Pre {self.short_name(name)} {dose_text}", drug.color)
        if drug.potentiates_frog_rectus_ach:
            self.log(
                f"Pre-incubated with {name} {dose_text}. No contracture is "
                "expected from the anticholinesterase itself. Allow the "
                "stated contact period before giving ACh."
            )
        else:
            self.log(
                f"Pre-incubated with {name} {dose_text}. Allow the stated "
                "contact period before giving ACh."
            )
        self._log_shift()
        self._update_pre_hint()
        self.status_label.setText(f"{name} {dose_text} is present in the bath.")

    def clear_pretreatments(self):
        """Remove every pretreatment without clearing the recording."""
        self.state.antagonist_name = None
        self.state.antagonist_conc = 0.0
        self.state.potentiator_name = None
        self.state.potentiator_conc = 0.0
        self.log(
            "Pretreatment cleared. Wash the tissue before the next series. "
            "Use Full reset for a fresh control series with a new recording."
        )
        self._update_pre_hint()
        self.status_label.setText("No pretreatment is present in the bath.")

    def _log_shift(self):
        """Report the apparent EC50 and the direction of the expected shift."""
        agonist_name = self.agonist_combo.currentText()
        try:
            summary = self.state.shift_summary(agonist_name)
        except ValueError:
            return
        direction = summary["direction"]
        if direction == "none":
            self.log(
                f"Net effect on the {agonist_name} curve: no appreciable "
                "shift at the present pre-incubation concentrations."
            )
            return
        if direction == "left":
            factor = 1.0 / summary["net_ratio"]
            self.log(
                f"Expected {factor:.1f} fold LEFT shift of the {agonist_name} "
                f"curve. Apparent EC50 "
                f"{dose_to_display(summary['apparent_ec50'])} against a "
                f"control of {dose_to_display(summary['control_ec50'])}. "
                "Emax is unchanged, so this is potentiation and not agonism."
            )
        else:
            factor = summary["net_ratio"]
            self.log(
                f"Expected {factor:.1f} fold RIGHT shift of the "
                f"{agonist_name} curve. Apparent EC50 "
                f"{dose_to_display(summary['apparent_ec50'])} against a "
                f"control of {dose_to_display(summary['control_ec50'])}. "
                "Emax is still reachable, so the blockade is surmountable."
            )
        if summary["dose_ratio"] > 1.05 and summary["potentiation_ratio"] > 1.05:
            self.log(
                f"Both agents are present. Blockade dose ratio "
                f"{summary['dose_ratio']:.1f} fold right against "
                f"{summary['potentiation_ratio']:.1f} fold left from "
                "cholinesterase inhibition. This is the basis of "
                "anticholinesterase reversal of a non depolarising blocker."
            )

    def wash_tissue(self):
        if self._anim_timer.isActive():
            self.status_label.setText("Please wait for the present recording to finish.")
            return
        if self.state.is_washed:
            self.log("Tissue is already washed and ready.")
            return
        current_absolute_height = 5.0 + response_height_mm(self.state.current_response)
        self.state.wash()
        self.organ_bath.clear_drug()
        self.graph.add_marker("Wash", "#2E7D32")
        self.log("Tissue washed with fresh aerated Frog Ringer solution.")
        self.status_label.setText("Tissue washed. It is ready for the next dose.")
        self._start_animation(generate_wash_curve(current_absolute_height, 5.0, 32))

    def full_reset(self):
        reply = QMessageBox.question(
            self, "Confirm reset",
            "Reset the experiment and remove all current recording data?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        self._anim_timer.stop()
        self.state.full_reset()
        self.pre_combo.setCurrentIndex(0)
        self._update_pre_hint()
        self.record_count = 0
        self.organ_bath.set_contraction(0)
        self.organ_bath.clear_drug()
        self.graph.clear()
        self.log_text.clear()
        self.log("Fresh tissue mounted. The experiment is ready.")
        self.status_label.setText("Ready. Add a drug after tissue equilibration.")

    def _start_animation(self, trace_data):
        self._anim_queue = list(trace_data)
        self._anim_index = 0
        self._anim_timer.start(35)

    def _play_animation(self):
        if self._anim_index >= len(self._anim_queue):
            self._anim_timer.stop()
            return
        _, height = self._anim_queue[self._anim_index]
        self.graph.add_point(height)
        contraction = max(0.0, min(100.0, (height - 5.0) / 45.0 * 100.0))
        self.organ_bath.set_contraction(contraction)
        self._anim_index += 1

    def _export_graph(self):
        try:
            path = self.graph.choose_and_save(
                self, "frog_rectus_complete_recording.png"
            )
        except (IOError, OSError) as exc:
            QMessageBox.warning(self, "Could not save image", str(exc))
            return
        if path:
            self.status_label.setText("Complete annotated recording saved as PNG.")
            self.log("Saved complete annotated recording as a PNG image.")

    def resizeEvent(self, event):
        compact = self.width() < 980
        orientation = Qt.Vertical if compact else Qt.Horizontal
        if self.splitter.orientation() != orientation:
            self.splitter.setOrientation(orientation)
            if compact:
                self.setMinimumHeight(1040)
                self.left_scroll.setMinimumHeight(430)
                self.splitter.setSizes([500, 350, 430])
            else:
                self.setMinimumHeight(0)
                self.left_scroll.setMinimumHeight(0)
                self.splitter.setSizes([310, 310, 650])
        super().resizeEvent(event)
