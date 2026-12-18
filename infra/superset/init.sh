#!/bin/sh
set -eu

superset db upgrade
superset init
python /opt/spotify-superset/bootstrap.py
