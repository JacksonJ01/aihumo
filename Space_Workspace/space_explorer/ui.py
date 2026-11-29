"""Embeddable PyQt6 Space Visualization Page: discovery, cart, FITS, and alignment."""
from __future__ import annotations
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlparse
from functools import partial
import json
import threading
import requests
import numpy as np
from PyQt6.QtCore import Qt, QObject, QRunnable, QThreadPool, pyqtSignal
from PyQt6.QtGui import QPixmap, QDesktopServices
from PyQt6.QtCore import QUrl
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QFormLayout, QTabWidget,
    QSplitter, QGroupBox, QLabel, QPushButton, QComboBox, QLineEdit,
    QSpinBox, QDoubleSpinBox, QTableWidget, QTableWidgetItem, QAbstractItemView,
    QMessageBox, QFileDialog, QSlider, QCheckBox, QProgressBar, QPlainTextEdit,
    QHeaderView, QFrame
)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from matplotlib.colors import LogNorm, Normalize, AsinhNorm
from .models import Query, Observation, Product
from .mast import MastClient, MjdDate
from .other_archives import CmrClient, PdsClient
from .storage import Workspace, MastDownloader, HumanSize, Cancelled, MEGABYTE
from .fits_data import FitsDataset, AlignImages, ComparisonStats
from .overlap import FindCandidates, RoughRadius
from .catalog import ARCHIVES, MISSION_EXAMPLES

CSS = '''
QWidget {background-color: #0c1422; color: #e2e8f0; font-size: 12px;}
QLabel#pageTitle { font-size: 23px; font-weight: 700; color: #f8fafc; }
QLabel#subTitle { color: #94a3b8; }
QGroupBox {border: 1px solid #23344c; border-radius: 9px; margin-top: 12px; padding: 12px 8px 8px; font-weight: 600;}
QGroupBox::title {subcontrol-origin: margin; left: 12px; padding: 0px 4px; color: #cbd5e1;}
QPushButton {background: #1c304b; border: 1px solid #324964; border-radius: 7px; padding: 7px 13px; font-weight: 600;}
QPushButton:hover {background: #285077;}
QPushButton:disabled {background: #142135; color: #6b7c91;}
QPushButton#primary {background: #0369a1; border-color: #0ea5e9; color: white;}
QPushButton#primary:hover {background: #0284c7;}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit {background: #121f31; border: 1px solid #34465c; border-radius: 6px; padding: 6px;}
QTableWidget {background: #101b2b; alternate-background-color: #15233a; border: 1px solid #324257; gridline-color: #25374c; selection-background-color: #155e75;}
QHeaderView::section {background: #1a2b41; color: #cbd5e1; border: 0; padding: 7px;}
QTabWidget::pane {border: 1px solid #30425d; border-radius: 7px;}
QTabBar::tab {background: #142338; color: #a4b7ca; border: 1px solid #253950; padding: 9px 18px;}
QTabBar::tab:selected {background: #224c6d; color: #f0f9ff;}
QProgressBar {background: #17283e; border: 1px solid #324257; border-radius: 4px; height: 12px;}
QProgressBar::chunk {background: #0ea5e9; border-radius: 4px;}
QSlider::groove:horizontal {height: 6px; background: #33465c; border-radius: 3px;}
QSlider::handle:horizontal {background: #38bdf8; border-radius: 7px; width: 15px; margin: -5px 0;}
QCheckBox {spacing: 6px;}
'''


def Button(text: str, click=None, primary=False) -> QPushButton:
    item = QPushButton(text)
    if primary:
        item.setObjectName('primary')
    if click is not None:
        item.clicked.connect(click)
    return item


def Table(headers: list[str]) -> QTableWidget:
    tbl = QTableWidget(0, len(headers))
    tbl.setHorizontalHeaderLabels(headers)
    tbl.setAlternatingRowColors(True)
    tbl.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    tbl.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
    tbl.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    tbl.horizontalHeader().setStretchLastSection(True)
    tbl.verticalHeader().hide()
    tbl.setSortingEnabled(False)
    return tbl


def Cell(text: object, data=None) -> QTableWidgetItem:
    item = QTableWidgetItem(str(text if text is not None else ''))
    if data is not None:
        item.setData(Qt.ItemDataRole.UserRole, data)
    return item


class TaskSignals(QObject):
    Result = pyqtSignal(object)
    Error = pyqtSignal(str)
    Progress = pyqtSignal(object)
    Finished = pyqtSignal()


class Task(QRunnable):
    def __init__(self, job):
        super().__init__()
        self.Job = job
        self.Signals = TaskSignals()
        self.setAutoDelete(False)

    def run(self):
        try:
            result = self.Job(self.Signals.Progress.emit)
            self.Signals.Result.emit(result)
        except Exception as exc:
            self.Signals.Error.emit(f'{type(exc).__name__}: {exc}')
        finally:
            self.Signals.Finished.emit()


class Plot(FigureCanvasQTAgg):
    def __init__(self):
        self.Figure = Figure(figsize=(8, 6), facecolor='#0d1522', constrained_layout=True)
        super().__init__(self.Figure)
        self.setMinimumSize(270, 220)

    def Reset(self, n=1, projection=None):
        self.Figure.clear()
        self.Axes = [self.Figure.add_subplot(1, n, k+1, projection=projection)
                     for k in range(n)]
        for ax in self.Axes:
            ax.set_facecolor('#101e30')
            ax.tick_params(colors='#cbd5e1')
            ax.title.set_color('#e2e8f0')
            ax.xaxis.label.set_color('#cbd5e1')
            ax.yaxis.label.set_color('#cbd5e1')
        return self.Axes


class FitsPanel(QWidget):
    """Left image / right graph; emits a reusable image-opened event to hosts."""
    PathOpened = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.Dataset: FitsDataset | None = None
        self.CurrentImage = None
        self.Step = 1
        self.CurrentPixel = None
        root = QVBoxLayout(self)
        bar = QHBoxLayout()
        bar.addWidget(Button('Open FITS', self.OpenDialog, True))
        self.FileLabel = QLabel('No file loaded')
        bar.addWidget(self.FileLabel, 1)
        bar.addWidget(QLabel('HDU'))
        self.Extensions = QComboBox()
        self.Extensions.currentIndexChanged.connect(self.ChangeExtension)
        bar.addWidget(self.Extensions)
        bar.addWidget(QLabel('Stretch'))
        self.Stretch = QComboBox()
        self.Stretch.addItems(['Asinh', 'Linear', 'Log'])
        self.Stretch.currentIndexChanged.connect(self.Render)
        bar.addWidget(self.Stretch)
        self.ThreeD = QCheckBox('3D intensity surface')
        self.ThreeD.toggled.connect(self.Render)
        bar.addWidget(self.ThreeD)
        root.addLayout(bar)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.ImagePlot = Plot()
        self.ImagePlot.mpl_connect('button_press_event', self.OnClickImage)
        self.GraphPlot = Plot()
        splitter.addWidget(self.ImagePlot)
        splitter.addWidget(self.GraphPlot)
        splitter.setSizes([610, 430])
        root.addWidget(splitter, 1)
        controls = QHBoxLayout()
        controls.addWidget(QLabel('Wavelength / plane'))
        self.Slider = QSlider(Qt.Orientation.Horizontal)
        self.Slider.setEnabled(False)
        self.Slider.valueChanged.connect(self.Render)
        controls.addWidget(self.Slider, 1)
        self.AxisLabel = QLabel('—')
        controls.addWidget(self.AxisLabel)
        root.addLayout(controls)
        self.Info = QLabel('Supports calibrated image planes, spectral cubes, pixel plots, and quick 3D intensity surfaces.')
        self.Info.setObjectName('subTitle')
        root.addWidget(self.Info)
        self.RenderEmpty()

    def RenderEmpty(self):
        for plot, text in ((self.ImagePlot, 'Image preview'), (self.GraphPlot, 'Pixel profile / spectrum')):
            ax = plot.Reset()[0]
            ax.text(.5, .5, text, ha='center', va='center', color='#64748b', transform=ax.transAxes)
            plot.draw_idle()

    def OpenDialog(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Load FITS image or cube', '',
                                             'FITS (*.fits *.fit *.fts *.fits.gz *.fz);;All Files (*)')
        if path:
            self.OpenPath(path)

    def OpenPath(self, path: str):
        try:
            data = FitsDataset(path)
        except Exception as exc:
            QMessageBox.warning(self, 'FITS error', str(exc))
            return
        if self.Dataset:
            self.Dataset.Close()
        self.Dataset = data
        self.FileLabel.setText(Path(path).name)
        self.Extensions.blockSignals(True)
        self.Extensions.clear()
        for idx, name, shape in data.Extensions:
            self.Extensions.addItem(f'{name} {shape}', idx)
        self.Extensions.blockSignals(False)
        self.CurrentPixel = None
        self.ChangeExtension()
        self.PathOpened.emit(str(path))

    def ChangeExtension(self, *_):
        if not self.Dataset or self.Extensions.currentData() is None:
            return
        self.Dataset.SelectExtension(int(self.Extensions.currentData()))
        self.Slider.blockSignals(True)
        self.Slider.setRange(0, self.Dataset.Planes-1)
        self.Slider.setValue(0)
        self.Slider.setEnabled(self.Dataset.Planes > 1)
        self.Slider.blockSignals(False)
        self.Render()

    def Render(self, *_):
        if not self.Dataset:
            return
        try:
            arr, step = self.Dataset.Sample(plane=self.Slider.value())
        except Exception as exc:
            self.Info.setText(f'Cannot render: {exc}')
            return
        self.CurrentImage, self.Step = arr, step
        ax = self.ImagePlot.Reset()[0]
        finite = arr[np.isfinite(arr)]
        if finite.size:
            lo, hi = (float(v) for v in np.percentile(finite, [1, 99.5]))
            if lo >= hi:
                hi = lo + 1
            mode = self.Stretch.currentText()
            if mode == 'Log':
                positive = finite[finite > 0]
                if len(positive):
                    bottom = max(np.percentile(positive, 1), np.finfo(float).tiny)
                    norm = LogNorm(vmin=bottom, vmax=max(float(hi), float(bottom)*1.01))
                else:
                    norm = Normalize(vmin=lo, vmax=hi)
            elif mode == 'Asinh':
                norm = AsinhNorm(linear_width=max(1e-8, .03*(hi-lo)), vmin=lo, vmax=hi)
            else:
                norm = Normalize(vmin=lo, vmax=hi)
            ax.imshow(arr, cmap='gray', origin='lower', norm=norm, interpolation='nearest')
        ax.set_title(self.Dataset.Header.get('EXTNAME', 'FITS image'))
        ax.set_xlabel(f'X in sampled pixels (×{step})')
        ax.set_ylabel(f'Y in sampled pixels (×{step})')
        self.ImagePlot.draw_idle()
        self.AxisLabel.setText(self.Dataset.SpectralAxisLabel(self.Slider.value()))
        self.Info.setText(f'{self.Dataset.Shape}  |  {self.Dataset.Header.get("BUNIT", "unknown units")}  '
                          f'| preview downsample ×{step}  | data stays on disk')
        self.RenderGraph()

    def OnClickImage(self, event):
        if self.Dataset is None or event.xdata is None or event.ydata is None:
            return
        if event.inaxes not in self.ImagePlot.Axes:
            return
        x, y = round(event.xdata*self.Step), round(event.ydata*self.Step)
        if x < 0 or y < 0 or x >= self.Dataset.Shape[-1] or y >= self.Dataset.Shape[-2]:
            return
        self.CurrentPixel = (x, y)
        self.RenderGraph()

    def RenderGraph(self):
        if self.Dataset is None or self.CurrentImage is None:
            return
        if self.ThreeD.isChecked():
            ax = self.GraphPlot.Reset(projection='3d')[0]
            arr = self.CurrentImage
            stride = max(1, int(np.ceil(max(arr.shape)/90)))
            grid = np.nan_to_num(arr[::stride, ::stride], nan=0, posinf=0, neginf=0)
            yy, xx = np.indices(grid.shape)
            ax.plot_surface(xx*stride, yy*stride, grid, cmap='viridis', linewidth=0,
                            antialiased=False, rstride=1, cstride=1)
            ax.set_xlabel('Pixel X')
            ax.set_ylabel('Pixel Y')
            ax.set_zlabel('Intensity')
            ax.set_title('Intensity surface (not physical 3D space)')
        else:
            ax = self.GraphPlot.Reset()[0]
            h, w = self.CurrentImage.shape
            if self.CurrentPixel:
                x, y = self.CurrentPixel
            else:
                x, y = (w//2)*self.Step, (h//2)*self.Step
            xx, yy = min(x//self.Step, w-1), min(y//self.Step, h-1)
            if self.Dataset.Planes > 1:
                spectrum = self.Dataset.PixelSpectrum(x, y)
                ax.plot(np.arange(len(spectrum)), spectrum, color='#38bdf8', linewidth=1)
                ax.set_xlabel('Plane index (wavelength only if calibrated)')
                ax.set_title(f'Pixel ({x},{y}) across planes')
            else:
                ax.plot(np.arange(w)*self.Step, self.CurrentImage[yy], color='#38bdf8')
                ax.set_xlabel('X pixel')
                ax.set_title(f'Intensity along image row y={y}')
            ax.set_ylabel(str(self.Dataset.Header.get('BUNIT', 'Native pixel value')))
            ax.grid(alpha=.15)
        self.GraphPlot.draw_idle()

    def Close(self):
        if self.Dataset:
            self.Dataset.Close()
            self.Dataset = None


class ComparePanel(QWidget):
    def __init__(self):
        super().__init__()
        self.First = self.Second = self.Mask = None
        root = QVBoxLayout(self)
        tools = QHBoxLayout()
        tools.addWidget(Button('Choose two FITS images & align by WCS', self.Choose, True))
        self.Alpha = QSlider(Qt.Orientation.Horizontal)
        self.Alpha.setRange(0, 100)
        self.Alpha.setValue(50)
        self.Alpha.valueChanged.connect(self.Render)
        tools.addWidget(QLabel('Second image opacity'))
        tools.addWidget(self.Alpha, 1)
        root.addLayout(tools)
        self.Chart = Plot()
        root.addWidget(self.Chart, 1)
        self.Note = QLabel('WCS reprojection aligns sky coordinates. Different filters are not directly comparable flux measurements.')
        self.Note.setWordWrap(True)
        root.addWidget(self.Note)

    def Choose(self):
        first, _ = QFileDialog.getOpenFileName(self, 'Reference FITS', '', 'FITS (*.fits *.fit *.fts *.fits.gz);;All files (*)')
        if not first:
            return
        second, _ = QFileDialog.getOpenFileName(self, 'Comparison FITS', '', 'FITS (*.fits *.fit *.fts *.fits.gz);;All files (*)')
        if not second:
            return
        self.Note.setText('Aligning 640-pixel preview images. Full-resolution science analysis is not performed.')
        a, b = first, second
        self.StartAlignment(a, b)

    def StartAlignment(self, first: str, second: str):
        def job(progress):
            fa = FitsDataset(first)
            fb = FitsDataset(second)
            try:
                a, b, mask = AlignImages(fa, fb)
                stats = ComparisonStats(a, b, mask)
                return a, b, mask, stats
            finally:
                fa.Close()
                fb.Close()
        self._Task = Task(job)
        self._Task.Signals.Result.connect(self.AlignmentReady)
        self._Task.Signals.Error.connect(lambda message: self.Note.setText('Alignment failed: ' + message))
        QThreadPool.globalInstance().start(self._Task)

    def AlignmentReady(self, output):
        self.First, self.Second, self.Mask, stats = output
        corr = f'{stats["pearson"]:.3f}' if stats['pearson'] is not None else 'undefined'
        self.Note.setText(f'WCS-aligned overlapping pixels: {stats["pixels"]:,} | normalized intensity '
                          f'Pearson correlation: {corr}. This is not proof of a physical correspondence.')
        self.Render()

    def Render(self, *_):
        if self.First is None:
            return
        axes = self.Chart.Reset(n=3)
        first = np.where(self.Mask, self.First, np.nan)
        second = np.where(self.Mask, self.Second, np.nan)
        axes[0].imshow(first, cmap='gray', origin='lower', vmin=0, vmax=1)
        axes[0].set_title('Reference')
        axes[1].imshow(first, cmap='gray', origin='lower', vmin=0, vmax=1)
        axes[1].imshow(second, cmap='magma', origin='lower', alpha=self.Alpha.value()/100, vmin=0, vmax=1)
        axes[1].set_title('WCS overlay')
        axes[2].imshow(np.where(self.Mask, first-second, np.nan), origin='lower', cmap='coolwarm', vmin=-1, vmax=1)
        axes[2].set_title('Normalized difference')
        self.Chart.draw_idle()


class SpaceVisualizationPage(QWidget):
    """Host embeds this QWidget in QStackedWidget/QTabWidget; no QApplication created here."""
    ObservationAdded = pyqtSignal(str)
    ProductOpened = pyqtSignal(str)

    def __init__(self, parent=None, workspace: Workspace | None = None):
        super().__init__(parent)
        self.Workspace = workspace or Workspace()
        self.Mast = MastClient()
        self.Cmr = CmrClient()
        self.Pds = PdsClient()
        self.Downloader = MastDownloader(self.Workspace)
        self.Threads = QThreadPool.globalInstance()
        self.Tasks = set()
        self.Page = 1
        self.LastQuery = Query()
        self.LastSearch = []
        self.CancelEvent = threading.Event()
        self._PreviewRequested = ''
        self._PreviewCache = {}
        self.setStyleSheet(CSS)
        self.Construct()
        self.RefreshCart()
        self.RefreshProducts()
        self.UpdateStorage()

    def RunTask(self, job, success, finish=None, error=None):
        task = Task(job)
        self.Tasks.add(task)
        task.Signals.Result.connect(success)
        task.Signals.Error.connect(error or (lambda msg: self.ShowError('Request failed', msg)))
        def done():
            self.Tasks.discard(task)
            if finish:
                finish()
        task.Signals.Finished.connect(done)
        self.Threads.start(task)
        return task

    def Construct(self):
        root = QVBoxLayout(self)
        header = QHBoxLayout()
        left = QVBoxLayout()
        title = QLabel('SPACE  /  DATA EXPLORER')
        title.setObjectName('pageTitle')
        left.addWidget(title)
        subtitle = QLabel('Explore public observations, build a selection cart, compare sky regions, and visualize FITS data.')
        subtitle.setObjectName('subTitle')
        left.addWidget(subtitle)
        header.addLayout(left, 1)
        self.DiskLabel = QLabel('Checking storage…')
        header.addWidget(self.DiskLabel)
        root.addLayout(header)
        self.Tabs = QTabWidget()
        root.addWidget(self.Tabs, 1)
        self.Discover = QWidget()
        self.Tabs.addTab(self.Discover, '01   DISCOVER')
        self.BuildDiscover()
        self.CartPage = QWidget()
        self.Tabs.addTab(self.CartPage, '02   COLLECTION CART')
        self.BuildCart()
        self.Fits = FitsPanel()
        self.Fits.PathOpened.connect(self.ProductOpened.emit)
        self.Tabs.addTab(self.Fits, '03   FITS LAB')
        self.Compare = ComparePanel()
        self.Tabs.addTab(self.Compare, '04   COMPARE')
        self.ArchivePage = QWidget()
        self.Tabs.addTab(self.ArchivePage, '05   API DIRECTORY')
        self.BuildArchivePage()
        self.Status = QLabel('Ready. No automatic downloads are enabled.')
        self.Status.setObjectName('subTitle')
        root.addWidget(self.Status)

    def BuildDiscover(self):
        root = QVBoxLayout(self.Discover)
        filters = QGroupBox('Archive search (metadata only)')
        grid = QGridLayout(filters)
        self.Source = QComboBox()
        self.Source.addItems(['MAST', 'Earthdata CMR', 'NASA PDS'])
        self.Source.currentTextChanged.connect(self.SourceChanged)
        self.Mission = QComboBox()
        self.Mission.setEditable(True)
        self.Mission.addItems(['ALL', 'JWST', 'HST', 'TESS', 'Kepler', 'K2', 'GALEX', 'SWIFT', 'IUE', 'PS1'])
        self.Target = QLineEdit()
        self.Target.setPlaceholderText('Target name (e.g. M101, ORION, Mars)')
        self.Instrument = QLineEdit()
        self.Instrument.setPlaceholderText('Instrument (e.g. NIRCAM)')
        self.Filter = QLineEdit()
        self.Filter.setPlaceholderText('Filter (e.g. F200W)')
        self.Kind = QComboBox()
        self.Kind.addItems(['ALL', 'image', 'cube', 'spectrum', 'timeseries'])
        self.Days = QComboBox()
        self.Days.addItem('Last 7 days', 7)
        self.Days.addItem('Last 30 days', 30)
        self.Days.addItem('Last 90 days', 90)
        self.Days.addItem('Last year', 365)
        self.Days.addItem('All public archive dates', 0)
        self.Days.setCurrentIndex(1)
        self.Ra = QLineEdit()
        self.Ra.setPlaceholderText('RA degrees (optional)')
        self.Dec = QLineEdit()
        self.Dec.setPlaceholderText('Dec degrees (optional)')
        self.Radius = QDoubleSpinBox()
        self.Radius.setDecimals(3)
        self.Radius.setRange(.001, 5)
        self.Radius.setSingleStep(.05)
        self.Radius.setValue(.1)
        grid.addWidget(QLabel('Archive'), 0, 0)
        grid.addWidget(self.Source, 0, 1)
        grid.addWidget(QLabel('Mission'), 0, 2)
        grid.addWidget(self.Mission, 0, 3)
        grid.addWidget(QLabel('Release window'), 0, 4)
        grid.addWidget(self.Days, 0, 5)
        grid.addWidget(QLabel('Target / keywords'), 1, 0)
        grid.addWidget(self.Target, 1, 1, 1, 2)
        grid.addWidget(QLabel('Instrument'), 1, 3)
        grid.addWidget(self.Instrument, 1, 4)
        grid.addWidget(QLabel('Filter'), 1, 5)
        grid.addWidget(self.Filter, 1, 6)
        grid.addWidget(QLabel('Kind'), 2, 0)
        grid.addWidget(self.Kind, 2, 1)
        grid.addWidget(QLabel('RA'), 2, 2)
        grid.addWidget(self.Ra, 2, 3)
        grid.addWidget(QLabel('Dec'), 2, 4)
        grid.addWidget(self.Dec, 2, 5)
        grid.addWidget(QLabel('Radius°'), 2, 6)
        grid.addWidget(self.Radius, 2, 7)
        actions = QHBoxLayout()
        self.SearchBtn = Button('Search observations', lambda: self.Search(), True)
        actions.addWidget(self.SearchBtn)
        self.BackBtn = Button('◀ Previous', lambda: self.Search(page=self.Page-1))
        self.NextBtn = Button('Next ▶', lambda: self.Search(page=self.Page+1))
        actions.addWidget(self.BackBtn)
        actions.addWidget(self.NextBtn)
        self.PageText = QLabel('Page 1')
        actions.addWidget(self.PageText)
        actions.addStretch(1)
        actions.addWidget(Button('Find matching JWST / Hubble region', self.FindCounterpart))
        actions.addWidget(Button('Add selected to cart', self.AddSelection))
        grid.addLayout(actions, 3, 0, 1, 8)
        root.addWidget(filters)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        self.Results = Table(['Mission', 'Target', 'Instrument', 'Filter', 'Type', 'Released', 'RA', 'Dec'])
        self.Results.itemSelectionChanged.connect(self.SelectedObservationChanged)
        left_layout.addWidget(self.Results)
        self.SearchNote = QLabel('Search by mission, filter, target, date, or sky coordinates.')
        self.SearchNote.setWordWrap(True)
        left_layout.addWidget(self.SearchNote)
        splitter.addWidget(left)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        preview_box = QGroupBox('Selected observation')
        pv_layout = QVBoxLayout(preview_box)
        self.Preview = QLabel('Preview will appear here if the archive provides one.')
        self.Preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.Preview.setMinimumHeight(240)
        self.Preview.setWordWrap(True)
        pv_layout.addWidget(self.Preview, 1)
        self.ObsMetadata = QPlainTextEdit()
        self.ObsMetadata.setReadOnly(True)
        self.ObsMetadata.setMaximumHeight(230)
        pv_layout.addWidget(self.ObsMetadata)
        pv_layout.addWidget(Button('Open archive record', self.OpenArchiveRecord))
        right_layout.addWidget(preview_box)
        splitter.addWidget(right)
        splitter.setSizes([780, 360])
        root.addWidget(splitter, 1)
        self.SourceChanged()

    def SourceChanged(self, *_):
        mast = self.Source.currentText() == 'MAST'
        for field in (self.Instrument, self.Filter, self.Kind, self.Days, self.Ra, self.Dec, self.Radius):
            field.setEnabled(mast)
        self.Mission.setEnabled(self.Source.currentText() != 'NASA PDS')
        if not mast:
            self.SearchNote.setText('Catalog discovery only. Download cart and FITS support currently require MAST products.')
        else:
            self.SearchNote.setText('MAST release date = date public data became available, not capture date. '
                                    'Results sorted within each retrieved page, not globally.')

    def BuildCart(self):
        root = QVBoxLayout(self.CartPage)
        obs_group = QGroupBox('Saved observations — no data files downloaded yet')
        vertical = QVBoxLayout(obs_group)
        self.CartTable = Table(['Archive', 'Mission', 'Target', 'Instrument', 'Release', 'ID'])
        self.CartTable.setMaximumHeight(200)
        vertical.addWidget(self.CartTable)
        obs_buttons = QHBoxLayout()
        obs_buttons.addWidget(Button('Remove selected observations', self.RemoveSelectedCart))
        self.ResolveBtn = Button('Find products for saved MAST observations', self.ResolveProducts, True)
        obs_buttons.addWidget(self.ResolveBtn)
        obs_buttons.addWidget(Button('Find cross-mission sky matches', self.FindSkyCandidates))
        obs_buttons.addWidget(Button('Export cart / sky matches', self.ExportCartReport))
        obs_buttons.addStretch(1)
        vertical.addLayout(obs_buttons)
        root.addWidget(obs_group)
        products_group = QGroupBox('File selection — check only the products you need')
        pv = QVBoxLayout(products_group)
        self.ProductsTable = Table(['Add', 'File', 'Type', 'Subgroup', 'Size', 'Status'])
        self.ProductsTable.itemChanged.connect(self.OnProductChecked)
        pv.addWidget(self.ProductsTable, 1)
        product_buttons = QHBoxLayout()
        product_buttons.addWidget(Button('Select small calibrated images', self.SelectSmallImages))
        product_buttons.addWidget(Button('Deselect all', self.DeselectProducts))
        product_buttons.addWidget(Button('Open local FITS', self.OpenLocalProduct))
        product_buttons.addWidget(Button('Delete selected local file', self.DeleteLocalProduct))
        self.SelectedTotal = QLabel('Selected: 0 B')
        product_buttons.addWidget(self.SelectedTotal)
        product_buttons.addStretch(1)
        pv.addLayout(product_buttons)
        root.addWidget(products_group, 1)
        bottom = QGroupBox('Download controls')
        controls = QHBoxLayout(bottom)
        controls.addWidget(QLabel('Quota'))
        self.Quota = QSpinBox()
        self.Quota.setRange(100, 4096)
        self.Quota.setSuffix(' MiB')
        self.Quota.setValue(self.Workspace.GetQuota()//MEGABYTE)
        self.Quota.valueChanged.connect(self.ChangeQuota)
        controls.addWidget(self.Quota)
        self.DownloadBtn = Button('Download checked files', self.DownloadChecked, True)
        controls.addWidget(self.DownloadBtn)
        controls.addWidget(Button('Cancel transfer', self.CancelDownloads))
        self.Progress = QProgressBar()
        controls.addWidget(self.Progress, 1)
        root.addWidget(bottom)
        caution = QLabel('Downloads are explicit only. 2 GiB minimum free-disk reserve; quota applies to local downloads. '
                         'Unknown product sizes are enforced while streaming. Preview images are fetched only into memory.')
        caution.setObjectName('subTitle')
        caution.setWordWrap(True)
        root.addWidget(caution)

    def BuildArchivePage(self):
        root = QVBoxLayout(self.ArchivePage)
        text = QLabel('Archive directory  •  “Integrated” means code is included, not that live availability was verified today.')
        text.setWordWrap(True)
        root.addWidget(text)
        table = Table(['Archive', 'Scope', 'Support', 'Notes'])
        for archive in ARCHIVES:
            i = table.rowCount()
            table.insertRow(i)
            for j, value in enumerate((archive.Name, archive.Coverage, archive.Status, archive.Notes)):
                table.setItem(i, j, Cell(value, archive.Endpoint if j == 0 else None))
        table.cellDoubleClicked.connect(lambda r, c: QDesktopServices.openUrl(
            QUrl(table.item(r, 0).data(Qt.ItemDataRole.UserRole))))
        root.addWidget(table, 1)
        root.addWidget(QLabel('Double-click an archive row to open its official documentation or source site.'))
        root.addWidget(QLabel('Selected mission examples (not all NASA missions): operational status and archives differ.'))
        missions = Table(['Mission', 'Operations', 'Archive', 'Mission page'])
        missions.setMaximumHeight(245)
        for mission in MISSION_EXAMPLES:
            r = missions.rowCount()
            missions.insertRow(r)
            for c, value in enumerate((mission.Name, mission.Operations, mission.DataArchive, mission.SourceUrl)):
                missions.setItem(r, c, Cell(value))
        missions.cellDoubleClicked.connect(lambda r, c: QDesktopServices.openUrl(
            QUrl(missions.item(r, 3).text())))
        root.addWidget(missions)
        root.addWidget(Button('Browse NASA’s full active / past missions directory',
             lambda: QDesktopServices.openUrl(QUrl('https://www.nasa.gov/missions/'))))

    def BuildQuery(self, page: int) -> Query:
        ra = self.Ra.text().strip()
        dec = self.Dec.text().strip()
        if bool(ra) != bool(dec):
            raise ValueError('Specify both RA and Dec, or neither.')
        return Query(Source=self.Source.currentText(), Mission=self.Mission.currentText().strip() or 'ALL',
            Target=self.Target.text().strip(), Instrument=self.Instrument.text().strip(),
            Filter=self.Filter.text().strip(), Kind=self.Kind.currentText(),
            ReleasedWithinDays=int(self.Days.currentData()), Page=page, PageSize=100,
            Ra=float(ra) if ra else None, Dec=float(dec) if dec else None,
            RadiusDeg=self.Radius.value())

    def Search(self, page=1):
        if not isinstance(page, int) or page < 1:
            return
        try:
            q = self.BuildQuery(page)
        except ValueError as exc:
            self.ShowError('Invalid search', str(exc))
            return
        self.LastQuery = q
        self.SearchBtn.setEnabled(False)
        self.Status.setText(f'Searching {q.Source}…')
        def job(progress):
            if q.Source == 'MAST':
                return self.Mast.Search(q)
            if q.Source == 'Earthdata CMR':
                return self.Cmr.Search(q)
            return self.Pds.Search(q)
        self.RunTask(job, self.DisplaySearch, lambda: self.SearchBtn.setEnabled(True))

    def DisplaySearch(self, response):
        self.Page = response.Page
        self.LastSearch = response.Items
        self.Results.setRowCount(0)
        for obs in self.LastSearch:
            r = self.Results.rowCount()
            self.Results.insertRow(r)
            values = (obs.Mission, obs.Target, obs.Instrument, obs.Filter, obs.Kind,
                      MjdDate(obs.ReleaseMjd),
                      f'{obs.Ra:.5f}' if obs.Ra is not None else '—',
                      f'{obs.Dec:.5f}' if obs.Dec is not None else '—')
            for c, value in enumerate(values):
                self.Results.setItem(r, c, Cell(value, obs if c == 0 else None))
        self.PageText.setText(f'Page {response.Page}  •  {len(response.Items)} results'
                              + (f' / {response.Total:,}' if response.Total is not None else ''))
        self.BackBtn.setEnabled(self.Page > 1)
        more = len(response.Items) == response.PageSize
        if response.Total is not None:
            more = response.Page * response.PageSize < response.Total
        self.NextBtn.setEnabled(more and self.Source.currentText() != 'NASA PDS')
        self.SearchNote.setText(response.Note)
        self.Status.setText(f'Fetched {len(response.Items)} metadata records. No scientific data downloaded.')
        self.Preview.setPixmap(QPixmap())
        self.Preview.setText('Select an observation for preview.')
        self.ObsMetadata.clear()

    def SelectedObservations(self) -> list[Observation]:
        records = []
        for index in self.Results.selectionModel().selectedRows():
            item = self.Results.item(index.row(), 0)
            if item is not None and isinstance(item.data(Qt.ItemDataRole.UserRole), Observation):
                records.append(item.data(Qt.ItemDataRole.UserRole))
        return records

    def SelectedObservationChanged(self):
        selected = self.SelectedObservations()
        if not selected:
            return
        obs = selected[0]
        meta = obs.ToDict()
        meta['ReleaseDateUTC'] = MjdDate(obs.ReleaseMjd)
        meta['ObservedDateUTC'] = MjdDate(obs.ObservedMjd)
        self.ObsMetadata.setPlainText(json.dumps(meta, indent=2, ensure_ascii=False))
        self.ShowPreview(obs.PreviewUrl)

    def ShowPreview(self, url: str):
        self._PreviewRequested = url
        self.Preview.setPixmap(QPixmap())
        if not url:
            self.Preview.setText('No preview image supplied by this archive.')
            return
        parsed = urlparse(url)
        # Do not fetch untrusted or insecure URLs from archive metadata.
        if parsed.scheme != 'https' or not (parsed.hostname or '').endswith('.stsci.edu'):
            self.Preview.setText('No safe HTTPS STScI preview available for this observation.')
            return
        if url in self._PreviewCache:
            self.ApplyPreview((url, self._PreviewCache[url]))
            return
        self.Preview.setText('Loading preview (small in-memory transfer)…')
        def job(progress):
            with requests.get(url, stream=True, timeout=20) as r:
                r.raise_for_status()
                chunks = bytearray()
                for chunk in r.iter_content(64*1024):
                    chunks.extend(chunk)
                    if len(chunks) > 6*MEGABYTE:
                        raise ValueError('Preview larger than 6 MiB')
                return url, bytes(chunks)
        self.RunTask(job, self.ApplyPreview,
                     error=lambda msg: self.Preview.setText('Preview unavailable: ' + msg)
                     if self._PreviewRequested == url else None)

    def ApplyPreview(self, result):
        url, payload = result
        if url != self._PreviewRequested:
            return
        self._PreviewCache[url] = payload
        # Keep a small memory cache, bounded by both entry count and payload size.
        if len(self._PreviewCache) > 12:
            self._PreviewCache.pop(next(iter(self._PreviewCache)))
        pix = QPixmap()
        if not pix.loadFromData(payload):
            self.Preview.setText('Archive preview was not a supported image.')
            return
        pix = pix.scaled(440, 280, Qt.AspectRatioMode.KeepAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
        self.Preview.setPixmap(pix)

    def OpenArchiveRecord(self):
        obs = self.SelectedObservations()
        if obs and obs[0].ArchiveUrl.startswith('https://'):
            QDesktopServices.openUrl(QUrl(obs[0].ArchiveUrl))

    def AddSelection(self):
        selected = self.SelectedObservations()
        if not selected:
            self.Status.setText('Select one or multiple rows to add to your cart.')
            return
        for obs in selected:
            self.Workspace.SaveObservation(obs)
            self.ObservationAdded.emit(obs.Key)
        self.RefreshCart()
        self.Status.setText(f'Added {len(selected)} observation(s) to your persistent collection cart.')


    def FindCounterpart(self):
        selected = self.SelectedObservations()
        if not selected:
            self.Status.setText('Select a MAST observation first to search its sky coordinates.')
            return
        anchor = selected[0]
        if anchor.Source != 'MAST' or anchor.Ra is None or anchor.Dec is None:
            self.Status.setText('This observation has no MAST sky coordinates for a counterpart search.')
            return
        self.Workspace.SaveObservation(anchor)
        self.RefreshCart()
        other_mission = 'HST' if anchor.Mission == 'JWST' else 'JWST'
        self.Source.setCurrentText('MAST')
        self.Mission.setCurrentText(other_mission)
        self.Target.clear()
        self.Instrument.clear()
        self.Filter.clear()
        self.Kind.setCurrentText('image')
        self.Days.setCurrentIndex(self.Days.count()-1)  # historical coverage too
        self.Ra.setText(f'{anchor.Ra:.6f}')
        self.Dec.setText(f'{anchor.Dec:.6f}')
        radius = RoughRadius(anchor)
        self.Radius.setValue(max(.01, min(5., (radius or .08) + .03)))
        self.Status.setText(f'Saved {anchor.Mission} observation; searching {other_mission} around its field.')
        self.Search()

    def ExportCartReport(self):
        import csv
        observations = self.Workspace.Observations()
        if not observations:
            self.Status.setText('Collection cart is empty.')
            return
        filename, _ = QFileDialog.getSaveFileName(self, 'Export co-location report',
                                                  'space_observation_cart.csv', 'CSV (*.csv)')
        if not filename:
            return
        if not filename.lower().endswith('.csv'):
            filename += '.csv'
        with open(filename, 'w', encoding='utf-8', newline='') as handle:
            writer = csv.writer(handle)
            writer.writerow(['record_kind','source_a','mission_a','obs_a','target_a',
                             'source_b','mission_b','obs_b','target_b','separation_deg',
                             'candidate_method','release_a','release_b'])
            for obs in observations:
                writer.writerow(['observation', obs.Source, obs.Mission, obs.Identifier,
                                 obs.Target,'','','','','','',MjdDate(obs.ReleaseMjd),''])
            for c in FindCandidates(observations):
                writer.writerow(['sky_candidate', c.First.Source, c.First.Mission,
                    c.First.Identifier, c.First.Target, c.Second.Source, c.Second.Mission,
                    c.Second.Identifier, c.Second.Target, f'{c.SeparationDeg:.8f}',
                    c.Status, MjdDate(c.First.ReleaseMjd), MjdDate(c.Second.ReleaseMjd)])
        self.Status.setText(f'Exported observation and overlap-candidate report: {filename}')

    def RefreshCart(self):
        self.CartTable.setRowCount(0)
        for obs in self.Workspace.Observations():
            row = self.CartTable.rowCount()
            self.CartTable.insertRow(row)
            for col, value in enumerate((obs.Source, obs.Mission, obs.Target,
                                         obs.Instrument, MjdDate(obs.ReleaseMjd), obs.Identifier)):
                self.CartTable.setItem(row, col, Cell(value, obs if col == 0 else None))

    def RemoveSelectedCart(self):
        keys = []
        for ix in self.CartTable.selectionModel().selectedRows():
            obs = self.CartTable.item(ix.row(), 0).data(Qt.ItemDataRole.UserRole)
            keys.append(obs.Key)
        if not keys:
            return
        self.Workspace.RemoveObservations(keys)
        self.RefreshCart()
        self.Status.setText(f'Removed {len(keys)} observation(s) from cart; existing downloaded files retained.')

    def ResolveProducts(self):
        obsids = [o.Identifier for o in self.Workspace.Observations() if o.Source == 'MAST']
        if not obsids:
            self.Status.setText('No MAST observations in cart. Other catalogs currently offer metadata only.')
            return
        self.ResolveBtn.setEnabled(False)
        self.Status.setText(f'Loading file inventories for {len(obsids)} observations…')
        self.RunTask(lambda progress: self.Mast.Products(obsids), self.ProductsResolved,
                     lambda: self.ResolveBtn.setEnabled(True))

    def ProductsResolved(self, result):
        products, truncated = result
        old = {p.Key: p for p in self.Workspace.Products()}
        for p in products:
            previous = old.get(p.Key)
            if previous:
                p.Selected = previous.Selected
                p.LocalPath = previous.LocalPath
        self.Workspace.SaveProducts(products)
        self.RefreshProducts()
        self.Status.setText(f'Found {len(products)} files. Select exactly which products to download.'
                            + (' Some inventories exceeded the page safety limit.' if truncated else ''))
        self.Tabs.setCurrentWidget(self.CartPage)

    def RefreshProducts(self):
        self.ProductsTable.blockSignals(True)
        self.ProductsTable.setRowCount(0)
        for p in self.Workspace.Products():
            r = self.ProductsTable.rowCount()
            self.ProductsTable.insertRow(r)
            check = Cell('')
            check.setFlags(Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled |
                           Qt.ItemFlag.ItemIsUserCheckable)
            check.setCheckState(Qt.CheckState.Checked if p.Selected else Qt.CheckState.Unchecked)
            check.setData(Qt.ItemDataRole.UserRole, p)
            self.ProductsTable.setItem(r, 0, check)
            values = (p.Filename, p.Kind, p.Subgroup, HumanSize(p.Size),
                      'Downloaded' if p.LocalPath and Path(p.LocalPath).exists() else
                      ('Available' if p.Downloadable else 'Link-only / unsupported'))
            for c, value in enumerate(values, 1):
                self.ProductsTable.setItem(r, c, Cell(value))
        self.ProductsTable.blockSignals(False)
        self.UpdateSelectionTotal()

    def OnProductChecked(self, item):
        if item.column() != 0:
            return
        product = item.data(Qt.ItemDataRole.UserRole)
        if not product:
            return
        product.Selected = item.checkState() == Qt.CheckState.Checked
        self.Workspace.SaveProducts([product])
        self.UpdateSelectionTotal()

    def UpdateSelectionTotal(self):
        chosen = [p for p in self.Workspace.Products() if p.Selected and p.Downloadable and
                  not (p.LocalPath and Path(p.LocalPath).exists())]
        total = sum(p.Size or 0 for p in chosen)
        missing = sum(p.Size is None for p in chosen)
        self.SelectedTotal.setText(f'Selected: {len(chosen)} files, {HumanSize(total)}'
                                   + (f' + {missing} unknown' if missing else ''))

    def SelectSmallImages(self):
        products = self.Workspace.Products()
        for p in products:
            n = p.Filename.lower()
            p.Selected = bool(p.Downloadable and p.Size is not None and p.Size <= 75*MEGABYTE
                              and p.Kind.upper() == 'SCIENCE'
                              and (n.endswith('_i2d.fits') or n.endswith('_drz.fits')
                                   or n.endswith('_drc.fits')))
        self.Workspace.SaveProducts(products)
        self.RefreshProducts()

    def DeselectProducts(self):
        products = self.Workspace.Products()
        for p in products:
            p.Selected = False
        self.Workspace.SaveProducts(products)
        self.RefreshProducts()

    def OpenLocalProduct(self):
        row = self.ProductsTable.currentRow()
        if row < 0:
            return
        p = self.ProductsTable.item(row, 0).data(Qt.ItemDataRole.UserRole)
        if p.LocalPath and Path(p.LocalPath).exists():
            self.Fits.OpenPath(p.LocalPath)
            self.Tabs.setCurrentWidget(self.Fits)
        else:
            self.Status.setText('This file has not been downloaded.')

    def DeleteLocalProduct(self):
        row = self.ProductsTable.currentRow()
        if row < 0:
            self.Status.setText('Select a product row to delete its downloaded file.')
            return
        p = self.ProductsTable.item(row, 0).data(Qt.ItemDataRole.UserRole)
        if not p.LocalPath or not Path(p.LocalPath).exists():
            self.Status.setText('No downloaded local file exists for this product.')
            return
        if QMessageBox.question(self, 'Delete local science file',
                f'Delete local file {p.Filename}?\nThe original NASA archive file is unaffected.') \
                != QMessageBox.StandardButton.Yes:
            return
        try:
            self.Workspace.DeleteDownloadedProduct(p)
            self.RefreshProducts()
            self.UpdateStorage()
            self.Status.setText(f'Deleted downloaded copy of {p.Filename}.')
        except Exception as exc:
            self.ShowError('Delete failed', str(exc))

    def ChangeQuota(self, value):
        try:
            self.Workspace.SetQuota(value)
            self.UpdateStorage()
        except ValueError as exc:
            self.Status.setText(str(exc))

    def UpdateStorage(self):
        used = self.Workspace.Usage()
        quota = self.Workspace.GetQuota()
        free = self.Workspace.FreeDisk()
        self.DiskLabel.setText(f'Local files {HumanSize(used)} / {HumanSize(quota)}  •  Free disk {HumanSize(free)}')

    def DownloadChecked(self):
        products = [p for p in self.Workspace.Products() if p.Selected and p.Downloadable
                    and not (p.LocalPath and Path(p.LocalPath).exists())]
        if not products:
            self.Status.setText('No downloadable, unchecked-from-disk products selected.')
            return
        known = sum(p.Size or 0 for p in products)
        unknown = sum(p.Size is None for p in products)
        detail = f'Download {len(products)} files?\nKnown total: {HumanSize(known)}'
        if unknown:
            detail += f'\n{unknown} files have unknown sizes; strict quota enforced during transfer.'
        detail += f'\nQuota: {HumanSize(self.Workspace.GetQuota())} | Free disk: {HumanSize(self.Workspace.FreeDisk())}'
        try:
            self.Workspace.EnsureSpace(known)
        except Exception as exc:
            self.ShowError('Insufficient capacity', str(exc))
            return
        if QMessageBox.question(self, 'Confirm downloads', detail) != QMessageBox.StandardButton.Yes:
            return
        self.CancelEvent = threading.Event()
        self.DownloadBtn.setEnabled(False)
        self.Progress.setValue(0)
        def job(progress):
            good, errors = [], []
            for index, p in enumerate(products):
                if self.CancelEvent.is_set():
                    break
                try:
                    path = self.Downloader.Download(p, lambda done, size:
                        progress((index, len(products), p.Filename, done, size)), self.CancelEvent)
                    good.append(str(path))
                except Cancelled:
                    break
                except Exception as exc:
                    errors.append((p.Filename, str(exc)))
                progress((index+1, len(products), p.Filename, 0, 0))
            return good, errors, self.CancelEvent.is_set()
        task = self.RunTask(job, self.DownloadFinished,
                            lambda: self.DownloadBtn.setEnabled(True))
        task.Signals.Progress.connect(self.UpdateProgress)

    def UpdateProgress(self, item):
        index, total, name, done, size = item
        pct = (index + (done/max(1, size or done) if done else 0)) / max(1, total)
        self.Progress.setValue(min(100, int(pct*100)))
        self.Status.setText(f'Downloading: {name}  •  {HumanSize(done)}')
        self.UpdateStorage()

    def DownloadFinished(self, info):
        good, errors, cancelled = info
        self.RefreshProducts()
        self.UpdateStorage()
        self.Status.setText(f'{len(good)} completed • {len(errors)} failed' + (' • Cancelled' if cancelled else ''))
        if errors:
            QMessageBox.warning(self, 'Download errors', '\n'.join(f'{name}: {error}' for name,error in errors[:10]))

    def CancelDownloads(self):
        self.CancelEvent.set()
        self.Status.setText('Cancellation requested; current network chunk will finish first.')

    def ShowError(self, title, message):
        self.Status.setText(f'{title}: {message}')
        QMessageBox.warning(self, title, message)

    def FindSkyCandidates(self):
        candidates = FindCandidates(self.Workspace.Observations())
        if not candidates:
            QMessageBox.information(self, 'Sky co-location',
                'No candidate pairs among selected observations with usable RA/Dec. '
                'Search JWST and HST around the same sky coordinates, then add both to cart.')
            return
        lines = [f'{c.First.Mission} ({c.First.Target}) × {c.Second.Mission} ({c.Second.Target}) '
                 f'| {c.SeparationDeg*60:.3f} arcmin | {c.Status}' for c in candidates[:35]]
        QMessageBox.information(self, 'Possible co-located observations', '\n'.join(lines))

    def closeEvent(self, event):
        self.CancelEvent.set()
        self.Fits.Close()
        super().closeEvent(event)

