"""Offline synthetic pipeline check. Never installs the synthetic model for deployment."""
import json
from pathlib import Path
import subprocess
from .app.voice import COMMANDS, run

ROOT = Path("results/phase3/synthetic")


def record(split, speaker, command, word, speed):
    folder = ROOT / split / command
    folder.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    f"flite=text={word}:voice={speaker}", "-af", f"atempo={speed}",
                    "-ar", "16000", "-ac", "1", str(folder / f"{speaker}-{word}-{speed}.wav")],
                   check=True)


if __name__ == "__main__":
    for word in COMMANDS:
        for speaker in ("slt", "kal", "rms"):
            for speed in (.9, 1., 1.1):
                record("train", speaker, word, word, speed)
        for speed in (.95, 1., 1.05):
            record("test", "awb", word, word, speed)
    for word in ("hello", "forward", "cancel", "turn", "report", "back"):
        record("test", "awb", "unknown", word, 1.)
    rows = run(ROOT, ROOT / "synthetic.npz")
    (ROOT / "evaluation.json").write_text(json.dumps(rows, indent=2))
    print([(r["label"], r["command"]) for r in rows])
    # A second speaker split with separate waveforms after calibration development.
    ROOT = ROOT / "replication"
    for word in COMMANDS:
        for speaker in ("slt", "kal", "awb"):
            for speed in (.85, 1., 1.15):
                record("train", speaker, word, word, speed)
        for speed in (.92, .98, 1.07):
            record("test", "rms", word, word, speed)
    for word in ("go", "left", "resume", "help", "pause", "right"):
        record("test", "rms", "unknown", word, 1.)
    rows = run(ROOT, ROOT / "synthetic.npz")
    (ROOT / "evaluation.json").write_text(json.dumps(rows, indent=2))
    print([(r["label"], r["command"]) for r in rows])
