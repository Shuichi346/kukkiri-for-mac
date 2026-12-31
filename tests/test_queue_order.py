import json
import os
from contextlib import closing

import pytest

gui = pytest.importorskip("kukkiri.gui")


@pytest.fixture
def win(tmp_path, monkeypatch):
    monkeypatch.setenv("KUKKIRI_PORTABLE", str(tmp_path))
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    w = gui.MainWindow()
    for name in ("a", "b", "c"):
        (tmp_path / f"{name}.mp4").write_bytes(b"")
    w.add_files([str(tmp_path / f"{n}.mp4") for n in ("a", "b", "c")])
    yield w
    w.close()
    app.processEvents()


def names(w):
    return [j.src.stem for j in w.jobs], [w.table.item(r, 0).text()[0] for r in range(w.table.rowCount())]


def test_a_video_moves_up_and_down_the_queue(win):
    win.table.selectRow(2)
    win._move_selected(-1)
    assert names(win) == (["a", "c", "b"], ["a", "c", "b"])
    win._move_selected(-1)
    win._move_selected(-1)
    assert names(win) == (["c", "a", "b"], ["c", "a", "b"])
    win._move_selected(1)
    assert names(win) == (["a", "c", "b"], ["a", "c", "b"])
    assert {i.row() for i in win.table.selectedIndexes()} == {1}


def test_the_video_being_restored_keeps_its_place_in_the_bookkeeping(win):
    win.current = 0
    win.table.cellWidget(0, gui._PROGRESS).setValue(400)
    win.table.selectRow(0)
    win._move_selected(1)
    assert win.current == 1 and win.jobs[1].src.stem == "a"
    assert win.table.cellWidget(1, gui._PROGRESS).value() == 400 and win.table.cellWidget(0, gui._PROGRESS).value() <= 0


def test_the_list_is_back_after_a_restart(win, tmp_path):
    win.set_section(1, "1:00", "30")
    win.jobs[0].output = tmp_path / "a restored.mp4"
    win.jobs[0].output.write_bytes(b"")
    win._set(0, "Done", 100, "0:01:00")
    win._set(1, "Stopped", 0)
    (tmp_path / "a.mp4").unlink()
    (tmp_path / "c.mp4").unlink()
    again = gui.MainWindow()
    again.load_queue()
    assert [(j.src.stem, j.status) for j in again.jobs] == [("a", "Done"), ("b", "Stopped")]
    assert (again.jobs[1].start, again.jobs[1].duration) == ("1:00", "30")
    assert again.table.item(0, gui._ETA).text() == gui.tr("took {time}", time="0:01:00")
    again._remove_finished()
    assert [j.src.stem for j in again.jobs] == ["b"]
    again.close()


def test_a_relative_path_is_saved_whole(win, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    win.add_files(["a.mp4"])
    assert win.jobs[-1].src == tmp_path / "a.mp4"


def test_the_list_is_saved_when_a_status_changes_with_its_time(win, monkeypatch):
    win._set(0, "Restoring", 10, "5")
    saves = []
    monkeypatch.setattr(win, "_save_queue", lambda save=win._save_queue: (saves.append(1), save()))
    win._set(0, "Restoring", 11, "4")
    assert not saves
    win._set(0, "Done", 100, "0:01:00")
    assert saves and gui.json.loads(win.settings.value("queue"))[0]["eta"] == "0:01:00"


@pytest.mark.parametrize("kept", [True, False])
def test_a_failed_restore_whose_part_is_the_kept_video_is_not_deleted(win, tmp_path, kept, monkeypatch):
    monkeypatch.setattr(win, "_next", lambda: None)
    win.current, win.jobs[0].output = 0, tmp_path / "o.mp4"
    part = gui.partial_path(win.jobs[0].output)
    part.write_bytes(b"restored")
    where = part if kept else tmp_path / "o.unfinished.mp4"

    class Proc:
        def readAllStandardOutput(self):
            return f"RuntimeError: ffmpeg mux failed (1); the restored video is kept as {where}: no space\n".encode()

    win.proc, win._partial, win._done, win._began = Proc(), "", False, 0
    win._read()
    win._finished(1, None)
    win.current = None
    assert part.exists() == kept
    assert win.jobs[0].status.startswith("Failed")


def test_a_skipped_video_does_not_come_back(win):
    win._set(0, "Skipped: {reason}", 0, "", "", reason="nothing to restore")
    win._set(1, "Failed (exit {code}), see log", code=1)
    again = gui.MainWindow()
    again.load_queue()
    assert [(j.src.stem, j.status.split()[0]) for j in again.jobs] == [("b", "Failed"), ("c", "Waiting")]
    again.close()


@pytest.fixture
def mac(monkeypatch):
    monkeypatch.setattr(gui, "MAC", True)


@pytest.fixture
def mac_job(mac, win, monkeypatch):
    monkeypatch.setattr(gui, "missing", lambda *args: False)
    worker = []
    monkeypatch.setattr(gui.QProcess, "start", lambda proc, python, args: worker.append(args))
    win.save_progress.setChecked(True)
    win.part_minutes.setValue(7)
    win.keep_fps.setChecked(True)
    win.sensitivity.setCurrentIndex(win.sensitivity.findData("high"))
    win.set_section(0, "1:00", "14:00")
    win._start_queue()
    assert "--save-progress" in worker[0]
    assert worker[0][worker[0].index("--part-minutes") + 1] == "7"
    job = win.jobs[0]
    directory = gui.job_dir(job.output)
    directory.mkdir()
    st = job.src.stat()
    identity = {"source": str(job.src.resolve()), "size": st.st_size, "mtime_ns": st.st_mtime_ns,
                "config": {"codec": "h264"}}
    (directory / "job.json").write_text(json.dumps({"identity": identity, "parts": [[0, 10500], [10500, 21000]],
                                                    "stride": 1, "fps": 25}))
    (directory / "part000.h264").write_bytes(b"first")
    (directory / "part000.json").write_text(json.dumps({"output_bytes": 5, "frames": 10500}))
    (directory / "part001.h264").write_bytes(b"not saved")
    yield job, directory, worker
    win.proc = None


@pytest.mark.parametrize("action", ["stop", "paused_quit", "failed"])
def test_mac_restart_uses_only_completed_sections_and_original_settings(mac_job, win, tmp_path, action):
    job, directory, worker = mac_job
    if action == "stop":
        win.cancelled = True
        win._finished(15, None)
        assert win.run_btn.text() == gui.tr("Resume")
        assert win.table.cellWidget(0, gui._PROGRESS).value() == 500
    elif action == "failed":
        win._finished(1, None)
    else:
        win._set(0, "Paused", 88)
    assert (directory / "part000.h264").read_bytes() == b"first"
    win.keep_fps.setChecked(False)
    win.part_minutes.setValue(1)
    win.save_progress.setChecked(False)
    win.sensitivity.setCurrentIndex(win.sensitivity.findData("low"))
    win.outdir.setText(str(tmp_path / "elsewhere"))
    win.settings.sync()
    with closing(gui.MainWindow()) as again:
        again.load_queue()
        again.language.setCurrentText("日本語")
        assert again.run_btn.text() == "再開"
        assert again.table.cellWidget(0, gui._PROGRESS).value() == 500
        if action != "failed":
            assert again.table.item(0, gui._STATUS).text() == "再開可能"
        again._start_queue()
        again.proc = None
        assert worker[-1] == worker[0]
        assert again.jobs[0].output == job.output
        assert not again.keep_fps.isChecked()
        assert not again.save_progress.isChecked() and again.part_minutes.value() == 1


def test_mac_remove_cancels_or_discards_only_saved_progress(mac_job, win, monkeypatch):
    job, directory, _ = mac_job
    win.cancelled = True
    win._finished(15, None)
    win.table.selectRow(0)
    buttons = gui.QMessageBox.StandardButton
    answers = iter([buttons.No, buttons.Yes])
    monkeypatch.setattr(gui.QMessageBox, "question", lambda *args: next(answers))
    win._remove_selected()
    assert directory.exists() and job in win.jobs
    win._remove_selected()
    assert job.src.exists() and not directory.exists() and job not in win.jobs
    assert win.run_btn.text() == gui.tr("Start")


def test_mac_resume_never_overwrites_an_existing_output(mac_job, win):
    job, directory, _ = mac_job
    win.cancelled = True
    win._finished(15, None)
    old = job.output
    old.write_bytes(b"existing")
    win._start_queue()
    assert job.output != old and old.read_bytes() == b"existing"
    assert directory.exists()


def test_mac_save_progress_is_opt_in_and_persists_with_interval(mac, win, monkeypatch):
    win.language.setCurrentText("日本語")
    assert win.save_progress.text() == "途中保存・再開"
    assert not win.save_progress.isChecked() and not win.part_minutes.isEnabled()
    assert win.part_minutes.suffix().strip() == "分"
    assert win.part_minutes.value() == 5 and win.part_minutes.minimum() == 1
    win.patch.setChecked(True)
    win.save_progress.setChecked(True)
    assert not win.patch.isChecked() and win.part_minutes.isEnabled()
    win.part_minutes.setValue(70)
    win.part_minutes.stepUp()
    assert win.part_minutes.value() == 71
    monkeypatch.setattr(gui.QInputDialog, "getText", lambda *args, **kwargs: ("saved", True))
    win._save_profile()
    win.patch.setChecked(True)
    assert not win.save_progress.isChecked() and not win.part_minutes.isEnabled()
    win.part_minutes.setValue(2)
    win._apply_profile("saved")
    assert win.save_progress.isChecked() and win.part_minutes.value() == 71
    win.settings.sync()
    with closing(gui.MainWindow()) as again:
        assert again.save_progress.isChecked() and again.part_minutes.isEnabled()
        assert again.part_minutes.value() == 71


@pytest.mark.parametrize("patch", [True, False])
def test_unsplit_mac_stop_discards_unfinished_output(mac, win, monkeypatch, patch):
    worker = []
    monkeypatch.setattr(gui.QProcess, "start", lambda proc, python, args: worker.extend(args))
    win.patch.setChecked(patch)
    win._next()
    assert "--save-progress" not in worker and "--part-minutes" not in worker
    assert ("--patch" in worker) == patch
    job = win.jobs[0]
    job.output.write_bytes(b"incomplete")
    win.cancelled = True
    win._finished(15, None)
    assert job.status == "Stopped" and not job.output.exists()


def test_mac_stop_after_atomic_publication_keeps_output(mac_job, win, monkeypatch):
    job, _, _ = mac_job
    win.language.setCurrentText("日本語")
    output = b"saving progress: 2 sections\nremaster:  50.2%   \rsaved through: 0:07:00\n"
    monkeypatch.setattr(gui.QProcess, "readAllStandardOutput", lambda self: output)
    win._read()
    assert "0:07:00 まで途中保存しました。" in win.log.toPlainText()
    job.output.write_bytes(b"finished")
    win.cancelled = True
    win._finished(15, None)
    assert job.status == "Done" and job.output.read_bytes() == b"finished"
