"""Local human recordings are isolated from offline and synthetic experiments."""
from hashlib import sha256
import json
from pathlib import Path
from threading import RLock
import wave

from . import voice

ROOT = Path(__file__).resolve().parents[2] / "voice_data" / "human"
LOCK = RLock()
GROUPS = {"train": voice.COMMANDS, "test": (*voice.COMMANDS, "unknown")}


def status():
    with LOCK:
        counts = {split: {w: len(list((ROOT / split / w).glob("*.wav"))) for w in words}
                  for split, words in GROUPS.items()}
        try:
            report = json.loads((ROOT / "report.json").read_text())
            valid = (report["passed"] is True and report["digest"] ==
                     sha256((ROOT / "human.npz").read_bytes()).hexdigest())
        except (OSError, ValueError, KeyError, TypeError):
            valid, report = False, None
        return dict(ready=valid, counts=counts, report=report)


def record(audio, split, word):
    if word not in GROUPS.get(split, ()):
        raise ValueError("Select a recording group and command")
    try:
        voice.mfcc(audio)
    except (wave.Error, EOFError) as error:
        raise ValueError("Invalid recording") from error
    with LOCK:
        name = sha256(audio).hexdigest() + ".wav"
        if any(ROOT.glob("*/*/" + name)):
            raise ValueError("Record a new sample for each example")
        folder = ROOT / split / word
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(audio)
        return status()


def calibrate(confirmed):
    if confirmed is not True:
        raise ValueError("Confirm that all recordings are human speech")
    with LOCK:
        counts = status()["counts"]
        if min(counts["train"].values()) < 3 or min(counts["test"].values()) < 1:
            raise ValueError("Record three training samples and one test per command plus an unknown test")
        candidate = ROOT / "candidate.npz"
        rows = voice.run(ROOT, candidate)
        # Conservative local smoke gate. A rejection or misclassification fails validation.
        correct = sum(r["command"] == (None if r["label"] == "unknown" else r["label"]) for r in rows)
        passed = correct == len(rows)
        report = dict(correct=correct, total=len(rows), passed=passed, rows=rows,
                      digest=sha256(candidate.read_bytes()).hexdigest())
        if passed:
            candidate.replace(ROOT / "human.npz")
        (ROOT / "report.json").write_text(json.dumps(report))
        return status()


def recognize(audio):
    with LOCK:
        if not status()["ready"]:
            raise RuntimeError("Human voice calibration required")
        with voice.np.load(ROOT / "human.npz", allow_pickle=False) as model:
            return voice.recognize(audio, model)
