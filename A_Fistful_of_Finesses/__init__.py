"""
Contract bridge rules and computer players.

Seats are numbered clockwise from North (0). A card is encoded as a suit
followed by a rank, e.g. `CT` for the ten of clubs.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from random import shuffle

__version__ = "2026.12.16.1956"

SEATS = ("North", "East", "South", "West")
NORTH, EAST, SOUTH, WEST = range(4)
RANKS = "23456789TJQKA"
SUITS = "CDHS"
STRAINS = (*SUITS, "NT")
BIDS = tuple(f"{level}{s}" for level in range(1, 8) for s in STRAINS)
DECK = tuple(s + r for s in "SHCD" for r in reversed(RANKS))


def rank(card: str) -> int:
    return RANKS.index(card[1])


@dataclass(frozen=True)
class Contract:
    """Represent the final bid, declarer and doubling level (0, 1 or 2)."""

    bid: str
    declarer: int
    double: int = 0

    @property
    def target(self) -> int:
        return 6 + int(self.bid[0])

    @property
    def strain(self) -> str:
        return self.bid[1:]

    @property
    def name(self) -> str:
        return self.bid + "X" * self.double

    def score(self, tricks: int, vulnerable: bool) -> int:
        """
        Return the duplicate score for the declaring side, including bonuses.
        """
        extra = tricks - self.target
        if extra < 0:
            down = -extra
            if not self.double:
                return -down * (100 if vulnerable else 50)
            penalty = 300 * down - 100 if vulnerable else (
                100 + min(2, down - 1) * 200 + max(0, down - 3) * 300
            )
            return -penalty * self.double

        unit = 20 if self.strain in ("C", "D") else 30
        base = (unit * int(self.bid[0]) + (10 if self.strain == "NT" else 0)) * 2**self.double
        bonus = (500 if vulnerable else 300) if base >= 100 else 50
        if self.target >= 12:
            bonus += (750 if vulnerable else 500) * (self.target - 11)
        over = (200 if vulnerable else 100) * self.double if self.double else unit
        return base + bonus + 50 * self.double + extra * over


def trick_winner(trick: Sequence[tuple[int, str]], trump: str) -> int:
    """Return the winning seat for a non-empty sequence of (seat, card) pairs."""
    led = trick[0][1][0]

    def strength(play):
        card = play[1]
        return card[0] == trump, card[0] == led, rank(card)

    return max(trick, key=strength)[0]


class Board:
    """Track the auction, play and North–South score for one deal."""

    def __init__(
        self,
        number: int = 1,
        *,
        hands: Sequence[Sequence[str]] | None = None,
        vulnerability: int | None = None,
    ) -> None:
        self.number = number
        self.dealer = (number - 1) % 4
        self.turn = self.dealer
        if vulnerability is None:
            vulnerability = (self.dealer + (number - 1) // 4) % 4
        self.vulnerability = vulnerability
        if hands is None:
            pack = list(DECK)
            shuffle(pack)
            hands = [pack[i::4] for i in range(4)]
        if len(hands) != 4 or any(len(h) != 13 for h in hands) or set().union(*hands) != set(DECK):
            raise ValueError("Deal all 52 cards once, with 13 cards per hand.")
        self.hands = [sorted(hand, key=DECK.index) for hand in hands]
        self.original = tuple(tuple(hand) for hand in self.hands)
        self.calls: list[tuple[int, str]] = []
        self.last_bid = None
        self.bidder = None
        self.double = 0
        self.contract: Contract | None = None
        self.trick: list[tuple[int, str]] = []
        self.completed: list[tuple[int, list[tuple[int, str]]]] = []
        self.wins = [0, 0]
        self.phase = "auction"
        self.auto_dummy = False

    @classmethod
    def example(cls) -> "Board":
        """
        Recreate the deal from Churchman’s card No. 36 after the opening lead.
        """
        groups = ("76 KQJ98 AQ AJ64", "QT9 AT54 9876 QT",
                  "AK32 - KJT5432 K2", "J854 7632 - 98753")
        hands = [[s + r for s, ranks in zip("SHDC", group.split())
                  for r in ranks if r != "-"] for group in groups]
        board = cls(36, hands=hands, vulnerability=3)
        board.turn = board.dealer = NORTH
        for call in "1C P 3D P 3H P 3S P 4C P 5D P 6D P 7D X P P XX P P P".split():
            board.call(call)
        board.play("C9")
        return board

    @property
    def dummy(self) -> int | None:
        if self.contract:
            return (self.contract.declarer + 2) % 4

    @property
    def revealed(self) -> bool:
        return bool(self.trick or self.completed)

    @property
    def our_dummy(self) -> bool:
        return self.phase == "play" and self.dummy in (NORTH, SOUTH)

    @property
    def human(self) -> bool:
        if self.phase == "auction":
            return self.turn == SOUTH
        if self.phase != "play" or len(self.trick) == 4:
            return False
        if self.our_dummy:
            return self.turn == self.contract.declarer or (self.turn == self.dummy and not self.auto_dummy)
        return self.turn == SOUTH

    def vulnerable(self, seat: int) -> bool:
        """Check the North–South (bit 0) or East–West (bit 1) vulnerability flag."""
        return bool(self.vulnerability & (1 << (seat % 2)))

    @property
    def score(self) -> int | None:
        if self.phase != "over":
            return None
        if not self.contract:
            return 0
        seat = self.contract.declarer
        points = self.contract.score(self.wins[seat % 2], self.vulnerable(seat))
        return -points if seat % 2 else points

    @property
    def result(self) -> str:
        if not self.contract:
            return "Passed out"
        diff = self.wins[self.contract.declarer % 2] - self.contract.target
        return "Made exactly" if diff == 0 else (
            f"Down {-diff}" if diff < 0 else f"Made with {diff} overtrick" + ("s" if diff > 1 else "")
        )

    def legal_calls(self) -> list[str]:
        if self.phase != "auction":
            return []
        options = ["P"]
        start = 0
        if self.last_bid:
            start = BIDS.index(self.last_bid) + 1
            opponents = self.bidder % 2 != self.turn % 2
            if not self.double and opponents:
                options.append("X")
            if self.double == 1 and not opponents:
                options.append("XX")
        return options + list(BIDS[start:])

    def call(self, call: str) -> None:
        """Record a legal call or raise `ValueError` without advancing the auction."""
        if call not in self.legal_calls():
            raise ValueError(f"Illegal call {call}")
        if call in BIDS:
            self.last_bid, self.bidder, self.double = call, self.turn, 0
        elif call != "P":
            self.double += 1
        self.calls.append((self.turn, call))
        self.turn = (self.turn + 1) % 4
        if len(self.calls) < 4 or any(c != "P" for _, c in self.calls[-3:]):
            return
        if not self.last_bid:
            self.phase = "over"
            return
        declarer = next(s for s, c in self.calls
                        if s % 2 == self.bidder % 2 and c[1:] == self.last_bid[1:])
        self.contract = Contract(self.last_bid, declarer, self.double)
        self.turn = (declarer + 1) % 4
        self.phase = "play"

    def legal_cards(self) -> list[str]:
        if self.phase != "play" or len(self.trick) == 4:
            return []
        hand = self.hands[self.turn]
        if self.trick:
            suit = self.trick[0][1][0]
            return [c for c in hand if c[0] == suit] or hand[:]
        return hand[:]

    def play(self, card: str) -> None:
        """Play a legal card or raise `ValueError` without changing the hand."""
        if card not in self.legal_cards():
            raise ValueError(f"Illegal play {card}")
        self.hands[self.turn].remove(card)
        self.trick.append((self.turn, card))
        self.turn = (self.turn + 1) % 4
        if len(self.trick) == 4:
            self.turn = trick_winner(self.trick, self.contract.strain)

    def collect(self) -> None:
        """Award the trick after all four cards have been displayed."""
        if len(self.trick) != 4:
            raise ValueError("Four cards are required to collect a trick.")
        self.wins[self.turn % 2] += 1
        self.completed.append((self.turn, self.trick))
        self.trick = []
        if len(self.completed) == 13:
            self.phase = "over"


def computer_call(board: Board) -> str:
    """
    Choose a legal call using natural openings, overcalls and raises.
    """
    hand = board.hands[board.turn]
    points = sum(max(0, rank(c) - 8) for c in hand)
    lengths = Counter(c[0] for c in hand)
    longest = max(SUITS, key=lambda s: (lengths[s], s in "HS", s))
    balanced = min(lengths[s] for s in SUITS) >= 2 and lengths[longest] <= 5
    own = [c for s, c in board.calls if s == board.turn and c in BIDS]
    partner = [c for s, c in board.calls if s == (board.turn + 2) % 4 and c in BIDS]
    legal = board.legal_calls()
    if partner and not own:
        opening = partner[-1]
        suit = opening[1:]
        if suit == "NT":
            if points >= 10 and "3NT" in legal:
                return "3NT"
            if points >= 8 and "2NT" in legal:
                return "2NT"
        elif lengths[suit] >= (3 if suit in "HS" else 4) and points >= 6:
            level = 2 if points < 10 else 3 if points < 13 else 4 if suit in "HS" else 5
            if f"{level}{suit}" in legal:
                return f"{level}{suit}"
        elif points >= 6:
            if points >= 13 and balanced and "3NT" in legal:
                return "3NT"
            for c in legal:
                if c in BIDS and int(c[0]) <= (1 if points < 10 else 2):
                    if (c[1:] == longest and lengths[longest] >= 4) or c[1:] == "NT":
                        return c
    if not partner and not own:
        if not board.last_bid and points >= 12:
            if balanced and 15 <= points <= 17:
                return "1NT"
            if balanced and points >= 20:
                return "2NT"
            if lengths[longest] < 5:
                longest = "D" if lengths["D"] > lengths["C"] else "C"
            return "1" + longest
        if points >= 11 and lengths[longest] >= 5:
            for level in range(1, 3 if points < 16 else 4):
                if f"{level}{longest}" in legal:
                    return f"{level}{longest}"
    if "X" in legal and int(board.last_bid[0]) >= 4 and points >= 16:
        return "X"
    return "P"


def computer_play(board: Board) -> str:
    """
    Choose a legal card, leading from length and avoiding overtaking partner.
    """
    cards = board.legal_cards()
    trump = board.contract.strain

    def cost(card):
        return card[0] == trump, rank(card)

    if not board.trick:
        lengths = Counter(c[0] for c in cards)
        suit = max(lengths, key=lambda s: (lengths[s], s != trump))
        holding = [c for c in cards if c[0] == suit]
        if holding[0][1] == "A" or (len(holding) > 1 and rank(holding[0]) == rank(holding[1]) + 1):
            return holding[0]
        return holding[min(3, len(holding) - 1)]
    winning = trick_winner(board.trick, trump)
    if winning % 2 != board.turn % 2:
        winners = [c for c in cards if trick_winner(board.trick + [(board.turn, c)], trump) == board.turn]
        if winners:
            if len(board.trick) == 2 and winners[0][0] == board.trick[0][1][0]:
                return max(winners, key=rank)
            return min(winners, key=cost)
    return min(cards, key=cost)
