"""Create and update the Spotify dashboard."""
import json
import os

from flask import g
from sqlalchemy.engine import URL
from superset.app import create_app
from superset.extensions import appbuilder, db

from charts import (
    CHART_ROWS, DIVERSITY_CHART, METRICS, MOST_ACTIVE_DAY,
    TRACK_METRICS_ROW, VISUAL_ROWS, WEEKLY_HEATMAP,
)


SLUG = "spotify-insights"
DASHBOARD_VERSION = "spotify_final_dashboard"
TRACK_METRICS_VERSION = "spotify_track_metrics"
DASHBOARD_ROWS = CHART_ROWS + VISUAL_ROWS
KPI_HEIGHT = 24


def create_dataset(owner):
    from superset.connectors.sqla.models import SqlaTable
    from superset.models.core import Database

    database = Database(database_name="Spotify Analytics", expose_in_sqllab=False)
    database.set_sqlalchemy_uri(URL.create(
        "postgresql+psycopg2", username="spotify_read",
        password=os.environ["SPOTIFY_READER_PASSWORD"], host="postgres", database="spotify",
    ).render_as_string(hide_password=False))
    db.session.add(database)
    db.session.flush()
    dataset = SqlaTable(
        database=database, catalog=None, schema="public", table_name="listening_events",
        main_dttm_col="listened_at", owners=[owner], cache_timeout=-1,
    )
    dataset.fetch_metadata()
    add_metrics(dataset, METRICS)
    db.session.add(dataset)
    db.session.flush()
    return dataset


def add_metrics(dataset, names):
    from superset.connectors.sqla.models import SqlMetric

    existing = {metric.metric_name for metric in dataset.metrics}
    for name in names:
        if name not in existing:
            title, expression = METRICS[name]
            dataset.metrics.append(SqlMetric(metric_name=name, verbose_name=title, expression=expression))


def create_chart(dataset, owner, title, viz_type, config):
    from superset.models.slice import Slice

    chart = Slice(
        slice_name=title, viz_type=viz_type, datasource_id=dataset.id, datasource_type="table",
        owners=[owner], cache_timeout=-1,
        params=json.dumps({
            "datasource": f"{dataset.id}__table", "viz_type": viz_type,
            "granularity_sqla": "listened_at", "time_range": "No filter",
            "adhoc_filters": [], "row_limit": 5000, "color_scheme": "spotify_pastel", **config,
        }, ensure_ascii=False),
    )
    db.session.add(chart)
    db.session.flush()
    return chart


def component(kind, id_, parents, children, **meta):
    return {"type": kind, "id": id_, "parents": parents, "children": children, "meta": meta}


def layout(rows):
    root, grid, header = "ROOT_ID", "GRID_ID", "HEADER_ID"
    grid_rows = []
    tree = {
        "DASHBOARD_VERSION_KEY": "v2",
        root: component("ROOT", root, [], [grid]),
        grid: component("GRID", grid, [root], grid_rows),
        header: component("HEADER", header, [], [], text="Пульс · Spotify Insights"),
    }
    for index, row in enumerate(rows):
        row_id = f"ROW-{index}"
        grid_rows.append(row_id)
        cells = []
        tree[row_id] = component("ROW", row_id, [root, grid], cells, background="BACKGROUND_TRANSPARENT")
        for chart in row:
            cell = f"CHART-{chart.id}"
            cells.append(cell)
            tree[cell] = component(
                "CHART", cell, [root, grid, row_id], [], chartId=chart.id,
                width=12 // len(row),
                height=chart_height(chart),
                sliceName=chart.slice_name, uuid=str(chart.uuid),
            )
    return tree


def chart_height(chart):
    if chart.viz_type == "big_number" or chart.slice_name == MOST_ACTIVE_DAY:
        return KPI_HEIGHT
    return 32 if chart.viz_type == "pie" else 48


def filter_config(dataset_id, id_, name, column=None):
    control = {"enableEmptyFilter": False, "multiSelect": True, "searchAllOptions": False}
    return {
        "id": f"NATIVE_FILTER-{id_}", "name": name, "type": "NATIVE_FILTER",
        "filterType": "filter_select" if column else "filter_time",
        "targets": [{"datasetId": dataset_id, "column": {"name": column}}] if column else [{}],
        "defaultDataMask": {"extraFormData": {}, "filterState": {}},
        "controlValues": control if column else {},
        "cascadeParentIds": [], "scope": {"rootPath": ["ROOT_ID"], "excluded": []},
        "description": "",
    }


def update_chart(chart, viz_type, config):
    params = json.loads(chart.params or "{}")
    params.setdefault("color_scheme", "spotify_pastel")
    params.update(config, viz_type=viz_type)
    chart.viz_type = viz_type
    chart.params = json.dumps(params, ensure_ascii=False)
    chart.query_context = None


def remove_chart_from_dashboard(dashboard, title, viz_type, remaining_row_titles=()):
    retired = {chart.id for chart in dashboard.slices
               if chart.slice_name == title and chart.viz_type == viz_type}
    if not retired:
        return

    tree = json.loads(dashboard.position_json or "{}")
    for cell in list(tree.values()):
        if not isinstance(cell, dict) or cell.get("type") != "CHART" or cell["meta"]["chartId"] not in retired:
            continue
        parent = tree[cell["parents"][-1]]
        parent["children"].remove(cell["id"])
        del tree[cell["id"]]
        if parent["type"] == "ROW" and not parent["children"]:
            tree[parent["parents"][-1]]["children"].remove(parent["id"])
            del tree[parent["id"]]
        elif parent["type"] == "ROW" and len(parent["children"]) == len(remaining_row_titles) and {
            tree[child_id]["meta"].get("sliceName") for child_id in parent["children"]
        } == set(remaining_row_titles):
            for child_id in parent["children"]:
                tree[child_id]["meta"]["width"] = 6
    dashboard.position_json = json.dumps(tree, ensure_ascii=False)
    dashboard.slices[:] = [chart for chart in dashboard.slices if chart.id not in retired]


def get_dataset():
    from superset.connectors.sqla.models import SqlaTable
    from superset.models.core import Database

    return (
        db.session.query(SqlaTable).join(Database)
        .filter(Database.database_name == "Spotify Analytics", SqlaTable.table_name == "listening_events")
        .one()
    )


def update_dashboard(dashboard, owner):
    remove_chart_from_dashboard(dashboard, "Время по типам контента и месяцам", "echarts_area")
    remove_chart_from_dashboard(
        dashboard, "Средняя доля дослушивания по месяцам", "echarts_timeseries_line",
        remaining_row_titles=[spec[0] for spec in TRACK_METRICS_ROW],
    )
    metadata = json.loads(dashboard.json_metadata or "{}")
    if metadata.get(DASHBOARD_VERSION):
        return

    dataset = get_dataset()
    charts = {chart.slice_name: chart for chart in dashboard.slices
              if chart.datasource_type == "table" and chart.datasource_id == dataset.id}
    if metadata.get("spotify_layout_v3") and dashboard.position_json:
        tree = json.loads(dashboard.position_json)
        kpis = [spec for row in DASHBOARD_ROWS for spec in row if spec[1] == "big_number"]
        for title, viz_type, config in [*kpis, WEEKLY_HEATMAP]:
            if title in charts:
                update_chart(charts[title], viz_type, config)
        resized = {charts[title].id for title in [MOST_ACTIVE_DAY, *(spec[0] for spec in kpis)]
                   if title in charts}
        for node in tree.values():
            if isinstance(node, dict) and node.get("type") == "CHART" and node["meta"]["chartId"] in resized:
                node["meta"]["height"] = KPI_HEIGHT
    else:
        rows = []
        for specs in DASHBOARD_ROWS:
            row = []
            for title, viz_type, config in specs:
                chart = charts.get(title)
                if chart is None:
                    chart = create_chart(dataset, owner, title, viz_type, config)
                else:
                    update_chart(chart, viz_type, config)
                row.append(chart)
            rows.append(row)
        dashboard.slices[:] = [chart for row in rows for chart in row]
        tree = layout(rows)

    dashboard.position_json = json.dumps(tree, ensure_ascii=False)
    metadata[DASHBOARD_VERSION] = True
    dashboard.json_metadata = json.dumps(metadata, ensure_ascii=False)


def add_track_metrics_row(dashboard, owner):
    metadata = json.loads(dashboard.json_metadata or "{}")
    if metadata.get(TRACK_METRICS_VERSION):
        title, viz_type, config = DIVERSITY_CHART
        for chart in dashboard.slices:
            if chart.slice_name == title and chart.viz_type == viz_type:
                metrics = config["metrics"]
                if json.loads(chart.params or "{}").get("metrics") != metrics:
                    update_chart(chart, viz_type, {"metrics": metrics})
        return

    dataset = get_dataset()
    add_metrics(dataset, ("discovery_rate", "completion_rate"))
    row = [create_chart(dataset, owner, *spec) for spec in TRACK_METRICS_ROW]
    dashboard.slices.extend(row)

    tree = json.loads(dashboard.position_json)
    fragment = layout([row])
    row_id = "ROW-track-metrics"
    node = fragment["ROW-0"]
    node["id"] = row_id
    tree[row_id] = node
    for cell_id in node["children"]:
        cell = fragment[cell_id]
        cell["parents"][-1] = row_id
        tree[cell_id] = cell
    tree["GRID_ID"]["children"].append(row_id)
    dashboard.position_json = json.dumps(tree, ensure_ascii=False)
    metadata[TRACK_METRICS_VERSION] = True
    dashboard.json_metadata = json.dumps(metadata, ensure_ascii=False)


def seed():
    from superset.models.dashboard import Dashboard

    security = appbuilder.sm
    admin = security.find_user(username="admin")
    if admin is None:
        admin = security.add_user(
            "admin", "Spotify", "Admin", "admin@localhost",
            security.find_role("Admin"), password=os.environ["SUPERSET_ADMIN_PASSWORD"],
        )
    if not admin:
        raise RuntimeError("Could not create the Superset administrator")
    g.user = admin
    dashboard = db.session.query(Dashboard).filter_by(slug=SLUG).one_or_none()
    if dashboard:
        update_dashboard(dashboard, admin)
        add_track_metrics_row(dashboard, admin)
        db.session.commit()
        return
    dataset = create_dataset(admin)
    rows = [[create_chart(dataset, admin, *chart) for chart in row]
            for row in [*DASHBOARD_ROWS, TRACK_METRICS_ROW]]
    dashboard = Dashboard(
        dashboard_title="Пульс · Spotify Insights", slug=SLUG, published=True, owners=[admin],
        slices=[chart for row in rows for chart in row],
        position_json=json.dumps(layout(rows), ensure_ascii=False),
        json_metadata=json.dumps({
            DASHBOARD_VERSION: True,
            TRACK_METRICS_VERSION: True,
            "native_filter_configuration": [
                filter_config(dataset.id, "period", "Период"),
                filter_config(dataset.id, "kind", "Тип контента", "kind"),
                filter_config(dataset.id, "platform", "Платформа", "platform"),
                filter_config(dataset.id, "country", "Страна", "country"),
            ],
        }, ensure_ascii=False),
    )
    db.session.add(dashboard)
    db.session.commit()


if __name__ == "__main__":
    with create_app().test_request_context():
        seed()
