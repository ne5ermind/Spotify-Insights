import os

from sqlalchemy.engine import URL


SECRET_KEY = os.environ["SUPERSET_SECRET_KEY"]
SQLALCHEMY_DATABASE_URI = URL.create(
    "postgresql+psycopg2", username="spotify", password=os.environ["POSTGRES_PASSWORD"],
    host="postgres", database="superset",
).render_as_string(hide_password=False)

ENABLE_PROXY_FIX = False

THEME_MODE = os.environ.get("SPOTIFY_THEME", "dark")
if THEME_MODE not in {"dark", "light"}:
    raise ValueError("SPOTIFY_THEME must be 'dark' or 'light'")

DARK_THEME = {
    "algorithm": "dark",
    "token": {
        "colorPrimary": "#b9a7f5",
        "colorInfo": "#a9c8f4",
        "colorSuccess": "#9edbc8",
        "colorWarning": "#f4d5a4",
        "colorError": "#f2afbb",
        "colorBgBase": "#151723",
        "colorBgLayout": "#151723",
        "colorBgContainer": "#202334",
        "colorBgElevated": "#292d41",
        "colorText": "#f0edf8",
        "colorTextSecondary": "#c4bfd6",
        "colorBorderSecondary": "#41465e",
        "borderRadius": 8,
    },
}
LIGHT_THEME = {
    "algorithm": "default",
    "token": {
        "colorPrimary": "#6149a3",
        "colorInfo": "#35649f",
        "borderRadius": 8,
    },
}
THEME_DEFAULT = DARK_THEME if THEME_MODE == "dark" else LIGHT_THEME
THEME_DARK = None

EXTRA_CATEGORICAL_COLOR_SCHEMES = [{
    "id": "spotify_pastel",
    "label": "Spotify Pastel",
    "colors": [
        "#b9a7f5", "#9edbc8", "#f4bbce", "#a9c8f4", "#f4d5a4",
        "#d4e4ae", "#e0acf2", "#a6d9e8", "#f3b49f", "#c5c6e8",
    ],
}]
