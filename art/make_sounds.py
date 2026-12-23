"""Synthesises every microwave noise into assets/*.wav. No samples used."""
import os, wave
import numpy as np

SR = 44100
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
rng = np.random.default_rng(9)


def T(s):
    return np.arange(int(SR * s)) / SR


def noise(s, lo, hi):
    n = int(SR * s)
    f = np.fft.rfft(rng.standard_normal(n))
    fr = np.fft.rfftfreq(n, 1 / SR)
    f *= np.exp(-((np.log2(np.maximum(fr, 1)) - np.log2((lo * hi) ** .5)) / (np.log2(hi / lo) / 2)) ** 4)
    x = np.fft.irfft(f, n)
    return x / np.abs(x).max()


def save(name, x, peak=.8):
    x = np.asarray(x, float)
    x = np.tanh(x / np.abs(x).max() * 1.1) / np.tanh(1.1) * peak
    with wave.open(os.path.join(OUT, name + ".wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())


def ring(t, freqs, decays, amps):
    return sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, d, a in zip(freqs, decays, amps))


# the hum: exactly 4 s of whole cycles, so it loops without a click
t = T(4)
hum = sum(a * np.sin(2 * np.pi * f * t + p) for f, a, p in
          [(60, .5, 0), (120, 1, .4), (180, .35, 1), (240, .5, 2), (360, .3, .3), (480, .18, 1), (720, .08, 2)])
hum *= 1 + .12 * np.sin(2 * np.pi * .5 * t) + .05 * np.sin(2 * np.pi * 7 * t)
save("hum", hum + 1.1 * noise(4, 150, 1500) + .25 * noise(4, 1800, 5000), .5)

# door
t = T(.45)
click = np.exp(-t * 160) * noise(.45, 900, 7000)
late = np.roll(click, int(.055 * SR)) * (t > .055)
save("door_open", click + .8 * late + .5 * ring(t, [170, 410, 930], [22, 30, 45], [1, .5, .3])
     + .1 * noise(.45, 400, 2500) * np.sin(np.pi * np.clip(t / .45, 0, 1)), .7)
save("door_close", 1.3 * ring(t, [82, 140, 260, 610], [16, 20, 28, 40], [1, .8, .5, .25])
     + np.exp(-t * 110) * noise(.45, 300, 6000) + .5 * late, .9)


# beeps are slightly square, like a cheap piezo
def beep(sec, f=2050):
    t = T(sec)
    env = np.clip(np.minimum(t / .003, (sec - t) / .006), 0, 1)
    return (np.sin(2 * np.pi * f * t) + .3 * np.sin(6 * np.pi * f * t)) * env


save("key", beep(.07), .32)
save("nope", np.concatenate([beep(.09, 640), np.zeros(int(.05 * SR)), beep(.16, 480)]), .4)
gap = np.zeros(int(.42 * SR))
save("done", np.concatenate([beep(.62), gap, beep(.62), gap, beep(.62), gap, beep(1.1)]), .75)
save("nag", beep(.55), .5)
t = T(1.8)
save("ding", ring(t, [1568, 3140, 4720, 6300, 8250], [2.6, 3.8, 6, 9, 12], [1, .5, .35, .2, .12]), .6)

for i in range(3):
    s = .5
    t = T(s)
    gate = np.repeat(rng.random(int(s * 180) + 1) ** 5, SR // 180 + 1)[:len(t)]
    buzz = np.sign(np.sin(2 * np.pi * 120 * t)) * noise(s, 1500, 11000)
    save(f"zap{i}", (buzz * gate + .3 * noise(s, 3000, 14000) * gate) * np.exp(-t * 5), .7)
t = T(.5)
save("plop", np.sin(2 * np.pi * np.cumsum(120 + 330 * np.exp(-t * 28)) / SR) * np.exp(-t * 12)
     + .4 * noise(.5, 200, 1500) * np.exp(-t * 35), .7)
t = T(1.6)
save("boom", ring(t, [48, 71, 110], [3, 4, 7], [1, .8, .5]) + 1.2 * noise(1.6, 60, 2500) * np.exp(-t * 5), .95)
g = np.concatenate([np.sign(np.sin(2 * np.pi * f * T(.028))) * (1 if f else 0) for f in rng.choice([0, 110, 330, 870, 1500, 2600, 4100], 11)])
save("glitch", np.round(g * 4) / 4 + .2 * rng.standard_normal(len(g)), .4)
t = T(1.25)
tick = (np.sin(2 * np.pi * 11 * t) > -.2) * (1 + .5 * np.sign(np.sin(2 * np.pi * 172 * t)))
save("print", noise(1.25, 1400, 7000) * tick * np.clip((1.25 - t) / .05, 0, 1), .28)
print("sounds:", len([f for f in os.listdir(OUT) if f.endswith(".wav")]))
