"""Readable product documentation shared by Settings and app guides."""
from __future__ import annotations

from dataclasses import dataclass
from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QTabWidget, QTextBrowser, QVBoxLayout, QWidget


@dataclass(frozen=True)
class AboutSection:
    title: str
    html: str


ABOUT_SECTIONS = (
    AboutSection(
        "Hub overview",
        """
        <h2>AIHM Workspace</h2>
        <p>The Hub is the central launch point for movement analysis, education tools, space research,
        simulations, robotics, and the shared services that connect them.</p>
        <h3>What the Hub page does</h3>
        <ul>
          <li><b>AIHuMo:</b> shows movement analysis and Justice Dance.</li>
          <li><b>Simulations:</b> shows NASA observations and the JAX Space Lab physics, agent, and future robotics applications.</li>
          <li><b>Education:</b> shows cognitive learning tools and the source-aware historical atlas.</li>
          <li><b>All:</b> filters the complete current application catalogue.</li>
          <li><b>Recent Apps:</b> gives a quick path back to the last opened workflows.</li>
          <li><b>All Apps:</b> provides a visual catalogue with descriptions and operating guides.</li>
          <li><b>Settings:</b> controls themes, appearance, storage defaults, playback, graphs,
              and this About documentation.</li>
        </ul>
        <h3>Future direction</h3>
        <p>The Hub will eventually support saved workspaces, downloads, active processing jobs,
        learning paths, historical investigations, simulations, and a global search across all of them.</p>
        """,
    ),
    AboutSection(
        "AIHuMo",
        """
        <h2>AIHuMo</h2>
        <p>AIHuMo is the active movement and annotation suite. It connects recordings, pose processing,
        annotations, alignment, graphs, feature files, and movement-based experiences.</p>
        <h3>Current areas</h3>
        <ul>
          <li><b>Movement Analysis:</b> process recordings, build pose features, annotate sessions,
              align views, and inspect synchronized measurements.</li>
          <li><b>Justice Dance:</b> practice rhythm, coordination, and partner synchronization.</li>
        </ul>
        <h3>Future capabilities</h3>
        <ul>
          <li>Reusable participant and session profiles.</li>
          <li>Progressive training plans and trend graphs.</li>
          <li>More accessible dance challenges and instructor-authored routines.</li>
          <li>Saved analysis workspaces that preserve source files, settings, annotations, and outputs.</li>
        </ul>
        """,
    ),
    AboutSection(
        "Education",
        """
        <h2>Education</h2>
        <p>Education brings together cognitive games, Vide Code programming lessons, and the historical
        interactive map. The goal is to make exploration, data literacy, reading, mathematics, and coding
        part of the same learning environment.</p>
        <h3>Historical Interactive Map</h3>
        <p>The historical explorer currently focuses on the United States. It combines a bounded local SQLite
        catalog with a synchronized map and a zoomable Gantt-style timeline. Other countries and geology are
        intentionally reserved for later provider adapters.</p>
        <ul>
          <li>Dynamic U.S. provider adapters with compressed raw payloads and a 3–5 GiB collection budget.</li>
          <li>Timeline lanes for U.S. political entities, events, wars, laws, migrations, and settlements.</li>
          <li>Map locations linked to U.S. events and historical place names.</li>
          <li>Source links, uncertainty, approximate dates, and provenance on every record.</li>
          <li>Saved investigations that can become lessons, exports, or review packets.</li>
        </ul>
        <h3>Geological context</h3>
        <p>Geology will have its own deep-time mode instead of being forced onto the same scale as human
        history. Users will be able to compare historical periods with regional formations, eras, tectonic
        events, and landforms while keeping the difference in time scale visible.</p>
        <h3>Future learning features</h3>
        <p>Education can grow into learner profiles, difficulty progression, saved study paths, teacher or
        parent review, accessible text and audio support, and lessons that combine history, science, math,
        and coding.</p>
        """,
    ),
    AboutSection(
        "Space / Simulations / Robotics",
        """
        <h2>Space / Simulations / Robotics</h2>
        <p>Space is the first application in this research and experimentation family. It starts with a
        NASA observation workspace and is structured to grow into physics, multi-agent, and robotics tools.</p>
        <h3>Space application modes</h3>
        <ul>
          <li><b>Mode 0 · NASA Lookup:</b> search and compare observations across missions and data providers,
              inspect metadata, estimate storage, manage a collection, and download selected products.</li>
          <li><b>Mode 1 · Space Simulation:</b> run the JAX Space Lab two-body orbital sandbox, display downloaded
              FITS images or cubes, and build toward agent and robotics simulations.</li>
          <li><b>Mode 2 · Annotations:</b> record research notes, review saved observations, and prepare
              annotations for cross-mission analysis.</li>
        </ul>
        <h3>NASA Observation Research</h3>
        <p>The NASA application searches and compares current and historical observations across missions
        and data providers. It is not limited to one telescope.</p>
        <ul>
          <li>Filter by mission, instrument, target, sky region, observation date, program status,
              wavelength, and data type.</li>
          <li>Browse thumbnails, metadata, source links, availability, and download size.</li>
          <li>Select observations into a working set and compare missions or wavelengths.</li>
          <li>Estimate required storage before downloading.</li>
          <li>Run data-specific computations and show images or video-like products on the left with
              graphs, spectra, tables, and measurements on the right.</li>
          <li>Save collections with provider, API, dataset, file, and pipeline provenance.</li>
        </ul>
        <h3>Simulations and robotics</h3>
        <p>Separate tools will support orbital and physics experiments, NetLogo-style agents, spacecraft
        scenarios, robot models, path planning, sensors, control, and autonomous behavior. These tools will
        share saved-workspace and visualization conventions without being tightly coupled to the NASA downloader.</p>
        """,
    ),
    AboutSection(
        "Shared services",
        """
        <h2>Shared platform services</h2>
        <p>The applications are different, but they should not repeatedly solve the same infrastructure problems.</p>
        <h3>Workspace manifests</h3>
        <p>A saved workspace records what the user selected, where data came from, which settings were used,
        which pipeline steps ran, and which outputs were created. This supports resumable movement sessions,
        NASA observation collections, historical investigations, simulations, and schedules.</p>
        <h3>Provenance</h3>
        <p>Every data-heavy tool should make its sources visible: API or dataset name, source URL, retrieval date,
        local files, transformations, and generated outputs.</p>
        <h3>Reusable components</h3>
        <ul>
          <li>Search and filtering.</li>
          <li>Storage estimation and download queues.</li>
          <li>Charts, graph panels, image viewers, and comparison views.</li>
          <li>Zoomable timelines for history, geology, scheduling, downloads, and processing jobs.</li>
          <li>Consistent themes, settings, empty states, status labels, and accessibility controls.</li>
        </ul>
        """,
    ),
)


def about_section_for_app(app_id: str, app_section: str = "") -> int:
    """Map a current Hub app to the broader About section that explains it."""
    if app_section == "Cognitive Games" or app_id in {"spelling_bee", "math_challenge", "vide_code"}:
        return 2
    if app_section in {"Games", "Movement Analysis"}:
        return 1
    return 0


class HubAboutPanel(QWidget):
    """Tabbed documentation panel used inside Settings and standalone readers."""

    def __init__(self, initial_section: int = 0, parent=None):
        super().__init__(parent)
        self.tabs = QTabWidget(objectName="aboutTabs")
        self.tabs.setTabPosition(QTabWidget.TabPosition.North)
        self.tabs.setDocumentMode(True)
        for section in ABOUT_SECTIONS:
            browser = QTextBrowser()
            browser.setOpenExternalLinks(True)
            browser.setOpenLinks(True)
            browser.setReadOnly(True)
            browser.setHtml(section.html)
            self.tabs.addTab(browser, section.title)
        self.tabs.setCurrentIndex(max(0, min(initial_section, self.tabs.count() - 1)))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.tabs)

    def select_section(self, index: int) -> None:
        self.tabs.setCurrentIndex(max(0, min(index, self.tabs.count() - 1)))


class HubAboutDialog(QDialog):
    def __init__(self, parent=None, *, initial_section: int = 0):
        super().__init__(parent)
        self.setWindowTitle("About AIHM Workspace")
        self.resize(900, 720)
        layout = QVBoxLayout(self)
        self.panel = HubAboutPanel(initial_section, self)
        layout.addWidget(self.panel, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

