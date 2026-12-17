# mediagatebaran - fail the render before a beta tester does

**A JSON -> TTS -> video pipeline fails for three boring reasons: a missing or empty asset, a silent audio track, a frozen frame. This checks the toolchain, every file the deck references, and the rendered MP4 (volume, freezes, black frames) with the local ffmpeg - before anyone watches it.**

```bash
mediagate runtime-check
mediagate doctor ./deck.json --assets ./assets
mediagate qa ./out/render.mp4 --min-rms -45 --max-freeze 2.0s
```

Python 3.8+ standard library only; it wraps the local free ffmpeg/ffprobe.

## The problem it solves

Automated video systems report "render failed" to their own developers, or worse, ship a silent video to a beta tester. The cause is almost never the renderer: it is an asset path that resolved to nothing, an empty TTS file, or a static slide that never moved. Each of those is cheap to detect and expensive to discover after upload.

## The three stages

- **`runtime-check`** - `ffmpeg` and `ffprobe` on PATH (ERROR if missing), `node` (WARN: needed for Chromium/Remotion), and the output directory writable when `--output-dir` is given.
- **`doctor DECK [--assets DIR]`** - walks the deck JSON and finds every media-looking string (by key: `audio`, `image`, `video`, `src`, `font`, `music`... or by extension: `.mp3`, `.png`, `.mp4`, `.ttf`...). Each one must exist, be a file, and be non-empty. Every slide `duration` must be > 0. Missing, empty and directory paths are reported with the exact path.
- **`qa VIDEO [--min-rms -45] [--max-freeze 2.0s]`** - `ffprobe` for duration and stream kinds, then one ffmpeg pass with `blackdetect`, `freezedetect` and `volumedetect`: no video stream, no audio stream, zero duration, mean volume below the threshold, freezes longer than the limit (a freeze that lasts to EOF is measured from its start to the end of the file), and black segments as warnings.

Every command prints a table and exits **1** when anything is an ERROR, `2` when the file cannot be read, `0` otherwise. `--json` on all three.

## Proof from this build

**17/17 tests pass** (`pytest tests -q`): 14 unit tests (runtime status with a fake `which`, output dir, nested path discovery, a deck with one valid / one empty / one missing asset and a zero duration, invalid JSON, an empty deck, the ffmpeg stderr parser, QA with a fake runner for silence + freeze + black + missing audio, low volume, and a clean summary, the CLI JSON exit codes, and `2.0s` parsing) plus **3 integration tests that generate real videos with ffmpeg** and check them: a moving video with a tone passes, a silent one is flagged, and a static one is flagged as frozen.

## Requirements

Python 3.8+, `ffmpeg` and `ffprobe` on PATH. Nothing else.

## Honest scope

- It measures a rendered file; it cannot fix the pipeline.
- `doctor` checks what the deck references, not what the renderer will actually read (a template that builds a path at runtime is invisible).
- The volume threshold is a heuristic: a quiet-but-intentional soundtrack can be flagged, so tune `--min-rms`.
- Freeze detection uses ffmpeg's noise threshold; a very low-motion animation can be reported as frozen.
- Black frames are warnings, not errors (a title card may be black on purpose).
- Nothing is uploaded anywhere: everything runs locally.

---

# العربية - mediagatebaran

**خط توليد الفيديو (JSON → TTS → فيديو) يفشل لثلاثة أسباب مملة: ملف مفقود أو فارغ، صوت صامت، أو إطار متجمّد. هذه الأداة تفحص الأدوات، وكل ملف يذكره العرض، والفيديو الناتج (الصوت والتجمّد والإطارات السوداء) بـffmpeg المحلي قبل أن يراه أحد.**

- **`runtime-check`**: وجود `ffmpeg` و`ffprobe` (خطأ إن غابا)، و`node` (تحذير)، وقابلية الكتابة في مجلد الإخراج.
- **`doctor`**: يمر على JSON العرض ويجد كل نص يشبه وسائط (بالمفتاح أو الامتداد)، ويتحقق من الوجود وعدم كونه مجلداً وعدم كونه فارغاً، ويتأكد أن مدة كل شريحة أكبر من صفر.
- **`qa`**: مدة الفيديو وأنواع المسارات، ثم تمريرة ffmpeg واحدة بـ`blackdetect` و`freezedetect` و`volumedetect`: غياب مسار فيديو أو صوت، مدة صفرية، متوسط صوت أقل من الحد، تجمّد أطول من الحد (وحتى نهاية الملف يُقاس من بدايته)، ومقاطع سوداء كتحذير.
- كل أمر يطبع جدولاً ويخرج بـ1 عند وجود خطأ، و2 إذا تعذّرت قراءة الملف، و`--json` متاح للثلاثة.
- **17/17 اختباراً ناجحاً**: منها **3 اختبارات تكامل تولّد فيديوهات حقيقية بـffmpeg** وتتحقق منها (فيديو متحرك بنغمة ينجح، صامت يُعلَّم، ثابت يُعلَّم كمتجمد).
- **النطاق بصدق:** يقيس الملف الناتج ولا يصلح الخط؛ ولا يرى المسارات التي تُبنى وقت التشغيل؛ وحد الصوت والتحذيرات اجتهادية فاضبطها؛ ولا يُرفع أي شيء إلى أي مكان.

---

**License:** MIT © 2026 Baran Avisat - free to use, modify and redistribute with the copyright notice kept.
