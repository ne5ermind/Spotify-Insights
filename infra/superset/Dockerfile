FROM apache/superset:6.0.0
USER root
RUN uv pip install --python /app/.venv/bin/python --no-cache psycopg2-binary==2.9.11
COPY bootstrap.py charts.py init.sh superset_config.py /opt/spotify-superset/
COPY patch_calendar.py /opt/spotify-superset/
RUN /app/.venv/bin/python /opt/spotify-superset/patch_calendar.py
USER superset
