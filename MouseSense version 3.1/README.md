# MouseSense 3.1 • Desk vibration study

An exploratory Windows desktop application for comparing aggregate mouse-movement activity during quiet and speaker-playback trials. It is intended for authorized, privacy-conscious experiments on your own equipment. It does not record microphone input or reconstruct speech from mouse data.

**Requirements:** 64-bit Windows and 64-bit Python 3.14 with Tkinter. There are no additional Python package dependencies. The prebuilt x64 reader DLL is included, along with its source and build script. New experiment sessions are saved locally; no prior personal sessions are included in this repository.

**Question** — Does an untouched mouse report more movement during speaker playback than during quiet periods?

Double-click **Start MouseSense.cmd**. Choose the source that is actually driving your Bluetooth speaker. Select **P** for a phone playing music or **W** for tones played by Windows. They have separate sessions. Keep one copy of MouseSense open.

## Phone and Bluetooth speaker

1. Leave the speaker paired to your phone. Keep the phone off the desk so your taps do not shake the mouse. Put the speaker and the mouse on the same table without touching each other. Choose a comfortable volume.
2. Select **P • Phone audio**. If your last run is finished, press **N**. Optionally type a short note such as “Song A, chorus, phone 25%” and press **Enter**. Use one clip and one volume per session. The app cannot read the phone or control its playback.
3. Select the USB mouse you want to measure. Press **C**, move only that mouse for four seconds, then let go and wait for the idle check.
4. Start with the song paused. Press **Space**. Keep your hands off the mouse and desk. Read the large cue in the window.

| Stage | Time | What to do |
| --- | --- | --- |
| Countdown and baseline | 3 + 5 seconds | Leave the phone silent. |
| Phone cue | 5 seconds | Press play only if asked. Otherwise leave the clip paused. |
| Settle | 3 seconds | Keep still and let playback continue if started. |
| Test | 5 seconds | Keep still. The app counts mouse movement reports. |
| Stop cue | 5 seconds | Pause the clip if playing. Prepare for the next quiet baseline. |

The app skips counting while you operate the phone and during the settling time. Six shuffled rounds, each with a quiet trial and a phone trial, take about **5 minutes 12 seconds**. If you miss a cue, press **Esc** before the test period ends, pause the phone yourself, and press **Space** to retry. At the stop cue the trial has already been saved. A trial is labelled according to the cue, so the app cannot detect a missed cue or a Bluetooth delay.

**H • History** shows previous attempts. Hover over a completed trial to compare the blue baseline and mint test counts. Click to pin it. Do this after recording so moving the mouse does not affect the result. **E** exports a readable results.txt and three CSV files under sessions → physical → session ID.

## Transcribe an audio recording

Press **T • Audio to text** while the experiment is idle. Choose an English speech recording you own or have permission to use. You can transfer a voice memo from your phone to the PC first. Select **Choose audio** and open a WAV, M4A or MP3. Review and edit the draft, then **Copy** or **Save TXT**. The tool uses the installed Windows English speech recognizer and local media codecs. It works offline. Background music, noise and accents can affect accuracy.

Only the chosen recording supplies words. MouseSense never records microphone input. The separate movement report counts how often Windows reported movement in each period. Many different sounds can give the same count, and multiplying a count cannot reconstruct a voice.

## PC tones only

1. Choose **W • PC tones**. The speaker must receive the sound from Windows for this experiment.
2. Place the selected mouse on the table and ensure the speaker does not touch it or its cable. Write down the distance and volume so you can repeat the setup.
3. Choose the Bluetooth speaker as the Windows sound output. If you see a completed session, press **N** for a new one. Start with the speaker low. Use **Tone volume** and press **V** for a one-second sample. Raise the slider gradually and preview again until comfortable. Silence other apps and notifications. The program cannot tell if the speaker is muted.
4. Try **USB ID 30FA-1440** first. Windows described it as “USB Gaming Mouse” on this PC. The other ID, **25A7-FA67**, was a “2.4G Receiver”. Windows did not confirm the brand. The short code after the slash helps distinguish devices of the same model.
5. Press **C** and move **only the wired mouse** steadily for 4 seconds. When prompted, let go. You get 3 seconds to settle, then 5 seconds of idle measurement. Tiny movement reports while untouched are called *jitter*. The app shows both counts separately. If the check fails, select the other device and repeat with the same mouse.
6. Press **Space** once. Take your hands off the mouse, keyboard and table. Keep the window in front. No tapping or clicking. It is normal for some trials to be completely quiet. The 18 trials take about **3 minutes 54 seconds** without pauses.
7. Press **E** after the last trial. Open **sessions → physical → your session ID** in this project. The first eight characters match the code in the window. Open **trials.csv** in Excel.

### Adjusting PC tone volume

Set **Tone volume** once. MouseSense remembers your last choice for new sessions and after the app closes, even if you never start a trial. The setting is stored locally in **sessions/physical/tone-volume.txt**. A first run with no prior setting or session starts at **10%**. The slider controls the preview and both tones from 0 to 100% in half-percent steps. At 0% preview and start are disabled. Windows and speaker volume stay under your control.

Once the countdown begins the level stays fixed for all 18 trials, including pauses and restarts. Press **N** between sessions to try a different level. The **tone_volume_pct** column in trials.csv and partial.csv records the session setting. Silent trials always play silence. For a useful comparison, keep the speaker's position and external volume unchanged and note those separately.

### What happens during a PC tone trial

| Time | What the app does | What you do |
| --- | --- | --- |
| 3 seconds | Counts down | Hands off |
| 5 seconds | Counts movement in quiet, called the baseline | Stay still |
| 5 seconds | Plays silence, a low 220 Hz tone or a higher 440 Hz tone and counts again | Stay still |

The app shuffles all three conditions once per round for six rounds. Hz here means sound cycles per second. The silent trial plays a file filled with zeros through the same audio system. Both tones have the same digital amplitude, though the speaker and table may respond differently.

## Pause and resume

- **Esc** pauses. Use it if the table moves, another sound plays or you accidentally touch the mouse. **Space** repeats that trial from its countdown. The unfinished attempt stays separate.
- Switching windows, minimizing, a timer delay over 250 milliseconds, a reported device error or failure to start playback also interrupts a trial. Read the reason in the window. If the mouse disconnects, use the same USB port and press **R** to refresh. Check the selected ID and press **C** again.
- Close using the app's **X**. Choose **P** or **W** to restore the latest saved session for that source and mouse. Press **C**, then **Space**. An unexpected exit leaves an unfinished attempt marked at the last saved stage. Its unsaved counts are unknown.
- **N** starts a separate session with a new ID. Export the old session first for easy access. Older files remain on disk. Changing USB ports can change the ID Windows provides.

## Reading the results

A report is one Windows mouse update containing relative movement. A small movement and a large movement can both add one report. A zero means no qualifying movement was received. It cannot tell you whether the table was perfectly still.

**Change** equals test reports minus quiet reports. For example, 25 test reports after 20 quiet reports give +5. If the silent trial in that round gave +8, the tone did **not** beat silence. These are example numbers.

**Avg. change** averages those differences for a condition. **Above quiet** counts how many times phone playback or a tone had a larger change than the quiet control in the same round. A tie does not count. Only finished pairs contribute.

The first version uses a simple exploratory rule. A tone must exceed silence in all six rounds to be flagged for another experiment. Anything else is marked inconclusive. This rule can miss a real effect. Even six out of six could be caused by something else. Repeat the session under the same conditions and try a separate session with the speaker on a different support. Keep the sessions separate. A response to speaker activity cannot establish speech recovery or word recognition.

### Files and privacy

Each session has its own local JSON progress file. **E** writes four files for that session. Exporting again updates those same files. The optional phone description is included, so leave personal details out if you will share the results.

| File | Contents |
| --- | --- |
| results.txt | A summary of the observed mouse activity. Speech transcripts are saved separately through Audio to text. |
| trials.csv | Completed trials only. Round number is called block. Still and test counts, difference, planned period and measured durations in seconds. |
| partial.csv | Interrupted attempts, stage, available counts and reason. Blank fields mean unavailable. |
| checks.csv | Deliberate movement and idle counts for finished device checks. Excluded from the experiment. |

Times are recorded in UTC. The app keeps totals, a device label and session details. It saves no pointer paths, individual mouse updates, key history or microphone audio. It generates the test sounds locally. No internet connection is needed to run the built app.

## How the program works

- **mouse_reader.cpp** is the C++ source. The built **mouse_reader.dll** is the part Windows loads. It uses [Windows Raw Input](https://learn.microsoft.com/en-us/windows/win32/inputdev/using-raw-input) to count only the selected mouse while the app is active. It ignores absolute positions, zero-motion updates and other devices.
- **windows_io.py** connects Python to that reader and makes short sound files with soft edges. **mousesense.py** draws the desktop window and handles controls. **experiment.py** runs the stages, shuffles trials, saves progress and calculates the results.
- The movement check requires at least 20 moving reports and a moving rate more than double the idle rate. This is a practical starting rule. Advertised device specifications are not measurements. Movement counts cannot determine DPI or polling rate. Windows playback and timing can introduce small delays. The recorded durations describe the software windows, without measuring when sound actually reached the table.

## Troubleshooting and software tests

This build uses 64-bit Python 3.14 with Tk on x64 Windows. No extra Python libraries are required. If the window does not open, read the message in the command window. Keep the DLL beside the Python files. If you changed the C++ source, close MouseSense and run **build.cmd**. It uses the local compiler in .build. If missing, it needs uv and internet access to download Zig 0.14.1 into that folder.

To check the software, open PowerShell in this project folder and run the following commands.

~~~powershell
& '.\Start MouseSense.cmd' --check-startup
py -3 -m unittest -v
~~~

The first command checks startup and closes. The tests use made-up counts in a temporary folder labelled simulated. They also check the audio files without playing them and verify that the native reader can receive a simulated Windows device notification. No simulated result enters the physical session folder. The physical speaker response still needs to be measured.
