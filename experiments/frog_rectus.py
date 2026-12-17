import tkinter as tk
import numpy as np
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from ui.display import set_window_size


class FrogRectusSimulation:

    COLOR_MAP = {
        "ACh alone (control)": "red",
        "ACh after Physostigmine": "blue",
        "ACh after d-Tubocurarine": "green",
    }

    def __init__(self, master):
        self.master = master
        self.master.title("Frog Rectus Abdominis – Organ Bath Simulation")
        set_window_size(self.master, 1000, 820, 820, 600, expand_large=True)
        self.master.configure(bg="#F4F8FC")

        header = tk.Frame(self.master, bg="#E7EEF6", padx=14, pady=8)
        header.pack(fill=tk.X)
        tk.Label(
            header, text="Frog Rectus Abdominis – Organ Bath Simulation",
            font=("Segoe UI", 14, "bold"), bg="#E7EEF6", fg="#0D47A1",
        ).pack(side=tk.LEFT)
        tk.Label(
            header, text="Virtual Pharmacology Laboratory", font=("Segoe UI", 9, "bold"),
            bg="#E7EEF6", fg="#526174",
        ).pack(side=tk.RIGHT)

        # Practical doses of acetylcholine in mL of standard solution.
        self.doses = [0.05, 0.1, 0.2, 0.4, 0.8]

        # Pretreatment shifts the acetylcholine curve along the dose axis.
        # A factor below 1 means a smaller ACh dose is now enough, that is a
        # leftward shift.  A factor above 1 means a larger dose is needed, that
        # is a rightward shift.  Emax is the same in every case, because
        # neither agent changes the contractile capacity of the muscle.
        self.PRETREATMENTS = {
            "ACh alone (control)": 1.0,
            "ACh after Physostigmine": 0.25,
            "ACh after d-Tubocurarine": 4.0,
        }

        # Reference ACh dose giving a half maximal contracture in the control
        # state, expressed in the same mL units as self.doses.
        self.ed50 = 0.3
        self.hill_n = 1.6
        self.emax_mm = 52.0

        # State
        self.time_offset = 0
        self.t = np.linspace(0, 10, 300)
        self.recorded = []   # (mode, dose, peak)

        # Figure
        # Keep a compact requested height so the action buttons and observation
        # list remain visible on 600-pixel-tall laptops.  Tk expands this canvas
        # automatically on desktop and projection displays.
        self.fig = Figure(figsize=(7.5, 2.2), dpi=100)
        self.ax = self.fig.add_subplot(111)

        self.canvas = FigureCanvasTkAgg(self.fig, master=self.master)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=12, pady=(10, 4))

        self.setup_controls()
        self.setup_plot()

    # ---------------- PLOT SETUP ----------------

    def setup_plot(self):
        self.ax.clear()
        self.ax.set_xlabel("Time")
        self.ax.set_ylabel("Contraction (mm)")
        self.ax.set_title("Frog Rectus Abdominis – Organ Bath Tracing")
        self.ax.set_ylim(0, 75)
        self.canvas.draw()

    # ---------------- PHYSIOLOGY ----------------

    def peak_response(self, dose, mode):
        """Peak contracture in mm for an ACh dose under the chosen pretreatment.

        The same saturable relation is used throughout.  Pretreatment changes
        only the apparent ED50, so the curves are parallel and share one Emax.
        """
        shift = self.PRETREATMENTS.get(mode, 1.0)
        apparent_ed50 = self.ed50 * shift
        return self.emax_mm * dose ** self.hill_n / (
            apparent_ed50 ** self.hill_n + dose ** self.hill_n
        )

    def contraction_curve(self, dose, mode):
        peak = self.peak_response(dose, mode)
        return peak * np.exp(-((self.t - 4) ** 2) / 1.5)

    # ---------------- ADMINISTER ----------------

    def administer(self):
        dose = float(self.dose_var.get())
        mode = self.mode_var.get()

        curve = self.contraction_curve(dose, mode)

        self.ax.plot(
            self.t + self.time_offset,
            curve,
            color=self.COLOR_MAP[mode],
            linewidth=2,
            label=f"{mode} – {dose} ml"
        )

        self.time_offset += 12
        self.ax.legend(fontsize=8)
        self.canvas.draw()

        peak = np.max(curve)
        self.recorded.append((mode, dose, peak))
        self.update_table()

    # ---------------- TABLE ----------------

    def update_table(self):
        self.table.delete(0, tk.END)
        for m, d, p in self.recorded:
            self.table.insert(
                tk.END,
                f"{m:<26}  ACh {d:<5} ml  →  {p:.1f} mm"
            )

    # ---------------- STUDENT DRC ----------------

    def plot_drc(self):
        if not self.recorded:
            return

        drc = tk.Toplevel(self.master)
        drc.title("Log Dose Response Curve")

        fig = Figure(figsize=(6, 5), dpi=100)
        ax = fig.add_subplot(111)

        # Every curve is expressed against ONE common maximum, the Emax of the
        # preparation.  Normalising each curve to its own highest recorded
        # response would move all the curves on top of each other and the
        # leftward and rightward shifts would disappear from the graph.
        for mode in self.PRETREATMENTS:
            data = sorted((d, p) for m, d, p in self.recorded if m == mode)
            if not data:
                continue

            doses, responses = zip(*data)
            responses = np.array(responses) / self.emax_mm * 100

            ax.plot(doses, responses, marker="o",
                    color=self.COLOR_MAP[mode], label=mode)

        ax.set_xscale("log")
        ax.set_ylim(0, 105)
        ax.set_xlabel("Log Dose of ACh (ml)")
        ax.set_ylabel("% of maximum response")
        ax.set_title("Log Dose Response Curve – Frog Rectus")
        ax.legend()
        ax.grid(True, linestyle="--", alpha=0.5)

        canvas = FigureCanvasTkAgg(fig, master=drc)
        canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        canvas.draw()

    # ---------------- STANDARD (EXAM) DRC ----------------

    def plot_standard_frog_rectus_drc(self):
        drc = tk.Toplevel(self.master)
        drc.title("Standard Frog Rectus DRC (Exam Graph)")

        # Smooth reference curves from the same saturable relation, so the
        # three curves are parallel and share one Emax.  The only difference
        # between them is the position along the log dose axis.
        doses = np.logspace(-2.2, 1.2, 160)

        fig = Figure(figsize=(7, 5), dpi=100)
        ax = fig.add_subplot(111)

        styles = {
            "ACh alone (control)": ("-", "red"),
            "ACh after Physostigmine": ("-", "blue"),
            "ACh after d-Tubocurarine": ("-", "green"),
        }
        for mode, (line, color) in styles.items():
            shift = self.PRETREATMENTS[mode]
            apparent = self.ed50 * shift
            response = 100 * doses ** self.hill_n / (
                apparent ** self.hill_n + doses ** self.hill_n
            )
            ax.plot(doses, response, line, color=color, linewidth=2.2,
                    label=f"{mode}  (ED50 {apparent:.3g} ml)")
            # Mark the ED50 of each curve to make the shift explicit.
            ax.plot([apparent], [50], "o", color=color, markersize=7)

        ax.axhline(50, color="#9E9E9E", linestyle=":", linewidth=1)
        ax.annotate("LEFT shift\npotentiation", xy=(0.075, 50),
                    xytext=(0.013, 72), color="blue", fontsize=9,
                    ha="center",
                    arrowprops=dict(arrowstyle="->", color="blue"))
        ax.annotate("RIGHT shift\ncompetitive block", xy=(1.2, 50),
                    xytext=(4.0, 28), color="green", fontsize=9,
                    ha="center",
                    arrowprops=dict(arrowstyle="->", color="green"))

        ax.set_xscale("log")
        ax.set_ylim(0, 105)
        ax.set_xlabel("Log Dose of Acetylcholine (ml)")
        ax.set_ylabel("% of maximum response")
        ax.set_title("Log Dose Response Curve – Frog Rectus Abdominis")
        ax.legend(fontsize=8, loc="lower right")
        ax.grid(True, which="both", linestyle="--", alpha=0.4)

        canvas = FigureCanvasTkAgg(fig, master=drc)
        canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        canvas.draw()

    # ---------------- CONTROLS ----------------

    def setup_controls(self):
        top = tk.Frame(
            self.master, bg="#FFFFFF", highlightbackground="#BFCBDD",
            highlightthickness=1, padx=12, pady=10,
        )
        top.pack(fill=tk.X, padx=12, pady=(4, 8))
        for column in range(4):
            top.grid_columnconfigure(column, weight=1)

        self.mode_var = tk.StringVar(value="ACh alone (control)")
        self.dose_var = tk.StringVar(value="0.05")

        tk.Label(top, text="Pretreatment:", bg="#FFFFFF", fg="#182433").grid(
            row=0, column=0, padx=5, pady=4, sticky="e"
        )
        drug_menu = tk.OptionMenu(
            top, self.mode_var, *self.PRETREATMENTS
        )
        drug_menu.configure(bg="#FFFFFF", fg="#182433", activebackground="#EAF4FF")
        drug_menu.grid(row=0, column=1, padx=5, pady=4, sticky="ew")

        tk.Label(top, text="ACh Dose (ml):", bg="#FFFFFF", fg="#182433").grid(
            row=0, column=2, padx=5, pady=4, sticky="e"
        )
        dose_menu = tk.OptionMenu(
            top, self.dose_var, *map(str, self.doses)
        )
        dose_menu.configure(bg="#FFFFFF", fg="#182433", activebackground="#EAF4FF")
        dose_menu.grid(row=0, column=3, padx=5, pady=4, sticky="ew")

        tk.Button(
            top, text="Administer",
            bg="#2E7D32", fg="white", activebackground="#388E3C",
            activeforeground="white", relief="raised", bd=1,
            font=("Segoe UI", 10, "bold"), pady=6, command=self.administer,
        ).grid(row=1, column=0, columnspan=2, padx=5, pady=6, sticky="ew")

        tk.Button(
            top, text="Plot Dose Response Curve",
            bg="#1565C0", fg="white", activebackground="#287CCB",
            activeforeground="white", relief="raised", bd=1,
            font=("Segoe UI", 10, "bold"), pady=6, command=self.plot_drc,
        ).grid(row=1, column=2, columnspan=2, padx=5, pady=6, sticky="ew")

        tk.Button(
            top,
            text="Show Standard DRC (Exam Graph)",
            bg="#6A1B9A",
            fg="white",
            activebackground="#7B2BAA", activeforeground="white",
            relief="raised", bd=1,
            font=("Segoe UI", 10, "bold"), pady=6,
            command=self.plot_standard_frog_rectus_drc,
        ).grid(row=2, column=0, columnspan=4, padx=5, pady=(2, 6), sticky="ew")

        tk.Label(
            top,
            text=(
                "Every tracing is a response to acetylcholine. Physostigmine "
                "and d-tubocurarine are pretreatments and give no contracture "
                "by themselves.\nPhysostigmine inhibits cholinesterase and "
                "shifts the ACh curve to the LEFT. d-Tubocurarine blocks "
                "nicotinic Nm receptors and shifts it to the RIGHT. "
                "Emax is unchanged."
            ),
            bg="#FFFFFF", fg="#4A5A6A", font=("Segoe UI", 8),
            justify="left", anchor="w", wraplength=760,
        ).grid(row=3, column=0, columnspan=4, padx=5, pady=(0, 2), sticky="ew")

        self.table = tk.Listbox(
            self.master,
            height=4,
            font=("Consolas", 10), bg="#FFFFFF", fg="#182433",
            selectbackground="#1565C0", selectforeground="white",
            relief="solid", bd=1,
        )
        self.table.pack(fill=tk.X, padx=12, pady=(0, 12))
