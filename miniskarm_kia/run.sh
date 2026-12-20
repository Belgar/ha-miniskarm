#!/usr/bin/with-contenv bashio
# Läs add-on-alternativ och starta miniskärmen.
export BRIGHTNESS="$(bashio::config 'brightness')"
export UPDATE_SECONDS="$(bashio::config 'update_seconds')"
export BJORKLOVEN_TEXT="$(bashio::config 'bjorkloven_text')"

cd /opt
exec python3 /opt/miniskarm.py
