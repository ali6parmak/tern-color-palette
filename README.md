# Tern OpenCode Palettes

51 custom themes (**72 looks**) for [Tern](https://stencil.so/tern), ported
from [`dsh-opencode-palette`](https://github.com/FeatherHunter/dsh-opencode-palette):
the opencode editor palettes plus the custom character/IP palettes (Genshin,
Kuromi, Harry Potter, Cyberpunk 2077, …).

Each theme is a regular Tern/omp theme file (`.json`) that appears in Tern's
theme picker with its own swatches, previews live, can be selected with
`tern theme "<name>"`, and works as a dark or light look exactly like a
built-in theme.

## Themes

**Dark + light (21):** Amoled, Carbonfox, Cobalt2, Cursor, Everforest,
Flexoki, Kanagawa, Lucent Orng, Material, Matrix, Mercury, Oc 2, Onedarkpro,
Opencode, Orng, Osaka Jade, Palenight, Shadesofpurple, Vercel, Vesper, Zenburn.

**Dark only (17):** Aura, Ayu, Catppuccin Frappe, Catppuccin Macchiato,
Cyberpunk 2077, Dc Comics, Evangelion, Genshin Night, Harry Potter, Mario
Night, Marvel, Naruto Night, Nightowl, Pokemon, Star Wars, Transformers,
Ultraman.

**Light only (13):** Disney, Doraemon, Dragon Ball, Evangelion Day, Genshin,
Hello Kitty, Kuromi, Lego, Mario, Naruto, One Piece, Sailor Moon, Zelda.

Not included because Tern already ships equivalent built-ins: Catppuccin,
Dracula, GitHub, Gruvbox, Monokai, Nord, One Dark (`one`), Rosé Pine,
Solarized, Synthwave '84 (`synthwave`), Tokyo Night.

## Install

### As a plugin (opt-in, recommended)

The repository is also a Tern plugin. It bundles the themes and copies only
the ones you choose into Tern's `themes` folder — nothing appears in the
Appearance picker until you install a set or a single theme.

```sh
tern plugin install github.com/ali6parmak/tern-color-palette
```

(or `tern plugin install /path/to/tern-color-palette` for a local checkout).
Open the command palette (`Ctrl+Shift+P` / `⌘K`) and search for **Tern Color
Palette**:

- **Manage themes…** — one picker listing sets (install/remove OpenCode
  presets, character palettes, or everything) and all 51 themes with their
  installed state. Pick a row to install it; pick an installed theme again to
  remove it. The manager reopens until you press Esc.
- **Install all themes** — bulk install.
- **Remove all installed themes** — deletes only the files this plugin owns.

Installed themes appear in **Settings › Appearance › Theme** and **Change
theme…** (`Ctrl+Shift+M` / `⌃⌘T`) like any other custom theme. The plugin
records which files it wrote and refuses to overwrite or delete a theme file
with the same name that it did not create.

### Manually (raw files)

Copy the theme files into Tern's `themes` folder (create it if it does not
exist — Tern does not create it for you):

```sh
mkdir -p ~/.config/tern/themes
cp themes/*.json ~/.config/tern/themes/
```

Paths on other platforms:

- macOS: `~/Library/Application Support/Tern/themes/`
- Windows: `%APPDATA%\Tern\themes\`
- Any platform with `TERN_CONFIG_DIR`: `$TERN_CONFIG_DIR/themes/`

Tern watches the folder live: new files show up in about a second. Open
**Settings › Appearance › Theme**, press **Change theme…**, or run
`tern theme "<name>"`. Dark and light looks of one theme are paired
automatically (`dark-genshin-night.json` shows as *Genshin Night*).

Theme files are `<appearance>-<id>.json` (Tern's two-look naming): themes
with both looks have two files sharing an id; single-look themes have only
the one they support. `palettes.json` lists every bundled theme and the two
sets for the plugin.

## How the palettes are mapped

The source palettes are DSH (opencode) UI palettes, not terminal schemes.
`scripts/convert.py` turns each one into a complete omp theme file:

- **Semantic tokens** keep their roles: DSH `background`/`backgroundPanel`/
  `backgroundElement`/`sidebarBg` feed Tern's terminal background, chrome and
  widget surfaces; `text`/`textMuted` feed text and muted text; status colors,
  markdown colors, diff colors and all nine `syntax*` colors map one-to-one to
  their omp counterparts.
- **omp tokens DSH does not have** (thinking borders, status-line segments,
  code-block borders, etc.) are derived from the same palette rather than
  invented freely.
- **Terminal ANSI colors** (none exist in the source) are chosen by matching
  the six ANSI hue targets against the palette's own chromatic colors, with
  semantic bonuses for appropriately named slots; bright variants are nudged
  away from the background and every non-fill ANSI slot clears Tern's 3:1
  contrast minimum. Palettes that lack a hue (monochrome themes, or a theme
  whose "success" is blue) get a synthesized ANSI hue in the palette's own
  saturation/lightness instead of a mislabeled one.
- **Dark/light classification** comes from each look's background luminance,
  checked against the source's declared appearance for custom presets.
- omp tokens Tern adjusts for legibility (text, syntax, accents) are left as
  authored, so Tern applies its normal in-hue legibility pass exactly as it
  does for built-in themes.

Regenerate the themes:

```sh
python3 scripts/convert.py --source ~/projects/dsh-opencode-palette
```

## Credits and license

Original palettes: [dsh-opencode-palette](https://github.com/FeatherHunter/dsh-opencode-palette)
by FeatherHunter (MIT), itself based on opencode's MIT theme assets and the
themes credited in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Tern
conversion and generator: MIT, see [LICENSE](LICENSE).
