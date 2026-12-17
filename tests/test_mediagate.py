# -*- coding: utf-8 -*-
"""Tests for mediagatebaran - standard library only, ffmpeg optional."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import doctor  # noqa: E402
import mediagatebaran as cli  # noqa: E402
import qa  # noqa: E402
import runtime  # noqa: E402

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")


class FakeProc:
    def __init__(self, stdout="", stderr="", returncode=0):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


class FakeRunner:
    """Stands in for subprocess.run: ffprobe -> JSON, ffmpeg -> filter stderr."""

    def __init__(self, probe, stderr):
        self.probe = probe
        self.stderr = stderr

    def __call__(self, command, capture_output=True, text=True):
        if command[0] == "ffprobe":
            return FakeProc(stdout=json.dumps(self.probe))
        return FakeProc(stderr=self.stderr)


def write(tmp, name, content=b"x"):
    path = os.path.join(tmp, name)
    os.makedirs(os.path.dirname(path) or tmp, exist_ok=True)
    mode = "w" if isinstance(content, str) else "wb"
    with open(path, mode) as fh:
        fh.write(content)
    return path


class RuntimeTests(unittest.TestCase):
    def test_missing_tools_are_reported(self):
        findings = runtime.check_runtime(which=lambda name: "/usr/bin/ffmpeg"
                                         if name == "ffmpeg" else None)
        by_name = {item["check"]: item["status"] for item in findings}
        self.assertEqual(by_name["ffmpeg"], "OK")
        self.assertEqual(by_name["ffprobe"], "ERROR")
        self.assertEqual(by_name["node"], "WARN")

    def test_output_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            findings = runtime.check_runtime(tmp)
            status = next(i["status"] for i in findings if i["check"] == "output-dir")
            self.assertEqual(status, "OK")
            findings = runtime.check_runtime(os.path.join(tmp, "missing"))
            status = next(i["status"] for i in findings if i["check"] == "output-dir")
            self.assertEqual(status, "ERROR")


class DoctorTests(unittest.TestCase):
    def test_walk_paths_finds_nested_media(self):
        deck = {"slides": [{"audio": "voice/1.mp3", "image": "img/a.png",
                            "text": "hello"}, {"src": "clip.mp4"}]}
        found = doctor.walk_paths(deck)
        references = [reference for _key, reference in found]
        for expected in ("voice/1.mp3", "img/a.png", "clip.mp4"):
            self.assertIn(expected, references)

    def test_doctor_reports_missing_empty_and_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "assets/ok.mp3", b"audio")
            write(tmp, "assets/empty.mp3", b"")
            deck = os.path.join(tmp, "deck.json")
            with open(deck, "w", encoding="utf-8") as fh:
                json.dump({"slides": [
                    {"duration": 2, "audio": "assets/ok.mp3"},
                    {"duration": 2, "audio": "assets/empty.mp3"},
                    {"duration": 2, "image": "assets/missing.png"},
                    {"duration": 0, "audio": "assets/ok.mp3"},
                ]}, fh)
            findings = doctor.doctor(deck)
        statuses = [item["status"] for item in findings]
        self.assertEqual(statuses.count("OK"), 1)
        self.assertGreaterEqual(statuses.count("ERROR"), 3)  # empty, missing, duration

    def test_doctor_invalid_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(tmp, "deck.json", "{not json")
            findings = doctor.doctor(path)
        self.assertEqual(findings[0]["status"], "ERROR")

    def test_doctor_empty_deck(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(tmp, "deck.json", json.dumps({"slides": []}))
            findings = doctor.doctor(path)
        self.assertEqual(findings[0]["status"], "ERROR")


class QaTests(unittest.TestCase):
    STDERR = """
[freezedetect @ 0x1] lavfi.freezedetect.freeze_start: 0.5
[freezedetect @ 0x1] lavfi.freezedetect.freeze_duration: 2.5
[freezedetect @ 0x1] lavfi.freezedetect.freeze_end: 3.0
[blackdetect @ 0x1] black_start:4 black_end:5
[Parsed_volumedetect_0 @ 0x1] mean_volume: -58.2 dB
[Parsed_volumedetect_0 @ 0x1] max_volume: -3.1 dB
"""

    def test_parse_filters(self):
        metrics = qa.parse_filters(self.STDERR)
        self.assertEqual(metrics["mean_volume"], -58.2)
        self.assertEqual(metrics["max_volume"], -3.1)
        self.assertEqual(metrics["freezes"], [{"start": 0.5, "duration": 2.5}])
        self.assertEqual(metrics["black"], [{"start": 4.0, "end": 5.0}])

    def test_qa_flags_silence_freeze_and_missing_audio(self):
        runner = FakeRunner(
            probe={"format": {"duration": "3.0"},
                   "streams": [{"codec_type": "video"}]},
            stderr=self.STDERR)
        result = qa.qa("fake.mp4", min_rms=-45, max_freeze=2.0, runner=runner)
        checks = {item["check"] for item in result["findings"]}
        self.assertIn("audio-stream", checks)
        self.assertIn("freeze", checks)
        self.assertIn("black", checks)

    def test_qa_low_volume_with_audio(self):
        runner = FakeRunner(
            probe={"format": {"duration": "3.0"},
                   "streams": [{"codec_type": "video"}, {"codec_type": "audio"}]},
            stderr=self.STDERR)
        result = qa.qa("fake.mp4", min_rms=-45, runner=runner)
        checks = {item["check"] for item in result["findings"]}
        self.assertIn("audio-level", checks)

    def test_qa_clean_summary(self):
        runner = FakeRunner(
            probe={"format": {"duration": "2.0"},
                   "streams": [{"codec_type": "video"}, {"codec_type": "audio"}]},
            stderr="mean_volume: -12.0 dB")
        result = qa.qa("fake.mp4", runner=runner)
        self.assertEqual(result["findings"][-1]["check"], "summary")
        self.assertEqual(result["findings"][-1]["status"], "OK")


class CliTests(unittest.TestCase):
    def test_doctor_json_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write(tmp, "deck.json", json.dumps(
                {"slides": [{"duration": 1, "image": "missing.png"}]}))
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = cli.main(["doctor", path, "--json"])
            rows = json.loads(buffer.getvalue())
        self.assertEqual(code, 1)
        self.assertTrue(any(row["status"] == "ERROR" for row in rows))

    def test_runtime_json(self):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = cli.main(["runtime-check", "--json"])
            rows = json.loads(buffer.getvalue())
        self.assertIn(code, (0, 1))
        self.assertTrue(rows)

    def test_qa_missing_file_returns_2(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(["qa", "/definitely/not/here.mp4"]), 2)

    def test_parse_seconds(self):
        self.assertEqual(cli.parse_seconds("2.0s"), 2.0)
        self.assertEqual(cli.parse_seconds("1.5"), 1.5)


@unittest.skipUnless(FFMPEG and FFPROBE, "ffmpeg/ffprobe not installed")
class IntegrationTests(unittest.TestCase):
    def make(self, tmp, name, args):
        path = os.path.join(tmp, name)
        subprocess.run([FFMPEG, "-y", "-loglevel", "error"] + args + [path], check=True)
        return path

    def test_good_video_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.make(tmp, "good.mp4", [
                "-f", "lavfi", "-i", "testsrc=duration=1:size=64x64:rate=10",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest"])
            result = qa.qa(path, max_freeze=2.0)
        errors = [item for item in result["findings"] if item["status"] == "ERROR"]
        self.assertEqual(errors, [])

    def test_silent_video_is_flagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.make(tmp, "silent.mp4", [
                "-f", "lavfi", "-i", "testsrc=duration=1:size=64x64:rate=10",
                "-c:v", "libx264", "-pix_fmt", "yuv420p"])
            result = qa.qa(path)
        self.assertIn("audio-stream", {item["check"] for item in result["findings"]})

    def test_frozen_video_is_flagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.make(tmp, "frozen.mp4", [
                "-f", "lavfi", "-i", "color=c=blue:s=64x64:d=2",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest"])
            result = qa.qa(path, max_freeze=0.5)
        self.assertIn("freeze", {item["check"] for item in result["findings"]})


if __name__ == "__main__":
    unittest.main()
