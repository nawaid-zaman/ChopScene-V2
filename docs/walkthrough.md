# ChopScene v2, step by step

From a long video to finished clips. Each step shows what you see on the screen.

[1. Start](#1-start-chopscene) · [2. Choose the AI](#2-choose-the-ai-that-picks-the-moments) · [3. Add a video](#3-add-a-video) · [4. Design and options](#4-choose-a-design-and-options) · [5. Create](#5-create-the-clips) · [6. Look](#6-look-at-your-clips) · [7. Edit](#7-edit-a-clip) · [8. Post](#8-post-it) · [Tips](#tips-for-better-clips) · [Problems](#if-something-goes-wrong)

## 1. Start ChopScene

Double-click `run.bat` in the ChopScene folder. The first time it sets itself up, which takes about 10 minutes. After that it opens the page `http://localhost:8765` in your browser.

A black window stays open while ChopScene runs. Close it when you want to stop ChopScene.

> Nothing installed yet? See [Install](../README.md#install) first.

![The ChopScene start page](images/step-start.webp)

## 2. Choose the AI that picks the moments

An AI reads what is said in your video and finds the best parts. You choose it on the start page, under **AI that picks the moments**:

| AI | What you need | Cost |
|---|---|---|
| **DeepSeek** | An API key from DeepSeek | You pay DeepSeek. The start page shows an estimate for the model you choose. |
| **ChatGPT** | An API key from OpenAI | You pay OpenAI |
| **Local (Ollama)** | [Ollama](https://ollama.com) and a model on your computer | Free, and nothing is sent to an AI company |

For DeepSeek or ChatGPT, click **Settings**, paste the key and click **Save**. The key is kept in a file on your computer and is never shown again.

For the free local AI, install Ollama and download a model once, for example with `ollama pull llama3.2:3b`. ChopScene lists the models you have and suggests others with their size. Bigger models usually choose better, but they need more memory.

<img src="images/step-settings.webp" alt="Settings with the fields for the AI keys and the local model" width="480">

## 3. Add a video

Drop a video on the page, or click the box to choose one. You can also paste a YouTube link, click **Fetch** and pick the quality. Choose 1080p when you can, above all for the designs **Creator Pop** and **Full Bleed**, which zoom in on the speaker.

The video needs speech, because ChopScene chooses by what is said. Only use videos you have the right to use.

![A video has been added](images/step-video.webp)

## 4. Choose a design and options

The designs are in groups. **Featured** comes first, with nine that work for almost every video. The other groups hold the rest, 79 designs in all. A star puts a design into your own group **Favourites**.

![The designs, with the group Featured open](images/step-designs.webp)

Designs marked "Takes longer" cut the speaker out of every picture, so they need several times as long. You can change the design later, for one clip or for all of them.

![The options for a new video](images/step-options.webp)

| Option | What it does |
|---|---|
| **Clip length** | Short (20 to 60 s), Standard (30 to 120 s), Long (1 to 3 min) or Story (1 to 5 min) |
| **What kind of video is it?** | Podcast, lecture, tutorial and so on, plus a note of your own. Both help ChopScene choose better. |
| **AI that picks the moments** | DeepSeek, ChatGPT or the local AI |
| **Transcription quality** | How carefully ChopScene listens. **Small** is a good start. Bigger is more accurate but slower. |
| **Language** | English, or Auto-detect for other languages |
| **Video quality** | **Better** is sharper. **Standard** is faster and makes smaller files. |
| **Finishing** | Captions, title, follow the speaker, a trailing video at the end, and a test run |

**First time?** Switch on **Test run**. It uses only the first 5 minutes and makes one clip.

## 5. Create the clips

ChopScene shows how long it will take on your computer. Click **Create clips**.

![The page while ChopScene is working](images/step-working.webp)

You see every step: it listens, finds moments, writes titles and makes the clips. You can cancel, or close ChopScene and carry on later. Finished work is kept.

## 6. Look at your clips

Play the clips right on the page. Delete the ones you do not like. **Design for all** changes the look of all clips at once, and **Add a clip** makes one from any part of the video that you choose yourself.

![Finished clips](images/step-clips.webp)

## 7. Edit a clip

Click **Edit** under a clip.

![The Edit panel](images/step-edit.webp)

| Part | What you can do |
|---|---|
| **Title** | Change it, let ChopScene write a new one, or hide it |
| **Captions** | Switch them off, or click **Re-subtitle** to write them again with a more accurate model |
| **Trim** | Move the start or the end |
| **Design** | Give this clip another look. The pictures show your own clip in each design. |
| **Framing** | **Follow the speaker**, **Centre**, **Whole picture** for slides, or **Custom** to move the picture yourself |
| **AI upscale** | Sharper edges for blocky videos in 360p or 480p. Optional: download it once in Settings. It needs 4 GB of free memory. |

Click **Apply & re-render** to make the clip again.

## 8. Post it

Scroll down in the Edit panel. **Write post text** gives you a caption and hashtags. Change them as you like, click **Copy** and paste them next to your video.

Under **Download** you get the finished clip, the raw cut without a design, or the subtitles as a file for YouTube and video editors.

<img src="images/step-post.webp" alt="Post text and downloads in the Edit panel" width="480">

## Tips for better clips

- **Tell ChopScene what the video is about.** One sentence in the note is enough.
- **Try another clip length** if the clips feel cut off or too long.
- **Use a good source.** 1080p gives sharper clips than 360p.
- **Names spelled wrong in the captions?** Click **Re-subtitle** and choose a bigger model.
- **A slide is cut off?** ChopScene shows slides and pictures whole when nobody is in them. If one is missed, for example because it has a photo of a person, open **Framing**, choose **Custom**, go to that moment and click **Whole picture from here**.
- **Wrong person in the picture?** Open **Framing**, choose **Custom** and drag the window to the right place.
- **Add your logo** in Settings. It appears in the **Signature** design.

## If something goes wrong

| What you see | What to do |
|---|---|
| "ChopScene needs Python 3.14" | Run `winget install Python.Python.3.14` in a terminal, then start `run.bat` again. A newer Python can stay installed: ChopScene finds the right one. |
| "The setup did not finish" | Check the internet connection, then start `run.bat` again. It begins anew. |
| "ffmpeg was not found" | Run `winget install Gyan.FFmpeg` in a terminal, then start ChopScene again. |
| "No key yet" | Add a key in Settings, or choose **Local (Ollama)**. |
| The project stopped because of the key or an empty balance | Correct it with the AI company or in Settings, then click **Retry**. ChopScene carries on where it stopped. |
| The page says that some minutes were not searched | Click **Ask the AI again**. It asks only for what is missing. |
| The page does not open | Check that the black window is still open, then go to `http://localhost:8765`. |
| It is slow | Choose a smaller transcription model and **Standard** video quality. The first video also takes longer, because the speech model is downloaded. |

[Back to the main page](../README.md)
