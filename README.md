# Sky Fall

Talk to your Windows PC. AI moves its own arrow.

## Start (free, with NVIDIA)

1. Download `SkyFallSetup.exe` from the [latest release](../../releases/latest) and double-click it. Windows may say "unknown publisher", because the app is not signed: choose **More info**, then **Run anyway**, only if you got it from this page.
2. The first start asks which AI to use: Claude or NVIDIA. For NVIDIA it then asks for a free key from [build.nvidia.com](https://build.nvidia.com/settings/api-keys). Paste it. Use your own key, never someone else's.
3. It downloads the speech model by itself (about 500 MB, one time) and is ready.

**How it sees with the free key:** your PC reads the words in the screenshot itself (about 0.3 seconds for a full screen) and gives every button and word a place the arrow can click, also in windows that tell Windows nothing about their buttons. That list goes to NVIDIA's Nemotron 3.5 Super; if it is slow or busy, the smaller Nemotron 3.5 Lightning helps out. For things without words, such as icons, the AI asks for the picture and gets the place back. NVIDIA refuses pictures at times; then it works from the words alone.

It is NVIDIA's trial service: it has a speed limit, its terms are for trying things out, and it makes more mistakes than Claude. The PC reads text in the languages that Windows has text recognition for.

**With Claude instead:** install [Claude Code](https://claude.com/claude-code), sign in, and choose "Claude" on the first start. There is no API key; it uses your plan's normal limits.

**From source:** install uv (`winget install astral-sh.uv`), then double-click `Sky Fall.cmd`.

| Do this | What happens |
|---|---|
| Click the **mic** on the pill | It keeps listening until you click it again. Just talk |
| Hold **Ctrl+Space**, talk, let go | It starts working |
| Tap Ctrl+Space, or click the pill | Open the chat and type (unless you hid it) |
| Press **Esc twice** | Everything stops |
| Right-click the pill | Hide or show the chat, Claude model and effort, show-only mode, privacy, voice, quit |

**Exact typing:** say "type ..." or "लिखो ..." and the rest of the sentence is typed at the cursor, word by word, without going to the AI. For longer text say "start typing" ("लिखना शुरू करो") and end with "stop typing" ("लिखना बंद करो"). It never presses Enter and does not type into terminals.

Give it several tasks at once, or more while it works: it does them one by one. Say "stop" or press Esc twice to drop them all.

When a task works, it says nothing and is ready for the next one. If you asked a question or something failed, one line shows on the pill. The full text is in the chat window. To hear replies too, right-click the pill and tick "Speak replies".

If another app owns Ctrl+Space, it uses Ctrl+Shift+Space. The pill tells you which at start.

You can also pick **ChatGPT**: it runs through the Codex app signed in with your ChatGPT account and uses your ChatGPT plan's limits. Codex's own shell, browser and plugins are switched off for it.

## Safety and privacy

- While it works, pictures of your main screen, button names and your request go to the AI you chose: NVIDIA, or Claude (Anthropic). NVIDIA gets the words on the screen as text, and a picture only when it needs one. "Share only the window in front" blacks out the rest.
- Your voice is turned into text on this PC. The recording is not sent.
- With the mic on, everything it hears is turned into text here and the text goes to the AI, which ignores what is not meant for it. That uses a little of your plan, and it can misjudge. Turn the mic off near videos, calls and other people.
- It asks before clicks and keys that look like sending, deleting, buying, installing or approving, and before anything in a terminal, code editor or the Claude app. This check goes by names and words, so it can miss an unlabelled button. Watch it work.
- Right-click the pill and tick **Ask only for private or risky things** to be asked less. Then it sends, posts, installs, deletes to the Recycle Bin and closes programs without asking. It asks only for private details, payments, deleting for good, running commands, registry changes and giving Claude permissions. With the mic always on, something it mishears could be sent, so check the chat it is in.
- It never types in password boxes, and blacks them out of the pictures, when Windows reports them as password boxes.
- Your NVIDIA key is encrypted by Windows for your user account and is only sent to NVIDIA.
- The AI gets only the screen tools in `server.py`: no files, no shell. They listen on this PC only, behind a random token.

## Limits

- Main monitor only.
- It cannot control windows running as administrator.
- The AI has its own small arrow and presses most things without touching your pointer. A few things have no such way (right-clicks, dragging, games, some drawn-on screens). For those it borrows your mouse for a moment, then puts it back.
- **Team mode** (Claude only): say "make a ppt on …" or "research on …". Seven workers, each with its own coloured arrow, research the web and write a PowerPoint into `Sky Fall Decks` in your user folder. They cannot touch your screen or files. It needs PowerPoint and uses much more of your Claude limit than a normal request.

- **Video editing** (Claude only): select a video in Explorer and say "edit this video, remove the pauses and add captions". If none is selected, it asks which one. Claude gets small pictures from the video and the spoken words, plans the cuts, speed, zoom, look, shape, captions and title, and 10 to 30 workers (12 at most for large pictures) render different parts at the same time. The result goes into `Sky Fall Videos`; the original is never changed. It cannot make animated effects.
- **Splitting work** (Claude only): name several things at once, such as "YouTube trends on one side, Instagram trends on another, and today's news on a third". Each job gets its own browser window and its own moving arrow, up to 10 at the same time, and you get one answer at the end. More jobs can join while the first are running. The windows use a separate browser profile: your sign-ins, cookies and tabs are not in it, and helpers can only open public pages, scroll and read. Needs Chrome, Edge, Brave or Vivaldi. Each helper uses your Claude limit.
- **Editing crew**: in a video edit every arrow has its own skill: director, clip finder, sound repair, captions, music, sound effects, and the cutters. They work at the same time. Music and effects are made on your PC, so nobody else owns them; your own song is used when you say its file name. It does not download music or clips from the web.
- **Premiere Pro** (Claude only): say "edit this in Premiere Pro". It finds the video in your open or latest project, asks if there are several, and makes a finished video plus a timeline of the cuts (and captions as .srt), which it then imports into Premiere. New music and effects come as a separate sound file on their own tracks. Speed changes, looks, titles and the repaired voice are only in the finished video.
- **Several steps at once**: when the next steps on the screen are clear, it does them in one go, with an arrow waiting at each control (Opus models). The clicks still happen one by one.
- **Background or live**: research runs in the background while you work, and "check how far Claude is" reads a window without bringing it to the front. Say "live" to see it done on the screen. Minimized windows and hidden browser tabs cannot be read in the background.
- **Drawing**: it looks at your screen and draws on it: boxes, circles, arrows and freehand lines, to explain something or as a picture. "Wipe it off" clears it.
- **Dashboard**: turn it on in the menu, or say "dashboard on". A full screen with live CPU, GPU, memory and disk, the busiest apps, and your tasks. Apps you ask for open in panels in the middle, up to four at a time; they are the real windows. Your other windows stay behind it, untouched. "Dashboard off" puts the windows from the panels back where they were.
- **Fewer tokens**: talk near the microphone that is not for the PC is held back, more strictly after some of it was ignored, and a screenshot that has not changed is not sent twice. The log shows the tokens of each task.
- **Storage**: "clean my storage" searches your folders, shows what may go, and moves only what you approve to the Recycle Bin. File names stay on this PC.
- **Learning by itself** (Claude only): every few requests it looks back and keeps habits and misheard words in your training folder. It never learns to skip a permission. Turn it off in the menu.
- **Permission by voice**: when it asks "Shall I go ahead?", say "हाँ", "कर दो", "ok" or "नहीं", "मत करो". Unless "Listen only to my voice" is on, anyone near the mic can answer.
- **Mic by voice**: "turn off your mic" / "mic band kar lo" puts it to sleep, "open your mic" / "mic khol lo" wakes it. Asleep, the microphone stays on to hear those words, but nothing is acted on or sent.
- **Cursors**: "single cursor" or "multi cursor", by voice or in the menu. Multi needs an Opus model; other models always use one. It splits team and video work between many arrows. Clicking on the screen is always one at a time, because Windows has one mouse.

## Code

| File | Job |
|---|---|
| `shauryafall/brain.py` | Runs Claude |
| `shauryafall/nvidia.py` | Runs NVIDIA's models |
| `shauryafall/sight.py` | Reads the words on the screen, on this PC |
| `shauryafall/customize.py`, `swap.py` | Sky Fall changes itself |
| `shauryafall/setup.py` | First-start window |
| `shauryafall/server.py` | The tools the AI can use |
| `shauryafall/control.py` | Screen, mouse, keyboard |
| `shauryafall/safety.py` | When to ask you first |
| `shauryafall/voice.py` | Speech to text |
| `shauryafall/ui.py` | Pill and arrows |
| `shauryafall/edit.py` | Video editing, Premiere timelines |
| `shauryafall/dashboard.py`, `pc.py` | Dashboard, PC status |
| `shauryafall/storage.py`, `storage_ui.py` | Storage clean-up |
| `shauryafall/trainer.py` | Learning by itself |
| `shauryafall/team.py` | Team mode: research and slides |
| `shauryafall/chat.py` | Chat window |
| `shauryafall/models.py` | Claude models and effort levels |

Tests: `python -m pytest`. Real test with Claude on a small window: `python -m tests.live`.

The idea comes from [Freefall](https://github.com/walidboulanouar/freefall). The code here is written from scratch.

## Live listening

With "Always listen" on, apps and sites open as soon as they are named ("Instagram खोल के ..."), and Claude gets each part of
the request at every short pause. If people keep talking, the speech is cut every 8 seconds, so a request is not held back.
Questions are answered in Notepad. The answers are kept in `~/.shauryafall/answers`.

An NVIDIA graphics card makes this much faster and more accurate. Install its speech libraries once (2 GB):
`uv pip install --target ~/.shauryafall/cuda nvidia-cublas-cu12 nvidia-cudnn-cu12`
Without them the app uses the processor and a smaller speech model, and only acts at the pauses.

"Learn my voice" in the menu makes the open microphone follow one person. Talk for 15 seconds somewhere quiet. The voiceprint is
encrypted and stays in `~/.shauryafall/voice.print`; "Forget my voice" deletes it. It is a filter, not a lock: a recording of you, or a
very similar voice, can get through.

## Answering a chat while you are busy

Say "I'm busy, talk to Asha for me". It answers the open chat as your AI assistant: each message starts with "🤖 AI:", and it
never pretends to be you. It touches only that chat window, tells you out loud when something matters, and stops on "stop",
double Esc, or after an hour. Right-click the pill and choose **People** to write each person's name on WhatsApp, Instagram and Snapchat; it opens the right chat without asking. The list is encrypted on your PC. The text
is part of what Claude is told. Anything about your partner is written only in the chat with them, and the log never holds what you say.

## Customize: it changes itself

Turn on **Customize** in the menu, or say "customize on", and say what should be different: a new skill, another answer, another look. Claude
changes a copy of the code, the copy is tested, built and started once, and only then does Sky Fall restart as the new version and delete the
old one. If the new version does not start, the old one comes back by itself. It takes a few minutes and uses your Claude plan. "Stop" throws
the change away. Customize turns off after 10 minutes without a wish. The parts that ask before risky actions and guard private details are
locked. It works where Sky Fall was installed from its code with `python build.py`, and with a Claude sign-in.

## It learns how you work

Tell it how you like something done and it remembers. It also picks up habits and misheard words on its own as you use it. Everything it keeps is plain text in `Shaurya Fall Training` in your user folder: `Rules.txt` and `Words.txt`. Choose **Open my training folder** in the pill's menu to read, edit or delete any line. The lines are part of what Claude is told; the AI model itself is not retrained. Passwords, codes and anything about a person marked private are never saved there.
