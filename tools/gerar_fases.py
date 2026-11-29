# -*- coding: utf-8 -*-
"""Gera as 3 fases do jogo, a folha de eventos Jogo (com som) e ajusta o .caproj.

Substitui o antigo tools/gerar_fase_tutorial.py: a Fase 1 sai igual, e agora tambem saem
a Fase 2 (horario de pico) e a Fase 3 (a entrega final), a transicao entre fases e o audio
(trilha por fase, motor, efeitos). Os arquivos de som sao gerados por tools/gerar_audio.py.

Uso:  python tools/gerar_fases.py            (gera tudo e roda a verificacao dos saltos)
      python tools/gerar_fases.py --verificar (so simula os saltos, sem gravar nada)
Depois rode tambem: python tools/gerar_menu.py (audio do menu e lista de layouts).
"""
import itertools
import math
import os
import shutil
import sys
from xml.sax.saxutils import escape

RAIZ = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
CAPROJ = os.path.join(RAIZ, "Motoboy Ultra Adventures.caproj")
BOM = "﻿"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gerar_audio import MUSICAS, SONS  # noqa: E402  (lista dos arquivos de som)

# faixa de SIDs propria deste gerador (430... = gerador antigo / rampas; 700... = menu)
_sid = itertools.count(450000000000001)


def sid():
    return str(next(_sid))


# object-types novos no .caproj usam outra faixa: assim os SIDs dos eventos podem crescer sem colidir com eles
_sid_tipo = itertools.count(460000000000001)


def esc(v):
    return escape(str(v), {'"': "&quot;"})


def attrs(d):
    return " ".join('%s="%s"' % (k, esc(v)) for k, v in d.items())


# ============================================================ EVENTOS (DSL)
def param(i, nome, valor):
    return '<param id="%d" name="%s">%s</param>' % (i, nome, esc(valor))


def _ace(tag, id_, nome, tipo, params=(), behavior=None, inverted=False):
    a = {}
    if behavior:
        a["behavior"] = behavior
    a["id"] = id_
    if inverted:
        a["inverted"] = 1
    a["name"] = nome
    a["sid"] = sid()
    a["type"] = tipo
    if not params:
        return "<%s %s />" % (tag, attrs(a))
    inner = "".join(param(*p) for p in params)
    return "<%s %s>%s</%s>" % (tag, attrs(a), inner, tag)


def cond(*args, **kw):
    return _ace("condition", *args, **kw)


def act(*args, **kw):
    return _ace("action", *args, **kw)


GATILHOS = ('name="On key pressed"', 'name="On landed"', 'name="On collision with another object"', 'name="On start of layout"')


def evento(conds, acts, subs=()):
    # o Construct 2 exige a condicao de gatilho (On ...) como a primeira do evento
    conds = sorted(conds, key=lambda c: not any(g in c for g in GATILHOS))
    s = '<event-block sid="%s"><conditions>%s</conditions><actions>%s</actions>' % (
        sid(), "".join(conds), "".join(acts))
    if subs:
        s += "<sub-events>%s</sub-events>" % "".join(subs)
    return s + "</event-block>"


def comentario(t):
    return "<comment>%s</comment>" % esc(t)


def grupo(titulo, descricao, itens):
    return '<event-group description="%s" sid="%s" title="%s"><sub-events>%s</sub-events></event-group>' % (
        esc(descricao), sid(), esc(titulo), "".join(itens))


def variavel(nome, valor, comentario_="", tipo="number"):
    return '<variable comment="%s" constant="0" name="%s" sid="%s" static="0" type="%s">%s</variable>' % (
        esc(comentario_), nome, sid(), tipo, esc(valor))


# ---- atalhos de condições / ações -----------------------------------
IGUAL, DIFERENTE, MENOR, MENOR_IGUAL, MAIOR, MAIOR_IGUAL = 0, 1, 2, 3, 4, 5


def var_cmp(nome, op, valor):
    return cond(-14, "Compare variable", "System", [(0, "Variable", nome), (1, "Comparison", op), (2, "Value", valor)])


def cmp2(a, op, b):
    return cond(-8, "Compare two values", "System", [(0, "First value", a), (1, "Comparison", op), (2, "Second value", b)])


def na_fase(nome):
    return cmp2("LayoutName", IGUAL, '"%s"' % nome)


def tecla(k):
    return cond(2, "Key is down", "Keyboard", [(0, "Key", k)])


def tecla_press(k):
    return cond(0, "On key pressed", "Keyboard", [(0, "Key", k)])


def no_chao(inv=False):
    return cond(2, "Is on floor", "motoCol", behavior="Platform", inverted=inv)


def toca(anim, inv=False):
    return cond(2, "Is playing", "moto", [(0, "Animation", '"%s"' % anim)], inverted=inv)


def uma_vez():
    return cond(-4, "Trigger once while true", "System")


def a_cada(seg):
    return cond(-6, "Every X seconds", "System", [(0, "Interval (seconds)", seg)])


def inicio_layout():
    return cond(-2, "On start of layout", "System")


def senao():
    return cond(-22, "Else", "System")


def estado(v):
    return var_cmp("Estado", IGUAL, v)


def set_var(n, v):
    return act(-9, "Set value", "System", [(0, "Variable", n), (1, "Value", v)])


def add_var(n, v):
    return act(-10, "Add to", "System", [(0, "Variable", n), (1, "Value", v)])


def sub_var(n, v):
    return act(-11, "Subtract from", "System", [(0, "Variable", n), (1, "Value", v)])


def set_text(obj, expr):
    return act(0, "Set text", obj, [(0, "Text", expr)])


def set_vis(obj, v):
    return act(-15, "Set visible", obj, [(0, "Visibility", v)])


def set_opac(obj, v):
    return act(-16, "Set opacity", obj, [(0, "Opacity", v)])


def set_cor(obj, expr):
    return act(4, "Set font color", obj, [(0, "Color", expr)])


def set_anim(obj, nome):
    return act(4, "Set animation", obj, [(0, "Animation", '"%s"' % nome), (1, "From", 1)])


def simular(ctrl):
    return act(7, "Simulate control", "motoCol", [(0, "Control", ctrl)], behavior="Platform")


def ir_para(layout):
    """Mesmo formato do gerar_menu.py (testado no Construct 2)."""
    return act(-25, "Go to layout", "System", [(0, "Layout", '"%s"' % layout)])


# ---- audio (IDs do plugin Audio do Construct 2) -------------------------
# Play = 0 (params 0 arquivo, 2 loop, 3 volume dB, 1 tag), Stop = 6, Is tag playing = 5.
def tocar(arquivo, volume=0, tag="", loop=False):
    return act(0, "Play", "Audio", [(0, "Audio file", arquivo), (2, "Loop", 1 if loop else 0),
                                    (3, "Volume", volume), (1, "Tag (optional)", '"%s"' % tag)])


def parar(tag):
    return act(6, "Stop", "Audio", [(0, "Tag", '"%s"' % tag)])


# ---- efeito de texto (SMASH! / CRUNCH! ...) ---------------------------
COR_SMASH = "rgb(255,210,90)"
COR_CRUNCH = "rgb(255,90,220)"
COR_PERFEITO = "rgb(90,240,255)"


def fx(texto, cor, dur=1.0):
    return [set_text("textFx", '"%s"' % texto), set_cor("textFx", cor), set_var("FxTimer", dur)]


def penalidade(segundos, texto, cor, lanche=0, som=None):
    """Espinho/queda/muro: perde tempo, zera o combo e volta ao último ponto seguro."""
    a = [sub_var("TempoRestante", segundos), set_var("Combo", 0)]
    if lanche:
        a.append(sub_var("QualidadeLanche", lanche))
    a += [
        act(-3, "Set position", "motoCol", [(0, "X", "SafeBX"), (1, "Y", "SafeBY")]),
        act(8, "Set vector X", "motoCol", [(0, "Vector X", 0)], behavior="Platform"),
        act(9, "Set vector Y", "motoCol", [(0, "Vector Y", 0)], behavior="Platform"),
        set_var("Invul", 1.5), set_var("RotAcum", 0), set_var("FlipsAr", 0),
        act(0, "Shake", "motoCol", [(0, "Magnitude", 12), (1, "Duration", 0.3), (2, "Mode", 0)], behavior="scrollto"),
    ]
    if som:
        a.append(tocar(som, -2))
    return a + fx(texto, cor)


def flip_acao():
    return [add_var("FlipsAr", 1), add_var("Combo", 1),
            add_var("PontosEstilo", "100 * Combo"), sub_var("QualidadeLanche", 8)] + fx("SMASH!", COR_SMASH)


def som_giro():
    """O tom do giro sobe com o combo (3 arquivos: giro1, giro2, giro3)."""
    return [evento([var_cmp("Combo", MENOR_IGUAL, 1)], [tocar("giro1", -4)]),
            evento([var_cmp("Combo", IGUAL, 2)], [tocar("giro2", -4)]),
            evento([var_cmp("Combo", MAIOR_IGUAL, 3)], [tocar("giro3", -4)])]


# ============================================================ OBJETOS (caproj)
def poly(pts):
    return "<collision-poly>%s</collision-poly>" % "".join('<point x="%s" y="%s" />' % p for p in pts)


RET = [(0, 0), (1, 0), (1, 1), (0, 1)]


def sprite_type(nome, anims, behaviors=(), hot=(0.5, 0.5), poligono=RET):
    """anims: [(nomeAnim, nFrames, speed)]"""
    novo_sid = lambda: str(next(_sid_tipo))
    s = '        <object-type name="%s" sid="%s">\n            <plugin id="Sprite" />\n' % (nome, novo_sid())
    if behaviors:
        s += "            <behaviors>\n"
        for bn, bid in behaviors:
            s += '                <behavior-type name="%s" sid="%s">\n                    <behavior id="%s" />\n                </behavior-type>\n' % (bn, novo_sid(), bid)
        s += "            </behaviors>\n"
    s += "            <animation-folder>\n"
    for an, nf, sp in anims:
        s += '                <animation framecount="%d" loop="0" name="%s" pingpong="0" repeatcount="1" repeatto="0" sid="%s" speed="%s">\n' % (nf, an, novo_sid(), sp)
        for f in range(nf):
            s += '                    <frame duration="1" hotspotX="%s" hotspotY="%s" original-source="%s">\n                        %s\n                    </frame>\n' % (
                hot[0], hot[1], esc("Animations\\%s\\%s\\%03d.png" % (nome, an, f)), poly(poligono))
        s += "                </animation>\n"
    s += "            </animation-folder>\n        </object-type>\n"
    return s


# ============================================================ LAYOUT
class Camada:
    def __init__(self, nome, sid_, px, py, fundo="255,255,255", transparente=1):
        self.nome, self.sid_, self.px, self.py = nome, sid_, px, py
        self.fundo, self.transparente = fundo, transparente
        self.itens = []

    def xml(self):
        s = ('        <layer name="%s" sid="%s">\n            <initially-visible>1</initially-visible>\n'
             '            <background-color>%s</background-color>\n            <transparent>%d</transparent>\n'
             '            <parallax>\n                <x>%s</x>\n                <y>%s</y>\n            </parallax>\n'
             '            <zoom-rate>1</zoom-rate>\n            <opacity>1</opacity>\n'
             '            <force-own-texture>0</force-own-texture>\n            <global>0</global>\n'
             '            <use-render-cells>0</use-render-cells>\n            <blend-mode>0</blend-mode>\n'
             '            <effect-fallback>0</effect-fallback>\n            <instances>\n') % (
            self.nome, self.sid_, self.fundo, self.transparente, self.px, self.py)
        s += "".join(self.itens)
        return s + "            </instances>\n            <effects />\n        </layer>\n"


_uid = itertools.count(10)   # Fase 1 comeca em 10 (igual ao gerador antigo); fases 2 e 3 trocam a faixa


def inst_sprite(cam, tipo, x, y, w, h, frame=0, behaviors=(), invisivel=False, hot=(0.5, 0.5), colisao=True, opacidade=1):
    z = len(cam.itens)
    s = ('                <instance type="%s" uid="%d">\n                    <properties>\n'
         '                        <initial-visibility>%s</initial-visibility>\n'
         '                        <initial-animation>Default</initial-animation>\n'
         '                        <initial-frame>%d</initial-frame>\n'
         '                        <collisions>%s</collisions>\n                    </properties>\n') % (
        tipo, next(_uid), "Invisible" if invisivel else "Visible", frame, "Enabled" if colisao else "Disabled")
    if behaviors:
        s += "                    <behavior-instances>\n"
        for b in behaviors:
            s += b
        s += "                    </behavior-instances>\n"
    s += ('                    <blend-mode>0</blend-mode>\n                    <effect-fallback>0</effect-fallback>\n'
          '                    <world>\n                        <x>%s</x>\n                        <y>%s</y>\n'
          '                        <z>%d</z>\n                        <width>%s</width>\n                        <height>%s</height>\n'
          '                        <depth>0</depth>\n                        <hotspotX>%s</hotspotX>\n'
          '                        <hotspotY>%s</hotspotY>\n                        <angle>0</angle>\n'
          '                        <opacity>%s</opacity>\n                    </world>\n                </instance>\n') % (
        x, y, z, w, h, hot[0], hot[1], opacidade)
    cam.itens.append(s)


BEH_SOLID = ('                        <behavior-instance type="Solid">\n                            <properties>\n'
             '                                <initial-state>Enabled</initial-state>\n                            </properties>\n'
             '                        </behavior-instance>\n')
BEH_JUMPTHRU = BEH_SOLID.replace('type="Solid"', 'type="Jumpthru"')
BEH_MOTO = ('                        <behavior-instance type="Platform">\n                            <properties>\n'
            '                                <max-speed>340</max-speed>\n                                <acceleration>1200</acceleration>\n'
            '                                <deceleration>1500</deceleration>\n                                <jump-strength>0</jump-strength>\n'
            '                                <gravity>1500</gravity>\n                                <max-fall-speed>1000</max-fall-speed>\n'
            '                                <double-jump>Disabled</double-jump>\n                                <jump-sustain>0</jump-sustain>\n'
            '                                <default-controls>No</default-controls>\n                                <initial-state>Enabled</initial-state>\n'
            '                            </properties>\n                        </behavior-instance>\n'
            '                        <behavior-instance type="ScrollTo">\n                            <properties>\n'
            '                                <initial-state>Enabled</initial-state>\n                            </properties>\n'
            '                        </behavior-instance>\n')


def beh_sine(movimento, periodo, magnitude):
    return ('                        <behavior-instance type="Sine">\n                            <properties>\n'
            '                                <active-on-start>Yes</active-on-start>\n'
            '                                <movement>%s</movement>\n                                <wave>Sine</wave>\n'
            '                                <period>%s</period>\n                                <period-random>0</period-random>\n'
            '                                <period-offset>0</period-offset>\n                                <period-offset-random>0</period-offset-random>\n'
            '                                <magnitude>%s</magnitude>\n                                <magnitude-random>0</magnitude-random>\n'
            '                            </properties>\n                        </behavior-instance>\n') % (movimento, periodo, magnitude)


def inst_texto(cam, tipo, texto, x, y, w, h, fonte, cor, halign="Left", invisivel=False):
    z = len(cam.itens)
    cam.itens.append(
        ('                <instance type="%s" uid="%d">\n                    <properties>\n'
         '                        <text>%s</text>\n                        <initial-visibility>%s</initial-visibility>\n'
         '                        <font>%s</font>\n                        <color>%s</color>\n'
         '                        <horizontal-alignment>%s</horizontal-alignment>\n'
         '                        <vertical-alignment>Top</vertical-alignment>\n'
         '                        <hotspot>Top-left</hotspot>\n                        <wrapping>Word</wrapping>\n'
         '                        <line-height>0</line-height>\n                    </properties>\n'
         '                    <blend-mode>0</blend-mode>\n                    <effect-fallback>0</effect-fallback>\n'
         '                    <world>\n                        <x>%s</x>\n                        <y>%s</y>\n'
         '                        <z>%d</z>\n                        <width>%s</width>\n                        <height>%s</height>\n'
         '                        <depth>0</depth>\n                        <hotspotX>0</hotspotX>\n                    </world>\n'
         '                </instance>\n') % (tipo, next(_uid), esc(texto), "Invisible" if invisivel else "Visible",
                                            fonte, cor, halign, x, y, z, w, h))


# ============================================================ MECÂNICAS
VEL_NORMAL, VEL_TURBO, VEL_FREIO = 340, 480, 150
ROT_AR = 450            # graus/s girando no ar
ROT_PASSIVA = 25        # graus/s em que o bico desce sozinho quando nenhuma seta é segurada
RAMPAS = {              # tipo: (largura, altura, ângulo da rampa em graus, multiplicador do impulso)
    "rampa": (384, 128, 18.4, 1.0),
    "rampaG": (512, 192, 20.6, 1.4),
}
GRAVIDADE, QUEDA_MAX = 1500, 1000
MARGEM = 48            # verificacao: o pouso tem que cair pelo menos isso para dentro do chao/plataforma

# ---- dicas: (x onde o texto passa a valer, texto) por fase -------------
DICAS = [
    (0, "Sua moto só anda pra frente!   [D] acelera   [A] freia"),
    (520, "Lombada à frente: freie [A], ou o lanche vai sacudir!"),
    (900, "Segure [↑] no chão para empinar (wheelie): vale estilo, mas amassa o lanche"),
    (1450, "RAMPA! A moto só salta em rampas. Não freie e mantenha a velocidade"),
    (2380, "Pouse com as rodas no chão. Pouso torto quebra o combo e amassa o lanche"),
    (2800, "Outra rampa: no ar, [↑] e [↓] giram a moto. Dê um FLIP e pouse reto!"),
    (3680, "Cada flip sobe o COMBO e rende pontos... mas o lanche amassa (olhe a barra)"),
    (4050, "Espinhos custam tempo! Passe por cima deles usando a rampa"),
    (4980, "Encadeie flips sem errar o pouso para multiplicar os pontos"),
    (5130, "Muros travam a moto. Salte por cima com a rampa, sem frear!"),
    (6040, "RAMPÃO final! Segure o giro e tente um flip duplo"),
    (7330, "Chegue à linha de chegada antes que o tempo acabe!"),
]
DICAS_FASE = {
    "Fase1": DICAS,
    "Fase2": [
        (0, "FASE 2 - HORÁRIO DE PICO: o jantar da Pixel-Burger esfria rápido!"),
        (1100, ""),
        (3500, "PLATAFORMA MÓVEL! Pule pela rampa sem frear e pouse em cima dela"),
        (5100, ""),
    ],
    "Fase3": [
        (0, "FASE 3 - A ENTREGA FINAL: pedido urgente da Rango Express. Agora é sem dicas!"),
        (1300, ""),
    ],
}
FASES = ("Fase1", "Fase2", "Fase3")
TRILHA = {"Fase1": "musica_fase1", "Fase2": "musica_fase2", "Fase3": "musica_fase3"}


def build_eventos():
    g = []
    ini = [comentario("Tempo e número de cada fase (todas as fases usam esta mesma folha de eventos).")]
    for n, f in enumerate(FASES, 1):
        ini.append(evento([inicio_layout(), na_fase(f)], [set_var("FaseAtual", n), set_var("TempoFase", MAPAS[f]["tempo"])]))
    ini += [
        comentario("Começar pela Fase 1 = campanha nova: zera a pontuação acumulada das fases."),
        evento([inicio_layout(), na_fase("Fase1")], [set_var("ScoreFase1", 0), set_var("ScoreFase2", 0), set_var("ScoreFase3", 0)]),
        evento([inicio_layout()], [
            set_var("Estado", 0), set_var("TempoRestante", "TempoFase"), set_var("QualidadeLanche", 100),
            set_var("Combo", 0), set_var("PontosEstilo", 0), set_var("RotAcum", 0), set_var("FlipsAr", 0),
            set_var("TempoNoAr", 0), set_var("FxTimer", 0), set_var("FimTimer", 0), set_var("IsWheelie", 0),
            set_var("Invul", 0), set_var("RampaLock", 0), set_var("VelAr", 0),
            set_var("SafeAX", "motoCol.X"), set_var("SafeAY", "motoCol.Y"),
            set_var("SafeBX", "motoCol.X"), set_var("SafeBY", "motoCol.Y"),
            set_var("MotorSom", 0), set_var("MotorAlvo", 2), set_var("UltimoSeg", 99),
        ]),
        comentario("Trilha da fase: para a música do menu e a da fase anterior, toca a desta fase em loop."),
        evento([inicio_layout()], [parar("menu"), parar("musica"), parar("motor")],
               [evento([na_fase(f)], [tocar(TRILHA[f], -8, "musica", True)]) for f in FASES]),
    ]
    g.append(grupo("Início da fase", "Zera o estado e as variáveis de gameplay a cada início/reinício do layout", ini))
    # ----------------------------------------------------------- controles
    c = [
        comentario("A moto SEMPRE anda para frente (Platform com 'Default controls' = No). Não há tecla de pulo: "
                   "só as rampas lançam a moto no ar. D/→ = turbo, A/← = freio (só no chão; no ar a velocidade se mantém). "
                   "MotorAlvo escolhe o som do motor: 1 freio, 2 normal, 3 turbo."),
        evento([estado(0)], [simular(1)]),
        evento([estado(0), no_chao()], [max_speed(VEL_NORMAL), set_var("MotorAlvo", 2)]),
        evento([estado(0), no_chao(), tecla(68)], [max_speed(VEL_TURBO), set_var("MotorAlvo", 3)]),
        evento([estado(0), no_chao(), tecla(39)], [max_speed(VEL_TURBO), set_var("MotorAlvo", 3)]),
        evento([estado(0), no_chao(), tecla(65)], [max_speed(VEL_FREIO), set_var("MotorAlvo", 1)]),
        evento([estado(0), no_chao(), tecla(37)], [max_speed(VEL_FREIO), set_var("MotorAlvo", 1)]),
        comentario("Chiado do pneu ao começar a frear no chão."),
        evento([estado(0), no_chao(), tecla_press(65)], [tocar("freio", -8)]),
        evento([estado(0), no_chao(), tecla_press(37)], [tocar("freio", -8)]),
    ]
    g.append(grupo("Controles", "Moto sempre avançando; turbo e freio", c))
    # ------------------------------------------------------------ som do motor
    m = [
        comentario("Loop do motor (tag motor): troca de arquivo quando muda entre freio / normal / turbo; para fora da corrida."),
        evento([estado(0), var_cmp("MotorSom", DIFERENTE, "MotorAlvo")], [parar("motor"), set_var("MotorSom", "MotorAlvo")], [
            evento([var_cmp("MotorSom", IGUAL, 1)], [tocar("motor_freio", -14, "motor", True)]),
            evento([var_cmp("MotorSom", IGUAL, 2)], [tocar("motor_normal", -13, "motor", True)]),
            evento([var_cmp("MotorSom", IGUAL, 3)], [tocar("motor_turbo", -12, "motor", True)]),
        ]),
        evento([var_cmp("Estado", DIFERENTE, 0), var_cmp("MotorSom", DIFERENTE, 0)], [parar("motor"), set_var("MotorSom", 0)]),
    ]
    g.append(grupo("Som do motor", "Ronco do motor acompanhando a velocidade", m))
    # ------------------------------------------------------------ ciclo da fase
    resultado = ('"ENTREGA CONCLUÍDA!" & newline & newline & "Bônus de tempo: " & BonusTempo & newline & '
                 '"Bônus de estilo: " & BonusEstilo & newline & newline & "PONTUAÇÃO FINAL: " & ScoreFinal & newline & newline & '
                 'FraseLanche & newline & newline & "[ENTER] próxima fase      [R] repetir"')
    campanha = ('"CAMPANHA CONCLUÍDA!" & newline & newline & "Pontuação da fase 3: " & ScoreFinal & newline & '
                '"Fase 1: " & ScoreFase1 & "     Fase 2: " & ScoreFase2 & newline & newline & '
                '"TOTAL DAS 3 ENTREGAS: " & ScoreCampanha & newline & newline & '
                'FraseLanche & newline & newline & "[ENTER] menu      [R] repetir a fase"')
    ciclo = [
        comentario("Cronômetro regressivo: só corre enquanto o jogador está em corrida (Estado = 0)."),
        evento([estado(0)], [sub_var("TempoRestante", "dt")]),
        comentario("Tempo esgotado: buzina cômica e reinício da mesma fase (sem vidas)."),
        evento([estado(0), var_cmp("TempoRestante", MENOR_IGUAL, 0)],
               [set_var("Estado", 2), set_var("TempoRestante", 0), set_var("FimTimer", 0), parar("musica"),
                tocar("tempo_esgotado", -2)] + fx("TEMPO ESGOTADO!", COR_CRUNCH, 3)),
        evento([estado(2)], [add_var("FimTimer", "dt")], [
            evento([var_cmp("FimTimer", MAIOR_IGUAL, 1.5)], [act(-26, "Restart layout", "System")]),
        ]),
        comentario("Alerta nos últimos 10 segundos: texto vermelho e um bipe por segundo."),
        evento([estado(0), var_cmp("TempoRestante", MENOR_IGUAL, 10), uma_vez()], [set_cor("textTempo", "rgb(255,70,90)")]),
        evento([estado(0), var_cmp("TempoRestante", MENOR_IGUAL, 10), cmp2("ceil(TempoRestante)", DIFERENTE, "UltimoSeg")],
               [set_var("UltimoSeg", "ceil(TempoRestante)"), tocar("alerta", -10)]),
        comentario("Chegada: calcula os bônus, guarda a pontuação da fase e toca a notificação de entrega."),
        evento([cond(0, "On collision with another object", "motoCol", [(0, "Object", "chegada")]), estado(0)], [
            set_var("Estado", 1), set_var("FxTimer", 0),
            set_var("BonusTempo", "floor(TempoRestante) * 100"),
            set_var("BonusEstilo", "PontosEstilo + round((100 - QualidadeLanche) * 10)"),
            set_var("ScoreFinal", "BonusTempo + BonusEstilo"),
            parar("musica"), tocar("entrega", -2), tocar("vitoria", -6, "musica"),
        ], [
            evento([var_cmp("FaseAtual", IGUAL, n)], [set_var("ScoreFase%d" % n, "ScoreFinal"),
                                                     set_var("ScoreCampanha", "ScoreFase1 + ScoreFase2 + ScoreFase3")])
            for n in (1, 2, 3)
        ]),
        evento([estado(1), var_cmp("QualidadeLanche", MAIOR_IGUAL, 75)], [set_var("FraseLanche", '"O lanche chegou quase intacto... que tédio!"')]),
        evento([estado(1), var_cmp("QualidadeLanche", MENOR, 75), var_cmp("QualidadeLanche", MAIOR_IGUAL, 50)], [set_var("FraseLanche", '"Lanche amassadinho. Cliente reclama, mas come."')]),
        evento([estado(1), var_cmp("QualidadeLanche", MENOR, 50), var_cmp("QualidadeLanche", MAIOR_IGUAL, 25)], [set_var("FraseLanche", '"Lanche esmagado! Isso aí é estilo."')]),
        evento([estado(1), var_cmp("QualidadeLanche", MENOR, 25)], [set_var("FraseLanche", '"Lanche DESTRUÍDO! Estilo máximo!"')]),
        evento([estado(1), uma_vez()], [set_vis("painelResultado", 1), set_vis("textResultado", 1)], [
            evento([var_cmp("FaseAtual", MENOR, 3)], [set_text("textResultado", resultado)]),
            evento([senao()], [set_text("textResultado", campanha)]),
        ]),
        comentario("No resultado: ENTER vai para a próxima fase (da Fase 3, volta ao menu); R repete a fase."),
        evento([estado(1), tecla_press(13)], [tocar("ui_ok", -6)], [
            evento([var_cmp("FaseAtual", IGUAL, 1)], [ir_para("Fase2")]),
            evento([var_cmp("FaseAtual", IGUAL, 2)], [ir_para("Fase3")]),
            evento([var_cmp("FaseAtual", IGUAL, 3)], [ir_para("Menu")]),
        ]),
        evento([estado(1), tecla_press(82)], [tocar("ui_ok", -6), act(-26, "Restart layout", "System")]),
    ]
    g.append(grupo("Ciclo da fase", "Tempo, chegada, vitória, derrota e troca de fase", ciclo))
    # ------------------------------------------------- rampas (única fonte de salto)
    r = [comentario(
        "Rampa = salto. Quando a moto chega à ponta da rampa recebe um impulso vertical que cresce com a "
        "velocidade e com o tamanho da rampa (rampaG = rampão). RampaLock impede o impulso de repetir no mesmo salto.")]
    for tipo, (w, h, ang, k) in RAMPAS.items():
        r.append(evento([
            estado(0), var_cmp("RampaLock", IGUAL, 0), sobre(tipo),
            cmp2("motoCol.X", MAIOR_IGUAL, "%s.X + %s.Width / 2 - 70" % (tipo, tipo)),
        ], [
            vec_y("-%s * (520 + 0.9 * motoCol.Platform.Speed)" % k),
            set_var("RampaLock", 1), set_var("RotAcum", 0), set_var("FlipsAr", 0), set_var("TempoNoAr", 0),
            sub_var("QualidadeLanche", 1), tocar("decolagem", -4 if tipo == "rampa" else -1),
        ]))
    r += [
        comentario("Lombada: solavanco em velocidade abala o lanche (freie antes!)."),
        evento([estado(0), sobre("lombada", 6), vel_cmp(MAIOR_IGUAL, 400), uma_vez()],
               [sub_var("QualidadeLanche", 4), tocar("lombada", -3)] + fx("SOLAVANCO!", COR_SMASH)),
        evento([estado(0), sobre("lombada", 6), vel_cmp(MAIOR_IGUAL, 250), vel_cmp(MENOR, 400), uma_vez()],
               [sub_var("QualidadeLanche", 2), tocar("lombada", -6)] + fx("SOLAVANCO!", COR_SMASH)),
    ]
    g.append(grupo("Rampas e lombadas", "Salto só por rampa; lombadas sacodem o lanche", r))
    # ------------------------------------------------- acrobacias e estilo
    a = [
        comentario("Rotação no ar (↑ anti-horário, ↓ horário) a %d°/s. RotAcum acumula a rotação para contar os flips." % ROT_AR),
        evento([estado(0), no_chao(True), tecla(38)], [
            act(-19, "Rotate counter-clockwise", "moto", [(0, "Degrees", "%d * dt" % ROT_AR)]), sub_var("RotAcum", "%d * dt" % ROT_AR)]),
        evento([estado(0), no_chao(True), tecla(40)], [
            act(-18, "Rotate clockwise", "moto", [(0, "Degrees", "%d * dt" % ROT_AR)]), add_var("RotAcum", "%d * dt" % ROT_AR)]),
        comentario("Sem nenhuma seta, o bico da moto desce devagar (como uma moto de verdade) para ajudar no pouso."),
        evento([estado(0), no_chao(True), tecla_nao(38), tecla_nao(40)], [
            act(-18, "Rotate clockwise", "moto", [(0, "Degrees", "%d * dt" % ROT_PASSIVA)])]),
        evento([no_chao(True)], [add_var("TempoNoAr", "dt"), set_var("VelAr", "motoCol.Platform.VectorY")]),
        comentario("Cada volta completa (~360°) é um flip: combo +1, pontos x combo, lanche -8%. O som do giro sobe com o combo."),
        evento([estado(0), var_cmp("RotAcum", MAIOR_IGUAL, 330)], flip_acao() + [sub_var("RotAcum", 360)], som_giro()),
        evento([estado(0), var_cmp("RotAcum", MENOR_IGUAL, -330)], flip_acao() + [add_var("RotAcum", 360)], som_giro()),
        comentario("Wheelie (segurar ↑ no chão, em movimento): pontos de estilo e dano leve no lanche."),
        evento([estado(0)], [set_var("IsWheelie", 0)]),
        evento([estado(0), no_chao(), tecla(38), vel_cmp(MAIOR, 40)], [set_var("IsWheelie", 1)]),
        evento([estado(0), var_cmp("IsWheelie", IGUAL, 1), a_cada(0.5)],
               [sub_var("QualidadeLanche", 0.5), add_var("PontosEstilo", "5 * max(1, Combo)")]),
        comentario("Pouso: até 35° do chão é pouso limpo; acima disso o combo quebra (CRUNCH!). "
                   "O impacto da queda também amassa o lanche (quanto mais alto o salto, mais dano)."),
        evento([estado(0), cond(9, "On landed", "motoCol", behavior="Platform")], [sub_var("QualidadeLanche", "max(0, (VelAr - 700) / 120)")], [
            evento([cmp2("abs(anglediff(moto.Angle, 0))", MENOR_IGUAL, 35)], [], [
                evento([var_cmp("FlipsAr", MAIOR, 0)], [add_var("PontosEstilo", "50 * Combo"), tocar("perfeito", -4)] + fx("PERFEITO!", COR_PERFEITO)),
                evento([var_cmp("FlipsAr", IGUAL, 0), var_cmp("TempoNoAr", MAIOR_IGUAL, 0.3)], [tocar("pouso", -6)]),
            ]),
            evento([senao()], [
                set_var("Combo", 0), sub_var("QualidadeLanche", 10), sub_var("TempoRestante", 1),
                act(0, "Shake", "motoCol", [(0, "Magnitude", 10), (1, "Duration", 0.25), (2, "Mode", 0)], behavior="scrollto"),
                tocar("crunch", -2),
            ] + fx("CRUNCH!", COR_CRUNCH)),
        ]),
        evento([cond(9, "On landed", "motoCol", behavior="Platform")],
               [set_var("FlipsAr", 0), set_var("RotAcum", 0), set_var("TempoNoAr", 0), set_var("RampaLock", 0)]),
        comentario("No chão a moto acompanha a inclinação da rampa; fora dela volta suavemente a 0°."),
        evento([no_chao(), sobre("rampa", 8, 0, True), sobre("rampaG", 8, 0, True)],
               [act(-8, "Set angle", "moto", [(0, "Angle", "anglelerp(moto.Angle, 0, min(1, 18 * dt))")])]),
        evento([no_chao(), sobre("rampa")],
               [act(-8, "Set angle", "moto", [(0, "Angle", "anglelerp(moto.Angle, -%s, min(1, 18 * dt))" % RAMPAS["rampa"][2])])]),
        evento([no_chao(), sobre("rampaG")],
               [act(-8, "Set angle", "moto", [(0, "Angle", "anglelerp(moto.Angle, -%s, min(1, 18 * dt))" % RAMPAS["rampaG"][2])])]),
        comentario("Limites."),
        evento([var_cmp("QualidadeLanche", MENOR, 0)], [set_var("QualidadeLanche", 0)]),
        evento([var_cmp("Combo", MENOR, 0)], [set_var("Combo", 0)]),
    ]
    g.append(grupo("Acrobacias e estilo", "Ângulo no ar, flips, wheelie e pouso", a))
    # ---------------------------------------------------- obstáculos / queda
    o = [
        comentario("Moeda de estilo (comida): +100 pontos de estilo."),
        evento([cond(0, "On collision with another object", "motoCol", [(0, "Object", "comida")])],
               [add_var("PontosEstilo", 100), act(-9, "Destroy", "comida"), tocar("coleta", -6)]),
        comentario("Invulnerabilidade curta depois de um respawn."),
        evento([var_cmp("Invul", MAIOR, 0)], [sub_var("Invul", "dt")]),
        comentario("Espinho: -3 s, combo zerado, -5% de lanche, volta ao ponto seguro."),
        evento([estado(0), var_cmp("Invul", MENOR_IGUAL, 0), cond(0, "On collision with another object", "motoCol", [(0, "Object", "espinho")])],
               penalidade(3, "AI! ESPINHO!", COR_CRUNCH, 5, "espinho")),
        comentario("Muro: a moto não passa; bater custa 2 s e 5% de lanche e volta ao ponto seguro (para tentar a rampa de novo)."),
        evento([estado(0), var_cmp("Invul", MENOR_IGUAL, 0), sobre("muro", 0, 6)],
               penalidade(2, "BATEU NO MURO!", COR_CRUNCH, 5, "muro")),
        comentario("Queda no vazio: -5 s e volta ao ponto seguro."),
        evento([estado(0), cond(-4, "Is outside layout", "motoCol")], penalidade(5, "QUEDA!", COR_CRUNCH, 0, "queda")),
        comentario("Memoriza posições seguras (duas amostras, 0,75 s) no chão e fora das rampas."),
        evento([estado(0), no_chao(), var_cmp("Invul", MENOR_IGUAL, 0), sobre("rampa", 8, 0, True), sobre("rampaG", 8, 0, True), a_cada(0.75)], [
            set_var("SafeBX", "SafeAX"), set_var("SafeBY", "SafeAY"),
            set_var("SafeAX", "motoCol.X"), set_var("SafeAY", "motoCol.Y - 8")]),
        comentario("Logo depois de um respawn libera o impulso da rampa de novo."),
        evento([var_cmp("Invul", MAIOR, 1.3)], [set_var("RampaLock", 0)]),
    ]
    g.append(grupo("Obstáculos e itens", "Espinhos, muros, queda e coletáveis", o))
    # ------------------------------------------------------------- dicas
    d = [comentario("Dicas: o texto muda conforme a posição da moto (listas DICAS_FASE no gerador).")]
    for f in FASES:
        lista = DICAS_FASE[f]
        for i, (x0, txt) in enumerate(lista):
            conds = [na_fase(f), cmp2("motoCol.X", MAIOR_IGUAL, x0)]
            if i + 1 < len(lista):
                conds.append(cmp2("motoCol.X", MENOR, lista[i + 1][0]))
            d.append(evento(conds, [set_text("textDica", '"%s"' % txt)]))
    g.append(grupo("Dicas", "Textos guiados pela posição na fase", d))
    # ------------------------------------------------------ visual da moto
    v = [
        comentario("Animações lendo o corpo físico motoCol."),
        evento([no_chao(True), toca("Jumping", True)], [set_anim("moto", "Jumping")]),
        evento([no_chao(), var_cmp("IsWheelie", IGUAL, 1), toca("Wheelie", True)], [set_anim("moto", "Wheelie")]),
        evento([no_chao(), var_cmp("IsWheelie", IGUAL, 0), cond(0, "Is moving", "motoCol", behavior="Platform"), toca("Running", True)],
               [set_anim("moto", "Running")]),
        evento([no_chao(), var_cmp("IsWheelie", IGUAL, 0), cond(0, "Is moving", "motoCol", behavior="Platform", inverted=True), toca("Idle", True)],
               [set_anim("moto", "Idle")]),
        comentario("O sprite visual (moto) segue o corpo físico (motoCol); só o visual gira."),
        evento([cond(-1, "Every tick", "System")], [act(-3, "Set position", "moto", [(0, "X", "motoCol.X"), (1, "Y", "motoCol.Y + 1")])]),
    ]
    g.append(grupo("Visual da moto", "Animações e acompanhamento do corpo físico", v))
    # ------------------------------------------------------------------ HUD
    h = [
        evento([cond(-1, "Every tick", "System")], [
            set_var("PontosAtuais", "PontosEstilo + round((100 - QualidadeLanche) * 10)"),
            set_text("textTempo", '"TEMPO " & zeropad(floor(ceil(TempoRestante) / 60), 2) & ":" & zeropad(ceil(TempoRestante) % 60, 2)'),
            set_text("textScore", '"PONTOS " & PontosAtuais'),
            set_text("textLanche", '"LANCHE " & round(QualidadeLanche) & "%"'),
            act(-5, "Set width", "barraLanche", [(0, "Width", "QualidadeLanche * 2")]),
        ]),
        evento([var_cmp("Combo", MAIOR, 0)], [set_text("textCombo", '"COMBO x" & Combo')]),
        evento([var_cmp("Combo", IGUAL, 0)], [set_text("textCombo", '""')]),
        comentario("Indicador de dano do lanche (4 estados)."),
        evento([var_cmp("QualidadeLanche", MAIOR_IGUAL, 75)], [act(5, "Set frame", "iconeLanche", [(0, "Frame number", 0)])]),
        evento([var_cmp("QualidadeLanche", MENOR, 75), var_cmp("QualidadeLanche", MAIOR_IGUAL, 50)], [act(5, "Set frame", "iconeLanche", [(0, "Frame number", 1)])]),
        evento([var_cmp("QualidadeLanche", MENOR, 50), var_cmp("QualidadeLanche", MAIOR_IGUAL, 25)], [act(5, "Set frame", "iconeLanche", [(0, "Frame number", 2)])]),
        evento([var_cmp("QualidadeLanche", MENOR, 25)], [act(5, "Set frame", "iconeLanche", [(0, "Frame number", 3)])]),
        comentario("Efeitos de texto (Smash/Crunch): somem em FxTimer segundos."),
        evento([cond(-1, "Every tick", "System")], [set_opac("textFx", "min(100, max(0, FxTimer * 250))")]),
        evento([var_cmp("FxTimer", MAIOR, 0), estado(0)], [sub_var("FxTimer", "dt")]),
    ]
    g.append(grupo("HUD", "Tempo, combo, pontos e indicador do lanche", h))

    vars_ = [
        comentario("Variáveis globais da partida"),
        variavel("TempoFase", MAPAS["Fase1"]["tempo"], "Tempo total da fase em segundos (definido no início de cada fase)"),
        variavel("TempoRestante", MAPAS["Fase1"]["tempo"], "Cronômetro regressivo"),
        variavel("Estado", 0, "0 = correndo, 1 = entrega concluída, 2 = tempo esgotado"),
        variavel("QualidadeLanche", 100, "Percentual do lanche (100 = intacto)"),
        variavel("Combo", 0, "Manobras encadeadas sem pouso ruim (multiplicador)"),
        variavel("PontosEstilo", 0, "Pontos de estilo acumulados por manobras"),
        variavel("PontosAtuais", 0, "Estilo + dano do lanche (mostrado no HUD)"),
        variavel("BonusTempo", 0), variavel("BonusEstilo", 0), variavel("ScoreFinal", 0),
        variavel("FraseLanche", "", "Frase do resultado conforme o estado do lanche", "string"),
        variavel("IsWheelie", 0, "1 enquanto a moto empina no chão"),
        variavel("RotAcum", 0, "Rotação acumulada no ar (graus) para contar flips"),
        variavel("FlipsAr", 0, "Flips feitos no salto atual"),
        variavel("TempoNoAr", 0, "Tempo do salto atual"),
        variavel("RampaLock", 0, "1 depois do impulso da rampa, até pousar"),
        variavel("VelAr", 0, "Velocidade vertical no ar (impacto do pouso)"),
        variavel("FxTimer", 0, "Tempo restante do texto de efeito"),
        variavel("FimTimer", 0, "Espera antes de reiniciar após tempo esgotado"),
        variavel("Invul", 0, "Segundos de invulnerabilidade após respawn"),
        variavel("SafeAX", 0), variavel("SafeAY", 0), variavel("SafeBX", 0), variavel("SafeBY", 0),
        variavel("FaseAtual", 1, "Número da fase em jogo (1 a 3)"),
        variavel("ScoreFase1", 0, "Pontuação final da Fase 1 nesta campanha"),
        variavel("ScoreFase2", 0, "Pontuação final da Fase 2 nesta campanha"),
        variavel("ScoreFase3", 0, "Pontuação final da Fase 3 nesta campanha"),
        variavel("ScoreCampanha", 0, "Soma das pontuações das fases concluídas"),
        variavel("MotorSom", 0, "Som do motor tocando: 0 nenhum, 1 freio, 2 normal, 3 turbo"),
        variavel("MotorAlvo", 2, "Som do motor que deveria estar tocando"),
        variavel("UltimoSeg", 99, "Último segundo em que tocou o bipe de alerta"),
    ]
    menu = [comentario("VOLTAR AO MENU (Esc)"), evento([tecla_press(27)], [ir_para("Menu")])]
    xml = ('<?xml version="1.0" encoding="utf-8" ?>\n<c2eventsheet>\n'
           '    <!--All the \'name\' attributes are ignored by Construct 2 - they are there for readability only.-->\n'
           '    <name>Jogo</name>\n    <events>%s%s%s</events>\n</c2eventsheet>\n') % ("".join(vars_), "".join(g), "".join(menu))
    return BOM + xml


def tecla_nao(k):
    return cond(2, "Key is down", "Keyboard", [(0, "Key", k)], inverted=True)


def sobre(tipo, dy=8, dx=0, inv=False):
    """motoCol encostada em (sobre) um objeto sólido, testada com pequeno deslocamento."""
    return cond(9, "Is overlapping at offset", "motoCol",
                [(0, "Object", tipo), (1, "X", dx), (2, "Y", dy)], inverted=inv)


def max_speed(v):
    return act(1, "Set max speed", "motoCol", [(0, "Max speed", v)], behavior="Platform")


def vec_y(v):
    return act(9, "Set vector Y", "motoCol", [(0, "Vector Y", v)], behavior="Platform")


def vel_cmp(op, v):
    return cond(1, "Compare speed", "motoCol", [(0, "Comparison", op), (1, "Speed", v)], behavior="Platform")


# ============================================================ MAPAS (tile = 64 px, topo do chão y = 768)
TILE = 64
TOPO = 768
CHAO_H = 192
ALT = 960
MOTO_X0 = 200
PLAT_W, PLAT_H = 192, 32           # imagem da plataforma
ALTO = 560                         # topo das plataformas da rota alta (Fase 3)

# Cada fase: chao = trechos de tiles [a, b]; rampas = (tipo, x da base esquerda); lombadas/espinhos/muros = x do centro;
# plataformas = (x esquerda, y do topo, n de pecas) fixas; moveis = (x esquerda, y do topo, n, "Vertical"/"Horizontal", periodo, magnitude);
# turbo = trechos [x0, x1] em que o "piloto" da verificacao acelera (o resto em velocidade normal).
MAPAS = {
    "Fase1": dict(
        largura=8000, tempo=55,
        chao=[(0, 32), (37, 52), (57, 105), (112, 124)],
        rampas=[("rampa", 27 * TILE), ("rampa", 47 * TILE), ("rampa", 66 * TILE), ("rampa", 83 * TILE), ("rampaG", 98 * TILE)],
        lombadas=[704], espinhos=[4748, 4812], muros=[5916], plataformas=[], moveis=[],
        chegada=7640,
    ),
    "Fase2": dict(
        largura=12000, tempo=50, ceu=0.55, fundo="35,15,50", letreiros=12,
        chao=[(0, 35), (40, 49), (54, 67), (78, 111), (132, 186)],
        rampas=[("rampa", 1920), ("rampa", 2816), ("rampa", 3968), ("rampa", 5504), ("rampaG", 6656),
                ("rampa", 8512), ("rampa", 9472), ("rampa", 10432)],
        lombadas=[700, 1100, 1500, 10150],
        espinhos=[5952, 6016, 6080],
        muros=[10980],
        plataformas=[],
        moveis=[(4588, 668, 2, "Vertical", 3, 48),            # 1a plataforma movel (com dica)
                (7472, 668, 3, "Vertical", 3, 40),            # depois do rampao: duas plataformas
                (8060, 708, 2, "Vertical", 3, 32)],
        chegada=11640,
        moedas=[("rampa", 1920, (0.45, 0.7, 0.95)), ("rampa", 8512, (0.4, 0.65, 0.9)), ("rampa", 9472, (0.4, 0.65, 0.9))],
        turbo=[],
    ),
    "Fase3": dict(
        largura=15000, tempo=55, ceu=0.25, fundo="20,10,35", letreiros=16,
        chao=[(0, 59), (66, 233)],          # vao largo de 384 px depois do rampao (igual ao da Fase 1): passa sem turbo
        rampas=[("rampa", 960), ("rampa", 2240), ("rampaG", 3328), ("rampa", 4992), ("rampa", 7040),
                ("rampa", 8320), ("rampa", 10048), ("rampaG", 11264), ("rampa", 13248)],
        lombadas=[600, 2000, 7700, 8000, 8900, 9300, 12600, 12900],
        espinhos=[1408, 1472, 1536, 2688, 2752, 2816] + [5440 + 64 * i for i in range(14)],
        muros=[10500],
        plataformas=[(7808, ALTO, 4), (8960, ALTO, 4)],
        moveis=[(5600, 668, 2, "Vertical", 2.5, 40),          # sobre o corredor de espinhos
                (5994, 700, 2, "Horizontal", 2.5, 50)],
        chegada=14500,
        moedas=[("rampa", 960, (0.45, 0.7)), ("rampa", 10048, (0.45, 0.7, 0.95))],
        moedas_alto=[(7900 + 90 * i, ALTO - 40) for i in range(6)] + [(9050 + 90 * i, ALTO - 40) for i in range(6)],
        turbo=[],
    ),
}
# rampa da rota alta fica em cima das plataformas (base y = ALTO); demais rampas ficam no chão
RAMPA_ALTA = {"Fase3": {8320: ALTO}}


def arco(tipo, base_x, ts, base_y=TOPO, vel=VEL_NORMAL):
    """Pontos (x, y) da trajetória do salto para posicionar as moedas de estilo."""
    w, h, _, k = RAMPAS[tipo]
    lip = base_x + w
    vy = k * (520 + 0.9 * vel)
    pts = []
    for t in ts:
        x = lip - 70 + vel * t
        y = base_y - h - (vy * t - 750 * t * t)
        pts.append((round(x), round(y)))
    return pts


def moedas_fase1():
    m = [(1100, 690), (1190, 690), (1280, 690)]
    m += arco("rampa", 27 * TILE, (0.45, 0.7, 0.95))
    m += arco("rampa", 47 * TILE, (0.4, 0.6, 0.8, 1.0))
    m += arco("rampa", 66 * TILE, (0.5, 0.75))
    m += arco("rampa", 83 * TILE, (0.5, 0.75))
    m += arco("rampaG", 98 * TILE, (0.5, 0.9, 1.3, 1.6))
    return m


F_G = "Arial,-40,700,0"


def hud(cam, tempo, dica):
    inst_texto(cam, "textTempo", "TEMPO 00:%d" % tempo, 40, 20, 420, 56, F_G, "255,255,255")
    inst_texto(cam, "textScore", "PONTOS 0", 40, 80, 420, 40, "Arial,-28,700,0", "90,240,255")
    inst_texto(cam, "textCombo", "", 560, 20, 480, 60, F_G, "255,90,220", "Center")
    inst_sprite(cam, "iconeLanche", 1290, 58, 64, 64, colisao=False)
    inst_sprite(cam, "barraLancheFundo", 1458, 50, 208, 28, colisao=False)
    inst_sprite(cam, "barraLanche", 1358, 50, 200, 20, hot=(0, 0.5), colisao=False)
    inst_texto(cam, "textLanche", "LANCHE 100%", 1320, 74, 240, 32, "Arial,-22,700,0", "255,170,90", "Right")
    inst_texto(cam, "textFx", "", 300, 180, 1000, 110, "Arial Black,-80,900,0", "255,210,90", "Center")
    inst_texto(cam, "textDica", dica, 40, 850, 1520, 36, "Arial,-26,700,0", "255,236,170", "Center")
    inst_sprite(cam, "painelResultado", 800, 450, 1000, 560, invisivel=True, colisao=False)
    inst_texto(cam, "textResultado", "", 340, 215, 920, 440, "Arial,-34,700,0", "255,255,255", "Center", invisivel=True)


def xml_layout(nome, sid_layout, largura, camadas):
    layers = "".join(c.xml() for c in camadas)
    return BOM + ('<?xml version="1.0" encoding="utf-8" ?>\n<c2layout>\n    <name>%s</name>\n    <sid>%s</sid>\n'
                  '    <event-sheet>Jogo</event-sheet>\n    <size>\n        <width>%d</width>\n        <height>%d</height>\n    </size>\n'
                  '    <margins>\n        <horizontal>500</horizontal>\n        <vertical>500</vertical>\n    </margins>\n'
                  '    <unbounded-scrolling>0</unbounded-scrolling>\n    <layers>\n%s    </layers>\n'
                  '    <nonworld-instances />\n    <effects />\n</c2layout>\n') % (nome, sid_layout, largura, ALT, layers)


def build_layout_fase1():
    """Igual ao gerador antigo (o arquivo Fase1.xml nao muda)."""
    mp = MAPAS["Fase1"]
    ceu = Camada("ceu", "900000000000000", 0.05, 0, fundo="45,20,60", transparente=0)
    predios = Camada("predios", "900000000000100", 0.35, 0)
    letreiros = Camada("letreiros", "900000000000200", 0.55, 0)
    jogo = Camada("plataforma", "646620672273430", 1, 1)
    cam_hud = Camada("HUD", "534375400233089", 0, 0)

    inst_sprite(ceu, "bgCeu", 1504, 450, 3008, 960, colisao=False)
    inst_sprite(predios, "bgPredios", 1504, 690, 3008, 420, colisao=False)
    inst_sprite(predios, "bgPredios", 4512, 690, -3008, 420, colisao=False)      # espelhado: emenda sem corte
    for i in range(8):
        inst_sprite(letreiros, "letreiroNeon%d" % (i % 4 + 1), 300 + i * 650, 400 + (i % 3) * 20, 200, 275, colisao=False)

    for (a, b) in mp["chao"]:
        for t in range(a, b + 1):
            inst_sprite(jogo, "chao", t * TILE + 32, TOPO + CHAO_H // 2, 64, 192, frame=t % 3, behaviors=[BEH_SOLID])
    for tipo, base in mp["rampas"]:
        w, h, _, _ = RAMPAS[tipo]
        inst_sprite(jogo, tipo, base + w // 2, TOPO - h // 2, w, h, behaviors=[BEH_SOLID])
    for x in mp["lombadas"]:
        inst_sprite(jogo, "lombada", x, TOPO - 12, 128, 24, behaviors=[BEH_SOLID])
    for x in mp["espinhos"]:
        inst_sprite(jogo, "espinho", x, TOPO - 16, 64, 32)
    for x in mp["muros"]:
        inst_sprite(jogo, "muro", x, TOPO - 64, 64, 128, behaviors=[BEH_SOLID])
    for (x, y) in moedas_fase1():
        inst_sprite(jogo, "comida", x, y, 60, 43, hot=(0.4965, 0.5024))
    inst_sprite(jogo, "chegada", mp["chegada"], TOPO - 96, 128, 192)
    inst_sprite(jogo, "motoCol", MOTO_X0, 736, 100, 60, invisivel=True, behaviors=[BEH_MOTO])
    inst_sprite(jogo, "moto", MOTO_X0, 737, 140.017, 85.750008)
    hud(cam_hud, mp["tempo"], DICAS[0][1])
    return xml_layout("Fase1", "779856328669726", mp["largura"], (ceu, predios, letreiros, jogo, cam_hud))


def build_layout(nome):
    """Fases 2 e 3: mesma estrutura da Fase 1, com ceu mais escuro, mais letreiros e plataformas."""
    mp = MAPAS[nome]
    larg = mp["largura"]
    ceu = Camada("ceu", sid(), 0.05, 0, fundo=mp["fundo"], transparente=0)
    predios = Camada("predios", sid(), 0.35, 0)
    letreiros = Camada("letreiros", sid(), 0.55, 0)
    jogo = Camada("plataforma", sid(), 1, 1)
    cam_hud = Camada("HUD", sid(), 0, 0)

    inst_sprite(ceu, "bgCeu", 1504, 450, 3008, 960, colisao=False, opacidade=mp["ceu"])
    alcance = (larg - 800) * 0.35 + 1600          # ate onde a camada de predios aparece (parallax 0.35)
    for i in range(int(alcance // 3008) + 1):
        inst_sprite(predios, "bgPredios", 1504 + 3008 * i, 690, 3008 if i % 2 == 0 else -3008, 420, colisao=False)
    for i in range(mp["letreiros"]):
        inst_sprite(letreiros, "letreiroNeon%d" % (i % 4 + 1), 300 + i * 650, 400 + (i % 3) * 20, 200, 275, colisao=False)

    for (a, b) in mp["chao"]:
        for t in range(a, b + 1):
            inst_sprite(jogo, "chao", t * TILE + 32, TOPO + CHAO_H // 2, 64, 192, frame=t % 3, behaviors=[BEH_SOLID])
    for (x0, y, n) in mp["plataformas"]:
        for k in range(n):
            inst_sprite(jogo, "plataforma", x0 + PLAT_W * k + PLAT_W // 2, y + PLAT_H // 2, PLAT_W, PLAT_H, behaviors=[BEH_JUMPTHRU])
    for (x0, y, n, mov, per, mag) in mp["moveis"]:
        for k in range(n):
            inst_sprite(jogo, "plataformaMovel", x0 + PLAT_W * k + PLAT_W // 2, y + PLAT_H // 2, PLAT_W, PLAT_H,
                        behaviors=[BEH_JUMPTHRU, beh_sine(mov, per, mag)])
    for tipo, base in mp["rampas"]:
        w, h, _, _ = RAMPAS[tipo]
        base_y = RAMPA_ALTA.get(nome, {}).get(base, TOPO)
        inst_sprite(jogo, tipo, base + w // 2, base_y - h // 2, w, h, behaviors=[BEH_SOLID])
    for x in mp["lombadas"]:
        inst_sprite(jogo, "lombada", x, TOPO - 12, 128, 24, behaviors=[BEH_SOLID])
    for x in mp["espinhos"]:
        inst_sprite(jogo, "espinho", x, TOPO - 16, 64, 32)
    for x in mp["muros"]:
        inst_sprite(jogo, "muro", x, TOPO - 64, 64, 128, behaviors=[BEH_SOLID])
    pts = []
    for tipo, base, ts in mp.get("moedas", []):
        pts += arco(tipo, base, ts)
    pts += mp.get("moedas_alto", [])
    for (x, y) in pts:
        inst_sprite(jogo, "comida", x, y, 60, 43, hot=(0.4965, 0.5024))
    inst_sprite(jogo, "chegada", mp["chegada"], TOPO - 96, 128, 192)
    inst_sprite(jogo, "motoCol", MOTO_X0, 736, 100, 60, invisivel=True, behaviors=[BEH_MOTO])
    inst_sprite(jogo, "moto", MOTO_X0, 737, 140.017, 85.750008)
    hud(cam_hud, mp["tempo"], DICAS_FASE[nome][0][1])
    return xml_layout(nome, sid(), larg, (ceu, predios, letreiros, jogo, cam_hud))


# ============================================================ VERIFICACAO DOS SALTOS
def superficies(nome, t):
    """Superficies onde a moto pode apoiar no instante t: (x0, x1, y_topo(x), nome)."""
    mp = MAPAS[nome]
    s = [(a * TILE, (b + 1) * TILE, lambda x: TOPO, "chao") for (a, b) in mp["chao"]]
    for (x0, y, n) in mp["plataformas"]:
        s.append((x0, x0 + PLAT_W * n, (lambda yy: (lambda x: yy))(y), "plataforma"))
    for (x0, y, n, mov, per, mag) in mp["moveis"]:
        d = mag * math.sin(2 * math.pi * t / per)
        if mov == "Vertical":
            s.append((x0, x0 + PLAT_W * n, (lambda yy: (lambda x: yy))(y + d), "movel"))
        else:
            s.append((x0 + d, x0 + d + PLAT_W * n, (lambda yy: (lambda x: yy))(y), "movel"))
    return s


def rampas_de(nome):
    out = []
    for tipo, base in MAPAS[nome]["rampas"]:
        w, h, _, k = RAMPAS[tipo]
        by = RAMPA_ALTA.get(nome, {}).get(base, TOPO)
        out.append((tipo, base, base + w, by, h, k))
    return out


def simula(nome, vel, atraso=0.0, turbo_trechos=None, freio_trechos=(), rastro=None):
    """Percorre a fase com um 'piloto' que nao gira a moto (velocidade fixa por trecho).
    atraso desloca a fase das plataformas moveis. Retorna (chegou, eventos)."""
    mp = MAPAS[nome]
    turbo_trechos = mp.get("turbo", []) if turbo_trechos is None else turbo_trechos
    dt = 1 / 240
    x, y, v, vy = float(MOTO_X0), float(TOPO), 0.0, 0.0
    chao, lock, t = True, False, atraso
    rampas = rampas_de(nome)
    eventos = []
    while t < atraso + 200:
        t += dt
        alvo = vel
        if any(a <= x <= b for a, b in turbo_trechos):
            alvo = VEL_TURBO
        if any(a <= x <= b for a, b in freio_trechos):
            alvo = VEL_FREIO
        if chao:
            v = min(alvo, v + 1200 * dt) if v < alvo else max(alvo, v - 1500 * dt)
        x += v * dt
        if rastro is not None:
            rastro.append((x, y))
        if x >= mp["chegada"] - 60:
            return True, eventos
        if chao:
            # em rampa?
            em_rampa = None
            for (tipo, x0, x1, by, h, k) in rampas:
                if x0 <= x <= x1 and abs(y - (by - h * (x - x0) / (x1 - x0))) < 40:
                    em_rampa = (tipo, x0, x1, by, h, k)
            if em_rampa:
                tipo, x0, x1, by, h, k = em_rampa
                y = by - h * (x - x0) / (x1 - x0)
                if not lock and x >= x1 - 70:
                    vy = -k * (520 + 0.9 * v)
                    chao, lock = False, True
                    eventos.append(("salto", tipo, round(x), round(v)))
                continue
            apoio = [s for s in superficies(nome, t) if s[0] - 40 <= x <= s[1] + 40 and abs(s[2](x) - y) < 12]
            if apoio:
                y = min(s[2](x) for s in apoio)
            else:
                chao, vy = False, 0.0
            # muro e espinho no chao
            for mx in mp["muros"]:
                if abs(mx - x) < 32 + 50 and y > TOPO - 128:
                    eventos.append(("MURO", round(x)))
                    return False, eventos
            for ex in mp["espinhos"]:
                if abs(ex - x) < 27 + 50 and y > TOPO - 30:
                    eventos.append(("ESPINHO", round(x)))
                    return False, eventos
            continue
        # no ar
        vy = min(QUEDA_MAX, vy + GRAVIDADE * dt)
        y0, y = y, y + vy * dt
        for mx in mp["muros"]:
            if abs(mx - x) < 32 + 50 and y > TOPO - 128:
                eventos.append(("MURO", round(x)))
                return False, eventos
        if y > ALT + 100:
            eventos.append(("QUEDA", round(x)))
            return False, eventos
        if vy > 0:
            # pouso numa rampa (descendo sobre o declive)
            for (tipo, x0, x1, by, h, k) in rampas:
                if x0 <= x <= x1:
                    ys = by - h * (x - x0) / (x1 - x0)
                    if y0 <= ys <= y + 1:
                        y, chao, lock = ys, True, False
                        eventos.append(("pouso", tipo, round(x)))
                        break
            if chao:
                continue
            for (x0, x1, fy, nm) in superficies(nome, t):
                ys = fy(x)
                if x0 + MARGEM <= x <= x1 + 20 and y0 <= ys + 1 and y >= ys:
                    y, chao, lock = ys, True, False
                    eventos.append(("pouso", nm, round(x)))
                    break
    return False, eventos + [("TEMPO",)]


def verificar():
    """Simula cada fase em velocidade normal e em turbo, com varias fases das plataformas moveis."""
    ok = True
    casos = {
        "Fase1": [("normal", VEL_NORMAL, []), ("turbo", VEL_TURBO, [])],
        "Fase2": [("normal", VEL_NORMAL, []), ("turbo", VEL_TURBO, [])],
        "Fase3": [("normal (rota baixa)", VEL_NORMAL, []), ("turbo (rota alta)", VEL_TURBO, [])],
    }
    for nome, lista in casos.items():
        for rotulo, vel, turbo in lista:
            falhas = []
            alto = False
            for k in range(8):
                chegou, ev = simula(nome, vel, atraso=k * 0.375, turbo_trechos=turbo)
                alto = alto or any(e[0] == "pouso" and e[1] == "plataforma" for e in ev)
                if not chegou:
                    falhas.append((k, ev[-1]))
            txt = "OK" if not falhas else "FALHOU %s" % falhas[:3]
            extra = " (passou pela rota alta)" if alto else ""
            if nome == "Fase1" and falhas:
                extra += "  <- Fase 1 original; o muro fica no limite da simulação sem turbo"
            print("  %-6s %-24s %s%s" % (nome, rotulo, txt, extra))
            if nome != "Fase1":     # a Fase 1 nao mudou: so serve de referencia para a simulacao
                ok = ok and not falhas
    return ok


# ============================================================ caproj
def patch_caproj():
    s = open(CAPROJ, encoding="utf-8-sig").read()
    if 'id="Audio"' not in s:
        s = s.replace('        <plugin author="Scirra" id="Keyboard" version="1">Keyboard</plugin>\n',
                      '        <plugin author="Scirra" id="Audio" version="1">Audio</plugin>\n'
                      '        <plugin author="Scirra" id="Keyboard" version="1">Keyboard</plugin>\n', 1)
        s = s.replace("    </object-folder>", '        <object-type name="Audio" sid="%s">\n            <plugin id="Audio" />\n'
                      '        </object-type>\n    </object-folder>' % next(_sid_tipo), 1)
        s = s.replace("    </global-instances>",
                      '        <global-instance type="Audio" uid="9990">\n            <properties>\n'
                      '                <timescale-audio>Off</timescale-audio>\n                <saveload>All</saveload>\n'
                      '                <play-in-background>No</play-in-background>\n                <positioned-audio></positioned-audio>\n'
                      '                <panning-model>HRTF</panning-model>\n                <distance-model>Inverse</distance-model>\n'
                      '                <listener-z-height>600</listener-z-height>\n                <reference-distance>600</reference-distance>\n'
                      '                <maximum-distance>10000</maximum-distance>\n                <roll-off-factor>1</roll-off-factor>\n'
                      '            </properties>\n        </global-instance>\n    </global-instances>', 1)
    if 'id="Sin"' not in s:
        s = s.replace('        <behavior author="Scirra" id="solid" version="1">Solid</behavior>\n',
                      '        <behavior author="Scirra" id="solid" version="1">Solid</behavior>\n'
                      '        <behavior author="Scirra" id="Sin" version="1">Sine</behavior>\n', 1)
    if 'name="plataformaMovel"' not in s:
        s = s.replace("    </object-folder>", sprite_type("plataformaMovel", [("Default", 1, 5)],
                                                      behaviors=[("Jumpthru", "jumpthru"), ("Sine", "Sin")]) + "    </object-folder>", 1)
    arquivos = lambda nomes: "".join('        <file name="%s.m4a" />\n        <file name="%s.ogg" />\n' % (n, n) for n in nomes)
    import re
    s = re.sub(r"    <sounds-folder\s*/>|    <sounds-folder>.*?</sounds-folder>",
               lambda _m: "    <sounds-folder>\n%s    </sounds-folder>" % arquivos(SONS), s, count=1, flags=re.S)
    s = re.sub(r"    <music-folder\s*/>|    <music-folder>.*?</music-folder>",
               lambda _m: "    <music-folder>\n%s    </music-folder>" % arquivos(MUSICAS), s, count=1, flags=re.S)
    lays = "".join("        <layout>%s.xml</layout>\n" % n for n in ("Menu", "ComoJogar", "Creditos") + FASES)
    s = re.sub(r"<layout-folder>.*?</layout-folder>", lambda _m: "<layout-folder>\n%s    </layout-folder>" % lays, s, count=1, flags=re.S)
    open(CAPROJ, "w", encoding="utf-8-sig").write(s)
    # imagem da plataforma movel = mesma da plataforma fixa
    dst = os.path.join(RAIZ, "Animations", "plataformaMovel", "Default")
    os.makedirs(dst, exist_ok=True)
    shutil.copyfile(os.path.join(RAIZ, "Animations", "plataforma", "Default", "000.png"), os.path.join(dst, "000.png"))


def grava(rel, txt):
    open(os.path.join(RAIZ, rel), "w", encoding="utf-8").write(txt)


def main():
    print("Verificação dos saltos (piloto sem giro, plataformas móveis em 8 fases diferentes):")
    ok = verificar()
    if "--verificar" in sys.argv:
        return
    if not ok:
        print("ATENÇÃO: algum trecho falhou na simulação - revise o mapa antes de testar no Construct 2.")
    faltando = [n for n in list(SONS) + list(MUSICAS) if not os.path.exists(os.path.join(RAIZ, "Files", n + ".ogg"))]
    if faltando:
        print("ATENÇÃO: sons ainda não gerados em Files/ (rode tools/gerar_audio.py):", ", ".join(faltando))
    grava("Event sheets/Jogo.xml", build_eventos())
    grava("Layouts/Fase1.xml", build_layout_fase1())
    global _uid
    _uid = itertools.count(20000)
    grava("Layouts/Fase2.xml", build_layout("Fase2"))
    _uid = itertools.count(30000)
    grava("Layouts/Fase3.xml", build_layout("Fase3"))
    patch_caproj()
    print("Fases geradas: Fase1.xml, Fase2.xml, Fase3.xml + Jogo.xml + .caproj")


if __name__ == "__main__":
    main()
