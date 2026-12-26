import pytest

gui = pytest.importorskip("kukkiri.gui")


def test_advanced_scrolls_in_a_short_window_and_the_wheel_changes_no_setting(tmp_path, monkeypatch):
    monkeypatch.setenv("KUKKIRI_PORTABLE", str(tmp_path))
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    w = gui.MainWindow()
    area = w.findChild(gui.SettingsArea)
    w.resize(1040, 640)
    w.show()
    app.processEvents()
    assert not area.isVisible()
    w.advanced_btn.setChecked(True)
    app.processEvents()
    fields = area.widget()
    assert area.isVisible() and w.height() == 640
    assert fields.height() >= fields.minimumSizeHint().height() and fields.minimumSizeHint().width() <= area.viewport().width()
    assert area.verticalScrollBar().maximum() > 0
    before = w.ltx_strength.value()
    app.sendEvent(w.ltx_strength, QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(), QPoint(0, -120), Qt.MouseButton.NoButton,
                                              Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
    assert w.ltx_strength.value() == before and area.verticalScrollBar().value() > 0
    w.close()


def test_advanced_toggle_keeps_model_across_language_changes(tmp_path, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    monkeypatch.setenv("KUKKIRI_PORTABLE", str(tmp_path))
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr(gui, "_nvidia_gpus", lambda: [])
    monkeypatch.setattr(gui.QTimer, "singleShot", lambda *args: None)
    app = gui.QApplication.instance() or gui.QApplication([])
    previous = gui.language()
    w = gui.MainWindow()
    try:
        w.language.setCurrentText("English")
        w.show()
        app.processEvents()
        area = w.findChild(gui.SettingsArea)
        button = w.advanced_btn
        assert not area.isVisible() and not button.isChecked()
        assert button.text() == "Advanced" and not button.icon().isNull()
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        assert area.isVisible() and button.isChecked()
        assert button.text() == "Hide settings"

        w.model.setCurrentIndex(w.model.findData("kiyo-ltx-v1.2"))
        w.language.setCurrentText("日本語")
        app.processEvents()
        assert button.text() == "設定を閉じる"
        assert area.isVisible() and button.isChecked()
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        assert not area.isVisible() and not button.isChecked()
        assert button.text() == "詳細設定" and "モデル" in button.toolTip()
        button.setFocus()
        QTest.keyClick(button, Qt.Key.Key_Space)
        assert area.isVisible() and button.isChecked()
        assert w.model.currentData() == "kiyo-ltx-v1.2"
    finally:
        w.close()
        gui._set_ui_language(previous)
