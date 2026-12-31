# ChopScene v2: technical notes

For developers, and for everybody who wants to know exactly how it works. The friendly version is in the [README](../README.md) and the [walkthrough](walkthrough.md).

ChopScene v2 is a FastAPI back end with a custom web front end (no build step). It has the same idea as ChopScene v1, rebuilt.

## Run

Double-click `run.bat` (or run it from a terminal). It creates the virtual environment on
the first run, starts the server and opens http://localhost:8765.

Needs Python 3.12, 3.13 or 3.14 (`winget install Python.Python.3.14`; onnxruntime has no Windows package for 3.15 yet) and
ffmpeg (`winget install Gyan.FFmpeg`). `run.bat` finds a fitting Python by itself and starts over when a setup was cut short. The package versions in `requirements.txt` are the ones it was
tested with; only yt-dlp may update itself forward, because video sites change often.

## How it works

0. **Get the video**: drop a file, or paste a YouTube link (any link yt-dlp supports). For links you pick the
   download quality; each option shows an estimated size, and 1080p is pre-selected when available.
1. **Transcribe** the whole video once with Whisper, keeping word-level timestamps.
2. **Find moments**: the transcript is sent to the AI (DeepSeek, ChatGPT or a local Ollama model)
   in overlapping blocks, using the same prompts and block logic as v1. Clip length is configurable.
3. **Title** each clip with the AI.
4. **Render** each clip in one ffmpeg pass in the design you chose. Captions come from the
   transcript already made in step 1, so nothing is transcribed twice.
5. **Review** every clip in the page. Per clip you can: trim the start or end, edit the title or
   have the AI write a new one, switch the design, set the framing (see below), re-subtitle with a more accurate Whisper model,
   have the AI write the text for posting it, download the finished clip, the raw cut or the subtitles, or delete it. "Add a clip" cuts any time range you type.

## Designs

| Design | Look |
| --- | --- |
| Creator Pop (default) | Full screen with big word-by-word highlighted captions |
| Full Bleed | Video fills the screen, title on top, captions in the lower third |
| Blur Frame | Uncropped video floating over a blurred copy of itself |
| Cinema | Letterboxed on black, amber rules, serif captions |
| Aurora | Moving gradient backdrop, framed video, pill captions |
| Signature | Square frame on a dark canvas, logo + title above, captions below (the v1 look) |

These six are the group Classic. The other 73 are in the groups Captions, With title, Two videos, Wow and Framed. `FEATURED` in `app/presets.py`
lists the nine that are shown first; each of them is in its own group as well.

The six are defined in `app/render.py` (`FORMATS` and the `_signature`, `_fullbleed`... builders), the others in `app/presets*.py`.
Adding another is one entry and one function. `tools/make_design_pictures.py` draws its small picture for the picker.

Six designs cut the speaker out of the picture (In Front, Word Collage, Pop Cutout, Neon Outline, Ghost Words, Freeze and Paint). `app/cutout.py`
does that with MODNet, on this computer. They take about three to six times as long as Creator Pop.

## Framing and following the speaker

Signature, Full Bleed and Creator Pop cut a portrait window out of a landscape video. Where that window sits is the
clip's **framing**, and it can be:

* **Follow the speaker** (default, switch it off per project on the start screen): ChopScene finds the camera cuts,
  finds the faces, watches the mouths to see who is talking, and keeps that person in frame. The window stays still while
  the speaker stays put, glides when they move or someone else starts talking, and jumps with the picture at a camera cut.
  When nobody is in the picture for at least a second between two cuts (a slide, a photo), the whole picture is shown on
  a blurred copy of itself. Inside one shot, such as a slide that fades in, it takes 2.5 seconds, and the change is soft.
  Faces narrower than 4% of the picture do not count, such as tiny people in an animation.
  A photo of a person on a slide counts as a face, so choose the whole picture by hand there.
* **Centre**: the middle of the picture, as before.
* **Whole picture**: everything is shown on a blurred background for the complete clip.
* **Custom**: in the clip's edit panel, scrub to any moment and drag the window over the picture. Every drag is a point;
  each point either glides ("Smooth") or jumps ("Jump") to its position, or shows the "Whole picture" until the next point. After "Find the speaker" the faces are drawn
  over the picture (amber = the face being followed), so you can check it and take over by hand where it is wrong.

All of it is done by code (`app/tracking.py`); you never have to point at anyone. Two face engines are built in:
**MediaPipe** (face landmarks; the lip gap tells who talks; faces it misses are filled in by YuNet) and **YuNet** alone
(a tiny detector; the mouth is read from pixel changes). Settings → Face detector chooses; Auto prefers MediaPipe.
`tools/compare_trackers.py` runs both on any stretch of any video, prints a table and writes a picture to look at:

```
ChopSceneEnv\Scripts\python.exe tools\compare_trackers.py "video.mp4" --start 300 --end 360
```

Models are in `models/` (YuNet 0.2 MB, MediaPipe face landmarker 3.7 MB).

## Video quality and AI upscaling

* **Video quality** (start screen): **Better** (default) resizes with a finer filter (Lanczos plus a light sharpen when the
  picture is stretched), cuts the portrait slice before enlarging it, and encodes at CRF 19 with adaptive quantisation
  tuned for dark scenes. **Standard** is the quick old setting (CRF 21). Better takes about 1.05x to 1.5x as long and
  makes files roughly twice as big. Measured on the test videos: a small, real gain in fine texture (beard, hair),
  not a dramatic one. A slower encoder preset gave almost nothing for much more waiting, so it is not used.
* **AI upscale** (optional, off by default, per clip, in the clip's edit panel): runs Upscayl Lite on the part of the
  picture the design uses and renders from that. It is not installed with ChopScene. Settings -> AI upscaling shows the
  download size (about 5 MB: the `upscayl-bin` program from github.com/upscayl/upscayl-ncnn and the `upscayl-lite-4x`
  model) and downloads it only when you click. Upscayl is AGPL-3.0 software; it is run as a separate program and is not
  bundled. A speed test then measures your graphics chip and every clip shows its own time estimate.
  It makes edges cleaner and blocks less visible; it does not add real detail. It pays off for low-quality sources
  (360p/480p downloads) where it is quick, and is slow on sharp HD video, where Better already looks as good.
  It needs **4 GB of free memory**. Below that the switch turns itself off (and back on when memory is free again), and a clip
  that reaches its turn while memory is short is made with the normal picture and says so. `CHOPSCENE_AI_MIN_FREE_GB=3` in
  `.env` changes the limit. Every downloaded file is checked against a known SHA-256 fingerprint before it is installed.
  The enlarged video is kept next to the clip (so a title change does not redo it) and removed when you switch AI
  off or delete the clip.

## Even sound, post text and subtitle file

* **Even sound** (automatic): every clip is measured and its volume turned up or down once, to -14 LUFS, the level YouTube,
  TikTok and Instagram use. A limiter catches the peaks. A silent recording is left alone, and one that is almost silent is raised by at
  most 24 dB. The trailing video is brought to the same level. The raw cut keeps its original sound. (`even_sound` in `app/ffutil.py`)
* **Post text** (in the clip's edit panel, only when you click **Write post text**): the AI writes a caption and 3 to 5 hashtags to
  paste next to the video. You can change and copy it; it is not shown in the video. It is one small AI request, with DeepSeek
  always on Flash. The rules for it are in `app/post.py`.
* **Subtitles** (in the clip's edit panel, under Download): the words of the clip as an SRT file, for YouTube and video editors.

## Telling the AI what kind of video it is

On the New project screen, "What kind of video is it?" takes a type (podcast or interview, lecture, tutorial, story
or vlog, panel or debate, speech or sermon, or "not sure") and an optional note of up to 300 characters. The type
adds a short paragraph to the clip-picking prompt (what a good clip looks like for that kind of video and what to
skip) and a one-line hint to the title prompt; the note is passed along word for word as the uploader's own words.
With "not sure" and no note, the prompts are exactly what they were before. The type is remembered for your next
project; the note belongs to one video and is cleared after you start it. The hints live in `VIDEO_TYPES` in
`app/llm.py`.

The base prompts (`SYSTEM_PROMPT`, `WORK_PROMPT`, `TITLE_PROMPT` in the same file) were rewritten from v1's:
no Duration column (durations are recomputed anyway), timestamps copied from the subtitle lines, a softer
"hook" rule, a hard length rule, outros and back-to-back splits of one explanation on the skip list, a note that
the AI only sees one section of the video, and titles in the transcript's language. A title over 8 words is
shortened (one retry, then cut). On two real podcasts the new wording found more clips than v1's (about 11-15
against 8-9 on a 25-minute video) and cut them cleanly about as often; an independent review judged roughly half
of the extra clips weak, so expect to delete a few. Two runs per version is too little to call it a proven win.

## DeepSeek models

On the start screen, with DeepSeek selected, you choose the model for picking clips (Pro: best picks, about 4x the
cost; Flash: fast and cheap) and the thinking effort (Off / Low / High / Max). Titles always use Flash with thinking off.
Each project shows its AI requests, tokens and an estimated cost. Payment, key and unknown-model errors stop at once
instead of being retried.

## Speed, time estimates and your computer

ChopScene never runs a fixed number of things at once. A small **Resource Governor** (`app/resources.py`) watches the
CPU, free RAM, swap, battery and how busy the machine already is, and decides how many renders, transcription parts and
AI requests may run side by side. It always lets at least one thing run, adds more only when there is room, and backs
off when memory gets tight. In Settings you can pick **Auto** (default), **Gentle** (keeps the PC quiet) or **Maximum**.

* **Speech recognition:** the faster engine (faster-whisper) runs the same Whisper models with less time and RAM. For long
  videos it splits the audio at quiet moments and transcribes the parts in parallel. The standard engine stays available.
* **Time estimates:** shown before you start and while a project runs, for the whole workflow and for each step. They start
  as a rough guess and are replaced by what your computer actually measured (`data/calibration.json`).

## When the AI does not answer

Every request is tried three times. If a part of a long video still gets no answer, the clips from the other parts are made
and the project page says which minutes were not searched. If a title could not be written, that clip keeps a temporary name.
In both cases **Ask the AI again** asks only for what is missing. A wrong key or an empty balance stops a new project at once,
and Retry continues from there.

## API keys

Open **Settings** in the app. Keys are written to `.env` in the ChopScene folder (same variable names
as v1: `CHATGPT_API_KEY`, `DEEPSEEK_API_KEY`). You can also copy v1's `.env` here.
"Local (Ollama)" needs no key. Pick its model from the drop-down in Settings or on the New project page: the models Ollama
already has here come first, then four suggestions with their size. ChopScene does not download them; it shows the
`ollama pull` command to run once.

## Your logo and trailing video

**Settings > Logo > Upload a logo** (PNG, JPG or WebP, up to 10 MB). It appears at the top of the Signature design; any shape is
fitted above the title. It is kept in `data/brand`. Without a logo that place stays empty; **Remove the logo** takes yours away again.

**Settings > Trailing video** takes a video of up to 60 seconds (500 MB) that plays, with its sound, after the end of a clip.
Switch it on for a new project under Finishing, for all clips of a project under Design for all, or for one clip in its editor.
A default comes from `assets/outro.mp4`; in the code and in saved projects the setting is called `outro`.

The server only listens on this computer and refuses requests that come from other websites.

## Layout

```
app/main.py        API routes
app/jobs.py        job store, worker queue, pipeline, clip edits
app/llm.py         prompts, providers, table parsing
app/post.py        rules for the post text (caption and hashtags)
app/download.py    yt-dlp link lookup and download
app/transcribe.py  Whisper
app/brand.py       the user's logo and trailing video
app/render.py      the six classic designs, ASS captions, ffmpeg graphs, the moving crop window
app/presets*.py    the other designs and the list of the featured ones
app/cutout.py      cuts the speaker out for the designs that need it
app/tracking.py    camera cuts, face detection, who is speaking, crop keyframes
app/upscale.py     optional AI upscaler (Upscayl): download, speed test, enlarging a clip
tests/             run_tests.py runs every check on isolated servers
tools/             compare_trackers.py (face engines side by side), make_design_pictures.py and make_design_frames.py (pictures of the designs)
models/            face models used by tracking, and the model that cuts the speaker out
fonts/             the fonts of the designs
frames/, loops/    drawn frames and moving backgrounds of the designs
bin/upscayl/       the optional AI upscaler, created when you download it in Settings
web/               index.html, styles.css, app.js (no build step)
assets/            outro.mp4 (the default trailing video)
data/              projects and rendered clips (created at runtime)
```

## Tests

```
ChopSceneEnv\Scripts\python.exe tests\run_tests.py            everything
ChopSceneEnv\Scripts\python.exe tests\run_tests.py fixes      one suite (presets, fixes, sync, settings, projects, framing, slides, quality, upscale, types, extras)
```

They use a stand-in for the AI (`CHOPSCENE_MOCK_LLM=1`, no cost) and their own data folder, so your projects are never touched.
They need a talking-head video of at least 150 s at `data/test_footage/excerpt.mp4` (1280x720).
