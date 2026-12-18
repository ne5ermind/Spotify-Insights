"""Use date-only cell tooltips for the Spotify calendar in Superset 6.0."""

from pathlib import Path


assets = Path("/app/superset/static/assets")
# Match the bundled cell tooltip only. The legend uses a separate formatter.
original = (
    r'(e=>`\n      ${t.options.timeFormatter(e.t)}: '
    r'<strong>${t.options.valueFormatter(e.v)}</strong>\n    `)'
)
replacement = (
    r'(e=>{const date=t.options.timeFormatter(e.t);'
    r'return /^\d{2}-\d{2}$/.test(date)?date:'
    r'`\n      ${date}: <strong>${t.options.valueFormatter(e.v)}</strong>\n    `})'
)

matches = []
for asset in assets.glob("*.chunk.js"):
    content = asset.read_text(encoding="utf-8")
    if original in content:
        matches.append((asset, content))

if len(matches) != 1 or matches[0][1].count(original) != 1:
    raise RuntimeError("Expected exactly one Superset 6.0 calendar cell tooltip")
asset, content = matches[0]
asset.write_text(content.replace(original, replacement), encoding="utf-8")
