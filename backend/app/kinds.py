"""Event kinds and what depends on them. Joyful and hommage events never share wording or rules (concept: separation of UX)."""

KINDS = ("wedding", "baptism", "ceremony", "funeral", "corporate")
TONE = {"wedding": "joyful", "baptism": "joyful", "ceremony": "joyful", "corporate": "joyful", "funeral": "hommage"}

# Commission on contributions, in basis points (2.5% = 250). Funerals carry none (concept: acquisition and ethics).
COMMISSION_BPS = {"wedding": 250, "baptism": 250, "ceremony": 250, "corporate": 0, "funeral": 0}

# Roles that must each sign a withdrawal. Funerals: family lead AND treasurer (concept: double signature). Others: the owner.
WITHDRAWAL_SIGNERS = {"funeral": ("lead", "treasurer")}
DEFAULT_SIGNERS = ("owner",)
# Who may open a withdrawal request (their request counts as their signature).
WITHDRAWAL_REQUESTERS = {"funeral": ("lead", "treasurer")}
DEFAULT_REQUESTERS = ("owner",)

MEMBER_ROLES = ("owner", "lead", "treasurer", "member")
PAYOUT_PROVIDERS = ("wave", "orange", "mtn", "moov")
OPERATOR_NAMES = {"wave": "Wave", "orange": "Orange Money", "mtn": "MTN MoMo", "moov": "Moov Money"}
# The operator's menu in Côte d'Ivoire. It only OPENS the menu: no operator is known to accept number, amount and reference in one code.
DIAL_CODES_CI = {"orange": "#144#", "mtn": "*133#", "moov": "*155#"}
VENDOR_CATEGORIES = ("traiteur", "fleuriste", "salle", "photo", "dj", "decor", "transport", "tenue", "autre")
COUNTRIES = ("CI", "CM", "SN")


def signers(kind: str) -> tuple[str, ...]:
    return WITHDRAWAL_SIGNERS.get(kind, DEFAULT_SIGNERS)


def requesters(kind: str) -> tuple[str, ...]:
    return WITHDRAWAL_REQUESTERS.get(kind, DEFAULT_REQUESTERS)


def commission(kind: str, amount_xof: int) -> int:
    return amount_xof * COMMISSION_BPS.get(kind, 250) // 10_000


# Card templates. Each belongs to ONE tone: a funeral can never wear a wedding card, and a wedding never a hommage one.
TEMPLATES = {
    "joyful": ("indigo", "kente", "wax", "ivoire"),
    "hommage": ("sobre", "bougie", "olivier"),
}
DEFAULT_TEMPLATE = {"joyful": "indigo", "hommage": "sobre"}
CLICK_TARGETS = ("rsvp", "gift", "map", "calendar")


def template_ok(kind: str, template: str) -> bool:
    return template in TEMPLATES[TONE[kind]]


# Background music of the card (original loops, see web/scripts/make-music.py). None = silence, the default. One tone each, like the templates.
MUSIC = {"joyful": ("kora", "fete"), "hommage": ("recueil",)}


def music_ok(kind: str, track: str) -> bool:
    return track in MUSIC[TONE[kind]]
