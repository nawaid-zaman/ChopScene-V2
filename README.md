<p align="center"><img src="docs/images/banner.svg" width="100%" alt="ChopScene v2. One long video turns into short vertical clips with captions."></p>

<h3 align="center">Turn one long podcast, interview or talk into short vertical clips with titles and captions, ready for TikTok, Reels and Shorts.</h3>

<p align="center"><a href="#install"><img src="docs/images/nav-install.svg" width="19.9%" alt="Install"></a><a href="#six-designs"><img src="docs/images/nav-designs.svg" width="19.9%" alt="Designs"></a><a href="#features"><img src="docs/images/nav-features.svg" width="19.9%" alt="Features"></a><a href="#walkthrough"><img src="docs/images/nav-walkthrough.svg" width="19.9%" alt="Walkthrough"></a><a href="#questions"><img src="docs/images/nav-questions.svg" width="19.9%" alt="Questions"></a></p>

<p align="center">
<img src="https://img.shields.io/badge/Windows-10%20%7C%2011-F5A623?style=flat-square&labelColor=17171A" alt="Windows 10 and 11">
<img src="https://img.shields.io/badge/Python-3.12%2B-F5A623?style=flat-square&labelColor=17171A" alt="Python 3.12 or newer">
<a href="LICENSE"><img src="https://img.shields.io/badge/licence-MIT-F5A623?style=flat-square&labelColor=17171A" alt="MIT licence"></a>
<img src="https://img.shields.io/badge/AI-DeepSeek%20%7C%20ChatGPT%20%7C%20Ollama-F5A623?style=flat-square&labelColor=17171A" alt="Works with DeepSeek, ChatGPT or Ollama">
</p>

**You need:** Windows, [Python](https://www.python.org/downloads/) 3.12 or newer, ffmpeg, and an AI: a DeepSeek or ChatGPT key, or the free local AI [Ollama](https://ollama.com).

<a id="which-chopscene-is-for-you"></a>
<h3><img src="docs/images/title-which-chopscene-is-for-you.svg" width="100%" alt="Which ChopScene is for you?"></h3>

| | ChopScene v2 (this page) | [ChopScene skill](https://github.com/nawaid-zaman/ChopScene-skills) |
|---|---|---|
| **Best if** | you want an app of its own | you already use Claude Code |
| **Who picks the moments** | DeepSeek, ChatGPT or a local AI | Claude |
| **API key** | Yes, or none with the local AI | None. It uses your Claude plan. |

<a id="from-long-to-short"></a>
<h3><img src="docs/images/title-from-long-to-short.svg" width="100%" alt="From long to short"></h3>

<img src="docs/images/before-after.svg" width="100%" alt="Before: a wide video of two speakers. After: a tall clip that follows the person who is talking, with captions.">

A wide video does not fit a phone. ChopScene finds the parts worth sharing, keeps the speaker in the picture and adds captions.

<a id="how-it-works"></a>
<h3><img src="docs/images/title-how-it-works.svg" width="100%" alt="How it works"></h3>

<img src="docs/images/how-it-works.svg" width="100%" alt="The steps from a long video to finished clips">

1. **Add a video** or paste a YouTube link.
2. **ChopScene listens** and writes down every word, on your own computer.
3. **The AI reads the text**, picks the best moments and writes a title for each.
4. **Your clips are made** in the design you chose. Then you can change anything.

<a id="six-designs"></a>
<h3><img src="docs/images/title-six-designs.svg" width="100%" alt="Six designs"></h3>

<img src="docs/images/designs.svg" width="100%" alt="The same clip shown in the six designs, one after another">

<img src="docs/images/designs-all.svg" width="100%" alt="All six designs side by side: Creator Pop, Full Bleed, Blur Frame, Cinema, Aurora and Signature">

| Design | What it looks like |
|---|---|
| **Creator Pop** (default) | Full screen with big word-by-word captions, no title |
| **Full Bleed** | The video fills the whole screen, title on top |
| **Blur Frame** | The whole picture in front of a blurred copy of itself |
| **Cinema** | Black bars, thin amber lines, elegant captions |
| **Aurora** | The video in a frame on a slowly moving, colourful background |
| **Signature** | Square picture on a dark background, your logo and the title above, captions below |

All of them are 1080 × 1920. You can change the design later, for one clip or for all.

<a id="the-post-text-is-written-for-you"></a>
<h3><img src="docs/images/title-the-post-text-is-written-for-you.svg" width="100%" alt="The post text is written for you"></h3>

<img src="docs/images/post-text.svg" width="100%" alt="ChopScene writes a caption and hashtags for a clip, ready to copy">

Click **Write post text** and the AI writes a caption and hashtags to paste next to your video. Change it as you like and click **Copy**.

<a id="change-anything-afterwards"></a>
<h3><img src="docs/images/title-change-anything-afterwards.svg" width="100%" alt="Change anything afterwards"></h3>

<img src="docs/images/edit.webp" width="100%" alt="Recording of the Edit panel: changing the title, the length and the design of a clip">

Trim the clip, change the title, choose another design or move the picture. ChopScene makes only that clip again.

<a id="features"></a>
<h3><img src="docs/images/title-features.svg" width="100%" alt="Features"></h3>

- **Finds the moments for you**, with DeepSeek, ChatGPT or a local AI.
- **Follows the speaker**, so the person talking stays in the picture.
- **Shows slides whole** when nobody is in the picture, then goes back to the speaker.
- **Captions and titles**, which you can switch off.
- **Post text** with hashtags, and a **subtitle file** for YouTube and video editors.
- **YouTube links**, with a choice of quality.
- **Your own logo and trailing video**, if you want them.
- **Adapts to your computer.** It does more at once on a strong computer and less on a small one, and shows how long it will take.
- **Nothing is lost.** Cancel or close it and carry on later.

**Even sound.** Quiet and loud recordings come out at the same level.

<img src="docs/images/even-sound.svg" width="100%" alt="Quiet and loud recordings are brought to the same level">

**AI upscale (optional).** Cleaner edges for blocky videos in 360p or 480p. It does not invent new detail.

<img src="docs/images/ai-upscale.svg" width="100%" alt="A blocky, low-quality picture before, and the same picture with cleaner edges after">

<a id="walkthrough"></a>
<h3><img src="docs/images/title-walkthrough.svg" width="100%" alt="Walkthrough"></h3>

1. **Start** ChopScene with `run.bat`.
2. **Choose the AI.** Paste your key in Settings, or use the free local AI.
3. **Add a video** or paste a YouTube link.
4. **Choose a design** and a clip length, then click **Create clips**.
5. **Watch your clips appear.**
6. Click **Edit** to trim a clip, change its title or design, or write the post text.
7. **Download** the clip and its subtitles.

<a href="docs/walkthrough.md"><img src="docs/images/step-clips.webp" width="100%" alt="The page with two finished clips"></a>

**[See every step with pictures →](docs/walkthrough.md)**

<a id="questions"></a>
<h3><img src="docs/images/title-questions.svg" width="100%" alt="Questions"></h3>

<details>
<summary><b>Is it free?</b></summary>

ChopScene itself costs nothing. With DeepSeek or ChatGPT you pay that company for the AI. With the local AI (Ollama) you pay nothing.
</details>

<details>
<summary><b>Do I need an API key?</b></summary>

Only for DeepSeek or ChatGPT. Keys are kept in a file called `.env` on your computer. The local AI needs no key.
</details>

<details>
<summary><b>Does my video leave my computer?</b></summary>

No. Only the text of what is said, and your note about the video, go to the AI you chose. With the local AI, those stay on your computer too. The page can be opened only on your own computer.
</details>

<details>
<summary><b>How long does it take?</b></summary>

That depends on your computer and the length of the video. ChopScene shows an estimate and gets better at it as it learns how fast your computer is. For a quick try, switch on **Test run**.
</details>

<details>
<summary><b>Which languages work?</b></summary>

English is the default. For other languages choose **Auto-detect**. The app itself is in English.
</details>

<details>
<summary><b>Does it work on a Mac?</b></summary>

It is made for Windows and has not been tested on a Mac.
</details>

<details>
<summary><b>May I use any YouTube video?</b></summary>

Only use videos you have the right to use.
</details>

<a id="if-something-goes-wrong"></a>
<h3><img src="docs/images/title-if-something-goes-wrong.svg" width="100%" alt="If something goes wrong"></h3>

<details>
<summary><b>Show the most common problems</b></summary>

| What you see | What to do |
|---|---|
| "Python 3.12 or newer is required" | Install [Python](https://www.python.org/downloads/) and tick **Add python.exe to PATH**. Then start `run.bat` again. |
| "ffmpeg was not found" | Run `winget install Gyan.FFmpeg` in a terminal, then start ChopScene again. |
| "No key yet" | Add a key in Settings, or choose **Local (Ollama)**. |
| The project stopped because of the key or an empty balance | Correct it, then click **Retry**. ChopScene carries on where it stopped. |
| It is slow | Choose a smaller transcription model and **Standard** video quality. |

More in the [walkthrough](docs/walkthrough.md#if-something-goes-wrong).
</details>

<a id="for-developers"></a>
<h3><img src="docs/images/title-for-developers.svg" width="100%" alt="For developers"></h3>

<details>
<summary><b>How it is built</b></summary>

A FastAPI back end and a plain web page without a build step. Whisper listens, ffmpeg makes the clips. The [technical notes](docs/technical.md) explain the designs, framing, speed, AI prompts, folder layout and tests.
</details>

<a id="install"></a>
<h3><img src="docs/images/title-install.svg" width="100%" alt="Install"></h3>

<img src="docs/images/install.svg" width="100%" alt="Installing ChopScene v2 in three steps">

**1. Install Python and ffmpeg.** Get [Python](https://www.python.org/downloads/) 3.12 or newer and tick **Add python.exe to PATH**. Then open a terminal and run:

```
winget install Gyan.FFmpeg
```

**2. Download ChopScene.** On this page click **Code**, then **Download ZIP**, and unpack it.

**3. Double-click `run.bat`.** The first start sets everything up and takes a few minutes. Then the page opens in your browser.

Next: **[the walkthrough](docs/walkthrough.md)**.

<a id="licence-and-credits"></a>
<h3><img src="docs/images/title-licence-and-credits.svg" width="100%" alt="Licence and credits"></h3>

ChopScene is free to use, change and share under the [MIT licence](LICENSE). Please keep the copyright line when you share it.

ChopScene is built on [Whisper](https://github.com/openai/whisper), [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [ffmpeg](https://ffmpeg.org), [yt-dlp](https://github.com/yt-dlp/yt-dlp), [OpenCV](https://github.com/opencv/opencv) and [MediaPipe](https://github.com/google-ai-edge/mediapipe). The optional upscaler is [Upscayl](https://github.com/upscayl/upscayl-ncnn) (AGPL-3.0). It is downloaded only if you ask for it.

The two small face models in [`models`](models) come from others and keep their own licences: YuNet (MIT) and MediaPipe Face Landmarker (Apache 2.0).
