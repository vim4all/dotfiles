#!/bin/bash
# App launcher ($mod+d): rofi with its .desktop cache. Reading some hundred small
# files takes seconds when they aren't in memory (hard disk). The cache is rebuilt
# when a folder changed (app installed or removed); after editing a .desktop file
# in place, `touch` its folder.
cache=${XDG_CACHE_HOME:-$HOME/.cache}/rofi-drun-desktop.cache
args=()
IFS=: read -ra dirs <<<"${XDG_DATA_HOME:-$HOME/.local/share}:${XDG_DATA_DIRS:-/usr/local/share:/usr/share:/var/lib/snapd/desktop}"
for d in "${dirs[@]}"; do
  [ "$d/applications" -nt "$cache" ] && args=(-drun-reload-desktop-cache)
done
exec rofi -show drun -drun-use-desktop-cache "${args[@]}"
