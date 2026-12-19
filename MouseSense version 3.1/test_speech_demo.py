"""Local checks only. The opt-in recognizer test uses a synthesized phrase."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import Mock, patch

import speech_demo as demo


class SpeechDemoTest(unittest.TestCase):
    def test_rejects_non_audio_and_missing(self):
        for name in ("experiment.py", "missing-file.wav", "unknown.csv"):
            with self.assertRaises(ValueError):
                demo.start_transcription(name)

    def test_result_and_errors(self):
        process = Mock(returncode=0)
        process.communicate.return_value = (b"Hello world\r\n", None)
        self.assertEqual(demo.read_transcript(process), "Hello world")
        process.returncode = 3
        with self.assertRaisesRegex(RuntimeError, "decode"):
            demo.read_transcript(process)

    def test_dialog_copy_and_save(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        win = demo.open_demo(root)
        buttons = {b["text"]: b for f in win.winfo_children() for b in f.winfo_children()
                   if isinstance(b, tk.Button)}
        self.assertEqual(buttons["Copy"]["state"], "disabled")
        child = Mock(returncode=0)
        child.communicate.return_value = (b"Test phrase", None)
        with (patch.object(demo.filedialog, "askopenfilename", return_value="test.wav"),
              patch.object(demo, "start_transcription", return_value=child)):
            buttons["Choose audio"].invoke()
            root.after(250, root.quit)
            root.mainloop()
        with (patch.object(win, "clipboard_clear"), patch.object(win, "clipboard_append") as copied):
            buttons["Copy"].invoke()
            copied.assert_called_once_with("Test phrase")
        with TemporaryDirectory() as tmp:
            dest = Path(tmp) / "transcript.txt"
            with patch.object(demo.filedialog, "asksaveasfilename", return_value=str(dest)):
                buttons["Save TXT"].invoke()
            self.assertEqual(dest.read_text(), "Test phrase")
        buttons["Close"].invoke()

    @unittest.skipUnless(os.getenv("MOUSESENSE_TEST_SPEECH") == "1", "Requires a Windows speech pack")
    def test_offline_windows_transcription(self):
        with TemporaryDirectory() as tmp:
            stem = Path(tmp) / "test voice's $recording"
            subprocess.run([str(demo.POWERSHELL), "-NoProfile", "-NonInteractive", "-Command", r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$synth=[System.Speech.Synthesis.SpeechSynthesizer]::new()
$stream = New-Object System.IO.MemoryStream
$synth.SetOutputToWaveStream($stream)
$synth.Speak("good morning, how are you today?")
$synth.Speak("hello world, one two three four")
$synth.SetOutputToNull()
$stream.Position=0

[IO.File]::WriteAllBytes($env:MOUSESENSE_TEST + '.wav', $stream.ToArray())
""" + demo._MEDIA + r"""
$encoder = [Windows.Media.MediaProperties.MediaEncodingProfile,Windows.Media.MediaProperties,ContentType=WindowsRuntime]
$auto = [Windows.Media.MediaProperties.AudioEncodingQuality]::Auto
foreach ($ext in @(".m4a", ".mp3")) {
    $profile = if ($ext -eq ".m4a") { $encoder::CreateM4a($auto) } else { $encoder::CreateMp3($auto) }
    $src = [IO.MemoryStream]::new($stream.ToArray())
    $audio = Convert-AudioStream $src $profile
    $file = [IO.File]::Create($env:MOUSESENSE_TEST + $ext)
    $audio.CopyTo($file)
    $file.Dispose()
}
"""], check=True, timeout=25, env={**os.environ, "MOUSESENSE_TEST": str(stem)},
                           creationflags=subprocess.CREATE_NO_WINDOW)
            for ext in demo.FORMATS:
                with self.subTest(ext=ext):
                    text = demo.read_transcript(demo.start_transcription(stem.with_suffix(ext)))
                    self.assertIn("morning", text.lower())


if __name__ == "__main__":
    unittest.main()
