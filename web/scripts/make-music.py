#!/usr/bin/env python3
"""Writes the three music loops of the cards: ORIGINAL music, synthesised here from sine waves, plucked strings (Karplus-Strong) and noise.
No sample, no recording, no third-party melody: there is nothing to license. Run:  python3 scripts/make-music.py   (needs ffmpeg for the mp3 step)

  kora     joyful, calm: plucked arpeggios in D major pentatonic over D - Bm - G - A, 92 bpm
  fete     joyful, lively: the same family of notes, faster, with a soft kick and a shaker, 108 bpm
  recueil  hommage: slow warm pads (Dm - Bb - Gm - A) and a far-off bell, no beat
"""
import array, math, os, random, struct, subprocess, sys, wave

SR = 22050
random.seed(7)  # the same files every time


def hz(note: str) -> float:
    names = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}
    n, octv = (note[:-1], int(note[-1]))
    return 440.0 * 2 ** (((names[n] + 12 * (octv + 1)) - 69) / 12)


def pluck(freq, dur, amp=0.5, decay=0.9965):
    """Karplus-Strong: a burst of noise in a delay line, averaged: sounds like a plucked string (a kora, a guitar)."""
    n = int(SR / freq)
    buf = [random.uniform(-1, 1) for _ in range(n)]
    out = []
    for i in range(int(SR * dur)):
        x = buf[i % n]
        buf[i % n] = decay * 0.5 * (x + buf[(i + 1) % n])
        out.append(x * amp)
    return out


def tone(freq, dur, amp=0.2, attack=0.02, release=0.3, harm=(1.0, 0.35, 0.12)):
    out = []
    for i in range(int(SR * dur)):
        t = i / SR
        env = min(1.0, t / attack) * min(1.0, max(0.0, (dur - t) / release))
        s = sum(h * math.sin(2 * math.pi * freq * (k + 1) * t) for k, h in enumerate(harm))
        out.append(amp * env * s)
    return out


def kick(amp=0.5):
    out = []
    for i in range(int(SR * 0.28)):
        t = i / SR
        f = 55 + 80 * math.exp(-t * 22)
        out.append(amp * math.sin(2 * math.pi * f * t) * math.exp(-t * 11))
    return out


def shaker(amp=0.12):
    out, prev = [], 0.0
    for i in range(int(SR * 0.07)):
        t = i / SR
        x = random.uniform(-1, 1)
        prev, hp = x, x - prev * 0.9  # crude high-pass
        out.append(amp * hp * math.exp(-t * 55))
    return out


def mix(track, sound, at):
    start = int(at * SR)
    for i, v in enumerate(sound):
        if start + i < len(track):
            track[start + i] += v


def finish(track, name, fade=0.35):
    peak = max(1e-9, max(abs(v) for v in track))
    g = 0.89 / peak  # about -1 dB: no clipping
    f = int(fade * SR)
    for i in range(f):  # a short fade at both ends so the loop restarts without a click
        k = i / f
        track[i] *= k
        track[-1 - i] *= k
    pcm = array.array("h", (int(max(-1, min(1, v * g)) * 32767) for v in track))
    wav = f"/tmp/{name}.wav"
    with wave.open(wav, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
    out = os.path.join(os.path.dirname(__file__), "..", "public", "music", f"{name}.mp3")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-ac", "1", "-ar", str(SR), "-b:a", "56k", out], check=True)
    os.remove(wav)
    print(f"{name}: {os.path.getsize(out) // 1024} KB, {len(track) / SR:.1f}s")


def arpeggio_track(bpm, chords, bars, perc=False):
    beat = 60.0 / bpm
    eighth = beat / 2
    total = len(chords) * 4 * beat * (bars // len(chords))
    track = [0.0] * int((total + 1.2) * SR)
    pent = {"D": ["D4", "F#4", "A4", "D5", "F#5"], "Bm": ["B3", "D4", "F#4", "B4", "D5"], "G": ["G3", "B3", "D4", "G4", "B4"], "A": ["A3", "C#4", "E4", "A4", "C#5"]}
    bass = {"D": "D2", "Bm": "B1", "G": "G1", "A": "A1"}
    pattern = [0, 2, 1, 3, 2, 4, 3, 2] if not perc else [0, 2, 3, 2, 1, 3, 4, 3]
    t = 0.0
    for _ in range(bars // len(chords)):
        for ch in chords:
            notes = pent[ch]
            mix(track, pluck(hz(bass[ch]), 1.6, 0.55, 0.9985), t)
            for i in range(8):
                mix(track, pluck(hz(notes[pattern[i]]), 0.9, 0.34 if i % 2 else 0.42), t + i * eighth)
            if perc:
                for b in range(4):
                    if b in (0, 2): mix(track, kick(0.55), t + b * beat)
                    mix(track, shaker(0.14 if b % 2 else 0.09), t + b * beat + beat / 2)
            t += 4 * beat
    return track[: int(total * SR)]


def pad_track():
    chords = [("D3", "F3", "A3", "D4"), ("Bb2", "D3", "F3", "Bb3"), ("G2", "Bb2", "D3", "G3"), ("A2", "C#3", "E3", "A3")]
    dur = 6.5
    track = [0.0] * int((dur * len(chords) * 2 + 1) * SR)
    t = 0.0
    for _ in range(2):
        for ch in chords:
            for note in ch:
                mix(track, tone(hz(note), dur + 1.5, 0.11, attack=1.6, release=2.4, harm=(1.0, 0.25, 0.06)), t)
                mix(track, tone(hz(note) * 1.003, dur + 1.5, 0.05, attack=2.0, release=2.4, harm=(1.0, 0.2)), t)  # a slight detune: warmth
            t += dur
        mix(track, tone(hz("A5"), 3.5, 0.045, attack=0.01, release=3.4, harm=(1.0, 0.12)), t - 3.2)  # a far-off bell
    return track[: int(dur * len(chords) * 2 * SR)]


if __name__ == "__main__":
    only = sys.argv[1:] or ["kora", "fete", "recueil"]
    if "kora" in only: finish(arpeggio_track(92, ["D", "Bm", "G", "A"], 8), "kora")
    if "fete" in only: finish(arpeggio_track(108, ["D", "Bm", "G", "A"], 8, perc=True), "fete")
    if "recueil" in only: finish(pad_track(), "recueil", fade=1.2)
