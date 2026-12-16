"""
Draw the bridge table using logical points independent of the window size.
"""

from collections.abc import Sequence
from functools import lru_cache
from math import cos, pi, sin
from pathlib import Path

import pygame as pg
import pygame.freetype as ft

from . import NORTH, SEATS, SOUTH, STRAINS, Board

ASSET_DIRECTORY = Path(__file__).parent
SCALE = 3
Colour = tuple[int, int, int]
BLACK, RED, WHITE = (22, 19, 18), (174, 18, 32), (255, 255, 255)
GREEN = (10, 110, 66)
TABLE_DECORATIONS = False  # Textured felt, borders and compass rose
SIDE_DECORATIONS = False   # Portraits beside the table
SUIT_INK = dict(S=BLACK, C=BLACK, H=RED, D=RED)
PAPER = (540, 1000)
TITLE = "A Fistful of Finesses"


def px(points: float) -> int:
    return round(SCALE * points)


def xy(x: float, y: float) -> tuple[int, int]:
    return px(x), px(y)


def rect(x: float, y: float, w: float, h: float) -> pg.Rect:
    return pg.Rect(px(x), px(y), px(w), px(h))


@lru_cache(maxsize=3)
def font(italic: bool) -> ft.Font:
    face = "Italic" if italic else "Regular"
    return ft.Font(str(ASSET_DIRECTORY / f"EBGaramond12-{face}.ttf"))


@lru_cache(maxsize=512)
def lettering(text: str, size: float, colour: Colour, italic: bool, bold: bool) -> tuple[pg.Surface, int]:
    face = font(italic)
    face.strength = .028
    style = ft.STYLE_STRONG if bold else ft.STYLE_NORMAL
    image, bounds = face.render(text, colour, size=px(size), style=style)
    # FreeType reports the distance from the baseline to the top of the bitmap.
    return image, bounds.y


@lru_cache(maxsize=64)
def baseline_offset(size: float, caps: bool = False) -> int:
    """
    Return the pixel offset from the row centre to the shared text baseline.
    """
    face = font(False)
    if caps:
        return round(face.get_rect("H", size=px(size)).y / 2)
    return round((face.get_sized_ascender(px(size)) + face.get_sized_descender(px(size))) / 2)


def pip(surf: pg.Surface, suit: str, x: float, y: float, size: float, colour: Colour | None = None) -> None:
    colour = colour or SUIT_INK[suit]

    def point(a, b):
        return xy(x + a * size, y + b * size)

    def shape(points):
        pg.draw.polygon(surf, colour, [point(a, b) for a, b in points])

    if suit == "D":
        shape([(0, -.56), (.39, 0), (0, .56), (-.39, 0)])
    elif suit == "C":
        for a, b in [(0, -.235), (-.238, .094), (.238, .094)]:
            pg.draw.circle(surf, colour, point(a, b), px(size * .255))
    else:
        # A pair of cubic curves forms each lobe.
        right = [(0, -.30), (.23, -.74), (.73, -.39), (.39, .04),
                 (.27, .20), (.10, .35), (0, .52)]
        arc = []
        for i in (0, 3):
            for j in range(13):
                t = j / 12
                weights = ((1-t)**3, 3*t*(1-t)**2, 3*t*t*(1-t), t**3)
                a, b = (sum(w*v for w, v in zip(weights, axis))
                        for axis in zip(*right[i:i+4]))
                arc.append((a, b if suit == "H" else -b * .88 - .055))
        shape(arc + [(-a, b) for a, b in reversed(arc)])
    if suit in "SC":
        shape([(-.07, 0), (.07, 0), (.05, .29), (.1, .42), (.2, .49),
               (-.2, .49), (-.1, .42), (-.05, .29)])


@lru_cache(maxsize=180)
def card_face(card: str | None, w: int, h: int) -> pg.Surface:
    surf = pg.Surface(xy(w + 2, h + 3), pg.SRCALPHA)
    box = rect(0, 0, w, h)
    pg.draw.rect(surf, (0, 0, 0, 58), box.move(px(1.1), px(1.8)), 0, px(4))
    pg.draw.rect(surf, WHITE, box, 0, px(4))
    pg.draw.rect(surf, BLACK, box, px(.85), px(4))
    if not card:
        back = box.inflate(-px(6), -px(6))
        pg.draw.rect(surf, RED, back, 0, px(2))
        surf.set_clip(back.inflate(-px(3), -px(3)))
        for i in range(-h, w+h, 6):
            for sign in (-1, 1):
                pg.draw.line(surf, WHITE, xy(i, 0), xy(i + sign*h, h), 1)
        pg.draw.rect(surf, WHITE, surf.get_clip(), 2)
        surf.set_clip(None)
        pg.draw.circle(surf, WHITE, xy(w/2, h/2), px(9))
        pip(surf, "D", w/2, h/2, 12)
        return surf
    suit, value = card
    label = "10" if value == "T" else value
    row_size = 33 if w < 50 else 35
    # Leave room above the tallest figures on the shorter landscape cards.
    size = 29 if w < 50 and value in "AKQJ" else min(row_size, round(h*.48))
    glyph, top = lettering(label, size, SUIT_INK[suit], False, True)
    # Face cards and old-style figures share a baseline even at different sizes.
    baseline = px(h*.275) + baseline_offset(row_size)
    surf.blit(glyph, (px(w/2)-glyph.get_width()//2, baseline-top))
    pip(surf, suit, w/2, h*.715, min(w*.55, h*.34))
    return surf


@lru_cache(maxsize=4)
def felt(size: int, decorations: bool) -> pg.Surface:
    surf = pg.Surface(xy(size, size))
    surf.fill(GREEN)
    if not decorations:
        return surf
    centre = size / 2
    light, dark = (175, 213, 183), (5, 90, 51)
    for margin, ink, width in [(0, BLACK, 1.4), (5, light, .8), (8, light, .4)]:
        pg.draw.rect(surf, ink, rect(margin, margin, size-2*margin, size-2*margin), px(width))
    for x in (16, size-16):
        for y in (16, size-16):
            pip(surf, "D", x, y, 8, light)

    def radial(i, radius):
        angle = pi*i/8
        return xy(centre+radius*cos(angle), centre+radius*sin(angle))

    for radius in (46, 50, 78):
        pg.draw.circle(surf, dark, xy(centre, centre), px(radius), 2)
    for i in range(0, 16, 2):
        tip = radial(i, 93 if i % 4 == 0 else 65)
        pg.draw.polygon(surf, dark, [tip, radial(i+1, 19), radial(i, 0)])
        pg.draw.polygon(surf, dark, [tip, radial(i-1, 19), radial(i, 0)], 2)
    pg.draw.circle(surf, GREEN, xy(centre, centre), px(15))
    pg.draw.circle(surf, dark, xy(centre, centre), px(15), 2)
    pip(surf, "S", centre, centre, 19, dark)
    return surf


class Table:
    """Draw the board and register active controls in keyboard navigation order."""

    def __init__(self, landscape: bool) -> None:
        ft.init()
        self.landscape = landscape
        self.decorations = TABLE_DECORATIONS
        self.width, self.height = PAPER[::-1] if landscape else PAPER
        self.surface = pg.Surface(xy(self.width, self.height))
        self.cx, self.cy, self.size = (295, 270, 276) if landscape else (270, 418, 286)
        self.col = 782 if landscape else 270
        self.span = 376 if landscape else 476
        self.portraits = []
        if SIDE_DECORATIONS:
            sheet = pg.image.load(ASSET_DIRECTORY / "players.png")
            w, h = sheet.get_size()
            n = 121 if landscape else 94
            for x in (0, round(w*.56)):
                portrait = sheet.subsurface(x, 0, round(w*.44), h)
                self.portraits.append(pg.transform.smoothscale(portrait, xy(n, n*1.15)))
        self.targets: dict[str, pg.Rect] = {}

    def line(
        self, x: float, y: float, x2: float, y2: float,
        colour: Colour = BLACK, width: float = 0.7,
    ) -> None:
        pg.draw.line(self.surface, colour, xy(x, y), xy(x2, y2), px(width))

    def box(
        self, x: float, y: float, w: float, h: float,
        fill: Colour | None = WHITE, edge: Colour | None = BLACK,
        width: float = 0.8, radius: float = 0,
    ) -> None:
        if fill:
            pg.draw.rect(self.surface, fill, rect(x, y, w, h), 0, px(radius))
        if edge:
            pg.draw.rect(self.surface, edge, rect(x, y, w, h), px(width), px(radius))

    def text(
        self, label: str | int, x: float, y: float, size: float,
        colour: Colour = BLACK, italic: bool = False, bold: bool = False,
        tracking: float = 0, limit: float | None = None, *,
        row_size: float | None = None, caps: bool = False,
    ) -> float:
        """Align mixed styles, spaced letters and fitted text to a common baseline."""
        row_size = row_size or size
        label = str(label)
        glyphs = [lettering(t, size, colour, italic, bold)
                  for t in (label if tracking else [label])]
        gap = px(tracking)
        width = sum(g.get_width() for g, _ in glyphs) + gap*(len(glyphs)-1)
        if limit and width > px(limit):
            return self.text(label, x, y, size*limit*SCALE/width*.97, colour, italic, bold,
                             tracking, row_size=row_size, caps=caps)
        left = px(x) - width//2
        baseline = px(y) + baseline_offset(row_size, caps)
        for g, top in glyphs:
            self.surface.blit(g, (left, baseline-top))
            left += g.get_width() + gap
        return width / SCALE

    def call(self, call: str, x: float, y: float, size: float = 21) -> None:
        if call[0].isdigit() and call[1] in SUIT_INK:
            tail = call[2:]
            xx = x - len(tail)*size*.36
            self.text(call[0], xx-size*.33, y, size*1.2, bold=True, row_size=size)
            pip(self.surface, call[1], xx+size*.29, y, size*.68)
            if tail:
                self.text(tail, x+size*.72, y, size*.78, row_size=size)
        else:
            self.text({"P":"Pass", "X":"Dbl", "XX":"Rdbl"}.get(call, call),
                      x, y, size, bold=call[0].isdigit())

    def target(self, key: str, x: float, y: float, w: float, h: float) -> bool:
        self.targets[key] = pg.Rect(round(x-w/2), round(y-h/2), round(w), round(h))
        return self.focus == key

    def button(
        self, key: str, name: str, x: float, y: float, w: float, h: float = 36,
        primary: bool = False, *, selected: bool | None = None,
    ) -> None:
        active = self.target(key, x, y, w, h)
        ink = RED if active or primary or selected else BLACK
        filled = active if selected is None else selected
        self.box(x-w/2, y-h/2, w, h, ink if filled else WHITE, ink, 1)
        if active and selected is not None:
            self.box(x-w/2+2, y-h/2+2, w-4, h-4, None, WHITE if selected else RED, .7)
        self.text(name, x, y, 20, WHITE if filled else ink, bold=True, limit=w-8)

    def heading(self) -> None:
        x, w = self.col, self.span
        y = 49 if self.landscape else 35
        for sign in (-1, 1):
            self.line(x+sign*138, y, x+sign*w/2, y)
            pip(self.surface, "S" if sign < 0 else "C", x+sign*121, y, 14)
            pip(self.surface, "H" if sign < 0 else "D", x+sign*101, y, 14)
        self.text("CONTRACT BRIDGE", x, y, 15, bold=True, tracking=2, caps=True)
        self.text(TITLE, x, y+39, 50 if self.landscape else 54, limit=w, caps=True)
        for shift in (70, 73):
            self.line(x-w/2, y+shift, x+w/2, y+shift, width=1.2 if shift == 70 else .5)
        board = self.board
        vul = ["Neither vulnerable", "N–S vulnerable", "E–W vulnerable", "Both vulnerable"]
        for dx, t in zip((-.36, -.05, .30),
                         [f"No. {board.number}", SEATS[board.dealer]+" deals", vul[board.vulnerability]]):
            self.text(t, x+dx*w, y+91, 19, italic=True, limit=w*.36)
        for dx in (-.215, .113):
            pip(self.surface, "D", x+w*dx, y+91, 6)

    def position(self, seat: int) -> int:
        return (seat - self.top) % 4

    def source(self, seat: int) -> tuple[int, int]:
        return [(self.cx, self.cy-200), (self.cx+200, self.cy),
                (self.cx, self.cy+200), (self.cx-200, self.cy)][self.position(seat)]

    def hand(self, seat: int) -> None:
        board = self.board
        pos = self.position(seat)
        upper = pos == 0
        active = board.phase != "over" and seat == board.turn and len(board.trick) < 4
        face = seat == SOUTH or (board.revealed and seat == board.dummy) or (
            seat == NORTH and board.dummy == SOUTH) or board.phase == "over"
        hand = board.original[seat] if board.phase == "over" else board.hands[seat]
        if pos in (1, 3):
            sign = 1 if pos == 1 else -1
            x = self.cx + sign*(205 if self.landscape else 200)
            if face:
                self.side_hand(x, seat, hand)
                return
            if self.portraits:
                art = self.portraits[int(pos == 1)]
                self.surface.blit(art, art.get_rect(center=xy(x, self.cy-27)))
                y = self.cy + (69 if self.landscape else 50)
            else:
                y = self.cy - 16
            self.text(SEATS[seat].upper(), x, y, 17, RED if active else BLACK, bold=True, tracking=1.6, caps=True)
            self.line(x-25, y+15, x+25, y+15, RED)
            self.text(f"{len(hand)} card" + ("s" if len(hand) != 1 else ""), x, y+32, 17, italic=True)
            return
        if self.landscape:
            y, label = (86, 36) if upper else (480, 430)
        else:
            y, label = (216, 158) if upper else (650, 589)
        legal = board.legal_cards() if active and board.human else []
        step, w, h = (40, 37, 62) if self.landscape else (37, 34, 69)
        for i, c in enumerate(hand):
            x = self.cx + (i-(len(hand)-1)/2)*step
            selected = c in legal and self.target("card "+c, x, y, step, h+12)
            lift = 6 if selected else 0
            self.surface.blit(card_face(c if face else None, w, h), xy(x-w/2, y-h/2-lift))
            if selected:
                self.box(x-w/2, y-h/2-lift, w, h, None, RED, 2, 4)
                self.line(x-w/2+2, y+h/2+3, x+w/2-2, y+h/2+3, RED, 2)

        role = "Dummy" if seat == board.dummy else "You" if seat == SOUTH else (
            "Declarer" if board.contract and seat == board.contract.declarer else "Partner")
        controls = board.our_dummy and seat == board.dummy
        x = self.cx-88 if controls else self.cx
        self.text(SEATS[seat].upper(), x-39, label, 17, RED if active else BLACK, bold=True,
                  tracking=1.6, row_size=20)
        pip(self.surface, "D", x+4, label, 6)
        self.text(role, x+43, label, 20, italic=True)
        if controls:
            self.button("dummy_you", "You", self.cx+36, label, 60, 26, selected=not board.auto_dummy)
            self.button("dummy_computer", "Computer", self.cx+120, label, 100, 26, selected=board.auto_dummy)
        start, end = (184, 230) if controls else (88, 157)
        for sign in (-1, 1):
            self.line(self.cx+start*sign, label, self.cx+end*sign, label, RED if active else BLACK)

    def side_hand(self, x: float, seat: int, hand: Sequence[str]) -> None:
        board = self.board
        self.text(SEATS[seat].upper(), x, self.cy-101, 17, bold=True, tracking=1, caps=True)
        role = "Dummy" if seat == board.dummy else "Defender"
        if board.contract and seat == board.contract.declarer:
            role = "Declarer"
        if board.contract:
            self.text(role, x, self.cy-78, 19, RED, italic=True)
        for i, suit in enumerate("SHDC"):
            y = self.cy-46+41*i
            pip(self.surface, suit, x, y, 14)
            ranks = " ".join(c[1].replace("T", "10") for c in hand if c[0] == suit)
            self.text(ranks or "—", x, y+19, 20, limit=101)

    def trick(self, progress: float) -> None:
        board, x, y, n = self.board, self.cx, self.cy, self.size
        for pos, (dx, dy) in enumerate(((0,-1), (1,0), (0,1), (-1,0))):
            seat = (self.top+pos) % 4
            self.text(SEATS[seat][0], x+dx*(n/2-23), y+dy*(n/2-23), 21, BLACK, bold=True, caps=True)
        for i, (seat, c) in enumerate(board.trick):
            dx, dy = [(0,-56), (64,0), (0,56), (-64,0)][self.position(seat)]
            cx, cy = x+dx, y+dy
            if i == len(board.trick)-1 and progress < 1:
                sx, sy = self.source(seat)
                cx += (sx-cx)*(1-progress)**3
                cy += (sy-cy)*(1-progress)**3
            self.surface.blit(card_face(c, 56, 81), xy(cx-28, cy-40))
            if len(board.trick) == 4 and board.turn == seat:
                self.box(cx-28, cy-40, 56, 81, None, RED, 2, 4)

    def bidding(self) -> None:
        board, x, y = self.board, self.cx, self.cy
        legal = board.legal_calls() if board.human else []
        for level in range(1, 8):
            for col, strain in enumerate(STRAINS):
                bid = str(level)+strain
                self.bid_cell(bid, x+(col-2)*49, y+(level-4.5)*31, 46, legal)
        for i, bid in enumerate(("P", "X", "XX")):
            self.bid_cell(bid, x+(i-1)*82, y+110, 78, legal)

    def bid_cell(self, bid: str, x: float, y: float, w: float, legal: Sequence[str]) -> None:
        if bid not in legal:
            self.box(x-w/2, y-14, w, 28, None, (88, 154, 119), .6, 2)
            self.text("–", x, y, 17, WHITE)
            return
        active = self.target("bid "+bid, x, y, w, 29)
        self.box(x-w/2, y-14, w, 28, WHITE, RED if active else BLACK, 2 if active else .5, 2)
        self.call(bid, x, y, 19)
        if active:
            self.line(x-w/3, y+10, x+w/3, y+10, RED, 1.4)

    def status(self) -> None:
        board, x = self.board, self.col
        y = 181 if self.landscape else 714
        if board.phase == "over":
            msg = f"{board.result}   ·   N–S {board.score:+d}"
        elif board.phase == "auction":
            msg = "Select a call" if board.human else f"{SEATS[board.turn]} to call"
        elif len(board.trick) == 4:
            msg = f"{SEATS[board.turn]} wins the trick"
        elif board.human:
            msg = "Play from dummy" if board.turn == board.dummy else (
                "Make the opening lead" if not board.revealed else "Select a card")
        elif board.our_dummy and board.turn == board.dummy:
            msg = "Computer plays from dummy"
        else:
            msg = f"{SEATS[board.turn]} to play"
        w = self.text(msg, x, y, 24, italic=True, limit=self.span-68)
        self.text("☞", x-w/2-25, y, 26, RED, caps=True)

    def auction(
        self, x: float, y: float, w: float, first: int, count: int, step: int = 19,
    ) -> None:
        board = self.board
        for i in range(4):
            seat = (board.dealer+i) % 4
            cx = x+w*(i-1.5)/4
            self.text(SEATS[seat].upper(), cx, y, 14, bold=True, tracking=.8, limit=w/4-4, caps=True)
        self.line(x-w/2, y+12, x+w/2, y+12)
        size = 18 if step < 22 else 21
        for idx in range(first*4, min((first+count)*4, len(board.calls)+1)):
            cx = x+w*(idx%4-1.5)/4
            cy = y+13+step*(idx//4-first+.5)
            if idx < len(board.calls):
                self.call(board.calls[idx][1], cx, cy, size)
            elif board.phase == "auction":
                self.text("?", cx, cy, 19, RED, italic=True, row_size=size)

    def record_strip(self) -> None:
        board, x, w = self.board, self.col, self.span
        y = 207 if self.landscape else 742
        h = 203 if self.landscape else 176
        self.line(x-w/2, y, x+w/2, y, width=1.2)
        divider = x+w*.125
        ax = x-w*.1875
        rx = x+w*.3125
        self.line(divider, y+9, divider, y+h-8, RED)
        self.text("Auction", ax, y+17, 20, RED, bold=True)
        count = 7 if self.landscape else 6
        rows = (len(board.calls)+3+(board.phase == "auction"))//4
        self.auction(ax, y+39, w*.58, max(0, rows-count), count)
        self.text("Contract", rx, y+17, 20, RED, bold=True)
        if board.contract:
            self.call(board.contract.name, rx, y+48, 28)
            self.text("by "+SEATS[board.contract.declarer], rx, y+75, 19, italic=True)
        elif board.last_bid:
            self.call(board.last_bid+"X"*board.double, rx, y+48, 26)
            self.text("Current bid", rx, y+75, 18, italic=True)
        else:
            self.text("—", rx, y+54, 24)
        self.line(rx-w*.135, y+96, rx+w*.135, y+96)
        self.text("Tricks", rx, y+115, 20, RED, bold=True)
        for i, name in enumerate(("N–S", "E–W")):
            xx = rx+(2*i-1)*w*.083
            self.text(name, xx, y+137, 16, caps=True)
            self.text(board.wins[i], xx, y+158, 24, bold=True)
        if self.landscape and board.phase == "play":
            self.text("Trick "+str(min(13, len(board.completed)+1))+" of 13", rx, y+187, 17, italic=True)
        self.line(x-w/2, y+h, x+w/2, y+h, width=1.2)
        self.line(x-w/2, y+h+3, x+w/2, y+h+3)
        for i, (key, title) in enumerate([("deal", "New deal…"), ("record", "Record…"),
                                          ("rotate", "Rotate"), ("guide", "Guide…")]):
            cx = x+w*(i-1.5)/4
            cy = 465 if self.landscape else 953
            if i:
                self.line(cx-w/8, cy-12, cx-w/8, cy+12, RED)
            active = self.target(key, cx, cy, w/4-2, 46)
            ink = RED if active or (key == "deal" and board.phase == "over") else BLACK
            width = self.text(title, cx, cy, 22, ink, bold=True, limit=w/4-8)
            if active:
                self.line(cx-width/2, cy+15, cx+width/2, cy+15, RED, 1.5)

    def dialogue(self, view: str, page: int, scores: Sequence[Board]) -> None:
        board = self.board
        self.targets.clear()
        x, y = self.width/2, self.height/2
        w, h = 468, 254 if view == "deal" else 468
        shade = pg.Surface(self.surface.get_size(), pg.SRCALPHA)
        shade.fill((0, 0, 0, 92))
        self.surface.blit(shade, (0, 0))
        y -= h/2
        for d in (0, 5):
            self.box(x-w/2+d, y+d, w-2*d, h-2*d, WHITE, BLACK, 1.3 if not d else .6)
        titles = {
            "deal": "New deal",
            "guide": "Guide to play",
            "record": "Play",
            "auction": "Auction",
            "scores": "Score sheet",
        }
        self.text(titles[view], x, y+37, 34)
        self.line(x-192, y+65, x+192, y+65, RED)
        if view == "deal":
            self.text("Select a shuffled deal or the grand slam.", x, y+91, 20)
            if board.phase != "over":
                self.text("The unfinished board will be discarded.", x, y+119, 18, italic=True)
            self.button("shuffle", "Shuffle and deal", x-101, y+163, 188, primary=True)
            self.button("example", "Replay No. 36", x+101, y+163, 188)
            self.button("close", "Cancel", x, y+213, 116)
            return
        if view == "guide":
            items = [
                ("Opening deal",
                 "On board No. 36, play a club from dummy.",
                 "For a shuffled board, select New deal…"),
                ("Auction",
                 "Bid as South for six tricks plus the bid level.",
                 "Three passes after a bid settle the contract."),
                ("Play",
                 "Follow suit if possible. The highest trump wins.",
                 "Otherwise, the highest card of the suit led wins.",
                 "The winner leads next. Press A to switch",
                 "between You and Computer beside Dummy."),
                ("Controls",
                 "Use the arrow keys to highlight a choice.",
                 "Press Enter to select or Esc to close a dialogue.",
                 "D  New deal     R  Record     L  Rotate     H  Guide"),
            ]
            yy = y+86
            for title, *lines in items:
                self.text(title, x, yy, 19, RED, bold=True)
                for line in lines:
                    yy += 21
                    self.text(line, x, yy, 19, limit=w-44)
                yy += 25
        else:
            for i, (key, label) in enumerate([("record","Play"), ("auction","Auction"), ("scores","Scores")]):
                self.button(key, label, x+(i-1)*134, y+98, 126, 32, key == view)
            if view == "record":
                turns = board.completed + ([(None, board.trick)] if board.trick else [])
                pages = max(1, (len(turns)+6)//7)
                for i, label in enumerate(("No.", *SEATS, "Won")):
                    self.text(label, x+(i-2.5)*68, y+146, 18, bold=True)
                if not turns:
                    self.text("No cards have been played.", x, y+239, 21, italic=True)
                for idx, (winner, trick) in enumerate(turns[page*7:page*7+7]):
                    yy = y+179+idx*28
                    self.text(1+page*7+idx, x-170, yy, 19, row_size=20)
                    for seat, card in trick:
                        xx = x+(seat-1.5)*68
                        self.text(card[1].replace("T","10"), xx-8, yy, 20)
                        pip(self.surface, card[0], xx+9, yy, 14)
                    if winner is not None:
                        self.text(SEATS[winner][0], x+170, yy, 18, RED, row_size=20)
            elif view == "auction":
                pages = max(1, (len(board.calls)+int(board.phase == "auction")+31)//32)
                self.auction(x, y+146, 394, page*8, 8, 26)
            else:
                pages = max(1, (len(scores)+5)//6)
                self.text(f"Duplicate   ·   N–S total   {sum(row.score for row in scores):+d}",
                          x, y+146, 21, RED)
                if not scores:
                    self.text("No boards have been completed.", x, y+239, 21, italic=True)
                for idx, row in enumerate(scores[::-1][page*6:page*6+6]):
                    yy = y+183+idx*32
                    self.text(f"No. {row.number}", x-171, yy, 18, row_size=19)
                    if row.contract:
                        self.call(row.contract.name, x-98, yy, 19)
                        self.text(SEATS[row.contract.declarer][0], x-51, yy, 17, row_size=19)
                    self.text(row.result, x+49, yy, 17, italic=True, limit=143, row_size=19)
                    self.text(f"{row.score:+d}", x+169, yy, 20, row_size=19)
            if pages > 1:
                if page:
                    self.button("prev", "Previous", x-142, y+385, 109, 30)
                self.text(f"{page+1} of {pages}", x, y+385, 18, italic=True, row_size=20)
                if page+1 < pages:
                    self.button("next", "Next", x+142, y+385, 109, 30)
        self.button("close", "Return", x, y+h-38, 116)

    def draw(
        self,
        board: Board,
        focus: str | None = None,
        progress: float = 1,
        view: str | None = None,
        page: int = 0,
        scores: Sequence[Board] = (),
    ) -> pg.Surface:
        """Render the current board and optional dialogue, then return the table surface."""
        self.targets.clear()
        self.board, self.focus = board, focus
        self.top = SOUTH if board.dummy == SOUTH else NORTH
        self.surface.fill(WHITE)
        for d in (9, 13):
            self.box(d, d, self.width-2*d, self.height-2*d, None, BLACK, 1.5 if d == 9 else .6)
        if self.landscape:
            self.line(569, 30, 569, 510)
        self.heading()
        self.surface.blit(felt(self.size, self.decorations), xy(self.cx-self.size/2, self.cy-self.size/2))
        # Register playable cards before the dummy controls for keyboard navigation.
        for offset in (2, 1, 3, 0):
            self.hand((self.top+offset) % 4)
        if board.phase == "auction" and board.human:
            self.bidding()
        else:
            self.trick(progress)
        self.status()
        self.record_strip()
        if view:
            self.dialogue(view, page, scores)
        return self.surface
