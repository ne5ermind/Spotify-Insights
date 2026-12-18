"""Superset metrics and charts for the Spotify dashboard."""

METRICS = {
    "hours": ("Часы", "COALESCE(SUM(ms), 0) / 3600000.0"),
    "plays": ("Прослушивания от 30 с", "COALESCE(SUM(play), 0)"),
    "active_days": ("Активные дни", "COUNT(DISTINCT active_day)"),
    "artists": ("Исполнители", "COUNT(DISTINCT music_artist)"),
    "tracks": ("Треки", "COUNT(DISTINCT music_track)"),
    "discovery_rate": ("Доля новой музыки",
                       "COUNT(DISTINCT music_track) FILTER (WHERE new_track) * 1.0 "
                       "/ NULLIF(COUNT(DISTINCT music_track), 0)"),
    "completion_rate": ("Средняя доля дослушивания",
                        "AVG(ms::numeric / duration_ms) "
                        "FILTER (WHERE kind = 'music' AND duration_ms > 0)"),
    "discoveries": ("Новые исполнители", "COALESCE(SUM(new_artist), 0)"),
    "average_day": ("Часов за активный день",
                    "SUM(ms) / 3600000.0 / NULLIF(COUNT(DISTINCT active_day), 0)"),
    "streak": ("Дней подряд", "public.longest_streak(ARRAY_AGG(DISTINCT active_day) "
               "FILTER (WHERE active_day IS NOT NULL))"),
    "top_five_rate": ("Доля времени у пяти лидеров",
                      "public.top_five_share(ARRAY_AGG(music_artist) FILTER (WHERE music_artist IS NOT NULL), "
                      "ARRAY_AGG(ms) FILTER (WHERE music_artist IS NOT NULL))"),
}


def trend(metric, percentage=False):
    return METRICS[metric][0], "big_number", {
        "metric": metric,
        "y_axis_format": ".1%" if percentage else ",.2~f",
        "x_axis": "listened_at", "time_grain_sqla": "P1M",
        "aggregation": "raw", "show_trend_line": True,
    }


def series(title, metric, grain, number_format=None):
    return title, "echarts_timeseries_line", {
        "x_axis": "listened_at", "time_grain_sqla": grain, "metrics": [metric],
        "row_limit": 10000,
        **({"y_axis_format": number_format} if number_format else {}),
    }


def table(title, dimensions, condition=None, metrics=("hours", "plays"), limit=30):
    filters = []
    if condition:
        filters.append({
            "clause": "WHERE", "expressionType": "SQL", "sqlExpression": condition,
            "filterOptionName": "scope-" + dimensions[0],
        })
    return title, "table", {
        "query_mode": "aggregate", "groupby": dimensions, "metrics": list(metrics),
        "row_limit": limit, "order_desc": True, "timeseries_limit_metric": metrics[0],
        "adhoc_filters": filters,
    }


def sql_dimension(label, expression):
    return {"expressionType": "SQL", "label": label, "sqlExpression": expression}


WEEKLY_HEATMAP = (
    "Часы по дням недели и времени суток", "heatmap_v2",
    {
        "x_axis": sql_dimension("Время суток", "LPAD(listen_hour::text, 2, '0') || ':00'"),
        "groupby": sql_dimension(
            "День недели", "(ARRAY['1 Пн', '2 Вт', '3 Ср', '4 Чт', '5 Пт', '6 Сб', '7 Вс'])[weekday]",
        ),
        "metric": {"expressionType": "SQL", "label": "Прослушано, ч", "sqlExpression": METRICS["hours"][1]},
        "y_axis_format": ",.2~f", "show_percentage": False,
        "row_limit": 168, "linear_color_scheme": "blue_white_yellow", "normalize_across": "heatmap",
        "sort_x_axis": "alpha_asc", "sort_y_axis": "alpha_desc",
    },
)
TOP_ARTISTS_TREEMAP = (
    "Время у 20 ведущих исполнителей", "treemap_v2", {
        "groupby": ["artist"], "metric": "hours", "row_limit": 20, "sort_by_metric": True,
        "adhoc_filters": [{"clause": "WHERE", "expressionType": "SQL",
                           "sqlExpression": "music_artist IS NOT NULL"}],
        "number_format": ",.2~f",
    },
)

MOST_ACTIVE_DAY = "Самый активный день"
MONTHLY_LISTENING = ("Прослушивания по месяцам", "echarts_timeseries_bar", {
    "x_axis": "listened_at", "time_grain_sqla": "P1M",
    "metrics": ["plays"], "y_axis_format": ",d",
})
CALENDAR = "Календарь прослушиваний"
CALENDAR_DATE_FORMAT = "%d-%m"
CHART_ROWS = [
    [trend("hours"), trend("plays"), trend("active_days")],
    [trend("artists"), trend("tracks"), trend("average_day")],
    [trend("streak"), trend("top_five_rate", percentage=True),
     table(MOST_ACTIVE_DAY, ["listened_day"], "ms > 0", limit=1)],
    [series("Динамика по дням", "hours", "P1D"), MONTHLY_LISTENING],
    [(CALENDAR, "cal_heatmap", {
        "metrics": ["hours"], "domain_granularity": "year", "subdomain_granularity": "day",
        "x_axis_time_format": CALENDAR_DATE_FORMAT,
        "row_limit": 10000, "time_range": "2 years ago : now",
    }),
     series("Открытия по месяцам", "discoveries", "P1M")],
    [table("Исполнители по времени", ["artist"], "music_artist IS NOT NULL"),
     table("Треки по времени", ["track", "artist", "music_track"], "music_track IS NOT NULL"),
     table("Альбомы по времени", ["album", "artist"], "music_album IS NOT NULL")],
    [WEEKLY_HEATMAP, TOP_ARTISTS_TREEMAP],
    [table("Платформы", ["platform"]), table("Типы контента", ["kind"]), table("Страны", ["country"])],
]

DIVERSITY_CHART = series("Разнообразие прослушивания по месяцам", {
    "expressionType": "SQL",
    "label": "Уникальные треки",
    "sqlExpression": METRICS["tracks"][1],
}, "P1M", ",d")
TRACK_METRICS_ROW = [
    DIVERSITY_CHART,
    series("Доля новой музыки по месяцам", "discovery_rate", "P1M", ".1%"),
]


def donut(title, dimension, metric, filters=None):
    return title, "pie", {
        "groupby": [dimension], "metric": metric, "donut": True,
        "innerRadius": 54, "outerRadius": 84, "show_legend": True,
        "legendOrientation": "bottom", "legendType": "scroll",
        "show_labels": True, "sort_by_metric": True, "label_type": "percent", "number_format": ",.2~f",
        "adhoc_filters": filters or [], "row_limit": 20,
    }


def flag_donut(title, column, yes, no):
    return donut(
        title, sql_dimension(title, f"CASE WHEN {column} = 1 THEN '{yes}' ELSE '{no}' END"),
        {"expressionType": "SQL", "label": "События", "sqlExpression": "COUNT(*)"},
        [{"clause": "WHERE", "expressionType": "SQL", "sqlExpression": f"{column} IS NOT NULL"}],
    )


VISUAL_ROWS = [
    [
        donut("Время по типам контента", "kind", "hours"),
        donut("Ночное и дневное прослушивание", sql_dimension(
            "Время суток", "CASE WHEN listen_hour < 6 THEN '00:00–06:00' ELSE '06:00–00:00' END",
        ), "hours"),
    ],
    [
        flag_donut("Доля пропусков", "skipped", "Пропущено", "Без пропуска"),
        flag_donut("Режим воспроизведения", "shuffle", "Случайный", "По порядку"),
    ],
]
