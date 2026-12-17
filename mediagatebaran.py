#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mediagatebaran - fail the render before a beta tester does.

    mediagate runtime-check
    mediagate doctor ./deck.json --assets ./assets
    mediagate qa ./out/render.mp4 --min-rms -45 --max-freeze 2.0s

Python 3.8+ standard library only; it wraps the local free ffmpeg/ffprobe.
"""
import argparse
import json
import sys

import doctor as doctor_module
import qa as qa_module
import runtime as runtime_module

VERSION = "1.0.0"


def parse_seconds(value):
    text = str(value).strip().lower()
    if text.endswith("s"):
        text = text[:-1]
    return float(text)


def flat(findings):
    return any(item["status"] == "ERROR" for item in findings)


def cmd_runtime(args):
    findings = runtime_module.check_runtime(args.output_dir)
    if args.json:
        print(json.dumps(findings, ensure_ascii=False, indent=2))
    else:
        print("mediagatebaran %s - runtime" % VERSION)
        for item in findings:
            print("[%-5s] %-12s %s" % (item["status"], item["check"], item["detail"]))
    return 1 if flat(findings) else 0


def cmd_doctor(args):
    findings = doctor_module.doctor(args.deck, args.assets)
    if args.json:
        print(json.dumps(findings, ensure_ascii=False, indent=2))
    else:
        print("mediagatebaran %s - doctor %s" % (VERSION, args.deck))
        for item in findings:
            print("[%-5s] %-18s %s" % (item["status"], item["check"], item["detail"]))
    return 1 if flat(findings) else 0


def cmd_qa(args):
    try:
        result = qa_module.qa(args.video, min_rms=args.min_rms,
                              max_freeze=parse_seconds(args.max_freeze))
    except (RuntimeError, OSError, ValueError) as error:
        print("mediagatebaran:", error, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    else:
        print("mediagatebaran %s - qa %s" % (VERSION, args.video))
        print("streams: video=%s audio=%s duration=%.2fs" % (
            result["info"]["video"], result["info"]["audio"], result["info"]["duration"]))
        print("mean volume: %s dB" % result["metrics"]["mean_volume"])
        for item in result["findings"]:
            print("[%-5s] %-13s %s" % (item["status"], item["check"], item["detail"]))
    return 1 if flat(result["findings"]) else 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="mediagatebaran",
        description="Three-stage pre-flight for JSON -> TTS -> video pipelines.")
    parser.add_argument("--version", action="version", version="mediagatebaran " + VERSION)
    sub = parser.add_subparsers(dest="command")

    runtime_cmd = sub.add_parser("runtime-check", help="ffmpeg, ffprobe, node, output dir")
    runtime_cmd.add_argument("--output-dir", default=None)
    runtime_cmd.add_argument("--json", action="store_true")

    doctor_cmd = sub.add_parser("doctor", help="every asset the deck references")
    doctor_cmd.add_argument("deck")
    doctor_cmd.add_argument("--assets", default=None)
    doctor_cmd.add_argument("--json", action="store_true")

    qa_cmd = sub.add_parser("qa", help="silent audio, frozen frames, black frames")
    qa_cmd.add_argument("video")
    qa_cmd.add_argument("--min-rms", type=float, default=-45.0)
    qa_cmd.add_argument("--max-freeze", default="2.0s")
    qa_cmd.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)
    if args.command == "runtime-check":
        return cmd_runtime(args)
    if args.command == "doctor":
        return cmd_doctor(args)
    if args.command == "qa":
        return cmd_qa(args)
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
