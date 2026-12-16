"""
################################################################################
#                                                                              #
# A Fistful of Finesses                                                        #
#                                                                              #
################################################################################
#                                                                              #
# LICENCE INFORMATION                                                          #
#                                                                              #
# This program is a Contract Bridge game.                                      #
#                                                                              #
# copyright (C) 2026 Will Breaden Madden, wbm@protonmail.ch                    #
#                                                                              #
# This software is released under the terms of the GNU General Public License  #
# version 3 (GPLv3).                                                           #
#                                                                              #
# This program is free software: you can redistribute it and/or modify it      #
# under the terms of the GNU General Public License as published by the Free   #
# Software Foundation, either version 3 of the License, or (at your option)    #
# any later version.                                                           #
#                                                                              #
# This program is distributed in the hope that it will be useful, but WITHOUT  #
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or        #
# FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for     #
# more details.                                                                #
#                                                                              #
# For a copy of the GNU General Public License, see                            #
# <http://www.gnu.org/licenses>.                                               #
#                                                                              #
################################################################################

Usage:
    A_Fistful_of_Finesses [--landscape] [--fresh]
    A_Fistful_of_Finesses (-h | --help)
    A_Fistful_of_Finesses --version

Options:
    -h --help      Show this help message.
    --version      Show the game version.
    --landscape    Start in landscape orientation.
    --fresh        Start with the auction on a shuffled board.
"""

import os
from collections.abc import Sequence
from time import monotonic

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
os.environ.setdefault("SDL_VIDEO_CENTERED", "1")

import numpy as np
import pygame as pg
from docopt import docopt
from vispy import gloo
from vispy.gloo.context import FakeCanvas

from . import Board, __version__, computer_call, computer_play
from .table import TITLE, Table

COMPUTER_DELAY_SECONDS = 0.42
TRICK_PAUSE_SECONDS = 1.08
CARD_SLIDE_SECONDS = 0.145

# SDL owns the window and input. VisPy renders into the SDL OpenGL context.
VERTEX = """
attribute vec2 position;
varying vec2 uv;
void main() {
    uv = vec2(0.5 + position.x * 0.5, 0.5 - position.y * 0.5);
    gl_Position = vec4(position, 0.0, 1.0);
}
"""
FRAGMENT = """
uniform sampler2D sheet;
uniform vec2 centre;
uniform vec2 scale;
uniform float decorations;
varying vec2 uv;
float grain(vec2 point) {
    return fract(52.982 * fract(dot(point, vec2(0.06711056, 0.00583715)))) - 0.5;
}
void main() {
    vec3 ink = texture2D(sheet, uv).rgb;
    // Only the baize uses green ink. Give it a fine nap and darken the rails.
    float cloth = smoothstep(0.03, 0.25, ink.g - ink.r);
    vec2 d = abs((uv - centre) * scale);
    float edge = smoothstep(0.67, 1.0, max(d.x, d.y));
    float noise = grain(gl_FragCoord.xy) + 0.5 * grain(floor(gl_FragCoord.xy / 2.0));
    ink *= 1.0 + decorations * cloth * (0.08 - 0.19 * edge + 0.21 * noise);
    ink -= (1.0 - cloth) * (0.014 - noise * 0.019);
    gl_FragColor = vec4(ink, 1.0);
}
"""


class Display:
    """Render the table and map window coordinates to logical points."""

    def __init__(self, table: Table) -> None:
        self.table = table
        dw, dh = pg.display.get_desktop_sizes()[0]
        factor = min(.94 * dw / table.width, (dh - 85) / table.height, 1.5)
        size = round(table.width * factor), round(table.height * factor)
        pg.display.set_mode(size, pg.OPENGL | pg.DOUBLEBUF | pg.RESIZABLE)
        pg.display.set_caption(TITLE)
        self.canvas = FakeCanvas()
        self.program = gloo.Program(VERTEX, FRAGMENT)
        self.program["position"] = np.array([[-1,-1], [1,-1], [-1,1], [1,1]], np.float32)
        self.program["centre"] = table.cx/table.width, table.cy/table.height
        self.program["scale"] = 2*table.width/table.size, 2*table.height/table.size
        self.program["decorations"] = float(table.decorations)
        self.texture = gloo.Texture2D(shape=(1, 1, 3), interpolation="linear")
        self.program["sheet"] = self.texture
        self.resize()

    def resize(self) -> None:
        w, h = pg.display.get_window_size()
        factor = min(w/self.table.width, h/self.table.height)
        self.area = pg.Rect(0, 0, max(1, round(self.table.width*factor)),
                           max(1, round(self.table.height*factor)))
        self.area.center = w//2, h//2
        gloo.set_viewport(self.area.left, h-self.area.bottom, *self.area.size)

    def point(self, pos: tuple[float, float]) -> tuple[float, float]:
        x, y = pos
        return ((x-self.area.left)*self.table.width/self.area.w,
                (y-self.area.top)*self.table.height/self.area.h)

    def present(self, image: pg.Surface) -> None:
        scaled = pg.transform.smoothscale(image, self.area.size)
        rgb = np.frombuffer(pg.image.tobytes(scaled, "RGB"), np.uint8)
        self.texture.set_data(rgb.reshape(self.area.h, self.area.w, 3))
        gloo.clear((.09, .08, .08, 1))
        self.program.draw("triangle_strip")
        self.canvas.flush()
        pg.display.flip()


class Game:
    """Manage a session, including the current board and completed scores."""

    def __init__(self, landscape: bool = False, fresh: bool = False) -> None:
        self.scores: list[Board] = []
        self.number = 0
        self.board = None
        self.running = True
        self.focus = self.view = None
        self.page = 0
        self.rotate(landscape)
        self.deal(fresh)

    def rotate(self, landscape: bool) -> None:
        if pg.display.get_surface() is not None:
            # SDL may otherwise retain the original OpenGL drawable size.
            pg.display.quit()
            pg.display.init()
        self.table = Table(landscape)
        self.display = Display(self.table)
        self.dirty = True

    def deal(self, fresh: bool) -> None:
        auto_dummy = self.board.auto_dummy if self.board else False
        if fresh:
            self.number += 1
            self.board = Board(self.number)
        else:
            self.board = Board.example()
        self.board.auto_dummy = auto_dummy
        self.view = None
        self.changed()

    def changed(self, slide: bool = False) -> None:
        board = self.board
        self.focus = None
        self.dirty = True
        now = monotonic()
        self.slide_start = now if slide else 0
        delay = TRICK_PAUSE_SECONDS if len(board.trick) == 4 else COMPUTER_DELAY_SECONDS
        self.next_action_at = now + delay
        if board.phase == "over":
            self.scores.append(board)

    def advance(self) -> None:
        board = self.board
        if self.view or board.human or board.phase == "over" or monotonic() < self.next_action_at:
            return
        if board.phase == "auction":
            board.call(computer_call(board))
        elif len(board.trick) == 4:
            board.collect()
        else:
            board.play(computer_play(board))
            self.changed(slide=True)
            return
        self.changed()

    def activate(self, key: str | None) -> None:
        if not key:
            return
        if key.startswith("card "):
            self.board.play(key.split()[1])
            self.changed(slide=True)
        elif key.startswith("bid "):
            self.board.call(key.split()[1])
            self.changed()
        elif key in ("dummy_you", "dummy_computer"):
            board = self.board
            if not board.our_dummy:
                return
            if key == "dummy_computer" and not board.auto_dummy and board.turn == board.dummy and len(board.trick) < 4:
                self.next_action_at = monotonic() + COMPUTER_DELAY_SECONDS
            board.auto_dummy = key == "dummy_computer"
        elif key == "rotate":
            self.rotate(not self.table.landscape)
        elif key in ("example", "shuffle"):
            self.deal(key == "shuffle")
        elif key in ("next", "prev"):
            self.page += 1 if key == "next" else -1
        else:
            self.view = None if key == "close" else key
            self.page = 0
            if key == "record":
                self.page = (len(self.board.completed)+bool(self.board.trick)-1)//7
                self.page = max(0, self.page)
        self.focus = None
        self.dirty = True

    def navigate(self, key: int, reverse: bool) -> None:
        targets = self.table.targets
        keys = list(targets)
        if not keys:
            return
        self.dirty = True
        if self.focus not in keys:
            self.focus = keys[-1 if reverse else 0]
            return
        if key in (pg.K_TAB, pg.K_LEFT, pg.K_RIGHT):
            delta = -1 if reverse or key == pg.K_LEFT else 1
            self.focus = keys[(keys.index(self.focus)+delta) % len(keys)]
            return
        cx, cy = targets[self.focus].center
        direction = -1 if key == pg.K_UP else 1
        choices = [(direction*(r.centery-cy), abs(cx-r.centerx), action)
                   for action, r in targets.items() if direction*(r.centery-cy)>0]
        if choices:
            self.focus = min(choices)[2]
        else:
            self.focus = min(keys, key=lambda k: (direction*targets[k].centery,
                                                  abs(cx-targets[k].centerx)))

    def keyboard(self, event: pg.event.Event) -> None:
        key = event.key
        if key == pg.K_ESCAPE:
            if self.view:
                self.activate("close")
            else:
                self.focus = None
                self.dirty = True
        elif key in (pg.K_LEFT, pg.K_RIGHT, pg.K_UP, pg.K_DOWN, pg.K_TAB):
            self.navigate(key, bool(event.mod & pg.KMOD_SHIFT))
        elif key in (pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE):
            if self.focus in self.table.targets:
                self.activate(self.focus)
        elif not self.view:
            shortcuts = {pg.K_l:"rotate", pg.K_h:"guide", pg.K_r:"record", pg.K_d:"deal",
                         pg.K_a:"dummy_you" if self.board.auto_dummy else "dummy_computer",
                         pg.K_p:"bid P", pg.K_x:"bid X"}
            action = shortcuts.get(key)
            if action in self.table.targets:
                self.activate(action)

    def event(self, event: pg.event.Event) -> None:
        if event.type == pg.QUIT:
            self.running = False
        elif event.type in (pg.WINDOWSIZECHANGED, pg.WINDOWEXPOSED, pg.WINDOWRESTORED):
            self.display.resize()
            self.dirty = True
        elif event.type == pg.KEYDOWN:
            self.keyboard(event)
        elif event.type in (pg.MOUSEMOTION, pg.MOUSEBUTTONDOWN, pg.FINGERDOWN):
            if event.type == pg.FINGERDOWN:
                w, h = pg.display.get_window_size()
                pos = (event.x*w, event.y*h)
            elif getattr(event, "touch", False):
                return  # SDL also sends synthetic mouse events for a touch.
            else:
                pos = event.pos
            point = self.display.point(pos)
            action = next((k for k, r in self.table.targets.items() if r.collidepoint(point)), None)
            if event.type == pg.MOUSEMOTION:
                if action != self.focus:
                    self.focus = action
                    self.dirty = True
            elif event.type == pg.FINGERDOWN or event.button == 1:
                self.activate(action)

    def paint(self) -> None:
        if not self.dirty:
            return
        progress = min(1, (monotonic() - self.slide_start) / CARD_SLIDE_SECONDS)
        self.display.present(self.table.draw(self.board, self.focus, progress,
                                             self.view, self.page, self.scores))
        self.dirty = progress < 1

    def run(self) -> None:
        clock = pg.time.Clock()
        while self.running:
            self.advance()
            self.paint()
            for event in pg.event.get():
                self.event(event)
                # Refresh hit regions before the next input in the same batch.
                if event.type in (pg.KEYDOWN, pg.MOUSEBUTTONDOWN, pg.FINGERDOWN):
                    self.paint()
            clock.tick(60)


def main(argv: Sequence[str] | None = None) -> None:
    """Parse command-line options and run the game until the window closes."""
    options = docopt(__doc__, argv=argv, version=f"{TITLE} {__version__}")
    pg.display.init()
    try:
        Game(landscape=options["--landscape"], fresh=options["--fresh"]).run()
    finally:
        pg.quit()


if __name__ == "__main__":
    main()
