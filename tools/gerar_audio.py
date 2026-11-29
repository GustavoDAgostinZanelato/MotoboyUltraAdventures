# -*- coding: utf-8 -*-
"""Sintetiza a trilha e os efeitos sonoros do jogo (Python puro, sem bibliotecas externas).

Gera arquivos WAV (44,1 kHz, mono) numa pasta de saida. Depois eles precisam virar OGG + M4A,
que e o que o Construct 2 usa (Chrome/Firefox tocam OGG; Safari toca M4A):
  - se o ffmpeg estiver no PATH, este script ja converte e grava em Files/;
  - senao, importe os WAV no Construct 2 (Sounds / Music > Import) ou converta com outra ferramenta.

Uso:  python tools/gerar_audio.py [pasta_wav]
A lista do que existe (e em qual pasta do Construct 2 cada arquivo entra) fica em SONS e MUSICAS.
"""
import math
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import wave

RAIZ = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SR = 44100
TAU = 2 * math.pi


# ============================================================ utilitarios
def memo(f):
    """Guarda o resultado de instrumentos repetidos (mesma nota/acorde) para acelerar a sintese.
    O resultado e so lido por mix(), nunca alterado."""
    cache = {}

    def g(*a):
        if a not in cache:
            cache[a] = f(*a)
        return cache[a]
    return g


def midi(n):
    return 440.0 * 2 ** ((n - 69) / 12.0)


def buf(seg):
    return [0.0] * int(seg * SR)


def mix(dst, src, ini=0, ganho=1.0):
    """Soma src em dst a partir da amostra ini (corta o que passar do fim)."""
    n = min(len(src), len(dst) - ini)
    for i in range(max(0, n)):
        dst[ini + i] += src[i] * ganho


def polyblep(t, dt):
    if t < dt:
        t /= dt
        return t + t - t * t - 1.0
    if t > 1.0 - dt:
        t = (t - 1.0) / dt
        return t * t + t + t + 1.0
    return 0.0


def osc(forma, freq, dur, fase=0.0, duty=0.5, glide_ate=None):
    """Oscilador com anti-aliasing (polyBLEP). glide_ate: frequencia final (varredura exponencial)."""
    n = int(dur * SR)
    out = [0.0] * n
    ph = fase
    for i in range(n):
        f = freq if glide_ate is None else freq * (glide_ate / freq) ** (i / max(1, n - 1))
        dt = f / SR
        if forma == "sin":
            v = math.sin(TAU * ph)
        elif forma == "saw":
            v = 2.0 * ph - 1.0 - polyblep(ph, dt)
        elif forma == "sq":
            v = (1.0 if ph < duty else -1.0) + polyblep(ph, dt) - polyblep((ph + 1.0 - duty) % 1.0, dt)
        else:  # tri
            v = 4.0 * abs(ph - 0.5) - 1.0
        out[i] = v
        ph += dt
        if ph >= 1.0:
            ph -= 1.0
    return out


def ruido(dur, seed):
    r = random.Random(seed)
    return [r.uniform(-1.0, 1.0) for _ in range(int(dur * SR))]


def env(sinal, a=0.005, d=0.1, s=0.7, r=0.1, nota=None):
    """ADSR linear; nota = duracao ate o release (padrao: tudo menos o release)."""
    n = len(sinal)
    na, nd, nr = int(a * SR), int(d * SR), int(r * SR)
    nn = n - nr if nota is None else min(n, int(nota * SR))
    for i in range(n):
        if i < na:
            g = i / max(1, na)
        elif i < na + nd:
            g = 1.0 - (1.0 - s) * (i - na) / max(1, nd)
        elif i < nn:
            g = s
        else:
            g = s * max(0.0, 1.0 - (i - nn) / max(1, nr))
        sinal[i] *= g
    return sinal


def decai(sinal, tau, ataque=0.002):
    na = int(ataque * SR)
    for i in range(len(sinal)):
        g = math.exp(-i / (tau * SR))
        if i < na:
            g *= i / max(1, na)
        sinal[i] *= g
    return sinal


def passa_baixa(sinal, fc, q=0.7, fc_fim=None):
    """Filtro de estado variavel (Chamberlin). fc_fim: varre o corte ao longo do som."""
    low = band = 0.0
    n = len(sinal)
    damp = 1.0 / max(0.5, q)
    out = [0.0] * n
    for i in range(n):
        c = fc if fc_fim is None else fc * (fc_fim / fc) ** (i / max(1, n - 1))
        f = 2.0 * math.sin(math.pi * min(c, SR / 6.5) / SR)
        low += f * band
        high = sinal[i] - low - damp * band
        band += f * high
        out[i] = low
    return out


def passa_banda(sinal, fc, q=2.0, fc_fim=None):
    low = band = 0.0
    n = len(sinal)
    damp = 1.0 / q
    out = [0.0] * n
    for i in range(n):
        c = fc if fc_fim is None else fc * (fc_fim / fc) ** (i / max(1, n - 1))
        f = 2.0 * math.sin(math.pi * min(c, SR / 6.5) / SR)
        low += f * band
        high = sinal[i] - low - damp * band
        band += f * high
        out[i] = band
    return out


def passa_alta(sinal, fc):
    a = 1.0 / (1.0 + TAU * fc / SR)
    out = [0.0] * len(sinal)
    y = xa = 0.0
    for i, x in enumerate(sinal):
        y = a * (y + x - xa)
        xa = x
        out[i] = y
    return out


def eco(sinal, atraso, fb=0.35, wet=0.3, cauda=1.0):
    d = int(atraso * SR)
    out = sinal + [0.0] * int(cauda * SR)
    for i in range(d, len(out)):
        out[i] += out[i - d] * fb
    return [sinal[i] * (1 - wet) + out[i] * wet if i < len(sinal) else out[i] * wet for i in range(len(out))]


def normaliza(sinal, pico_db=-1.0, loop=False):
    """Tira o nivel DC (loop: subtrai a media, sem mexer na emenda; efeito: passa-alta 20 Hz) e normaliza."""
    if loop:
        m = sum(sinal) / len(sinal)
        sinal = [v - m for v in sinal]
    else:
        sinal = passa_alta(sinal, 20)
    p = max(1e-9, max(abs(v) for v in sinal))
    g = 10 ** (pico_db / 20.0) / p
    return [math.tanh(v * g * 1.1) / math.tanh(1.1) for v in sinal]


def fade(sinal, ini=0.003, fim=0.01):
    n = len(sinal)
    for i in range(min(n, int(ini * SR))):
        sinal[i] *= i / (ini * SR)
    nf = int(fim * SR)
    for i in range(min(n, nf)):
        sinal[n - 1 - i] *= i / nf
    return sinal


def grava_wav(caminho, sinal):
    with wave.open(caminho, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1.0, min(1.0, v)) * 32767)) for v in sinal))


# ============================================================ bateria
@memo
def bumbo(forte=1.0):
    s = osc("sin", 150, 0.35, glide_ate=42)
    s = decai(s, 0.11)
    clique = decai(passa_alta(ruido(0.02, 7), 2000), 0.004)
    mix(s, clique, 0, 0.3)
    return [v * forte for v in s]


@memo
def caixa(forte=1.0, seed=11):
    tom = decai(osc("tri", 190, 0.2), 0.05)
    r = decai(passa_banda(ruido(0.25, seed), 2400, 0.9), 0.07)
    mix(r, tom, 0, 0.5)
    return [v * forte for v in r]


@memo
def chimbal(aberto=False, forte=1.0, seed=21):
    r = passa_alta(ruido(0.3 if aberto else 0.06, seed), 7000)
    return [v * forte for v in decai(r, 0.09 if aberto else 0.018)]


@memo
def palma(forte=1.0):
    s = [0.0] * int(0.25 * SR)
    for k, atraso in enumerate((0, 0.011, 0.022)):
        mix(s, decai(passa_banda(ruido(0.2, 31 + k), 1500, 1.2), 0.03 if k < 2 else 0.08), int(atraso * SR))
    return [v * forte for v in s]


# ============================================================ instrumentos
@memo
def baixo(freq, dur, corte=900):
    a = osc("saw", freq, dur)
    b = osc("sq", freq / 2, dur, duty=0.5)
    s = [0.7 * x + 0.4 * y for x, y in zip(a, b)]
    s = passa_baixa(s, corte * 2.2, 1.6, fc_fim=corte * 0.6)
    return env(s, 0.004, 0.08, 0.6, 0.03)


@memo
def _pad(freqs, dur):
    s = [0.0] * int(dur * SR)
    for f in freqs:
        for det in (-0.18, 0.18):
            mix(s, osc("saw", f * 2 ** (det / 12.0), dur, fase=random.Random(int(f)).random()), 0, 0.22)
    s = passa_baixa(s, 1400, 0.8)
    return env(s, dur * 0.25, 0.2, 0.8, dur * 0.25)


def pad(freqs, dur):
    return _pad(tuple(freqs), dur)


@memo
def arpejo(freq, dur):
    s = osc("sq", freq, dur, duty=0.25)
    s = passa_baixa(s, 3500, 0.9)
    return env(s, 0.002, 0.06, 0.3, 0.04)


@memo
def solo(freq, dur):
    a = osc("saw", freq, dur)
    b = osc("saw", freq * 1.005, dur)
    s = passa_baixa([x + y for x, y in zip(a, b)], 3200, 1.2)
    # vibrato leve por modulacao de amplitude (barato) e envelope
    for i in range(len(s)):
        s[i] *= 0.85 + 0.15 * math.sin(TAU * 5.5 * i / SR)
    return env(s, 0.01, 0.1, 0.7, 0.06)


# ============================================================ musicas
# acordes: notas MIDI (raiz no grave); progressao de 4 compassos repetida
MUSICAS = {
    # nome: (bpm, acordes, intensidade 0-3, compassos, semente)
    "musica_menu": (100, [[57, 60, 64], [53, 57, 60], [48, 52, 55], [55, 59, 62]], 0, 16, 1),
    "musica_fase1": (110, [[48, 52, 55], [55, 59, 62], [57, 60, 64], [53, 57, 60]], 1, 16, 2),
    "musica_fase2": (125, [[52, 55, 59], [48, 52, 55], [55, 59, 62], [50, 54, 57]], 2, 16, 3),
    "musica_fase3": (140, [[50, 53, 57], [46, 50, 53], [43, 46, 50], [45, 49, 52]], 3, 16, 4),
}


def musica(bpm, acordes, nivel, compassos, semente):
    rng = random.Random(semente)
    bt = 60.0 / bpm
    comp = 4 * bt
    total = compassos * comp
    cauda = 2.0
    pista = buf(total + cauda)
    pos = lambda t: int(t * SR)

    for c in range(compassos):
        t0 = c * comp
        ac = acordes[c % len(acordes)]
        secao_b = c >= compassos // 2
        # pad (acorde inteiro do compasso)
        mix(pista, pad([midi(n) for n in ac] + [midi(ac[0] + 12)], comp + 0.3), pos(t0), 0.55 if nivel else 0.7)
        # baixo
        raiz = midi(ac[0] - 12)
        if nivel == 0:
            passos = [(0, 2 * bt), (2 * bt, 2 * bt)]
        elif nivel == 1:
            passos = [(k * bt / 2, bt / 2) for k in range(8)]
        elif nivel == 2:
            passos = [(k * bt / 2, bt / 2) for k in range(8)]
        else:
            passos = [(k * bt / 4, bt / 4) for k in range(16)]
        for k, (dt, du) in enumerate(passos):
            f = raiz * (2 if (nivel >= 2 and k % 2 == 1) else 1)
            mix(pista, baixo(f, du * 0.95, 700 + 250 * nivel), pos(t0 + dt), 0.5)
        # arpejo em semicolcheias (no menu: colcheias)
        notas = [midi(n + 12) for n in ac] + [midi(ac[0] + 24)]
        passo = bt / (2 if nivel == 0 else 4)
        arp = buf(comp + 1.2)
        k = 0
        t = 0.0
        while t < comp - 1e-6:
            ordem = [0, 1, 2, 3, 2, 1] if nivel < 3 else [0, 2, 1, 3]
            mix(arp, arpejo(notas[ordem[k % len(ordem)]], passo * 0.9), pos(t), 0.22)
            k += 1
            t += passo
        mix(pista, eco(arp, bt * 0.75, 0.3, 0.35, 0.0), pos(t0))
        # bateria
        for b in range(4):
            tb = t0 + b * bt
            if nivel == 0:
                if b in (0, 2):
                    mix(pista, bumbo(0.6), pos(tb), 0.7)
                mix(pista, chimbal(False, 0.4, 21 + b), pos(tb + bt / 2), 0.5)
                continue
            if nivel == 1:
                if b in (0, 2):
                    mix(pista, bumbo(), pos(tb), 0.9)
            else:
                mix(pista, bumbo(), pos(tb), 0.9)
                if nivel == 3 and b == 3:
                    mix(pista, bumbo(0.7), pos(tb + 3 * bt / 4), 0.8)
            if b in (1, 3):
                mix(pista, caixa(1.0, 11 + c), pos(tb), 0.55)
                if nivel == 3:
                    mix(pista, palma(), pos(tb), 0.35)
            subdiv = 2 if nivel == 1 else 4
            for s_ in range(subdiv):
                aberto = nivel >= 2 and s_ == 2
                mix(pista, chimbal(aberto, 1.0 if s_ % 2 == 0 else 0.6, 41 + s_ + b), pos(tb + s_ * bt / subdiv), 0.28)
        # virada na bateria no fim de cada 4 compassos (fases)
        if nivel >= 2 and c % 4 == 3:
            for s_ in range(4):
                mix(pista, caixa(0.6 + 0.1 * s_, 70 + s_), pos(t0 + 3 * bt + s_ * bt / 4), 0.45)
        # solo na segunda metade (fases 1 a 3)
        if secao_b and nivel >= 1:
            ritmo = [(0, 1.5), (1.5, 0.5), (2, 1), (3, 0.5), (3.5, 0.5)] if nivel < 3 else \
                    [(0, 0.5), (0.5, 0.5), (1, 1), (2, 0.5), (2.5, 0.5), (3, 1)]
            escala = sorted({n + 24 for n in ac} | {n + 12 for n in ac})
            idx = rng.randrange(len(escala))
            sl = buf(comp + 1.0)
            for (b0, du) in ritmo:
                idx = max(0, min(len(escala) - 1, idx + rng.choice((-1, 0, 1, 1, 2, -2))))
                mix(sl, solo(midi(escala[idx]), du * bt * 0.92), pos(b0 * bt), 0.2 + 0.03 * nivel)
            mix(pista, eco(sl, bt * 0.75, 0.25, 0.25, 0.0), pos(t0))
    # loop sem emenda: a cauda (eco/release) que passou do fim volta para o comeco
    n = int(total * SR)
    for i in range(len(pista) - n):
        pista[i] += pista[n + i]
    return normaliza(pista[:n], -1.5, loop=True)


def vinheta_vitoria():
    s = buf(3.2)
    notas = [72, 76, 79, 84]
    for k, n in enumerate(notas):
        mix(s, arpejo(midi(n), 0.16), int(k * 0.11 * SR), 0.5)
    mix(s, pad([midi(n) for n in (60, 64, 67, 72)], 2.4), int(0.44 * SR), 0.9)
    mix(s, solo(midi(84), 1.4), int(0.44 * SR), 0.35)
    mix(s, bumbo(), int(0.44 * SR), 0.8)
    mix(s, palma(), int(0.44 * SR), 0.4)
    return normaliza(fade(eco(s, 0.18, 0.3, 0.3, 0.0)), -2)


def tempo_esgotado():
    """'Wah wah wah waaah' comico (trombone triste)."""
    s = buf(2.2)
    t = 0.0
    for k, (n, du) in enumerate(((67, 0.32), (66, 0.32), (65, 0.32), (64, 1.0))):
        nota = osc("saw", midi(n - 12), du)
        for i in range(len(nota)):
            vib = 1.0 + (0.3 * math.sin(TAU * 6 * i / SR) if k == 3 else 0.0)
            nota[i] *= vib
        nota = passa_baixa(nota, 1600, 2.0, fc_fim=500)
        mix(s, env(nota, 0.02, 0.05, 0.8, 0.08), int(t * SR), 0.7)
        t += du + 0.02
    return normaliza(fade(s), -2)


# ============================================================ efeitos
def motor(freq_disparo, brilho, seg, seed):
    """Loop de motor: trem de pulsos na frequencia de disparo + ruido sincronizado, sem emenda."""
    ciclos = max(2, 2 * round(freq_disparo * seg / 2))   # par: o ronco (meia frequencia) tambem fecha o loop
    f = ciclos / seg               # frequencia ajustada para fechar o loop num numero inteiro de ciclos
    n = int(seg * SR)
    r = random.Random(seed)
    jit = [r.uniform(0.75, 1.0) for _ in range(ciclos)]     # irregularidade da combustao, periodica no loop
    s = [0.0] * (2 * n)            # sintetiza 2 voltas e fica com a 2a (filtro ja estabilizado = sem clique)
    for i in range(2 * n):
        ph = (i * f / SR)
        k = int(ph) % ciclos
        fr = ph - int(ph)
        pulso = math.exp(-fr * 7.0) * jit[k]
        s[i] = pulso - 0.25
    s = passa_baixa(s, brilho, 1.4)
    ronco = osc("saw", f / 2, 2 * seg)
    ronco = passa_baixa(ronco, brilho * 0.6, 1.0)
    out = [0.75 * a + 0.35 * b for a, b in zip(s[n:], ronco[n:])]
    return normaliza(out, -3, loop=True)


def freio():
    r = passa_banda(ruido(0.7, 101), 2600, 6.0)
    guincho = osc("sin", 1900, 0.7)
    for i in range(len(guincho)):
        guincho[i] *= 1 + 0.02 * math.sin(TAU * 13 * i / SR)
    s = [0.6 * a + 0.25 * b for a, b in zip(r, guincho)]
    return normaliza(fade(env(s, 0.02, 0.1, 0.8, 0.35)), -3)


def decolagem():
    r = passa_banda(ruido(0.6, 111), 300, 1.5, fc_fim=2500)
    rev = passa_baixa(osc("saw", 70, 0.6, glide_ate=160), 1200)
    s = [0.6 * a + 0.4 * b for a, b in zip(r, rev)]
    return normaliza(fade(env(s, 0.03, 0.1, 0.8, 0.3)), -3)


def giro(semitons):
    f0 = 500 * 2 ** (semitons / 12.0)
    r = passa_banda(ruido(0.35, 121 + semitons), f0, 2.5, fc_fim=f0 * 4)
    tom = osc("sin", f0 * 1.2, 0.35, glide_ate=f0 * 2.4)
    s = [0.7 * a + 0.25 * b for a, b in zip(r, tom)]
    return normaliza(fade(env(s, 0.04, 0.05, 0.8, 0.2)), -4)


def pouso():
    s = decai(osc("sin", 95, 0.3, glide_ate=50), 0.07)
    mix(s, decai(passa_baixa(ruido(0.1, 131), 900), 0.02), 0, 0.5)
    return normaliza(fade(s), -3)


def perfeito():
    s = buf(1.1)
    for k, n in enumerate((84, 88, 91, 96)):
        nota = osc("sin", midi(n), 0.5)
        mix(nota, osc("sin", midi(n) * 2.76, 0.5), 0, 0.25)
        mix(s, decai(nota, 0.15), int(k * 0.06 * SR), 0.4)
    return normaliza(fade(eco(s, 0.12, 0.3, 0.3, 0.0)), -4)


def crunch():
    s = decai(osc("sin", 70, 0.6, glide_ate=40), 0.12)
    mix(s, decai(passa_baixa(ruido(0.5, 141), 2500), 0.08), 0, 0.8)
    r = random.Random(142)
    for _ in range(14):     # estalos de lanche amassando
        t = r.uniform(0.02, 0.4)
        mix(s, decai(passa_banda(ruido(0.03, r.randrange(10000)), r.uniform(1500, 4000), 3), 0.006), int(t * SR), 0.6)
    return normaliza(fade(s), -2)


def lombada():
    s = buf(0.4)
    for t in (0.0, 0.09):
        mix(s, decai(osc("sin", 80, 0.2, glide_ate=50), 0.05), int(t * SR), 0.9)
    metal = [0.0] * int(0.35 * SR)
    for f in (523, 1187, 1873):
        mix(metal, osc("sin", f, 0.35), 0, 0.2)
    mix(s, decai(metal, 0.06), int(0.01 * SR), 0.5)
    return normaliza(fade(s), -3)


def espinho():
    s = decai(passa_alta(ruido(0.05, 151), 1500), 0.01)
    s += [0.0] * int(0.7 * SR)
    chiado = decai(passa_banda(ruido(0.7, 152), 5000, 1.0), 0.25)
    mix(s, chiado, int(0.02 * SR), 0.5)
    mix(s, decai(osc("sin", 110, 0.2, glide_ate=60), 0.05), 0, 0.6)
    return normaliza(fade(s), -3)


def muro():
    s = decai(osc("sin", 70, 0.5, glide_ate=38), 0.1)
    mix(s, decai(passa_baixa(ruido(0.4, 161), 1200), 0.06), 0, 0.8)
    mix(s, decai(passa_banda(ruido(0.3, 162), 700, 4), 0.05), int(0.05 * SR), 0.4)
    return normaliza(fade(s), -2)


def queda():
    s = osc("sin", 1500, 0.9, glide_ate=180)
    for i in range(len(s)):
        s[i] *= 1 + 0.08 * math.sin(TAU * 9 * i / SR)
    return normaliza(fade(env(s, 0.02, 0.1, 0.9, 0.15)), -8)


def alerta():
    return normaliza(fade(env(passa_baixa(osc("sq", 880, 0.13), 3000), 0.003, 0.03, 0.7, 0.04)), -6)


def entrega():
    s = buf(1.0)
    for k, n in enumerate((88, 93)):
        nota = osc("sin", midi(n), 0.7)
        mix(nota, osc("sin", midi(n) * 2.0, 0.7), 0, 0.3)
        mix(nota, osc("sin", midi(n) * 3.01, 0.7), 0, 0.1)
        mix(s, decai(nota, 0.22), int(k * 0.14 * SR), 0.5)
    return normaliza(fade(s), -3)


def coleta():
    s = buf(0.22)
    mix(s, env(osc("sq", midi(83), 0.06, duty=0.25), 0.002, 0.02, 0.6, 0.02), 0, 0.5)
    mix(s, env(osc("sq", midi(88), 0.14, duty=0.25), 0.002, 0.04, 0.5, 0.08), int(0.06 * SR), 0.5)
    return normaliza(fade(s), -5)


def ui_mover():
    return normaliza(fade(env(osc("sq", 660, 0.05, duty=0.25), 0.001, 0.02, 0.4, 0.02)), -8)


def ui_ok():
    s = buf(0.18)
    mix(s, env(osc("sq", 660, 0.06, duty=0.25), 0.001, 0.02, 0.5, 0.02), 0, 0.5)
    mix(s, env(osc("sq", 990, 0.1, duty=0.25), 0.001, 0.03, 0.5, 0.05), int(0.07 * SR), 0.5)
    return normaliza(fade(s), -6)


# nome do arquivo (sem extensao) -> funcao.  Pasta "Sounds" do Construct 2.
SONS = {
    "motor_freio": lambda: motor(26, 600, 1.0, 1),
    "motor_normal": lambda: motor(40, 900, 1.0, 2),
    "motor_turbo": lambda: motor(58, 1500, 1.0, 3),
    "freio": freio,
    "decolagem": decolagem,
    "giro1": lambda: giro(0),
    "giro2": lambda: giro(4),
    "giro3": lambda: giro(7),
    "pouso": pouso,
    "perfeito": perfeito,
    "crunch": crunch,
    "lombada": lombada,
    "espinho": espinho,
    "muro": muro,
    "queda": queda,
    "alerta": alerta,
    "tempo_esgotado": tempo_esgotado,
    "entrega": entrega,
    "vitoria": vinheta_vitoria,
    "coleta": coleta,
    "ui_mover": ui_mover,
    "ui_ok": ui_ok,
}


def main():
    saida = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="motoboy_wav_")
    os.makedirs(saida, exist_ok=True)
    todos = [(n, f) for n, f in SONS.items()] + [(n, (lambda a=a: musica(*a))) for n, a in MUSICAS.items()]
    for nome, f in todos:
        grava_wav(os.path.join(saida, nome + ".wav"), f())
        print("  wav:", nome)
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        destino = os.path.join(RAIZ, "Files")
        for nome, _ in todos:
            wav = os.path.join(saida, nome + ".wav")
            subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", wav, "-c:a", "libvorbis", "-q:a", "5",
                            os.path.join(destino, nome + ".ogg")], check=True)
            subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", wav, "-c:a", "aac", "-b:a", "128k",
                            os.path.join(destino, nome + ".m4a")], check=True)
        print("OGG e M4A gravados em Files/.")
    else:
        print("WAVs em %s. Sem ffmpeg: converta para OGG + M4A e copie para Files/." % saida)


if __name__ == "__main__":
    main()
