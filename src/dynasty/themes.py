"""Documentary color themes."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Theme:
    id: str
    name: str
    bg: tuple[int, int, int]
    bg_alt: tuple[int, int, int]
    ink: tuple[int, int, int]
    muted: tuple[int, int, int]
    gold: tuple[int, int, int]
    accent: tuple[int, int, int]
    medallion: tuple[int, int, int]
    medallion_inner: tuple[int, int, int]
    line: tuple[int, int, int]
    marriage: tuple[int, int, int]
    alliance: tuple[int, int, int]
    rivalry: tuple[int, int, int]
    usurpation: tuple[int, int, int]
    spotlight: tuple[int, int, int]
    panel: tuple[int, int, int]
    scrubber: tuple[int, int, int]
    dead: tuple[int, int, int]
    serif: bool = True


THEMES: dict[str, Theme] = {
    "parchment": Theme(
        id="parchment",
        name="Parchment",
        bg=(232, 214, 176),
        bg_alt=(214, 190, 146),
        ink=(62, 42, 24),
        muted=(112, 86, 54),
        gold=(138, 96, 32),
        accent=(122, 46, 36),
        medallion=(92, 58, 28),
        medallion_inner=(244, 230, 196),
        line=(120, 86, 48),
        marriage=(156, 112, 36),
        alliance=(46, 92, 78),
        rivalry=(140, 42, 36),
        usurpation=(112, 48, 96),
        spotlight=(168, 112, 32),
        panel=(222, 202, 160),
        scrubber=(92, 58, 28),
        dead=(150, 128, 96),
    ),
    "royal-velvet": Theme(
        id="royal-velvet",
        name="Royal Velvet",
        bg=(42, 12, 28),
        bg_alt=(68, 18, 40),
        ink=(244, 228, 196),
        muted=(196, 164, 132),
        gold=(218, 176, 82),
        accent=(196, 64, 84),
        medallion=(218, 176, 82),
        medallion_inner=(58, 16, 36),
        line=(168, 124, 72),
        marriage=(218, 176, 82),
        alliance=(96, 168, 148),
        rivalry=(220, 84, 92),
        usurpation=(188, 112, 196),
        spotlight=(232, 196, 96),
        panel=(54, 16, 34),
        scrubber=(218, 176, 82),
        dead=(120, 88, 96),
    ),
    "dark-doc": Theme(
        id="dark-doc",
        name="Dark Documentary",
        bg=(14, 16, 20),
        bg_alt=(24, 28, 34),
        ink=(232, 228, 218),
        muted=(156, 154, 146),
        gold=(212, 176, 92),
        accent=(196, 72, 64),
        medallion=(212, 176, 92),
        medallion_inner=(28, 32, 40),
        line=(92, 96, 104),
        marriage=(212, 176, 92),
        alliance=(88, 164, 156),
        rivalry=(208, 76, 72),
        usurpation=(168, 112, 196),
        spotlight=(232, 196, 112),
        panel=(22, 26, 32),
        scrubber=(212, 176, 92),
        dead=(88, 90, 94),
    ),
    "encyclopedia": Theme(
        id="encyclopedia",
        name="Encyclopedia",
        bg=(244, 241, 232),
        bg_alt=(228, 224, 212),
        ink=(28, 32, 38),
        muted=(92, 96, 104),
        gold=(46, 74, 112),
        accent=(140, 42, 48),
        medallion=(46, 74, 112),
        medallion_inner=(252, 250, 244),
        line=(120, 124, 132),
        marriage=(46, 74, 112),
        alliance=(36, 108, 96),
        rivalry=(156, 44, 48),
        usurpation=(96, 56, 128),
        spotlight=(46, 74, 112),
        panel=(236, 232, 222),
        scrubber=(46, 74, 112),
        dead=(160, 160, 156),
        serif=True,
    ),
}


def get_theme(theme_id: str) -> Theme:
    key = theme_id.strip().lower()
    if key not in THEMES:
        known = ", ".join(THEMES)
        raise ValueError(f"unknown theme {theme_id!r}; choose one of: {known}")
    return THEMES[key]


def list_themes() -> list[str]:
    return list(THEMES)
