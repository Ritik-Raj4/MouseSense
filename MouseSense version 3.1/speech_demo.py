"""Optional audio-file demo. Local Windows speech recognition, independent of trials."""
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox
from tkinter.scrolledtext import ScrolledText

POWERSHELL = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
FORMATS = (".wav", ".m4a", ".mp3")

# Windows Media transcodes phone recordings to mono PCM in memory. The resulting
# WAV can contain extra chunks before the PCM data, so locate the data chunk.
_MEDIA = r"""
Add-Type -AssemblyName System.Runtime.WindowsRuntime
function Convert-AudioStream($stream,$profile) {
$win = [System.IO.WindowsRuntimeStreamExtensions]
$target = [Windows.Storage.Streams.InMemoryRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime]::new()
$converter = [Windows.Media.Transcoding.MediaTranscoder,Windows.Media.Transcoding,ContentType=WindowsRuntime]::new()
$converter.AlwaysReencode = $true
$job = $converter.PrepareStreamTranscodeAsync($win::AsRandomAccessStream($stream), $target, $profile)
$tasks = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq "AsTask" -and $_.GetParameters().Count -eq 1 }
$prepare = ($tasks | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' }).MakeGenericMethod([Windows.Media.Transcoding.PrepareTranscodeResult])
$result = $prepare.Invoke($null, @($job)).GetAwaiter().GetResult()
if (!$result.CanTranscode) { throw $result.FailureReason }
$run = ($tasks | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncActionWithProgress`1' }).MakeGenericMethod([double])
$null = $run.Invoke($null, @($result.TranscodeAsync())).GetAwaiter().GetResult()
$target.Seek(0)
return $win::AsStreamForRead($target)
}
"""

_CONVERT = _MEDIA + r"""
$profile = [Windows.Media.MediaProperties.MediaEncodingProfile,Windows.Media.MediaProperties,ContentType=WindowsRuntime]::CreateWav([Windows.Media.MediaProperties.AudioEncodingQuality]::Auto)
$profile.Audio = [Windows.Media.MediaProperties.AudioEncodingProperties]::CreatePcm(16000, 1, 16)
$audio = Convert-AudioStream $stream $profile
$reader = [IO.BinaryReader]::new($audio)
$audio.Position = 12
while ($true) {
    $name = [Text.Encoding]::ASCII.GetString($reader.ReadBytes(4))
    $size = $reader.ReadUInt32()
    if ($name -eq "data") { break }
    $audio.Position += $size + ($size % 2)
}
$format = [System.Speech.AudioFormat.SpeechAudioFormatInfo]::new(16000,[System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,[System.Speech.AudioFormat.AudioChannel]::Mono)
$engine.SetInputToAudioStream($audio,$format)
"""

# Always use the chosen file as input. The path is passed as an environment
# variable, never interpreted as part of the PowerShell command.
_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$code = 2
try {
    Add-Type -AssemblyName System.Speech
    $info = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers() |
        Where-Object { $_.Culture.TwoLetterISOLanguageName -eq 'en' } | Select-Object -First 1
    if (!$info) { exit 2 }
    $engine = [System.Speech.Recognition.SpeechRecognitionEngine]::new($info)
    $engine.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
    $code = 3
    $stream = [IO.File]::OpenRead($env:MOUSESENSE_AUDIO)
    $audio = $null
    if ([IO.Path]::GetExtension($env:MOUSESENSE_AUDIO) -eq '.wav') {
        try { $engine.SetInputToWaveStream($stream); $audio = $stream }
        catch { $stream.Position = 0 }
    }
    if (!$audio) {
""" + _CONVERT + r"""
    }
    $code = 4
    do {
        $before = $audio.Position
        $phrase = $engine.Recognize([TimeSpan]::FromSeconds(30))
        if ($phrase) { [Console]::WriteLine($phrase.Text) }
    } while ($audio.Position -lt $audio.Length -and ($phrase -or $audio.Position -gt $before))
} catch { exit $code }
finally {
    if ($engine) { $engine.Dispose() }
    if ($audio) { $audio.Dispose() }
    if ($stream) { $stream.Dispose() }
}
"""
ERRORS = {
    2: "Windows English speech recognition is unavailable. Check your installed speech language.",
    3: "Windows could not decode this file. Try exporting your recording as a PCM WAV file.",
    4: "Windows could not finish recognition. Try a clear English speech recording.",
}


def start_transcription(path):
    path = Path(path)
    if path.suffix.lower() not in FORMATS or not path.is_file():
        raise ValueError("Choose an existing WAV, M4A or MP3 recording.")
    return subprocess.Popen(
        [str(POWERSHELL), "-NoProfile", "-NonInteractive", "-Command", _SCRIPT],
        env={**os.environ, "MOUSESENSE_AUDIO": str(path.resolve())},
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def read_transcript(process):
    output, _ = process.communicate()
    if process.returncode:
        raise RuntimeError(ERRORS.get(process.returncode, "Windows speech recognition failed."))
    return output.decode("utf-8-sig", errors="replace").strip().replace("\r\n", "\n")


def _worker(process, results):
    try:
        results.put((read_transcript(process), None))
    except (OSError, RuntimeError) as error:
        results.put(("", str(error)))


def open_demo(parent):
    """Open a modal audio file viewer. No microphone, mouse or trial inputs."""
    bg, panel, text, soft, mint = "#091624", "#12283b", "#eef6ff", "#b6cedf", "#70ecd0"
    win = tk.Toplevel(parent, bg=bg, padx=20, pady=16)
    win.title("MouseSense  /  Audio file to text")
    win.transient(parent)
    win.columnconfigure(0, weight=1)
    win.rowconfigure(4, weight=1)
    win.minsize(560, 400)
    win.grab_set()
    job = timer = None
    results = Queue()

    def label(row, title, size=10, color=soft):
        widget = tk.Label(win, text=title, anchor="w", justify="left", bg=bg, fg=color,
                          font=("Segoe UI", size), wraplength=550)
        widget.grid(row=row, column=0, sticky="ew", pady=(0, 6))
        return widget

    label(0, "Audio file to text", 17, text)
    label(1, "Choose an English speech recording. Windows transcribes that file offline. "
             "Mouse readings and the microphone stay out of the transcript.")
    source = label(2, "WAV   /   M4A   /   MP3", color=mint)
    status = label(3, "Clear speech works best. Check the words before using them.")
    transcript = ScrolledText(win, height=10, width=55, bg=panel, fg=text, insertbackground=text,
                              font=("Segoe UI", 11), wrap="word", padx=12, pady=10, relief="flat")
    transcript.grid(row=4, column=0, sticky="nsew")
    controls = tk.Frame(win, bg=bg)
    controls.grid(row=5, column=0, sticky="ew", pady=(14, 0))

    def button(title, action, primary=False):
        b = tk.Button(controls, text=title, command=action, padx=10, pady=6, relief="flat",
                      font=("Segoe UI", 10, "bold"), fg=bg if primary else text,
                      bg=mint if primary else "#23445d", disabledforeground="#7890a3")
        b.pack(side="left", padx=(0, 8))
        return b

    def poll():
        nonlocal timer, job
        try:
            value, error = results.get_nowait()
        except Empty:
            timer = win.after(100, poll)
            return
        job = timer = None
        choose_btn.config(state="normal")
        close_btn.config(text="Close")
        if not value:
            status.config(text=error or "No speech recognized. Choose another recording.")
            return
        transcript.config(state="normal")
        transcript.insert("1.0", value)
        status.config(text="Draft from the audio file. Edit any mistakes below.")
        copy_btn.config(state="normal")
        save_btn.config(state="normal")

    def choose():
        nonlocal job
        path = filedialog.askopenfilename(parent=win, title="Choose a spoken recording",
                                           filetypes=[("Audio", "*.wav *.m4a *.mp3")])
        if not path:
            return
        try:
            job = start_transcription(path)
        except (ValueError, OSError) as error:
            messagebox.showerror("Unable to open recording", str(error), parent=win)
            return
        source.config(text=Path(path).name)
        transcript.config(state="normal")
        transcript.delete("1.0", "end")
        transcript.config(state="disabled")
        for b in (choose_btn, copy_btn, save_btn):
            b.config(state="disabled")
        close_btn.config(text="Cancel")
        status.config(text="Transcribing locally with Windows…")
        Thread(target=_worker, args=(job, results), daemon=True).start()
        poll()

    def copy():
        win.clipboard_clear()
        win.clipboard_append(transcript.get("1.0", "end-1c"))
        status.config(text="Copied the transcript.")

    def save():
        path = filedialog.asksaveasfilename(parent=win, defaultextension=".txt",
                                             filetypes=[("Plain text", "*.txt")])
        if not path:
            return
        if Path(path).suffix.lower() != ".txt":
            status.config(text="Choose a file name ending in .txt.")
            return
        try:
            Path(path).write_text(transcript.get("1.0", "end-1c"), encoding="utf-8")
            status.config(text="Saved " + Path(path).name)
        except OSError as error:
            messagebox.showerror("Could not save text", str(error), parent=win)

    def cleanup(event):
        if event.widget is not win:
            return
        if timer:
            win.after_cancel(timer)
        if job and job.poll() is None:
            job.terminate()

    choose_btn = button("Choose audio", choose, True)
    copy_btn = button("Copy", copy)
    save_btn = button("Save TXT", save)
    close_btn = button("Close", win.destroy)
    for widget in (transcript, copy_btn, save_btn):
        widget.config(state="disabled")
    win.bind("<Destroy>", cleanup)
    win.bind("<Escape>", lambda event: win.destroy())
    choose_btn.focus_set()
    return win
