#!/usr/bin/env python3
"""Convert the palettes of dsh-opencode-palette into Tern (omp) JSON themes.

The source repository (https://github.com/FeatherHunter/dsh-opencode-palette)
stores its colors for DSH, a web UI: either the opencode theme shape
(``defs`` + ``theme`` with ``{dark, light}`` values) or a flat custom preset.
Tern reads omp theme files (``<config>/themes/{dark-,light-}<id>.json``).

Every palette is mapped through its semantic roles: DSH's status, markdown,
diff and syntax colors keep their meaning, and the omp tokens Tern does not
receive from DSH are derived from the palette itself. The terminal ANSI table
does not exist in the source, so it is constructed from the palette's hue
roles (with bright variants nudged away from the background).
"""

from __future__ import annotations

import argparse
import colorsys
import json
import re
import sys
from pathlib import Path

DEFAULT_SOURCE = Path.home() / "projects" / "dsh-opencode-palette"

# Tern built-in themes that already cover a DSH preset. Skipped on purpose:
# a custom file would collide with the built-in id/title, and the built-ins
# already give users these palettes.
BUILTIN_EQUIVALENTS = {
    "catppuccin",
    "dracula",
    "github",
    "gruvbox",
    "monokai",
    "nord",
    "one-dark",  # Tern: "one"
    "rosepine",  # Tern: "rose-pine"
    "solarized",
    "synthwave84",  # Tern: "synthwave"
    "tokyonight",  # Tern: "tokyo-night"
}

# omp theme schema (packages/tui/src/theme/schema.ts) requires every key here.
REQUIRED_FOREGROUND = [
    "accent",
    "border",
    "borderAccent",
    "borderMuted",
    "success",
    "error",
    "warning",
    "muted",
    "dim",
    "text",
    "thinkingText",
    "userMessageText",
    "customMessageText",
    "customMessageLabel",
    "toolTitle",
    "toolOutput",
    "mdHeading",
    "mdLink",
    "mdLinkUrl",
    "mdCode",
    "mdCodeBlock",
    "mdCodeBlockBorder",
    "mdQuote",
    "mdQuoteBorder",
    "mdHr",
    "mdListBullet",
    "toolDiffAdded",
    "toolDiffRemoved",
    "toolDiffContext",
    "syntaxComment",
    "syntaxKeyword",
    "syntaxFunction",
    "syntaxVariable",
    "syntaxString",
    "syntaxNumber",
    "syntaxType",
    "syntaxOperator",
    "syntaxPunctuation",
    "thinkingOff",
    "thinkingMinimal",
    "thinkingLow",
    "thinkingMedium",
    "thinkingHigh",
    "thinkingXhigh",
    "bashMode",
    "pythonMode",
    "statusLineSep",
    "statusLineModel",
    "statusLinePath",
    "statusLineGitClean",
    "statusLineGitDirty",
    "statusLineContext",
    "statusLineSpend",
    "statusLineStaged",
    "statusLineDirty",
    "statusLineUntracked",
    "statusLineOutput",
    "statusLineCost",
    "statusLineSubagents",
]
REQUIRED_BACKGROUND = [
    "selectedBg",
    "userMessageBg",
    "customMessageBg",
    "toolPendingBg",
    "toolSuccessBg",
    "toolErrorBg",
    "statusLineBg",
]

HEX_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


def normalize_hex(value: object) -> str | None:
    if not isinstance(value, str) or not HEX_RE.match(value):
        return None
    digits = value.lstrip("#")
    if len(digits) == 3:
        digits = "".join(c * 2 for c in digits)
    # Tern ignores the alpha channel; flatten to RGB.
    if len(digits) == 8:
        digits = digits[:6]
    return "#" + digits.lower()


def resolve(value: object, defs: dict, depth: int = 0) -> str | None:
    if depth > 16:
        return None
    if isinstance(value, str):
        hexc = normalize_hex(value)
        if hexc:
            return hexc
        if value in defs:
            return resolve(defs[value], defs, depth + 1)
    return None


def rgb(hexc: str) -> tuple[float, float, float]:
    digits = hexc.lstrip("#")
    return tuple(int(digits[i : i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]


def to_hex(r: float, g: float, b: float) -> str:
    def channel(v: float) -> int:
        return max(0, min(255, round(v * 255)))

    return "#{:02x}{:02x}{:02x}".format(channel(r), channel(g), channel(b))


def relative_luminance(hexc: str) -> float:
    def linear(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = rgb(hexc)
    return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)


def contrast(a: str, b: str) -> float:
    la, lb = relative_luminance(a), relative_luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def mix(a: str, b: str, amount: float) -> str:
    """Blend ``a`` toward ``b`` by ``amount`` (0 = a, 1 = b)."""
    ar, ag, ab = rgb(a)
    br, bg, bb = rgb(b)
    return to_hex(
        ar + (br - ar) * amount,
        ag + (bg - ag) * amount,
        ab + (bb - ab) * amount,
    )


def hsl(hexc: str) -> tuple[float, float, float]:
    r, g, b = rgb(hexc)
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    return h * 360, s, l


def from_hsl(h: float, s: float, l: float) -> str:
    s = max(0.0, min(1.0, s))
    l = max(0.0, min(1.0, l))
    r, g, b = colorsys.hls_to_rgb((h % 360) / 360, l, s)
    return to_hex(r, g, b)


def hue_distance(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return min(d, 360 - d)


def is_light(bg: str) -> bool:
    return relative_luminance(bg) >= 0.4


def source_looks(path: Path) -> list[tuple[str, dict[str, str]]]:
    """Return (appearance, resolved colors) looks for one source file."""
    data = json.loads(path.read_text())
    if "colors" in data and "theme" not in data:
        colors = {k: normalize_hex(v) for k, v in data["colors"].items()}
        colors = {k: v for k, v in colors.items() if v}
        if "background" not in colors:
            raise ValueError(f"{path}: custom preset has no background")
        appearance = data.get("appearance")
        guess = "light" if is_light(colors["background"]) else "dark"
        if appearance and appearance != guess:
            raise ValueError(
                f"{path}: declared appearance={appearance} but background is {guess}"
            )
        return [(guess, colors)]

    defs = data.get("defs", {})
    raw = data.get("theme", {})
    dark: dict[str, str] = {}
    light: dict[str, str] = {}
    for key, value in raw.items():
        if isinstance(value, dict):
            for appearance, target in (("dark", dark), ("light", light)):
                if appearance in value:
                    resolved = resolve(value[appearance], defs)
                    if resolved:
                        target[key] = resolved
        else:
            resolved = resolve(value, defs)
            if resolved:
                dark[key] = resolved
                light[key] = resolved

    def fill_background(colors: dict[str, str]) -> None:
        """A transparent canvas (e.g. lucent-orng) falls back to its panel."""
        if colors.get("background"):
            return
        for key in (
            "backgroundPanel",
            "backgroundElement",
            "backgroundMenu",
            "sidebarBg",
            "codeBlockBg",
        ):
            if colors.get(key):
                colors["background"] = colors[key]
                return

    if dark:
        fill_background(dark)
    if light:
        fill_background(light)

    looks: list[tuple[str, dict[str, str]]] = []
    if dark and dark.get("background"):
        guess = "light" if is_light(dark["background"]) else "dark"
        if guess == "dark":
            looks.append(("dark", dark))
    if light and light.get("background") and light != dark:
        guess = "light" if is_light(light["background"]) else "dark"
        if guess == "light":
            looks.append(("light", light))
    if not looks:
        # Single-look theme whose values were plain strings: classify by bg.
        colors = dark if dark else light
        if not colors or not colors.get("background"):
            raise ValueError(f"{path}: no resolvable background")
        looks.append(("light" if is_light(colors["background"]) else "dark", colors))
    return looks


ANSI_HUE_SLOTS = (
    # name, target hue, preferred source keys, hue tolerance
    ("red", 0, ("error", "diffRemoved", "syntaxVariable", "syntaxKeyword", "markdownStrong"), 48),
    ("green", 120, ("success", "diffAdded", "syntaxString", "syntaxFunction"), 50),
    ("yellow", 52, ("warning", "syntaxType", "syntaxNumber", "markdownEmph", "markdownBlockQuote"), 50),
    # Cyan and blue are close; resolve cyan first so a true blue can still be
    # found for blue instead of both slots reusing one hue.
    ("cyan", 190, ("syntaxOperator", "syntaxFunction", "info", "markdownLinkText"), 42),
    ("blue", 222, ("secondary", "info", "primary", "markdownLink", "syntaxFunction"), 40),
    ("magenta", 305, ("secondary", "syntaxKeyword", "markdownHeading", "accent"), 58),
)

ANSI_POOL_EXCLUDE = {
    "background",
    "backgroundPanel",
    "backgroundElement",
    "backgroundMenu",
    "sidebarBg",
    "codeBlockBg",
    "codeHeaderBg",
    "inputBg",
    "bubbleBg",
    "border",
    "borderActive",
    "borderSubtle",
}


def assign_ansi_hues(colors: dict[str, str], appearance: str) -> dict[str, str]:
    """Pick six distinct ANSI hues out of the palette, not just fixed slots.

    Source palettes often name their hues differently (for example, opencode's
    blue lives in ``secondary`` while ``info`` is cyan). A small subset DP
    chooses the six distinct palette colors whose hues best match the six
    ANSI targets at once, with a bonus for semantically named slots. Choosing
    jointly avoids the classic failure of picking the same blue for cyan and
    leaving the blue slot with a purple.

    Palettes that lack a hue entirely (monochrome themes, or lucent-orng where
    "success" is blue) get a synthesized ANSI hue in the theme's typical
    saturation/lightness rather than mislabeling blue as green.
    """
    pool: dict[str, dict] = {}
    saturations: list[float] = []
    lightnesses: list[float] = []
    for key, value in colors.items():
        h, s, l = hsl(value)
        saturations.append(s)
        lightnesses.append(l)
        if key in ANSI_POOL_EXCLUDE or key.endswith("Bg"):
            continue
        if s < 0.15 or not (0.08 <= l <= 0.95):
            continue
        entry = pool.setdefault(value, {"h": h, "s": s, "keys": set()})
        entry["keys"].add(key)

    avg_s = sum(saturations) / len(saturations)
    avg_l = sum(lightnesses) / len(lightnesses)
    synth_s = max(0.45, min(0.85, avg_s))
    if appearance == "dark":
        synth_l = max(0.58, min(0.78, avg_l))
    else:
        synth_l = max(0.28, min(0.45, avg_l))

    slots = ANSI_HUE_SLOTS
    n = len(slots)
    # (hex, allowed slot or None for any, base cost)
    candidates: list[tuple[str, int | None, float, set[str]]] = [
        (hexv, None, 0.0, info["keys"]) for hexv, info in pool.items()
    ]
    for j, (_name, target, _preferred, _tol) in enumerate(slots):
        synth = from_hsl(target, synth_s, synth_l)
        if synth in pool:
            synth = from_hsl(target, synth_s, min(0.95, synth_l + 0.06))
        candidates.append((synth, j, 42.0, set()))

    full = (1 << n) - 1
    dp: list[tuple[float, tuple[str | None, ...]] | None] = [None] * (1 << n)
    dp[0] = (0.0, (None,) * n)
    for hexv, only_slot, base_cost, keys in candidates:
        update: list[tuple[int, float, tuple[str | None, ...]]] = []
        for mask, state in enumerate(dp):
            if state is None:
                continue
            cost, slots_filled = state
            for j, (_, target, preferred, _tol) in enumerate(slots):
                if mask & (1 << j):
                    continue
                if only_slot is not None and j != only_slot:
                    continue
                if only_slot is not None:
                    entry_cost = base_cost
                else:
                    entry_cost = hue_distance(hsl(hexv)[0], target)
                    if keys & set(preferred):
                        entry_cost -= 10.0
                assignment = list(slots_filled)
                assignment[j] = hexv
                update.append(
                    (mask | (1 << j), cost + entry_cost, tuple(assignment))
                )
        for new_mask, new_cost, assignment in update:
            current = dp[new_mask]
            if current is None or new_cost < current[0]:
                dp[new_mask] = (new_cost, assignment)

    assignment = dp[full][1] if dp[full] else (colors.get("text", "#808080"),) * n
    return {
        slots[i][0]: assignment[i] or colors.get("text", "#808080") for i in range(n)
    }


def adjust_bright(hexc: str, appearance: str, bg: str) -> str:
    """Bright ANSI variant: lighter on dark themes, deeper on light themes."""
    h, s, l = hsl(hexc)
    if appearance == "dark":
        target_l = l + (1.0 - l) * 0.22
        target_s = min(1.0, s * 1.06)
        candidate = from_hsl(h, target_s, target_l)
        if contrast(candidate, bg) < 3.0:
            # Keep it legible first; Tern also enforces 3:1.
            l2 = l
            while contrast(from_hsl(h, s, l2), bg) < 3.0 and l2 < 0.9:
                l2 += 0.02
            candidate = from_hsl(h, s, l2)
        return candidate
    target_l = max(0.0, l * 0.82) if l > 0.35 else l
    target_s = min(1.0, s * 1.1)
    return from_hsl(h, target_s, target_l)


def ensure_contrast(hexc: str, bg: str, minimum: float, appearance: str) -> str:
    """Nudge a color away from the background until it clears ``minimum``."""
    if contrast(hexc, bg) >= minimum:
        return hexc
    h, s, l = hsl(hexc)
    step = 0.02
    if appearance == "light":
        current = l
        while contrast(from_hsl(h, s, current), bg) < minimum and current > 0.02:
            current -= step
        return from_hsl(h, s, current)
    current = l
    while contrast(from_hsl(h, s, current), bg) < minimum and current < 0.98:
        current += step
    return from_hsl(h, s, current)


def build_theme(colors: dict[str, str], appearance: str, title: str) -> dict:
    bg = colors["background"]
    fg = colors["text"]
    panel = colors.get("backgroundPanel") or mix(bg, fg, 0.06)
    element = colors.get("backgroundElement") or panel
    sidebar = colors.get("sidebarBg") or panel
    border = colors.get("border") or mix(bg, fg, 0.28)
    border_active = colors.get("borderActive") or border
    border_subtle = colors.get("borderSubtle") or mix(bg, fg, 0.14)
    muted = colors.get("textMuted") or mix(bg, fg, 0.6)
    dim = border_subtle
    accent = colors.get("primary") or colors.get("accent") or colors.get("info") or fg
    secondary = colors.get("secondary") or colors.get("syntaxKeyword") or accent
    error = colors.get("error") or colors.get("diffRemoved") or "#cc3333"
    success = colors.get("success") or colors.get("diffAdded") or "#33aa55"
    warning = colors.get("warning") or colors.get("syntaxType") or "#cc9900"
    info = colors.get("info") or colors.get("markdownLink") or accent

    syntax = {
        key: colors.get(key)
        for key in (
            "syntaxComment",
            "syntaxKeyword",
            "syntaxFunction",
            "syntaxVariable",
            "syntaxString",
            "syntaxNumber",
            "syntaxType",
            "syntaxOperator",
            "syntaxPunctuation",
        )
    }
    syntax_comment = syntax["syntaxComment"] or dim
    syntax_keyword = syntax["syntaxKeyword"] or secondary
    syntax_function = syntax["syntaxFunction"] or accent
    syntax_variable = syntax["syntaxVariable"] or fg
    syntax_string = syntax["syntaxString"] or success
    syntax_number = syntax["syntaxNumber"] or warning
    syntax_type = syntax["syntaxType"] or warning
    syntax_operator = syntax["syntaxOperator"] or syntax.get("syntaxPunctuation") or fg
    syntax_punctuation = (
        syntax.get("syntaxPunctuation") or syntax.get("syntaxOperator") or fg
    )

    code_block = colors.get("codeBlockBg") or panel
    code_header = colors.get("codeHeaderBg") or panel

    out_colors: dict[str, str] = {
        "accent": accent,
        "border": border,
        "borderAccent": border_active,
        "borderMuted": border_subtle,
        "success": success,
        "error": error,
        "warning": warning,
        "muted": muted,
        "dim": dim,
        "text": fg,
        "assistantMessageText": fg,
        "thinkingText": muted,
        "userMessageText": fg,
        "customMessageText": fg,
        "customMessageLabel": secondary,
        "toolTitle": accent,
        "toolOutput": fg,
        "mdHeading": colors.get("markdownHeading") or syntax_keyword,
        "mdLink": colors.get("markdownLink") or syntax_function,
        "mdLinkUrl": colors.get("markdownLinkText") or muted,
        "mdCode": colors.get("markdownCode") or syntax_string,
        "mdCodeBlock": colors.get("markdownCodeBlock") or colors.get("markdownCode") or fg,
        "mdCodeBlockBorder": border,
        "mdQuote": colors.get("markdownBlockQuote") or muted,
        "mdQuoteBorder": border,
        "mdHr": colors.get("markdownHorizontalRule") or border,
        "mdListBullet": colors.get("markdownListItem") or accent,
        "toolDiffAdded": colors.get("diffAdded") or success,
        "toolDiffRemoved": colors.get("diffRemoved") or error,
        "toolDiffContext": colors.get("diffContext") or muted,
        "syntaxComment": syntax_comment,
        "syntaxKeyword": syntax_keyword,
        "syntaxFunction": syntax_function,
        "syntaxVariable": syntax_variable,
        "syntaxString": syntax_string,
        "syntaxNumber": syntax_number,
        "syntaxType": syntax_type,
        "syntaxOperator": syntax_operator,
        "syntaxPunctuation": syntax_punctuation,
        "thinkingOff": dim,
        "thinkingMinimal": muted,
        "thinkingLow": info,
        "thinkingMedium": accent,
        "thinkingHigh": secondary,
        "thinkingXhigh": accent,
        "thinkingMax": accent,
        "bashMode": info,
        "pythonMode": warning,
        "btwMode": accent,
        "statusLineSep": border_subtle,
        "statusLineModel": accent,
        "statusLinePath": info,
        "statusLineGitClean": success,
        "statusLineGitDirty": warning,
        "statusLineContext": secondary,
        "statusLineSpend": info,
        "statusLineStaged": success,
        "statusLineDirty": warning,
        "statusLineUntracked": info,
        "statusLineOutput": muted,
        "statusLineCost": accent,
        "statusLineSubagents": secondary,
        "selectedBg": element,
        "userMessageBg": colors.get("bubbleBg") or panel,
        "customMessageBg": panel,
        "toolPendingBg": panel,
        "toolSuccessBg": colors.get("diffAddedBg") or mix(bg, success, 0.10),
        "toolErrorBg": colors.get("diffRemovedBg") or mix(bg, error, 0.10),
        "statusLineBg": sidebar,
    }

    # Derived omp keys are finished; enforce the omp schema.
    missing = [
        key
        for key in REQUIRED_FOREGROUND + REQUIRED_BACKGROUND
        if key not in out_colors
    ]
    if missing:
        raise ValueError(f"{title}: converter left required tokens out: {missing}")

    # Terminal palette: 0-7 normal, 8-15 bright.
    if appearance == "light":
        ansi0 = fg
        ansi7 = element
        ansi8 = border_subtle
        ansi15 = bg
    else:
        ansi0 = panel
        ansi7 = mix(fg, bg, 0.25)
        ansi8 = border_subtle
        ansi15 = fg

    hues = assign_ansi_hues(colors, appearance)
    red = hues["red"]
    green = hues["green"]
    yellow = hues["yellow"]
    blue = hues["blue"]
    magenta = hues["magenta"]
    cyan = hues["cyan"]

    normal = [ansi0, red, green, yellow, blue, magenta, cyan, ansi7]
    bright = [
        ansi8,
        adjust_bright(red, appearance, bg),
        adjust_bright(green, appearance, bg),
        adjust_bright(yellow, appearance, bg),
        adjust_bright(blue, appearance, bg),
        adjust_bright(magenta, appearance, bg),
        adjust_bright(cyan, appearance, bg),
        ansi15,
    ]
    # ANSI 0 (black on dark, otherwise the darkest ink) and 15 (white on
    # light, otherwise the brightest ink) double as fills; leave them raw.
    # Every other slot clears Tern's 3:1 ANSI minimum up front.
    ansi = [
        c if index in (0, 15) else ensure_contrast(c, bg, 3.0, appearance)
        for index, c in enumerate(normal + bright)
    ]

    return {
        "name": title,
        "colors": out_colors,
        "export": {
            "pageBg": bg,
            "cardBg": code_block or panel,
            "infoBg": code_header or element,
        },
        "terminal": {
            "background": bg,
            "foreground": fg,
            "chrome": sidebar,
            "widget": element,
            "cursor": accent,
            "ansi": ansi,
        },
    }


def title_for(theme_id: str) -> str:
    return " ".join(part.capitalize() for part in theme_id.split("-"))


def collect(source: Path) -> list[dict]:
    themes: list[dict] = []
    seen: set[str] = set()
    for directory, group_id in (
        (source / "src" / "themes", "presets"),
        (source / "src" / "custom-presets", "characters"),
    ):
        paths = sorted(directory.glob("*.json"))
        for path in paths:
            theme_id = path.stem
            if theme_id == "MANIFEST":
                continue
            if group_id == "presets" and theme_id in BUILTIN_EQUIVALENTS:
                continue
            if theme_id in seen:
                raise ValueError(f"{path}: duplicate theme id {theme_id}")
            seen.add(theme_id)
            opportunities = source_looks(path)
            for appearance, colors in opportunities:
                title = title_for(theme_id)
                theme = build_theme(colors, appearance, title)
                themes.append(
                    {
                        "id": theme_id,
                        "appearance": appearance,
                        "title": title,
                        "group": group_id,
                        "source": str(path.relative_to(source)),
                        "theme": theme,
                    }
                )
    return themes


def catalog_for(themes: list[dict]) -> dict:
    groups = [
        {"id": "presets", "title": "OpenCode presets", "themes": []},
        {"id": "characters", "title": "Character palettes", "themes": []},
    ]
    by_id: dict[str, dict] = {}
    for group in groups:
        for entry in themes:
            if entry["group"] != group["id"]:
                continue
            record = by_id.get(entry["id"])
            if record is None:
                record = {
                    "id": entry["id"],
                    "title": entry["title"],
                    "files": [],
                }
                by_id[entry["id"]] = record
                group["themes"].append(record)
            record["files"].append(f"{entry['appearance']}-{entry['id']}.json")
    return {"groups": groups}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent.parent / "themes")
    args = parser.parse_args()

    if not (args.source / "src" / "themes").is_dir():
        print(f"error: {args.source} is not a dsh-opencode-palette checkout", file=sys.stderr)
        return 2

    themes = collect(args.source)
    args.out.mkdir(parents=True, exist_ok=True)
    for entry in themes:
        target = args.out / f"{entry['appearance']}-{entry['id']}.json"
        target.write_text(json.dumps(entry["theme"], indent=2, ensure_ascii=False) + "\n")
    catalog_path = args.out.parent / "palettes.json"
    catalog_path.write_text(json.dumps(catalog_for(themes), indent=2, ensure_ascii=False) + "\n")

    print(f"wrote {len(themes)} theme looks across {len({t['id'] for t in themes})} themes to {args.out}")
    print(f"wrote {catalog_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
