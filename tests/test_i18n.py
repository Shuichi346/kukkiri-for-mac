from collections import Counter
from contextlib import closing
from string import Formatter

import pytest

from kukkiri import i18n


@pytest.mark.parametrize("locale", ["ja", "ja_JP", "ja-JP"])
def test_japanese_system_language(locale):
    assert i18n.system_language(locale) == "ja"


def test_translations_are_complete_and_preserve_format_fields():
    def fields(text):
        return Counter(
            (name, spec, conv)
            for _, name, spec, conv in Formatter().parse(text)
            if name is not None
        )

    assert i18n.LANGUAGES["ja"] == "日本語"
    for key, translations in i18n._STRINGS.items():
        assert len(translations) == len(i18n.LANGUAGES) - 1, key
        expected = fields(key)
        for text in translations:
            assert text.strip(), key
            assert fields(text) == expected, key


@pytest.fixture
def desktop(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("KUKKIRI_PORTABLE", str(tmp_path))
    gui = pytest.importorskip("kukkiri.gui")
    monkeypatch.setattr(gui, "_nvidia_gpus", lambda: [])
    monkeypatch.setattr(gui.QTimer, "singleShot", lambda *args: None)
    app = gui.QApplication.instance() or gui.QApplication([])
    previous = i18n.language()
    try:
        yield gui
    finally:
        gui._set_ui_language(previous)
        del app


def test_japanese_selection_updates_queue_and_survives_restart(
    desktop, tmp_path, monkeypatch
):
    gui = desktop
    monkeypatch.setattr(gui, "system_language", lambda locale: "en")
    video = tmp_path / "video.mp4"
    video.touch()
    with closing(gui.MainWindow()) as window:
        window.add_files([str(video)] * 4, check=False)
        window._set(1, "Restoring", 50, "3.5")
        window._set(2, "Done", 100, "0:01:20")
        window._set(3, "Skipped: {reason}", reason="nothing to restore")
        assert window.run_btn.text() == "Start"
        assert window.table.item(0, gui._STATUS).text() == "Waiting"
        window.language.setCurrentText("日本語")
        assert window.language.currentData() == "ja"
        assert window.run_btn.text() == "開始"
        assert window.table.item(0, gui._STATUS).text() == "待機中"
        assert window.table.item(1, gui._ETA).text() == "3.5 分"
        assert window.table.item(2, gui._ETA).text() == "所要 0:01:20"
        assert window.table.item(3, gui._STATUS).text() == "スキップ（復元対象なし）"
        assert all(key in i18n._STRINGS for _, key in window._texts)
        window.settings.sync()

    i18n.set_language("en")
    with closing(gui.MainWindow()) as reopened:
        assert reopened.language.currentText() == "日本語"
        assert reopened.run_btn.text() == "開始"
        reopened.load_queue()
        assert reopened.table.item(2, gui._ETA).text() == "所要 0:01:20"
        reopened.language.setCurrentText("English")
        assert reopened.table.item(2, gui._ETA).text() == "took 0:01:20"


def test_japanese_default_and_saved_preference(desktop, tmp_path, monkeypatch):
    gui = desktop
    monkeypatch.setattr(gui, "system_language", lambda locale: "ja")
    video = tmp_path / "old.mp4"
    video.touch()
    with closing(gui.MainWindow()) as window:
        assert window.language.currentText() == "日本語"
        assert not window.settings.contains("language")
        window._put_back([{"src": str(video), "status": "Done", "eta": "took 1:02:03"}])
        assert window.table.item(0, gui._ETA).text() == "所要 1:02:03"
        window.language.setCurrentText("English")
        window.settings.sync()
    with closing(gui.MainWindow()) as reopened:
        assert reopened.language.currentData() == "en"
        assert reopened.run_btn.text() == "Start"
