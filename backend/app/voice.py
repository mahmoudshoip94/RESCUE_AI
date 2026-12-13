"""Local isolated-word MFCC / left-to-right diagonal GMM-HMM recognizer."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import subprocess
from pathlib import Path
import wave

import numpy as np

COMMANDS = ("start", "stop", "reset", "status")
MODEL = Path(__file__).resolve().parents[2] / "models" / "voice.npz"
STATES = 5
BANDS = 26


def mfcc(audio):
    with wave.open(BytesIO(audio)) as wav:
        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 16000):
            raise ValueError("Use 16 kHz mono 16-bit PCM WAV")
        x = np.frombuffer(wav.readframes(48001), dtype="<i2").astype(float) / 32768
    if not 1600 <= len(x) <= 48000 or np.max(np.abs(x)) < .01:
        raise ValueError("No clear command of 0.1 to 3 seconds")
    voiced = np.flatnonzero(np.abs(x) > .035 * np.max(np.abs(x)))
    x = x[max(0, voiced[0]-480):voiced[-1]+480]
    if len(x) < 1200:
        raise ValueError("Insufficient speech")
    x /= np.max(np.abs(x))
    x[1:] -= .97 * x[:-1]
    frames = np.lib.stride_tricks.sliding_window_view(x, 400)[::160]
    power = abs(np.fft.rfft(frames * np.hamming(400), 512)) ** 2
    mel = np.linspace(0, np.log1p(8000/700), BANDS+2)
    edges = 700 * np.expm1(mel)
    frequencies = np.linspace(0, 8000, 257)
    filters = [np.maximum(0, np.minimum((frequencies-a)/(b-a), (c-frequencies)/(c-b)))
               for a, b, c in zip(edges, edges[1:], edges[2:])]
    log_energy = np.log(np.maximum(power @ np.array(filters).T, 1e-9))
    dct = np.cos(np.pi / BANDS * np.outer(np.arange(BANDS) + .5, np.arange(13)))
    cepstra = log_energy @ dct
    # Center each utterance to reduce channel and speaker offsets.
    return cepstra - cepstra.mean(axis=0)


def log_density(x, means, variances, weights):
    delta = x[:, None, :] - means
    return np.log(weights) - .5 * (np.log(2*np.pi*variances) + delta**2 / variances).sum(axis=2)


def mixture(x):
    # Two-component Gaussian mixture, fitted by expectation maximization.
    means = x[[len(x)//4, 3*len(x)//4]].copy()
    variances = np.tile(x.var(axis=0) + .1, (2, 1))
    weights = np.array([.5, .5])
    for _ in range(8):
        logp = log_density(x, means, variances, weights)
        resp = np.exp(logp - np.logaddexp.reduce(logp, axis=1, keepdims=True))
        counts = resp.sum(axis=0) + 1e-8
        weights = counts / counts.sum()
        means = resp.T @ x / counts[:, None]
        variances = np.maximum(.08, resp.T @ (x*x) / counts[:, None] - means**2)
    return means, variances, weights


def viterbi(x, model):
    means, variances, weights, stay = model
    emissions = np.stack([np.logaddexp.reduce(log_density(x, *params), axis=1)
                          for params in zip(means, variances, weights)], axis=1)
    scores = np.full(STATES, -np.inf)
    scores[0] = emissions[0, 0]
    back = np.zeros_like(emissions, dtype=bool)
    loops, exits = np.log(stay), np.log1p(-stay)
    for t in range(1, len(x)):
        same = scores + loops
        forward = np.r_[-np.inf, scores[:-1] + exits[:-1]]
        back[t] = forward > same
        scores = emissions[t] + np.maximum(same, forward)
    path = np.full(len(x), STATES - 1)
    for t in range(len(x)-1, 0, -1):
        path[t-1] = path[t] - int(back[t, path[t]])
    return float((scores[-1] + exits[-1]) / len(x)), path


def fit_word(samples):
    paths = [np.arange(len(x)) * STATES // len(x) for x in samples]
    for _ in range(5):
        groups = [np.concatenate([x[path == i] for x, path in zip(samples, paths)])
                  for i in range(STATES)]
        stay = np.array([1 - (len(samples)+1)/(len(g)+2) for g in groups])
        model = (*[np.stack(a) for a in zip(*(mixture(g) for g in groups))], stay)
        paths = [viterbi(x, model)[1] for x in samples]
    return model


def fit(samples):
    features = {word: [mfcc(audio) for audio in samples[word]] for word in COMMANDS}
    if any(len(group) < 3 for group in features.values()):
        raise ValueError("Provide at least three recordings per command")
    pooled = np.concatenate([x for group in features.values() for x in group])
    mean, std = pooled.mean(axis=0), np.maximum(.01, pooled.std(axis=0))
    models = []
    scores = []
    for word in COMMANDS:
        group = [(x - mean)/std for x in features[word]]
        model = fit_word(group)
        models.append(model)
        # Calibrate against excluded training recordings, never the test set.
        for fold in range(3):
            held = fit_word([x for i, x in enumerate(group) if i * 3 // len(group) != fold])
            scores.extend(viterbi(x, held)[0] for i, x in enumerate(group) if i * 3 // len(group) == fold)
    return dict(mean=mean, std=std, floor=np.percentile(scores, 5)-1,
                **{key: np.stack(items) for key, items in zip(
                    ("means", "variances", "weights", "stay"), zip(*models))})


def recognize(audio, model):
    try:
        x = (mfcc(audio) - model["mean"]) / model["std"]
    except (ValueError, wave.Error, EOFError):
        return {"command": None, "reason": "Invalid or silent audio"}
    models = zip(*(model[k] for k in ("means", "variances", "weights", "stay")))
    ranked = sorted(((viterbi(x, m)[0], word) for word, m in zip(COMMANDS, models)), reverse=True)
    score, word = ranked[0]
    margin = score - ranked[1][0]
    accepted = score >= model["floor"] and margin >= .45
    return dict(command=word if accepted else None, score=score, margin=margin)


def spoken_status(mission, running):
    """Optional local speech fallback. Only engine counters enter the fixed template."""
    if not mission:
        words = "No active mission"
    else:
        state = "Complete" if mission["success"] else "Timed out" if mission["done"] else (
            "Running" if running else "Stopped")
        words = (f"{state}. {mission['rescued_count']} of {len(mission['victims'])} rescued. "
                 f"{mission['remaining_steps']} steps left.")
    return subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                           f"flite=text={words}:voice=slt", "-f", "wav", "pipe:1"],
                          capture_output=True, check=True, timeout=5).stdout


def run(root, destination):
    def read(split, word):
        return [f.read_bytes() for f in sorted((root / split / word).glob("*.wav"))]
    samples = {w: read("train", w) for w in COMMANDS}
    training = {sha256(a).digest() for group in samples.values() for a in group}
    model = fit(samples)
    rows = []
    for word in (*COMMANDS, "unknown"):
        tests = read("test", word)
        if not tests:
            raise ValueError(f"Missing test recordings for {word}")
        for audio in tests:
            if sha256(audio).digest() in training:
                raise ValueError("Train/test recording overlap")
            rows.append(dict(label=word, **recognize(audio, model)))
    destination.parent.mkdir(parents=True, exist_ok=True)
    np.savez(destination, **model)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path, default=MODEL)
    args = parser.parse_args()
    print(json.dumps(run(args.root, args.output), indent=2))
