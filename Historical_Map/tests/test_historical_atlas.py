import sys
from pathlib import Path

AppsRoot = Path(__file__).resolve().parents[2]
if str(AppsRoot) not in sys.path:
    sys.path.insert(0, str(AppsRoot))

from AIHMapps.Historical_Map.historical_atlas import (
    HistoricalAtlasDialog,
    HistoricalImportEngine,
    HistoricalSQLiteStore,
    US_PREVIEW_RECORDS,
)


def test_historical_store_preserves_dynamic_fields_and_deduplicates(tmp_path):
    store = HistoricalSQLiteStore(tmp_path / "atlas")
    engine = HistoricalImportEngine(store)
    connector = engine.connectors["wikidata"]
    record = connector.normalize(
        {"item": "Q1", "itemLabel": "Test event", "alternateName": "Example"},
        source_record_id="Q1",
        title="Test event",
        entity="United States",
        region="North America",
        category="historical event",
        start_year="1776-07-04",
        date_precision="day",
    )

    assert store.upsert_record(record) is True
    assert store.upsert_record(record) is False
    rows = store.records()
    assert len(rows) == 1
    assert '"alternateName": "Example"' in rows[0]["extra_json"]
    assert store.usage_bytes > 0


def test_historical_dialog_exposes_provider_catalog_and_budget(qt_app, tmp_path):
    store = HistoricalSQLiteStore(tmp_path / "atlas")
    dialog = HistoricalAtlasDialog(store=store)
    try:
        assert dialog.source_combo.count() == 2
        assert dialog.budget.minimum() == 3
        assert dialog.budget.maximum() == 5
        assert dialog.table.columnCount() == 14
    finally:
        dialog.close()


def test_empty_historical_dialog_has_visible_preview_graph_and_map(qt_app, tmp_path):
    store = HistoricalSQLiteStore(tmp_path / "atlas")
    dialog = HistoricalAtlasDialog(store=store)
    try:
        assert dialog.seeded_preview_records == len(US_PREVIEW_RECORDS)
        assert dialog.table.rowCount() == len(US_PREVIEW_RECORDS)
        assert len(dialog.timeline.rows) == len(US_PREVIEW_RECORDS)
        assert len(dialog.map_canvas.rows) == len(US_PREVIEW_RECORDS)
        assert dialog.timeline.minimumHeight() >= 86 + len(US_PREVIEW_RECORDS) * 31
    finally:
        dialog.close()


def test_historical_view_modes_keep_splitter_and_zoom_controls(qt_app, tmp_path):
    dialog = HistoricalAtlasDialog(store=HistoricalSQLiteStore(tmp_path / "atlas"))
    try:
        dialog.show()
        qt_app.processEvents()

        dialog._set_view_mode("timeline")
        assert dialog.timeline_box.isVisible()
        assert not dialog.map_box.isVisible()

        dialog._set_view_mode("map")
        assert not dialog.timeline_box.isVisible()
        assert dialog.map_box.isVisible()

        dialog._set_view_mode("dual")
        assert dialog.timeline_box.isVisible()
        assert dialog.map_box.isVisible()

        dialog.timeline_zoom_in()
        assert dialog.timeline._view_bounds is not None
        dialog.timeline_reset_zoom()
        assert dialog.timeline._view_bounds is None

        dialog.map_zoom_in()
        assert dialog.map_canvas._zoom > 1.0
        dialog.map_reset_zoom()
        assert dialog.map_canvas._zoom == 1.0
    finally:
        dialog.close()

