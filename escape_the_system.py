#!/usr/bin/env python3
"""
ESCAPE THE SYSTEM  -  a Lode Runner-style puzzle-platformer with a Legal Name Fraud theme.

You are a living soul (the glowing figure). System Agents - clerks, bailiffs and cops - chase you
through the courthouse, the bank and the vault. Collect every BCCRSS document to unlock the EXIT door,
dig holes to trap the agents, grab the Truth Nuggets, and find the hidden JANE DOE-755 card.

    pip install pygame-ce        (or pygame)
    python escape_the_system.py

CONTROLS
    LEFT / RIGHT   (or A / D)     walk, or move along a rope
    UP / DOWN      (or W / S)     climb ladders, drop off ladders and ropes
    Z  (or Q)                     dig the block down-LEFT       X  (or E)  dig the block down-RIGHT
    SPACE                         dig in the direction you are facing
    P / ESC  pause     R  restart level     M / N  music / sound     F11  fullscreen

DIGGING
    Stand on a floor block with an empty space beside you and dig.  The brick is destroyed INSTANTLY.  The hole
    stays open for a few seconds, then refills - but never while YOU are inside it or in the pocket below it,
    so you can always climb back out.  Agents that walk over the hole fall in and are trapped - you can walk
    over their heads.  Any agent still inside when the hole refills is destroyed.
    Steel blocks cannot be dug.  Ladders and ropes cannot be dug through.
    The screen WRAPS: walk off the left edge and you appear on the right (and the agents can do it too).

LEVEL FORMAT (so you can add your own levels at the bottom of LEVEL_ART)
    Every level is a 28 x 16 grid.  Each tile is a number:
        0 empty    1 brick (diggable)   2 ladder   3 player spawn   4 enemy spawn   5 BCCRSS document
        6 JANE DOE-755 card (exactly one per level)   7 exit door   8 rope   9 truth nugget   10 steel
    A level may be written as 16 lists of 28 numbers, or as 16 strings using these characters:
        .=0  #=1  H=2  P=3  E=4  B=5  J=6  X=7  -=8  T=9  S=10
"""

import array
import json
import math
import random
import sys
import threading
import webbrowser
from collections import deque
from pathlib import Path

import pygame

# ---------------------------------------------------------------------------
# CONFIG
# ---------------------------------------------------------------------------
COLS, ROWS, TILE = 28, 16, 40
HUD_TOP, HUD_BOT = 48, 32
W, H = COLS * TILE, HUD_TOP + ROWS * TILE + HUD_BOT        # 1120 x 720
FPS = 60
TITLE = "ESCAPE THE SYSTEM"
LINK_URL = "https://legalnamefraud.carrd.co"
HUD_LEFT_TEXT = "READ THE BCCRSS"
try:
    SAVE_PATH = Path(__file__).with_name("escape_the_system_save.json")
except NameError:
    SAVE_PATH = Path("escape_the_system_save.json")

EMPTY, BRICK, LADDER, SPAWN, ENEMY, BCCRSS, JANE, EXIT, ROPE, NUGGET, STEEL = range(11)
CHAR_CODES = {".": 0, " ": 0, "#": 1, "H": 2, "P": 3, "E": 4, "B": 5, "J": 6, "X": 7, "-": 8, "T": 9, "S": 10}

# timing (seconds)
DIG_TIME = 0.0            # bricks are destroyed instantly
DIG_FREEZE = 0.14         # tiny pause so the dig feels solid
OPEN_TIME = 6.0           # how long a hole stays open
TRAP_TIME = 4.5           # how long an agent is stuck in a hole
RESPAWN_TIME = 3.5
WALK_SPEED, CLIMB_SPEED, FALL_SPEED = 6.3, 5.2, 9.5       # tiles per second (player)

# scoring
PTS_BCCRSS, PTS_NUGGET, PTS_JANE, PTS_TRAP, PTS_CRUSH = 100, 250, 2500, 75, 300
START_LIVES = 3

CYAN = (60, 235, 255)
GOLD = (255, 208, 64)
RED = (225, 40, 55)
MAGENTA = (255, 60, 220)
GREEN = (60, 255, 140)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)

TRUTH_HINTS = [
    "Read the BCCRSS.",
    "Babylon Is Fallen.",
    "Judge Bows.",
    "You Are Not A Legal Name.",
    "Cutting the cord to the legal name is winning.",
    "BCCRSS - find out what it means at legalnamefraud.carrd.co",
    "Legal Name Fraud Truth Channel - click the link at the bottom of the screen.",
]

# ---------------------------------------------------------------------------
# LEVELS  (28 x 16 each - see the legend in the docstring)
# ---------------------------------------------------------------------------
LEVEL_ART = [
    dict(name="THE COURTHOUSE", enemy_speed=0.5, wake=(6.0, 4.5), hint="Dig a hole, lure the agent over it, then walk across his head.",
         rows=[
             "............................",
             "...B..H.T..------..B..H..X..",
             "######H####......#####H#####",
             "......H...............H.....",
             ".B....H.....H...B...E.H..HT.",
             "############H############H##",
             "............H............H..",
             ".B.H...-----H.....H.B....H..",
             "###H###.....######H#########",
             "...H..............H.........",
             "...H.T...H...B----H..T..H...",
             "#########H####....######H###",
             ".........H..............H...",
             ".P.......H..........T...H.B.",
             "############################",
             "##############J#############",
         ]),
    dict(name="THE BANK", enemy_speed=0.56, wake=(5.0, 4.0), hint="Steel cannot be dug. Ropes let you cross gaps - and drop on agents below.",
         rows=[
             "............................",
             ".X.H....B.....H.T...B...EH..",
             "###H##########H##SSSSSS##H##",
             "...H..........H..........H..",
             ".B.H..----.HB.H...B...H.TH..",
             "######....#H##########H#####",
             "...........H..........H.....",
             "...H..B....H..T.H.----H..BH.",
             "###H############H#....####H#",
             "...H............H.........H.",
             ".H.H.----.H.B---H...H.BE..H.",
             "#H###....#H##...####H#######",
             ".H........H.........H.......",
             ".H.....T..H...P..T..H......B",
             "############################",
             "#####################SJS####",
         ]),
    dict(name="THE VAULT", enemy_speed=0.62, wake=(4.5, 3.5), hint="Three agents wake up one at a time. Make holes, make them fall.",
         rows=[
             "............................",
             ".BH.----.H..B.X..H..E.B...T.",
             "##H#....#H#######H########H#",
             "..H......H.......H........H.",
             "..H.HE.B.HT.---H.HB.----H.HB",
             "SSS#H#######...H####....H###",
             "....H..........H........H...",
             ".H..HB..---.H.BH.---.TH.HB..",
             "#H######...#H####...##H##SSS",
             ".H..........H.........H.....",
             ".B.H.----T.HH..B..H---H.E.H.",
             "###H#....##HSSSS##H....###H#",
             "...H.......H......H.......H.",
             "...H...B...H..P...H....B..H.",
             "############################",
             "#######SJS##################",
         ]),
    dict(name="THE POLICE STATION", enemy_speed=0.68, wake=(4.0, 3.0), hint="The screen wraps around - slip off one side and appear on the other.",
         rows=[
             "............................",
             ".B....H.B.X.EH....----...H..",
             "######H######H####....###H##",
             "......H......H...........H..",
             "...H..H....H.H..----TBH..HE.",
             "###H#######H####....##H#####",
             "...H.......H..........H.....",
             "TB.H.----T.HH....BB..BH.....",
             "###H#....###H#####SSS#H#####",
             "...H........H.........H.....",
             "...H.H...B.HH.B----E..H...H.",
             "#####H#####H###....#######H#",
             ".....H.....H..............H.",
             ".B.B.HP....H...........T..HB",
             "############################",
             "####################SJS#####",
         ]),
    dict(name="THE CENTRAL BANK", enemy_speed=0.74, wake=(3.5, 2.8), hint="Fewer ladders now. Plan your route before you grab the documents.",
         rows=[
             "............................",
             ".B.HBE.----BXBHB----.....HB.",
             "###H###....###H#....#####H##",
             "...H..........H..........H..",
             ".H.H........H.H.....---.BHH.",
             "#H##########H#SSS###...###H#",
             ".H..........H.............H.",
             ".HB...---E.HH...----..BB.HH.",
             "#H####...##H####....#####H##",
             ".H.........H.............H..",
             ".HBT.BB.TH.H.---.H..T..H.H..",
             "#SSSSS###H###...#H#####H####",
             ".........H.......H.....H....",
             ".........H..B.E.TH.....H..P.",
             "############################",
             "####SJS#####################",
         ]),
    dict(name="THE COURT OF JUDGMENT", enemy_speed=0.8, wake=(3.0, 2.5), hint="Four agents. Never stand in a hole when it refills.",
         rows=[
             "............................",
             "..BB.B.TE----.H...X.H..E.BB.",
             "#########....#H#####H#######",
             "..............H.....H.......",
             "B..B.....H.B..H.---.HH....B.",
             "#########H######...##H######",
             ".........H...........H......",
             "B..H..B..H....T.----.H...H.E",
             "###H############....#####H##",
             "...H.....................H..",
             ".H.H.----....BT...----.BHHB.",
             "#H###....###SSSSS#....##H###",
             ".H......................H...",
             ".H......TPT..........B.EH...",
             "############################",
             "###############SJS##########",
         ]),
]


def parse_rows(rows):
    """Turn a level (strings or lists of ints) into a 2-D list of tile codes."""
    grid = []
    for r in rows:
        grid.append([CHAR_CODES[c] for c in r] if isinstance(r, str) else [int(v) for v in r])
    assert len(grid) == ROWS and all(len(r) == COLS for r in grid), "levels must be 28 x 16"
    return grid


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def lerp(a, b, t):
    return a + (b - a) * t


# ---------------------------------------------------------------------------
# SOUND (synthesised) + a small music loop built in a thread
# ---------------------------------------------------------------------------
RATE = 22050


def _wave(kind, ph):
    if kind == "sine":
        return math.sin(ph)
    if kind == "tri":
        return 2 / math.pi * math.asin(math.sin(ph))
    if kind == "square":
        return 0.6 if math.sin(ph) >= 0 else -0.6
    return 2 * ((ph / (2 * math.pi)) % 1.0) - 1          # saw


def synth(freq, dur, vol=0.4, kind="sine", f_end=None, attack=0.004, decay=6.0, noise=0.0):
    n = int(RATE * dur)
    out, ph = [], 0.0
    for i in range(n):
        u = i / max(1, n - 1)
        f = freq if f_end is None else freq + (f_end - freq) * u
        ph += 2 * math.pi * f / RATE
        env = min(1.0, (i / RATE) / attack) * math.exp(-decay * u)
        out.append((_wave(kind, ph) * (1 - noise) + random.uniform(-1, 1) * noise) * env * vol)
    return out


def mix(parts):
    length = max(int(RATE * st) + len(b) for st, b in parts)
    out = [0.0] * length
    for st, buf in parts:
        off = int(RATE * st)
        for i, v in enumerate(buf):
            out[off + i] += v
    return out


class Sfx:
    def __init__(self):
        global RATE
        self.ok = False
        self.enabled = True
        self.music_on = True
        self.snd = {}
        self.music = None
        self.music_data = None
        self.music_channel = None
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(RATE, -16, 1, 512)
            RATE, _f, self.channels = pygame.mixer.get_init()
            self.ok = True
        except pygame.error:
            return
        S = self.snd
        S["collect"] = self._make(mix([(0, synth(880, 0.08, 0.3, "square", decay=5)),
                                       (0.07, synth(1320, 0.16, 0.3, "square", decay=4))]), 0.6)
        S["nugget"] = self._make(mix([(i * 0.06, synth(f, 0.18, 0.3, "tri", decay=4))
                                      for i, f in enumerate([880, 1175, 1480])]), 0.7)
        S["dig"] = self._make(synth(180, 0.9, 0.25, "saw", f_end=90, decay=1.2, noise=0.55), 0.5)
        S["open"] = self._make(synth(300, 0.2, 0.2, "sine", f_end=200, decay=4, noise=0.4), 0.5)
        S["trap"] = self._make(mix([(0, synth(150, 0.18, 0.6, "sine", f_end=50, decay=7)),
                                    (0, synth(0, 0.08, 0.3, "sine", noise=1.0, decay=9))]), 0.9)
        S["crush"] = self._make(mix([(0, synth(110, 0.3, 0.7, "sine", f_end=40, decay=5)),
                                     (0, synth(0, 0.25, 0.5, "sine", noise=1.0, decay=6))]), 0.9)
        S["death"] = self._make(synth(520, 0.9, 0.35, "saw", f_end=70, decay=2.5), 0.8)
        S["exit"] = self._make(mix([(i * 0.07, synth(f, 0.3, 0.3, "tri", decay=3))
                                    for i, f in enumerate([523, 659, 784, 1047, 1319])]), 0.8)
        S["jane"] = self._make(mix([(i * 0.08, synth(f, 0.4, 0.3, "tri", decay=3))
                                    for i, f in enumerate([523, 659, 784, 1047, 784, 1047, 1319, 1568])]), 0.9)
        S["win"] = self._make(mix([(i * 0.13, synth(f, 0.55, 0.3, "tri", decay=3))
                                   for i, f in enumerate([523, 659, 784, 1047, 784, 1047, 1319])]), 0.9)
        S["lose"] = self._make(mix([(i * 0.22, synth(f, 0.5, 0.3, "saw", decay=3))
                                    for i, f in enumerate([440, 392, 349, 294])]), 0.8)
        S["click"] = self._make(synth(900, 0.05, 0.25, "square", decay=8), 0.5)
        threading.Thread(target=self._build_music, daemon=True).start()

    def _make(self, samples, vol=1.0):
        buf = array.array("h")
        for v in samples:
            s = int(max(-1.0, min(1.0, v)) * 32000)
            for _ in range(self.channels):
                buf.append(s)
        snd = pygame.mixer.Sound(buffer=buf.tobytes())
        snd.set_volume(vol)
        return snd

    def _build_music(self):
        """A dark, pulsing synth loop (A minor), 8 bars."""
        try:
            bpm = 118
            step = 60.0 / bpm / 2
            total = int(RATE * step * 64)
            out = [0.0] * total

            def add(start_step, buf):
                off = int(RATE * step * start_step)
                for i, v in enumerate(buf):
                    if off + i >= total:
                        break
                    out[off + i] += v
            roots = [110.0, 110.0, 87.31, 98.0, 110.0, 130.81, 98.0, 82.41]
            arp = [1, 1.5, 2, 1.5]
            cache = {}
            for bar, root in enumerate(roots):
                for k in range(8):
                    f = root * arp[k % 4] * (2 if k % 2 else 1)
                    key = ("a", round(f, 1))
                    if key not in cache:
                        cache[key] = synth(f * 2, step * 0.9, 0.11, "square", decay=3.5)
                    add(bar * 8 + k, cache[key])
                    if k % 2 == 0:
                        key = ("b", root)
                        if key not in cache:
                            cache[key] = synth(root / 2, step * 1.8, 0.30, "tri", decay=1.5)
                        add(bar * 8 + k, cache[key])
            kick = synth(120, 0.12, 0.45, "sine", f_end=45, decay=6)
            hat = synth(0, 0.03, 0.05, "sine", noise=1.0, decay=8)
            for st in range(64):
                if st % 4 == 0:
                    add(st, kick)
                if st % 2 == 1:
                    add(st, hat)
            peak = max(0.01, max(abs(v) for v in out))
            gain = min(1.0, 0.9 / peak)
            buf = array.array("h")
            for v in out:
                s16 = int(max(-1.0, min(1.0, v * gain)) * 32000)
                for _ in range(self.channels):
                    buf.append(s16)
            self.music_data = buf.tobytes()
        except Exception:
            self.music_data = None

    def poll(self):
        if self.ok and self.music is None and self.music_data is not None:
            self.music = pygame.mixer.Sound(buffer=self.music_data)
            self.music.set_volume(0.20)
            self.music_channel = self.music.play(loops=-1)
            if not self.music_on and self.music_channel:
                self.music_channel.pause()

    def play(self, name):
        if self.ok and self.enabled and name in self.snd:
            self.snd[name].play()

    def toggle_music(self):
        self.music_on = not self.music_on
        if self.music_channel:
            (self.music_channel.unpause if self.music_on else self.music_channel.pause)()

    def toggle_sound(self):
        self.enabled = not self.enabled


# ---------------------------------------------------------------------------
# LEVEL
# ---------------------------------------------------------------------------
class Hole:
    """A dug block. It is destroyed instantly and stays open for a few seconds, then refills."""

    def __init__(self, x, y):
        self.x, self.y = x % COLS, y
        self.phase = "open"
        self.t = 0.0


def wdist(a, b):
    """Horizontal distance on a screen that wraps around."""
    d = abs(a - b) % COLS
    return min(d, COLS - d)


class Level:
    def __init__(self, data):
        self.name = data["name"]
        self.hint = data.get("hint", "")
        self.enemy_speed = data.get("enemy_speed", 0.6)
        self.wake = data.get("wake", (5.0, 4.0))             # (first agent wakes after, then one more every ...) seconds
        self.grid = parse_rows(data["rows"])                 # the plain 2-D array of tile codes
        self.tile = [[0] * COLS for _ in range(ROWS)]        # terrain only (brick / ladder / rope / steel / exit)
        self.player_spawn = (1, 1)
        self.enemy_spawns = []
        self.bccrss, self.nuggets, self.jane = set(), set(), None
        self.exit_pos = None
        for y in range(ROWS):
            for x in range(COLS):
                c = self.grid[y][x]
                if c in (BRICK, LADDER, ROPE, STEEL, EXIT):
                    self.tile[y][x] = c
                if c == SPAWN:
                    self.player_spawn = (x, y)
                elif c == ENEMY:
                    self.enemy_spawns.append((x, y))
                elif c == BCCRSS:
                    self.bccrss.add((x, y))
                elif c == NUGGET:
                    self.nuggets.add((x, y))
                elif c == JANE:
                    self.jane = (x, y)
                elif c == EXIT:
                    self.exit_pos = (x, y)
        assert self.jane is not None, f"{self.name}: every level needs exactly one JANE DOE-755 card (6)"
        assert sum(r.count(JANE) for r in self.grid) == 1, f"{self.name}: more than one JANE DOE-755 card"
        assert self.exit_pos is not None, f"{self.name}: no exit door (7)"
        self.total_bccrss = len(self.bccrss)
        self.total_nuggets = len(self.nuggets)
        self.exit_open = False
        self.holes = {}
        self.heads = set()            # cells holding a trapped agent (you can stand on these)
        self._blind = False           # pathfinding flag: agents do not 'see' open holes (so they fall in)

    # ----- terrain queries (the screen wraps left <-> right) -----
    def terr(self, x, y):
        if 0 <= y < ROWS:
            return self.tile[y][x % COLS]
        return STEEL

    def is_hole(self, x, y):
        if self._blind:
            return False
        h = self.holes.get((x % COLS, y))
        return bool(h and h.phase == "open")

    def solid(self, x, y, enemy=False):
        t = self.terr(x, y)
        if t == STEEL:
            return True
        if t == BRICK:
            return not self.is_hole(x, y)
        if t == EXIT:
            return enemy or not self.exit_open
        return False

    def supports(self, x, y):
        return self.solid(x, y) or self.terr(x, y) == LADDER or (x % COLS, y) in self.heads

    def can_stand(self, x, y):
        if self.terr(x, y) in (LADDER, ROPE) or self.supports(x, y + 1):
            return True
        # inside an open hole you cling to the walls of the shaft (lets you climb in and out of deep pockets)
        return self.is_hole(x, y) and self.solid(x - 1, y) and self.solid(x + 1, y)

    def moves(self, x, y, enemy=False):
        """Legal single-tile moves from (x, y): list of (name, nx, ny). Used by the player AND the enemy pathfinder."""
        out = []
        if not self.can_stand(x, y):
            if not self.solid(x, y + 1, enemy):
                out.append(("down", x, y + 1))
            return out
        for name, dx in (("left", -1), ("right", 1)):
            if not self.solid(x + dx, y, enemy):
                out.append((name, (x + dx) % COLS, y))
        t = self.terr(x, y)
        if not self.solid(x, y - 1, enemy):
            if t == LADDER or self.is_hole(x, y) or self.is_hole(x, y - 1):      # climb a ladder / out of a hole
                out.append(("up", x, y - 1))
        if not self.solid(x, y + 1, enemy):
            if t in (LADDER, ROPE) or self.terr(x, y + 1) in (LADDER, ROPE) or self.is_hole(x, y):
                out.append(("down", x, y + 1))
        return out

    def path_step(self, start, goal, rng=None, enemy=True):
        """Breadth-first search toward `goal`. If the goal cannot be reached, head for the reachable tile that is
        closest to it (that is how agents end up walking into holes). Returns the next tile or None."""
        if start == goal:
            return None
        # Agents plan as if open holes were solid floor, so they walk straight into them (and get trapped).
        # An agent already inside a hole plans with the real map so it can climb out.
        self._blind = not self.is_hole(*start)
        try:
            return self._path_step(start, goal, rng, enemy)
        finally:
            self._blind = False

    def _path_step(self, start, goal, rng, enemy):
        def dist(c):
            return wdist(c[0], goal[0]) + abs(c[1] - goal[1])
        prev = {start: None}
        q = deque([start])
        best, best_d = start, dist(start)
        found = False
        while q:
            cur = q.popleft()
            if cur == goal:
                found = True
                break
            d = dist(cur)
            if d < best_d:
                best, best_d = cur, d
            nbrs = self.moves(cur[0], cur[1], enemy)
            if rng:
                rng.shuffle(nbrs)
            for _n, nx, ny in nbrs:
                if (nx, ny) not in prev:
                    prev[(nx, ny)] = cur
                    q.append((nx, ny))
        node = goal if found else best
        if node == start:
            return None
        while prev[node] != start:
            node = prev[node]
        return node

    def update_holes(self, dt, game):
        for pos, h in list(self.holes.items()):
            h.t += dt
            if h.phase == "open" and h.t >= OPEN_TIME:
                if game.pocket_occupied(h):
                    h.t = OPEN_TIME - 0.6        # never seal the player in: stay open while you are inside the pocket
                    continue
                del self.holes[pos]
                game.on_hole_close(h)


# ---------------------------------------------------------------------------
# ACTORS
# ---------------------------------------------------------------------------
class Actor:
    def __init__(self, tx, ty):
        self.tx, self.ty = tx, ty
        self.nx, self.ny = tx, ty        # target tile (x may be un-wrapped, e.g. -1, while crossing the screen edge)
        self.moving = False
        self.prog = 0.0
        self.speed = WALK_SPEED
        self.facing = 1
        self.anim = 0.0

    @property
    def x(self):
        return self.tx + (self.nx - self.tx) * self.prog if self.moving else float(self.tx)

    @property
    def y(self):
        return self.ty + (self.ny - self.ty) * self.prog if self.moving else float(self.ty)

    def cell(self):
        """The tile the actor mostly occupies."""
        if self.moving and self.prog >= 0.5:
            return self.nx % COLS, self.ny
        return self.tx, self.ty

    def begin(self, nx, ny, speed):
        dx = nx - self.tx
        if dx > COLS // 2:                       # crossing the screen edge: take the short way round
            dx -= COLS
        elif dx < -(COLS // 2):
            dx += COLS
        self.nx, self.ny = self.tx + dx, ny
        self.speed = speed
        self.moving = True
        self.prog = 0.0
        if dx:
            self.facing = 1 if dx > 0 else -1

    def step(self, dt, game):
        """Advance the actor: finishes moves, decides new ones, carries leftover time (smooth, frame-rate safe)."""
        left = dt
        guard = 0
        while left > 1e-6 and guard < 8:
            guard += 1
            if not self.moving:
                self.decide(game)
                if not self.moving:
                    break
            need = (1.0 - self.prog) / max(0.01, self.speed)
            if left >= need:
                left -= need
                self.tx, self.ty = self.nx % COLS, self.ny
                self.nx = self.tx
                self.moving = False
                self.prog = 0.0
                self.arrive(game)
            else:
                self.prog += left * self.speed
                left = 0.0
        self.anim += dt

    def decide(self, game):
        pass

    def arrive(self, game):
        pass


class Player(Actor):
    def __init__(self, tx, ty):
        super().__init__(tx, ty)
        self.dig_req = 0
        self.dig_req_t = 0.0
        self.busy = 0.0
        self.alive = True

    def request_dig(self, side):
        self.dig_req, self.dig_req_t = side, 0.35

    def update(self, dt, game):
        self.dig_req_t = max(0.0, self.dig_req_t - dt)
        if self.dig_req_t <= 0:
            self.dig_req = 0
        if self.busy > 0:
            self.busy -= dt
            self.anim += dt
            return
        self.step(dt, game)

    def try_dig(self, game):
        side, self.dig_req = self.dig_req, 0
        lvl = game.level
        x, y = self.tx, self.ty
        if not lvl.solid(x, y + 1) or lvl.terr(x, y) not in (EMPTY, LADDER):
            return False                                   # must stand on a floor block
        ax = (x + side) % COLS
        if lvl.terr(ax, y) != EMPTY or (ax, y) in game.enemy_cells():
            return False                                   # the space beside you must be free
        if lvl.terr(ax, y + 1) != BRICK or (ax, y + 1) in lvl.holes:
            return False                                   # only plain bricks can be dug
        h = Hole(ax, y + 1)
        lvl.holes[(ax, y + 1)] = h                          # the brick is gone immediately
        self.busy = DIG_FREEZE
        self.facing = side
        game.sfx.play("dig")
        game.on_hole_open(h)
        return True

    def decide(self, game):
        if game.state != "PLAY":
            return
        lvl = game.level
        x, y = self.tx, self.ty
        if not lvl.can_stand(x, y):
            self.begin(x, y + 1, FALL_SPEED)
            return
        if self.dig_req and self.try_dig(game):
            return
        legal = {n: (nx, ny) for n, nx, ny in lvl.moves(x, y)}
        for d in game.wanted_dirs():
            if d in legal:
                nx, ny = legal[d]
                climbing = d in ("up", "down") or lvl.terr(x, y) in (LADDER, ROPE)
                self.begin(nx, ny, CLIMB_SPEED if climbing else WALK_SPEED)
                return

    def arrive(self, game):
        game.player_arrived()


class Enemy(Actor):
    NAMES = ("CLERK", "BAILIFF", "COP")

    def __init__(self, tx, ty, idx, speed_mult, wake_t):
        super().__init__(tx, ty)
        self.idx = idx
        self.spawn = (tx, ty)
        self.kind = self.NAMES[idx % 3]
        self.mult = speed_mult * random.uniform(0.95, 1.05)
        self.alive = True
        self.dormant = True               # agents "wake up" one at a time, so a level starts calmly
        self.wake_t = wake_t
        self.trapped = False
        self.trap_t = 0.0
        self.respawn_t = 0.0
        self.grace = 0.0
        self.wait = 0.0
        self.rng = random.Random(idx * 97 + 13)

    def harmless(self):
        return (not self.alive) or self.dormant or self.trapped or self.grace > 0

    def update(self, dt, game):
        if not self.alive:
            self.respawn_t -= dt
            if self.respawn_t <= 0:
                game.respawn_enemy(self)
            return
        if self.dormant:
            if game.level_time >= self.wake_t:
                self.dormant = False
                self.grace = 1.2
                game.burst(self.tx * TILE + 20, HUD_TOP + self.ty * TILE + 20, RED, 18)
                game.sfx.play("open")
            return
        self.grace = max(0.0, self.grace - dt)
        self.wait = max(0.0, self.wait - dt)
        if self.trapped:
            self.trap_t -= dt
        self.step(dt, game)

    def decide(self, game):
        lvl = game.level
        x, y = self.tx, self.ty
        if not lvl.can_stand(x, y):
            self.begin(x, y + 1, FALL_SPEED * 0.8)
            return
        if self.trapped and self.trap_t > 0:
            return
        if self.wait > 0 or self.grace > 0.6:
            return
        px, py = game.player.cell()
        step = lvl.path_step((x, y), (px, py), self.rng, enemy=True)
        if step is None:
            return
        if step in game.enemy_cells(exclude=self):
            self.wait = 0.12
            return
        climbing = step[1] != y or lvl.terr(x, y) in (LADDER, ROPE)
        speed = (CLIMB_SPEED if climbing else WALK_SPEED) * self.mult
        self.trapped = False
        self.begin(step[0], step[1], speed)

    def arrive(self, game):
        if game.level.is_hole(self.tx, self.ty) and not self.trapped:
            self.trapped = True
            self.trap_t = TRAP_TIME
            game.on_trapped(self)


# ---------------------------------------------------------------------------
# DRAWING HELPERS
# ---------------------------------------------------------------------------
def radial(r, color, power=2.0):
    s = pygame.Surface((2 * r, 2 * r), pygame.SRCALPHA)
    for i in range(r, 0, -2):
        a = int(255 * (1 - i / r) ** power)
        pygame.draw.circle(s, (*color, a), (r, r), i)
    return s


def _limb(s, pts, w, col, ol):
    for width, c in ((w + 4, ol), (w, col)):
        pygame.draw.lines(s, c, False, [(float(x), float(y)) for x, y in pts], width)
        for x, y in pts:
            pygame.draw.circle(s, c, (int(x), int(y)), width // 2)


def _leg(hip, a, bend, l1=15, l2=15):
    k = (hip[0] + math.sin(a) * l1, hip[1] + math.cos(a) * l1)
    f = (k[0] + math.sin(a - bend) * l2, k[1] + math.cos(a - bend) * l2)
    return [hip, k, f]


def _arm(sh, a1, a2, l1=12, l2=11):
    e = (sh[0] + math.sin(a1) * l1, sh[1] + math.cos(a1) * l1)
    h = (e[0] + math.sin(a2) * l2, e[1] + math.cos(a2) * l2)
    return [sh, e, h]


class CharArt:
    """Hand-drawn (with pygame.draw) animated characters: the living soul and three kinds of System Agent.
    Every frame is rendered at 2x and smoothed down, then cached."""
    PAL = {
        "SOUL": dict(main=(48, 226, 252), dark=(0, 150, 190), ol=(0, 52, 78), skin=(236, 255, 255), boot=(0, 80, 110)),
        "CLERK": dict(main=(84, 88, 104), dark=(52, 54, 68), ol=(14, 14, 20), skin=(214, 196, 176), boot=(24, 24, 30)),
        "BAILIFF": dict(main=(34, 34, 42), dark=(18, 18, 24), ol=(0, 0, 0), skin=(206, 186, 168), boot=(10, 10, 12)),
        "COP": dict(main=(34, 42, 86), dark=(18, 22, 54), ol=(4, 6, 20), skin=(210, 190, 172), boot=(8, 8, 14)),
    }

    def __init__(self):
        self.cache = {}

    def get(self, who, pose, f, facing):
        key = (who, pose, f % 8, facing)
        img = self.cache.get(key)
        if img is None:
            img = self.cache[key] = self.render(who, pose, f % 8, facing)
        return img

    @staticmethod
    def pose(pose, f):
        ph = f * math.pi / 4
        s, c = math.sin(ph), math.cos(ph)
        pi = math.pi
        if pose == "walk":
            return dict(legs=[(-0.78 * s, 0.9 * max(0, s)), (0.78 * s, 0.9 * max(0, -s))],
                        arms=[(0.78 * s, 0.78 * s + 0.5), (-0.78 * s, -0.78 * s + 0.55)], bob=abs(c) * 2.4)
        if pose == "climb":
            return dict(legs=[(0.4 + 0.5 * s, 0.9), (0.4 - 0.5 * s, 0.9)],
                        arms=[(pi - 0.15 + 0.55 * s, pi - 0.05 + 0.4 * s), (pi + 0.15 - 0.55 * s, pi + 0.05 - 0.4 * s)], bob=0)
        if pose == "rope":
            return dict(legs=[(-0.2 + 0.2 * s, 0.25), (0.2 - 0.2 * s, 0.25)],
                        arms=[(pi - 0.3, pi - 0.12), (pi + 0.25, pi + 0.1)], bob=0)
        if pose == "fall":
            return dict(legs=[(-0.45, 0.35), (0.5, 0.35)], arms=[(-2.4, -2.9), (2.4, 2.9)], bob=0)
        if pose == "dig":
            return dict(legs=[(-0.3, 0.0), (0.3, 0.0)], arms=[(-1.2, -0.7), (0.8, 0.45)], bob=1.5)
        if pose == "trap":
            return dict(legs=[(-0.1, 0.5), (0.12, 0.5)],
                        arms=[(pi - 0.5 + 0.45 * s, pi - 0.1), (pi + 0.5 - 0.45 * s, pi + 0.1)], bob=0)
        return dict(legs=[(-0.1, 0.0), (0.12, 0.0)], arms=[(0.1, 0.35), (-0.05, 0.5)], bob=s * 0.8)      # idle

    def render(self, who, pose, f, facing):
        P = self.pose(pose, f)
        C = self.PAL[who]
        big = pygame.Surface((80, 92), pygame.SRCALPHA)
        bob = P["bob"]
        ph = f * math.pi / 4
        sw = math.sin(ph)
        sh_b, sh_f = (37, 37 - bob), (43, 37 - bob)
        legs = [_leg((38, 58), *P["legs"][0]), _leg((42, 58), *P["legs"][1])]
        arms = [_arm(sh_b, *P["arms"][0]), _arm(sh_f, *P["arms"][1])]
        ol = C["ol"]
        # --- back arm / back leg / scarf ---
        _limb(big, arms[0], 7, C["dark"], ol)
        pygame.draw.circle(big, C["skin"] if who != "SOUL" else WHITE, (int(arms[0][2][0]), int(arms[0][2][1])), 4)
        _limb(big, legs[0], 9, C["dark"], ol)
        pygame.draw.ellipse(big, C["boot"], (legs[0][2][0] - 4, legs[0][2][1] - 3, 11, 7))
        if who == "SOUL":
            sc = [(41, 31 - bob), (28, 29 - bob + 3 * sw), (14, 35 - bob + 5 * sw), (11, 41 - bob + 3 * sw),
                  (22, 38 - bob + 2 * sw), (34, 38 - bob)]
            pygame.draw.polygon(big, (255, 214, 90), sc)
            pygame.draw.polygon(big, (150, 100, 0), sc, 2)
        # --- torso ---
        wide = 3 if who != "SOUL" else 0
        torso = [(31 - wide, 33 - bob), (49 + wide, 33 - bob), (48 + wide, 59), (32 - wide, 59)]
        pygame.draw.polygon(big, ol, [(x + (3 if x > 40 else -3), y + (-3 if y < 40 else 3)) for x, y in torso])
        pygame.draw.polygon(big, C["main"], torso)
        pygame.draw.polygon(big, C["dark"], [(31 - wide, 50), (49 + wide, 50), (48 + wide, 59), (32 - wide, 59)])
        pygame.draw.line(big, (255, 220, 100), (32 - wide, 54), (48 + wide, 54), 4)        # belt
        pygame.draw.rect(big, (255, 245, 200), (38, 51, 7, 6), border_radius=1)           # buckle
        # --- per-character torso details ---
        if who == "SOUL":
            pygame.draw.circle(big, (190, 255, 255), (41, 45 - bob // 2), 8)
            pygame.draw.circle(big, WHITE, (41, 45 - bob // 2), 5)
            pygame.draw.line(big, (0, 150, 190), (34, 36 - bob), (48, 36 - bob), 2)
        elif who == "CLERK":
            pygame.draw.polygon(big, WHITE, [(36, 33 - bob), (46, 33 - bob), (41, 46)])           # shirt
            pygame.draw.polygon(big, (210, 30, 44), [(40, 38 - bob), (43, 38 - bob), (44, 52), (41, 55), (39, 52)])   # red tie
            pygame.draw.polygon(big, C["dark"], [(31, 33 - bob), (38, 33 - bob), (40, 48), (34, 56)])   # lapel
            pygame.draw.rect(big, (230, 230, 240), (44, 42, 6, 4))                              # name tag
        elif who == "BAILIFF":
            pygame.draw.polygon(big, (200, 30, 40), [(34, 33 - bob), (40, 33 - bob), (50, 56), (44, 58)])  # red sash
            for y in (40, 47):
                pygame.draw.circle(big, (255, 210, 80), (46, y), 2)
            pygame.draw.rect(big, (255, 210, 80), (31, 34 - bob, 5, 3))                          # epaulette
        elif who == "COP":
            pygame.draw.polygon(big, (210, 214, 226), [(43, 40), (47, 38), (51, 40), (50, 46), (47, 49), (44, 46)])  # badge
            pygame.draw.polygon(big, ol, [(43, 40), (47, 38), (51, 40), (50, 46), (47, 49), (44, 46)], 1)
            pygame.draw.rect(big, (255, 70, 80), (31, 34 - bob, 4, 3))
        # --- head ---
        hx, hy = 42, 20 - bob
        pygame.draw.circle(big, ol, (hx, hy), 13)
        pygame.draw.circle(big, C["skin"], (hx, hy), 11)
        if who == "SOUL":
            for pts in (((34, hy - 8), (30, hy - 20), (38, hy - 12)), ((38, hy - 10), (40, hy - 24), (45, hy - 11)),
                        ((44, hy - 10), (52, hy - 21), (50, hy - 8))):
                pygame.draw.polygon(big, (170, 255, 255), pts)
                pygame.draw.polygon(big, (0, 130, 170), pts, 1)
            pygame.draw.ellipse(big, (255, 214, 90), (30, hy - 27, 24, 8), 3)                 # halo
            pygame.draw.ellipse(big, (10, 40, 60), (46, hy - 4, 5, 8))                         # eye
            pygame.draw.circle(big, WHITE, (49, hy - 2), 1)
            pygame.draw.ellipse(big, (10, 40, 60), (37, hy - 3, 4, 6))
            pygame.draw.arc(big, (10, 40, 60), (44, hy + 1, 8, 6), 3.4, 5.9, 2)               # smile
            pygame.draw.circle(big, (150, 255, 255), (50, hy + 3), 2)
        else:
            pygame.draw.ellipse(big, (255, 60, 60), (46, hy - 4, 6, 5))                        # glowing red eye
            pygame.draw.circle(big, (255, 200, 200), (49, hy - 2), 1)
            pygame.draw.ellipse(big, (255, 60, 60), (37, hy - 3, 4, 4))
            pygame.draw.line(big, (60, 20, 24), (45, hy + 6), (52, hy + 5), 2)                 # grim mouth
            pygame.draw.line(big, (60, 20, 24), (44, hy - 8), (52, hy - 6), 2)                 # frown brow
            if who == "CLERK":
                pygame.draw.polygon(big, (18, 18, 22), [(31, hy - 4), (34, hy - 14), (46, hy - 14), (53, hy - 8), (46, hy - 9), (36, hy - 6)])
                pygame.draw.circle(big, (240, 240, 250), (49, hy - 2), 6, 2)                   # glasses
                pygame.draw.circle(big, (240, 240, 250), (38, hy - 1), 4, 2)
                pygame.draw.line(big, (240, 240, 250), (43, hy - 2), (45, hy - 2), 2)
            elif who == "BAILIFF":
                pygame.draw.rect(big, (22, 22, 28), (30, hy - 15, 25, 7), border_radius=2)       # flat cap
                pygame.draw.rect(big, (22, 22, 28), (46, hy - 9, 13, 3))
                pygame.draw.circle(big, (255, 210, 80), (46, hy - 12), 3)
                pygame.draw.ellipse(big, (20, 14, 14), (42, hy + 3, 12, 4))                     # moustache
            elif who == "COP":
                pygame.draw.polygon(big, (14, 16, 30), [(30, hy - 6), (32, hy - 17), (52, hy - 17), (54, hy - 6)])
                pygame.draw.rect(big, (255, 60, 70), (31, hy - 9, 22, 3))                       # red cap band
                pygame.draw.polygon(big, (14, 16, 30), [(46, hy - 8), (60, hy - 7), (46, hy - 4)])   # visor
                pygame.draw.circle(big, (255, 214, 90), (42, hy - 13), 3)
                pygame.draw.rect(big, (6, 6, 10), (36, hy - 5, 20, 6), border_radius=2)         # sunglasses
                pygame.draw.line(big, (255, 80, 80), (47, hy - 3), (53, hy - 3), 2)
        # --- front leg / front arm / held item ---
        _limb(big, legs[1], 9, C["main"], ol)
        pygame.draw.ellipse(big, C["boot"], (legs[1][2][0] - 4, legs[1][2][1] - 3, 12, 7))
        _limb(big, arms[1], 7, C["main"], ol)
        hxp, hyp = arms[1][2]
        pygame.draw.circle(big, WHITE if who == "SOUL" else C["skin"], (int(hxp), int(hyp)), 4)
        if who == "CLERK":
            pts = [(hxp - 3, hyp - 15), (hxp + 12, hyp - 13), (hxp + 10, hyp + 3), (hxp - 5, hyp + 1)]
            pygame.draw.polygon(big, (245, 245, 250), pts)
            pygame.draw.polygon(big, ol, pts, 2)
            for k in range(3):
                pygame.draw.line(big, (120, 120, 140), (hxp - 1, hyp - 11 + k * 4), (hxp + 8, hyp - 10 + k * 4), 1)
        elif who in ("BAILIFF", "COP"):
            pygame.draw.line(big, ol, (hxp, hyp), (hxp + 12, hyp - 17), 6)
            pygame.draw.line(big, (96, 64, 30) if who == "BAILIFF" else (30, 30, 36), (hxp, hyp), (hxp + 12, hyp - 17), 3)
            if who == "COP":
                pygame.draw.circle(big, (255, 70, 80), (int(hxp + 12), int(hyp - 17)), 3)
        elif pose == "dig":
            pygame.draw.circle(big, (190, 255, 255), (int(hxp + 3), int(hyp + 3)), 6)
            pygame.draw.circle(big, WHITE, (int(hxp + 3), int(hyp + 3)), 3)
        small = pygame.transform.smoothscale(big, (40, 46))
        if facing < 0:
            small = pygame.transform.flip(small, True, False)
        return small


class Sprites:
    def __init__(self):
        mono = "consolas,couriernew,dejavusansmono,monospace"
        self.f_mono = pygame.font.SysFont(mono, 20, bold=True)
        self.f_small = pygame.font.SysFont(mono, 15, bold=True)
        self.f_big = pygame.font.SysFont(mono, 34, bold=True)
        self.f_title = pygame.font.SysFont("impact,arialblack,arial", 64)
        self.f_med = pygame.font.SysFont("impact,arialblack,arial", 34)
        self._txt = {}
        self.brick = self.make_brick()
        self.steel = self.make_steel()
        self.ladder = self.make_ladder()
        self.rope = self.make_rope()
        self.bccrss = self.make_scroll()
        self.nugget = self.make_feather()
        self.jane = self.make_card()
        self.chars = CharArt()
        self.glow_player = radial(54, CYAN, 1.6)
        self.glow_gold = radial(30, GOLD, 1.8)
        self.glow_mag = radial(40, MAGENTA, 1.8)
        self.glow_red = radial(34, RED, 1.8)
        self.glow_green = radial(60, GREEN, 1.6)
        self.glyphs = {}
        for lv, col in enumerate(((0, 70, 40), (0, 120, 70), (30, 180, 100))):
            for ch in "01BCRSX$%#":
                self.glyphs[(ch, lv)] = self.f_small.render(ch, True, col)

    def text(self, font, s, color):
        key = (id(font), s, color)
        if key not in self._txt:
            if len(self._txt) > 500:
                self._txt.clear()
            self._txt[key] = font.render(s, True, color)
        return self._txt[key]

    def make_brick(self):
        s = pygame.Surface((TILE, TILE))
        s.fill((54, 54, 60))
        pygame.draw.rect(s, (30, 30, 34), (0, 0, TILE, TILE), 2)
        for y in (13, 26):
            pygame.draw.line(s, (36, 36, 40), (2, y), (TILE - 3, y), 2)
        for y, xs in ((0, (20,)), (13, (8, 32)), (26, (20,))):
            for x in xs:
                pygame.draw.line(s, (36, 36, 40), (x, y), (x, y + 13), 2)
        pygame.draw.line(s, (104, 104, 118), (2, 2), (TILE - 3, 2), 2)
        pygame.draw.line(s, (104, 104, 118), (2, 2), (2, TILE - 3), 1)
        return s

    def make_steel(self):
        s = pygame.Surface((TILE, TILE))
        s.fill((86, 92, 108))
        pygame.draw.rect(s, (40, 44, 56), (0, 0, TILE, TILE), 3)
        pygame.draw.rect(s, (130, 138, 158), (5, 5, TILE - 10, TILE - 10), 1)
        for x, y in ((8, 8), (TILE - 8, 8), (8, TILE - 8), (TILE - 8, TILE - 8)):
            pygame.draw.circle(s, (170, 176, 196), (x, y), 3)
            pygame.draw.circle(s, (40, 44, 56), (x, y), 3, 1)
        return s

    def make_ladder(self):
        s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        for x in (9, TILE - 10):
            pygame.draw.line(s, (232, 190, 84), (x, 0), (x, TILE), 4)
            pygame.draw.line(s, (255, 230, 150), (x - 1, 0), (x - 1, TILE), 1)
        for y in range(5, TILE, 10):
            pygame.draw.line(s, (180, 140, 56), (9, y), (TILE - 10, y), 3)
        return s

    def make_rope(self):
        s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        pts = [(x, 9 + int(3 * math.sin(x / 5.0))) for x in range(0, TILE + 1, 4)]
        pygame.draw.lines(s, (120, 96, 60), False, [(x, y + 1) for x, y in pts], 5)
        pygame.draw.lines(s, (214, 180, 120), False, pts, 3)
        return s

    def make_scroll(self):
        s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        pygame.draw.rect(s, (255, 226, 90), (10, 8, 20, 24), border_radius=3)
        pygame.draw.rect(s, (160, 120, 20), (10, 8, 20, 24), 2, border_radius=3)
        for y in (13, 18, 23):
            pygame.draw.line(s, (130, 96, 20), (14, y), (26, y), 2)
        pygame.draw.ellipse(s, (255, 190, 60), (6, 5, 28, 7))
        pygame.draw.ellipse(s, (160, 120, 20), (6, 5, 28, 7), 2)
        pygame.draw.ellipse(s, (255, 190, 60), (6, 28, 28, 7))
        pygame.draw.ellipse(s, (160, 120, 20), (6, 28, 28, 7), 2)
        return s

    def make_feather(self):
        s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        pygame.draw.polygon(s, (255, 214, 90), [(20, 5), (28, 14), (26, 28), (20, 35), (14, 28), (12, 14)])
        pygame.draw.polygon(s, (255, 250, 200), [(20, 8), (25, 15), (22, 26), (20, 30)])
        pygame.draw.line(s, (170, 120, 20), (20, 6), (20, 36), 2)
        return s

    def make_card(self):
        s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        pygame.draw.rect(s, (255, 70, 225), (5, 8, 30, 24), border_radius=4)
        pygame.draw.rect(s, (255, 235, 130), (5, 8, 30, 24), 2, border_radius=4)
        pygame.draw.circle(s, (255, 235, 130), (14, 17), 4)
        pygame.draw.rect(s, (255, 235, 130), (10, 22, 9, 6), border_radius=2)
        for y in (15, 20, 25):
            pygame.draw.line(s, (255, 235, 130), (22, y), (32, y), 2)
        return s


# ---------------------------------------------------------------------------
# GAME
# ---------------------------------------------------------------------------
DIRKEYS = {"left": (pygame.K_LEFT, pygame.K_a), "right": (pygame.K_RIGHT, pygame.K_d),
           "up": (pygame.K_UP, pygame.K_w), "down": (pygame.K_DOWN, pygame.K_s)}


class Game:
    def __init__(self, screen):
        self.screen = screen
        self.clock = pygame.time.Clock()
        self.spr = Sprites()
        self.sfx = Sfx()
        self.high = self.load_high()
        self.state = "TITLE"            # TITLE PLAY DEAD LEVELDONE GAMEOVER WIN PAUSE
        self.time = 0.0
        self.t_state = 0.0
        self.level_idx = 0
        self.score = 0
        self.lives = START_LIVES
        self.order = []
        self.parts = []
        self.texts = []
        self.msg = ["", 0.0]
        self.link_rect = pygame.Rect(0, 0, 1, 1)
        rng = random.Random(4)
        self.rain = [dict(x=rng.randrange(0, W, 20), y=rng.uniform(-400, H), v=rng.uniform(40, 130),
                          chars=[rng.choice("01BCRSX$%#") for _ in range(14)]) for _ in range(46)]
        self.new_run()
        self.state = "TITLE"

    # ----- persistence -----
    def load_high(self):
        try:
            with open(SAVE_PATH, "r", encoding="utf-8") as f:
                return int(json.load(f).get("high", 0))
        except (OSError, ValueError, AttributeError):
            return 0

    def save_high(self):
        try:
            with open(SAVE_PATH, "w", encoding="utf-8") as f:
                json.dump({"high": self.high}, f)
        except OSError:
            pass

    # ----- run / level setup -----
    def new_run(self):
        self.level_idx = 0
        self.score = 0
        self.lives = START_LIVES
        self.load_level()

    def load_level(self):
        self.level = Level(LEVEL_ART[self.level_idx])
        lvl = self.level
        self.player = Player(*lvl.player_spawn)
        wake0, step = lvl.wake
        self.enemies = [Enemy(x, y, i, lvl.enemy_speed, wake0 + i * step) for i, (x, y) in enumerate(lvl.enemy_spawns)]
        self.parts, self.texts = [], []
        self.level_time = 0.0
        self.invuln = 1.2
        self.collected_nuggets = 0
        self.jane_found = False
        self.death_reason = ""
        self.order = []
        self.set_msg(f"{lvl.name}:  collect every BCCRSS document - then reach the EXIT", 4.0)
        self.hint = TRUTH_HINTS[(self.level_idx * 2 + self.lives) % len(TRUTH_HINTS)]

    def set_msg(self, text, secs=3.0):
        self.msg = [text, secs]

    def enemy_cells(self, exclude=None):
        return {e.cell() for e in self.enemies if e.alive and e is not exclude}

    # ----- input -----
    def wanted_dirs(self):
        keys = pygame.key.get_pressed()
        held = [d for d, ks in DIRKEYS.items() if any(keys[k] for k in ks)]
        self.order = [d for d in self.order if d in held] + [d for d in held if d not in self.order]
        return list(reversed(self.order))

    def on_key(self, key):
        K = pygame
        if key == K.K_F11:
            pygame.display.toggle_fullscreen()
        elif key == K.K_m:
            self.sfx.toggle_music()
        elif key == K.K_n:
            self.sfx.toggle_sound()
        if self.state == "TITLE":
            if key in (K.K_RETURN, K.K_SPACE):
                self.start_run()
            elif key == K.K_ESCAPE:
                self.quit()
        elif self.state == "PLAY":
            if key in (K.K_z, K.K_q):
                self.player.request_dig(-1)
            elif key in (K.K_x, K.K_e):
                self.player.request_dig(1)
            elif key == K.K_SPACE:
                self.player.request_dig(self.player.facing)
            elif key in (K.K_p, K.K_ESCAPE):
                self.state = "PAUSE"
            elif key == K.K_r:
                self.kill_player("RESTARTED", free=True)
        elif self.state == "PAUSE":
            if key in (K.K_p, K.K_ESCAPE, K.K_RETURN, K.K_SPACE):
                self.state = "PLAY"
            elif key == K.K_q:
                self.quit()
        elif self.state in ("LEVELDONE", "GAMEOVER", "WIN"):
            if key in (K.K_RETURN, K.K_SPACE) and self.t_state > 0.8:
                self.advance()
            elif key == K.K_ESCAPE:
                self.quit()

    def on_click(self, pos):
        if self.link_rect.collidepoint(pos):
            try:
                webbrowser.open(LINK_URL)
            except Exception:
                pass
            return
        if self.state == "TITLE":
            self.start_run()
        elif self.state == "PAUSE":
            self.state = "PLAY"
        elif self.state in ("LEVELDONE", "GAMEOVER", "WIN") and self.t_state > 0.8:
            self.advance()

    def quit(self):
        pygame.quit()
        sys.exit()

    def to_state(self, st):
        self.state = st
        self.t_state = 0.0

    def start_run(self):
        self.new_run()
        self.to_state("PLAY")
        self.sfx.play("click")

    def advance(self):
        if self.state == "LEVELDONE":
            self.level_idx += 1
            self.load_level()
            self.to_state("PLAY")
        elif self.state in ("GAMEOVER", "WIN"):
            self.new_run()
            self.to_state("PLAY")
        self.sfx.play("click")

    # ----- events from the world -----
    def burst(self, x, y, color, n=10, speed=120):
        for _ in range(n):
            a = random.uniform(0, math.tau)
            sp = random.uniform(30, speed)
            self.parts.append([x, y, math.cos(a) * sp, math.sin(a) * sp - 20, random.uniform(0.3, 0.8), color])
        del self.parts[:-300]

    def float_text(self, text, tx, ty, color=GOLD):
        self.texts.append([text, tx * TILE + TILE // 2, HUD_TOP + ty * TILE, 1.3, color])

    def add_score(self, pts):
        self.score += pts
        if self.score > self.high:
            self.high = self.score

    def player_arrived(self):
        p, lvl = self.player, self.level
        pos = (p.tx, p.ty)
        if pos in lvl.bccrss:
            lvl.bccrss.discard(pos)
            self.add_score(PTS_BCCRSS)
            self.sfx.play("collect")
            self.burst(pos[0] * TILE + 20, HUD_TOP + pos[1] * TILE + 20, GOLD, 12)
            self.float_text(f"+{PTS_BCCRSS}", pos[0], pos[1] - 0.4)
            if not lvl.bccrss and not lvl.exit_open:
                lvl.exit_open = True
                self.sfx.play("exit")
                self.set_msg("ALL BCCRSS COLLECTED  -  THE EXIT IS OPEN!", 4.5)
                ex, ey = lvl.exit_pos
                self.burst(ex * TILE + 20, HUD_TOP + ey * TILE + 20, GREEN, 30, 200)
        if pos in lvl.nuggets:
            lvl.nuggets.discard(pos)
            self.collected_nuggets += 1
            self.add_score(PTS_NUGGET)
            self.sfx.play("nugget")
            self.burst(pos[0] * TILE + 20, HUD_TOP + pos[1] * TILE + 20, (255, 250, 200), 14)
            self.float_text(f"TRUTH NUGGET +{PTS_NUGGET}", pos[0], pos[1] - 0.4, (255, 250, 200))
        if lvl.jane == pos and not self.jane_found:
            self.jane_found = True
            self.add_score(PTS_JANE)
            self.lives += 1
            self.sfx.play("jane")
            self.burst(pos[0] * TILE + 20, HUD_TOP + pos[1] * TILE + 20, MAGENTA, 40, 220)
            self.float_text(f"JANE DOE-755 FOUND!  +{PTS_JANE}  +1 LIFE", pos[0], pos[1] - 0.6, MAGENTA)
            self.set_msg("JANE DOE-755 FOUND!  +1 LIFE  -  the hole stays open while you climb out", 5.0)
        if lvl.terr(*pos) == EXIT and lvl.exit_open:
            self.level_complete()

    def pocket_occupied(self, h):
        """True while you are in the hole (or the pocket below it) - a hole never refills on top of you."""
        px, py = self.player.cell()
        if not self.player.alive or px != h.x or py < h.y:
            return False
        return all(not self.level.solid(h.x, yy) for yy in range(h.y + 1, py + 1))

    def on_hole_open(self, h):
        self.sfx.play("open")
        self.burst(h.x * TILE + 20, HUD_TOP + h.y * TILE + 20, (190, 190, 205), 12)

    def on_hole_close(self, h):
        pos = (h.x, h.y)
        if self.player.alive and self.player.cell() == pos:
            self.kill_player("CRUSHED IN YOUR OWN HOLE")
        for e in self.enemies:
            if e.alive and e.cell() == pos:
                self.add_score(PTS_CRUSH)
                self.float_text(f"AGENT DESTROYED +{PTS_CRUSH}", h.x, h.y - 1, RED)
                self.burst(h.x * TILE + 20, HUD_TOP + h.y * TILE + 20, RED, 24, 180)
                self.sfx.play("crush")
                e.alive = False
                e.trapped = False
                e.moving = False
                e.respawn_t = RESPAWN_TIME

    def on_trapped(self, e):
        self.add_score(PTS_TRAP)
        self.sfx.play("trap")
        self.float_text(f"TRAPPED +{PTS_TRAP}", e.tx, e.ty - 1, (255, 150, 150))

    def respawn_enemy(self, e):
        """Bring a destroyed agent back far away from you and from the other agents."""
        px, py = self.player.cell()
        others = [o.cell() for o in self.enemies if o.alive and o is not e]

        def score(sp):
            d = min([wdist(sp[0], px) + abs(sp[1] - py)] + [wdist(sp[0], o[0]) + abs(sp[1] - o[1]) for o in others])
            return d
        spots = sorted(self.level.enemy_spawns, key=score, reverse=True)
        x, y = spots[0]
        e.tx, e.ty, e.nx, e.ny = x, y, x, y
        e.moving, e.alive, e.trapped, e.grace = False, True, False, 1.5
        self.burst(x * TILE + 20, HUD_TOP + y * TILE + 20, RED, 16)

    def kill_player(self, reason, free=False):
        if self.state != "PLAY" or not self.player.alive:
            return
        self.player.alive = False
        self.death_reason = reason
        px, py = self.player.x, self.player.y
        self.burst(px * TILE + 20, HUD_TOP + py * TILE + 20, CYAN, 40, 240)
        self.sfx.play("death")
        self.free_restart = free
        self.to_state("DEAD")

    def level_complete(self):
        if self.state != "PLAY":
            return
        self.time_bonus = max(0, int(150 - self.level_time)) * 10
        self.level_bonus = 500 + self.time_bonus
        self.add_score(self.level_bonus)
        self.save_high()
        last = self.level_idx >= len(LEVEL_ART) - 1
        self.sfx.play("win" if last else "exit")
        self.to_state("WIN" if last else "LEVELDONE")

    # ----- update -----
    def update(self, dt):
        self.t_state += dt
        self.time += dt
        for r in self.rain:
            r["y"] += r["v"] * dt
            if r["y"] - 14 * 15 > H:
                r["y"] = random.uniform(-200, 0)
        for pt in self.parts[:]:
            pt[0] += pt[2] * dt
            pt[1] += pt[3] * dt
            pt[3] += 200 * dt
            pt[4] -= dt
            if pt[4] <= 0:
                self.parts.remove(pt)
        for tx in self.texts[:]:
            tx[3] -= dt
            tx[2] -= 26 * dt
            if tx[3] <= 0:
                self.texts.remove(tx)
        if self.msg[1] > 0:
            self.msg[1] -= dt
        if self.state == "PLAY":
            self.update_play(dt)
        elif self.state == "DEAD":
            if self.t_state > 1.5:
                if not getattr(self, "free_restart", False):
                    self.lives -= 1
                if self.lives <= 0:
                    self.save_high()
                    self.sfx.play("lose")
                    self.to_state("GAMEOVER")
                else:
                    self.load_level()
                    self.to_state("PLAY")

    def update_play(self, dt):
        lvl = self.level
        self.level_time += dt
        self.invuln = max(0.0, self.invuln - dt)
        lvl.update_holes(dt, self)
        lvl.heads = {e.cell() for e in self.enemies if e.alive and e.trapped}
        self.player.update(dt, self)
        for e in self.enemies:
            e.update(dt, self)
        lvl.heads = {e.cell() for e in self.enemies if e.alive and e.trapped}
        # agents catch you
        if self.state == "PLAY" and self.player.alive and self.invuln <= 0:
            px, py = self.player.x, self.player.y
            for e in self.enemies:
                dxw = (e.x - px + COLS / 2) % COLS - COLS / 2
                if not e.harmless() and abs(dxw) < 0.62 and abs(e.y - py) < 0.72:
                    self.kill_player("CAUGHT BY A SYSTEM AGENT")
                    break

    # ----- drawing -----
    def sxy(self, x, y):
        return x * TILE, HUD_TOP + y * TILE

    def draw_rain(self, s):
        for r in self.rain:
            for i, ch in enumerate(r["chars"]):
                y = r["y"] - i * 15
                if -15 < y < H:
                    lv = 2 if i == 0 else (1 if i < 4 else 0)
                    s.blit(self.spr.glyphs[(ch, lv)], (r["x"], y))

    def draw_board(self, s):
        sp, lvl = self.spr, self.level
        for y in range(ROWS):
            for x in range(COLS):
                t = lvl.tile[y][x]
                px, py = x * TILE, HUD_TOP + y * TILE
                if t == BRICK:
                    h = lvl.holes.get((x, y))
                    if h is None:
                        s.blit(sp.brick, (px, py))
                    else:
                        left = OPEN_TIME - h.t
                        ghost = sp.brick.copy()
                        a = 70 if left > 1.4 else int(70 + 150 * (1 - left / 1.4))
                        if left <= 1.4 and int(self.time * 12) % 2:
                            a = 200
                        ghost.set_alpha(a)
                        pygame.draw.rect(s, (8, 10, 14), (px, py, TILE, TILE))
                        s.blit(ghost, (px, py))
                        pygame.draw.rect(s, (20, 200, 235), (px, py, TILE, TILE), 1)
                elif t == STEEL:
                    s.blit(sp.steel, (px, py))
                elif t == LADDER:
                    s.blit(sp.ladder, (px, py))
                elif t == ROPE:
                    s.blit(sp.rope, (px, py))
                elif t == EXIT:
                    self.draw_exit(s, px, py)
        # collectibles
        bob = math.sin(self.time * 4) * 2
        for (x, y) in lvl.bccrss:
            px, py = x * TILE, HUD_TOP + y * TILE
            s.blit(sp.glow_gold, (px + 20 - 30, py + 20 - 30))
            s.blit(sp.bccrss, (px, py + bob))
        for (x, y) in lvl.nuggets:
            px, py = x * TILE, HUD_TOP + y * TILE
            s.blit(sp.glow_gold, (px + 20 - 30, py + 20 - 30))
            s.blit(sp.nugget, (px, py - bob))
        if lvl.jane and not self.jane_found:
            px, py = lvl.jane[0] * TILE, HUD_TOP + lvl.jane[1] * TILE
            pulse = 0.7 + 0.3 * math.sin(self.time * 5)
            g = sp.glow_mag.copy()
            g.set_alpha(int(255 * pulse))
            s.blit(g, (px + 20 - 40, py + 20 - 40))
            s.blit(sp.jane, (px, py + bob))

    def draw_exit(self, s, px, py):
        lvl = self.level
        door = pygame.Rect(px + 4, py + 2, TILE - 8, TILE - 2)
        if lvl.exit_open:
            pulse = 0.6 + 0.4 * math.sin(self.time * 6)
            g = self.spr.glow_green.copy()
            g.set_alpha(int(255 * pulse))
            s.blit(g, (px + 20 - 60, py + 20 - 60))
            pygame.draw.rect(s, (10, 70, 40), door, border_radius=4)
            pygame.draw.rect(s, GREEN, door, 3, border_radius=4)
            t = self.spr.text(self.spr.f_small, "EXIT", GREEN)
            s.blit(t, t.get_rect(center=(px + 20, py + 20)))
        else:
            pygame.draw.rect(s, (60, 14, 20), door, border_radius=4)
            pygame.draw.rect(s, (170, 40, 50), door, 3, border_radius=4)
            pygame.draw.rect(s, (210, 190, 90), (px + 12, py + 18, 16, 13), border_radius=2)
            pygame.draw.arc(s, (210, 190, 90), (px + 14, py + 8, 12, 14), 0, math.pi, 3)

    def blit_wrap(self, s, img, x, y):
        """Blit something that may be crossing the left/right screen edge."""
        s.blit(img, (x, y))
        if x < 0:
            s.blit(img, (x + W, y))
        elif x + img.get_width() > W:
            s.blit(img, (x - W, y))

    def player_pose(self):
        p, lvl = self.player, self.level
        if p.busy > 0:
            return "dig", int(p.anim * 8)
        if p.moving:
            if p.ny != p.ty:
                if lvl.terr(p.tx, p.ty) == LADDER or lvl.terr(p.nx, p.ny) == LADDER or lvl.is_hole(p.tx, p.ty) \
                        or lvl.is_hole(p.nx, p.ny):
                    return "climb", int(p.anim * 12)
                return "fall", 0
            if lvl.terr(p.tx, p.ty) == ROPE:
                return "rope", int(p.anim * 10)
            return "walk", int(p.anim * 11)
        t = lvl.terr(p.tx, p.ty)
        if t == LADDER and not lvl.supports(p.tx, p.ty + 1):
            return "climb", 2
        if t == ROPE:
            return "rope", 0
        return "idle", int(p.anim * 3)

    def enemy_pose(self, e):
        lvl = self.level
        if e.trapped:
            return "trap", int(e.anim * 9)
        if e.moving:
            if e.ny != e.ty:
                if lvl.terr(e.tx, e.ty) == LADDER or lvl.terr(e.nx, e.ny) == LADDER or lvl.is_hole(e.tx, e.ty):
                    return "climb", int(e.anim * 11)
                return "fall", 0
            if lvl.terr(e.tx, e.ty) == ROPE:
                return "rope", int(e.anim * 9)
            return "walk", int(e.anim * 9)
        t = lvl.terr(e.tx, e.ty)
        if t == LADDER and not lvl.supports(e.tx, e.ty + 1):
            return "climb", 2
        return ("rope", 0) if t == ROPE else ("idle", int(e.anim * 3))

    def draw_player(self, s):
        p = self.player
        x, y = p.x * TILE, HUD_TOP + p.y * TILE
        pulse = 0.8 + 0.2 * math.sin(self.time * 6)
        g = self.spr.glow_player.copy()
        g.set_alpha(int(210 * pulse))
        self.blit_wrap(s, g, x + 20 - 54, y + 22 - 54)
        pose, f = self.player_pose()
        img = self.spr.chars.get("SOUL", pose, f, p.facing)
        self.blit_wrap(s, img, x, y - 3)
        if p.busy > 0:                                          # dig sparks
            ax = x + 20 + p.facing * 22
            pygame.draw.circle(s, (190, 255, 255), (int(ax), int(y + 40)), 4)

    def draw_enemy(self, s, e):
        if not e.alive:
            return
        x, y = e.x * TILE, HUD_TOP + e.y * TILE
        if e.dormant:                                           # still asleep: a faint warning shimmer
            img = self.spr.chars.get(e.kind, "idle", 0, 1).copy()
            img.set_alpha(60 + int(30 * math.sin(self.time * 5)))
            self.blit_wrap(s, img, x, y - 3)
            pygame.draw.circle(s, (120, 20, 30), (int(x + 20), int(y + 20)), int(16 + 4 * math.sin(self.time * 5)), 1)
            return
        if e.grace > 0 and int(self.time * 14) % 2:
            return
        self.blit_wrap(s, self.spr.glow_red, x + 20 - 34, y + 22 - 34)
        pose, f = self.enemy_pose(e)
        img = self.spr.chars.get(e.kind, pose, f, e.facing)
        self.blit_wrap(s, img, x, y - 3)
        if e.trapped:
            t = self.spr.text(self.spr.f_small, f"{max(0, int(e.trap_t) + 1)}", (255, 220, 220))
            s.blit(t, t.get_rect(center=(int(x + 20), int(y - 8))))

    def draw_hud(self, s):
        sp, lvl = self.spr, self.level
        pygame.draw.rect(s, (8, 10, 14), (0, 0, W, HUD_TOP))
        pygame.draw.line(s, (30, 200, 120), (0, HUD_TOP - 1), (W, HUD_TOP - 1), 2)
        t = outlined_text(sp.f_big, HUD_LEFT_TEXT, GOLD, (90, 50, 0))
        s.blit(t, (14, (HUD_TOP - t.get_height()) // 2))
        mid = sp.text(sp.f_mono, f"LEVEL {self.level_idx + 1}/{len(LEVEL_ART)}: {lvl.name}", (180, 255, 210))
        s.blit(mid, mid.get_rect(midleft=(340, HUD_TOP // 2)))
        line1 = sp.text(sp.f_mono, f"SCORE {self.score:06d}    LIVES {self.lives}", WHITE)
        s.blit(line1, line1.get_rect(midright=(W - 14, 15)))
        line2 = sp.text(sp.f_small, f"BCCRSS LEFT {len(lvl.bccrss)}     TRUTH NUGGETS {self.collected_nuggets}/{lvl.total_nuggets}"
                        f"     BEST {self.high:,}", (170, 255, 200) if lvl.bccrss else GREEN)
        s.blit(line2, line2.get_rect(midright=(W - 14, 36)))
        # bottom bar
        by = HUD_TOP + ROWS * TILE
        pygame.draw.rect(s, (8, 10, 14), (0, by, W, HUD_BOT))
        pygame.draw.line(s, (30, 200, 120), (0, by), (W, by), 2)
        hover = self.link_rect.collidepoint(pygame.mouse.get_pos())
        col = WHITE if hover else CYAN
        t = sp.f_mono.render(LINK_URL, True, col)
        r = t.get_rect(center=(W // 2, by + HUD_BOT // 2))
        s.blit(t, r)
        pygame.draw.line(s, col, (r.left, r.bottom), (r.right, r.bottom), 1)
        self.link_rect = r.inflate(14, 8)
        hint = sp.text(sp.f_small, "Z/X dig   P pause   R restart", (110, 140, 125))
        s.blit(hint, hint.get_rect(midleft=(12, by + HUD_BOT // 2)))
        if self.msg[1] > 0 and self.msg[0]:
            m = outlined_text(sp.f_mono, self.msg[0], WHITE, BLACK)
            m.set_alpha(int(255 * min(1.0, self.msg[1] / 0.6)))
            s.blit(m, m.get_rect(center=(W // 2, HUD_TOP + 22)))

    def draw_play(self, s):
        s.fill((10, 12, 16))
        self.draw_rain(s)
        dim = pygame.Surface((W, H), pygame.SRCALPHA)
        dim.fill((6, 8, 12, 110))
        s.blit(dim, (0, 0))
        pygame.draw.rect(s, (14, 20, 24), (0, HUD_TOP, W, ROWS * TILE), 0) if False else None
        self.draw_board(s)
        for e in self.enemies:
            self.draw_enemy(s, e)
        if self.player.alive:
            self.draw_player(s)
        for x, y, vx, vy, life, col in self.parts:
            pygame.draw.circle(s, col, (int(x), int(y)), max(1, int(life * 5)))
        for text, x, y, life, col in self.texts:
            img = outlined_text(self.spr.f_small, text, col, BLACK)
            img.set_alpha(int(255 * min(1.0, life / 0.5)))
            s.blit(img, img.get_rect(center=(int(x), int(y))))
        self.draw_hud(s)
        if self.state == "DEAD":
            ov = pygame.Surface((W, H), pygame.SRCALPHA)
            ov.fill((90, 0, 10, int(120 * min(1.0, self.t_state / 0.6))))
            s.blit(ov, (0, 0))
            t = outlined_text(self.spr.f_med, self.death_reason, RED, BLACK, 3)
            s.blit(t, t.get_rect(center=(W // 2, H // 2)))
        if self.level_time < 3.5 and self.state == "PLAY":
            a = int(255 * min(1.0, (3.5 - self.level_time)))
            t = outlined_text(self.spr.f_med, f"LEVEL {self.level_idx + 1}:  {self.level.name}", GOLD, (80, 40, 0), 3)
            t.set_alpha(a)
            s.blit(t, t.get_rect(center=(W // 2, H // 2 - 40)))
            h = self.spr.text(self.spr.f_mono, "TRUTH HINT:  " + self.level.hint, (200, 255, 220))
            h = h.copy()
            h.set_alpha(a)
            s.blit(h, h.get_rect(center=(W // 2, H // 2 + 10)))

    def draw_panel_screen(self, s, title, tcol, lines, prompt):
        s.fill((8, 10, 14))
        self.draw_rain(s)
        dim = pygame.Surface((W, H), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 150))
        s.blit(dim, (0, 0))
        t = outlined_text(self.spr.f_title, title, tcol, BLACK, 4)
        s.blit(t, t.get_rect(center=(W // 2, 150)))
        for i, (txt, col) in enumerate(lines):
            img = self.spr.text(self.spr.f_mono, txt, col)
            s.blit(img, img.get_rect(center=(W // 2, 250 + i * 36)))
        if self.t_state > 0.8 and int(self.time * 2) % 2 == 0:
            p = self.spr.text(self.spr.f_mono, prompt, WHITE)
            s.blit(p, p.get_rect(center=(W // 2, 520)))
        head = outlined_text(self.spr.f_big, HUD_LEFT_TEXT, GOLD, (90, 50, 0))
        s.blit(head, head.get_rect(center=(W // 2, 600)))
        hover = self.link_rect.collidepoint(pygame.mouse.get_pos())
        col = WHITE if hover else CYAN
        t = self.spr.f_mono.render(LINK_URL, True, col)
        r = t.get_rect(center=(W // 2, 650))
        s.blit(t, r)
        pygame.draw.line(s, col, (r.left, r.bottom), (r.right, r.bottom), 1)
        self.link_rect = r.inflate(14, 8)

    def draw_title(self, s):
        s.fill((8, 10, 14))
        self.draw_rain(s)
        dim = pygame.Surface((W, H), pygame.SRCALPHA)
        dim.fill((0, 0, 0, 120))
        s.blit(dim, (0, 0))
        t1 = outlined_text(self.spr.f_title, "ESCAPE THE SYSTEM", CYAN, (0, 60, 70), 4)
        s.blit(t1, t1.get_rect(center=(W // 2, 110)))
        t2 = outlined_text(self.spr.f_med, "A LEGAL NAME FRAUD PUZZLE-PLATFORMER", GOLD, (80, 40, 0), 3)
        s.blit(t2, t2.get_rect(center=(W // 2, 170)))
        story = ["You are a living soul. The System Agents - clerks, bailiffs and cops - hunt you.",
                 "Collect every BCCRSS document to unlock the EXIT. Dig holes to trap the agents.",
                 "Grab Truth Nuggets for points, and find the hidden JANE DOE-755 card for a bonus life."]
        for i, ln in enumerate(story):
            img = self.spr.text(self.spr.f_mono, ln, (190, 255, 215))
            s.blit(img, img.get_rect(center=(W // 2, 235 + i * 28)))
        # legend with the real sprites
        items = [(self.spr.bccrss, "BCCRSS (collect all)"), (self.spr.nugget, "Truth nugget"),
                 (self.spr.jane, "JANE DOE-755"), (self.spr.steel, "Steel (no digging)")]
        for i, (img, label) in enumerate(items):
            x = 170 + i * 220
            s.blit(img, (x, 345))
            s.blit(self.spr.text(self.spr.f_small, label, (200, 220, 210)), (x + 42, 357))
        ctrl = ["LEFT / RIGHT / UP / DOWN (or WASD)  move and climb       Z / X (or Q / E)  dig left / right",
                "SPACE  dig the way you face      P  pause      R  restart level      M / N  music / sound"]
        for i, ln in enumerate(ctrl):
            img = self.spr.text(self.spr.f_small, ln, (170, 200, 185))
            s.blit(img, img.get_rect(center=(W // 2, 420 + i * 24)))
        if int(self.time * 2) % 2 == 0:
            p = outlined_text(self.spr.f_med, "PRESS ENTER OR CLICK TO START", WHITE, BLACK, 2)
            s.blit(p, p.get_rect(center=(W // 2, 505)))
        s.blit(self.spr.text(self.spr.f_small, f"BEST SCORE {self.high:,}", (160, 200, 180)),
               self.spr.text(self.spr.f_small, f"BEST SCORE {self.high:,}", (0, 0, 0)).get_rect(center=(W // 2, 545)))
        head = outlined_text(self.spr.f_big, HUD_LEFT_TEXT, GOLD, (90, 50, 0))
        s.blit(head, head.get_rect(center=(W // 2, 600)))
        hover = self.link_rect.collidepoint(pygame.mouse.get_pos())
        col = WHITE if hover else CYAN
        t = self.spr.f_mono.render(LINK_URL, True, col)
        r = t.get_rect(center=(W // 2, 650))
        s.blit(t, r)
        pygame.draw.line(s, col, (r.left, r.bottom), (r.right, r.bottom), 1)
        self.link_rect = r.inflate(14, 8)

    def draw(self):
        s = self.screen
        if self.state == "TITLE":
            self.draw_title(s)
        elif self.state in ("PLAY", "DEAD", "PAUSE"):
            self.draw_play(s)
            if self.state == "PAUSE":
                dim = pygame.Surface((W, H), pygame.SRCALPHA)
                dim.fill((0, 0, 0, 170))
                s.blit(dim, (0, 0))
                t = outlined_text(self.spr.f_title, "PAUSED", GOLD, BLACK, 4)
                s.blit(t, t.get_rect(center=(W // 2, 280)))
                for i, txt in enumerate(["P / ESC / ENTER  resume", "Q  quit"]):
                    img = self.spr.text(self.spr.f_mono, txt, WHITE)
                    s.blit(img, img.get_rect(center=(W // 2, 360 + i * 34)))
        elif self.state == "LEVELDONE":
            lvl = self.level
            self.draw_panel_screen(s, "LEVEL COMPLETE", GREEN, [
                (f"{lvl.name} - ESCAPED!", (200, 255, 220)),
                (f"TIME BONUS +{self.time_bonus}     LEVEL BONUS +{self.level_bonus}", WHITE),
                (f"TRUTH NUGGETS {self.collected_nuggets}/{lvl.total_nuggets}     "
                 f"JANE DOE-755 {'FOUND' if self.jane_found else 'NOT FOUND'}", MAGENTA if self.jane_found else (150, 150, 160)),
                (f"SCORE {self.score:,}    LIVES {self.lives}", GOLD),
                ("TRUTH HINT:  " + TRUTH_HINTS[(self.level_idx + 3) % len(TRUTH_HINTS)], (200, 255, 220)),
            ], f"PRESS ENTER / CLICK  -  LEVEL {self.level_idx + 2}")
        elif self.state == "GAMEOVER":
            self.draw_panel_screen(s, "GAME OVER", RED, [
                ("THE SYSTEM CAUGHT YOU", (255, 160, 160)),
                (f"YOU REACHED LEVEL {self.level_idx + 1}:  {self.level.name}", WHITE),
                (f"SCORE {self.score:,}      BEST {self.high:,}", GOLD),
                ("TRUTH HINT:  " + TRUTH_HINTS[(self.level_idx + 1) % len(TRUTH_HINTS)], (200, 255, 220)),
            ], "PRESS ENTER / CLICK TO TRY AGAIN      ESC = QUIT")
        elif self.state == "WIN":
            self.draw_panel_screen(s, "YOU ESCAPED THE SYSTEM!", GREEN, [
                ("EVERY LEVEL COMPLETE - BABYLON IS FALLEN", (200, 255, 220)),
                (f"FINAL SCORE {self.score:,}      BEST {self.high:,}", GOLD),
                ("Judge Bows.", WHITE),
                ("TRUTH HINT:  " + TRUTH_HINTS[(self.level_idx + 3) % len(TRUTH_HINTS)], (200, 255, 220)),
            ], "PRESS ENTER / CLICK TO PLAY AGAIN      ESC = QUIT")
        pygame.display.flip()

    # ----- main loop -----
    def run(self):
        while True:
            dt = min(self.clock.tick(FPS) / 1000.0, 0.05)
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    self.quit()
                elif e.type == pygame.KEYDOWN:
                    self.on_key(e.key)
                elif e.type == pygame.MOUSEBUTTONUP and e.button == 1:
                    self.on_click(e.pos)
            self.sfx.poll()
            self.update(dt)
            self.draw()


def outlined_text(font, text, fill, outline, thick=2):
    base = font.render(text, True, fill)
    w, h = base.get_size()
    surf = pygame.Surface((w + 2 * thick, h + 2 * thick), pygame.SRCALPHA)
    o = font.render(text, True, outline)
    for a in range(0, 360, 45):
        surf.blit(o, (thick + int(round(math.cos(math.radians(a)) * thick)),
                      thick + int(round(math.sin(math.radians(a)) * thick))))
    surf.blit(base, (thick, thick))
    return surf


def main():
    pygame.mixer.pre_init(RATE, -16, 1, 512)
    pygame.init()
    pygame.display.set_caption(TITLE + "  -  Legal Name Fraud Truth Channel")
    try:
        screen = pygame.display.set_mode((W, H), pygame.SCALED | pygame.RESIZABLE)
    except pygame.error:
        screen = pygame.display.set_mode((W, H))
    Game(screen).run()


if __name__ == "__main__":
    main()
