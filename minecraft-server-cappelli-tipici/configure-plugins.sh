#!/bin/sh
# Applies the settings this server needs on top of each plugin's default config, before the server starts.
# A file the plugin has not generated yet is skipped, so a fresh install picks these up from its second start.
# Never fails: a problem here must not keep the server down.
# Usage: configure-plugins.sh [data-dir]

plugins="${1:-/data}/plugins"

# edit <file> <command reading the file on stdin and writing the new content to stdout>
edit() {
  file="$plugins/$1"
  shift
  [ -f "$file" ] || return 0
  tmp=$(mktemp) || return 0
  # Writing through the existing file keeps its owner and mode.
  if "$@" <"$file" >"$tmp" && [ -s "$tmp" ] && ! cmp -s "$tmp" "$file"; then
    cat "$tmp" >"$file" && echo "configure-plugins: updated ${file#"$plugins"/}"
  fi
  rm -f "$tmp"
}

# Essentials commands that would replace vanilla ones the LuckPerms builder group relies on are
# disabled; new players get no kit or broadcast; respawning is left to the server.
essentials() {
  awk '
    { sub(/\r$/, "") } # some plugins write CRLF
    skip && (/^ *-/ || /^ +#/) { next }
    { skip = 0 }
    /^disabled-commands:/ {
      print "disabled-commands:"
      n = split("tp teleport give gamemode time weather kill clear enchant xp", c, " ")
      for (i = 1; i <= n; i++) print "  - " c[i]
      skip = 1
      next
    }
    /^[^ #]/ { top = $1 }
    top == "newbies:" && /^  kit:/ { print "  kit: \047\047"; next }
    top == "newbies:" && /^  announce-format:/ { print "  announce-format: \047\047"; next }
    /^respawn-listener-priority:/ { print "respawn-listener-priority: none"; next }
    { print }
  '
}

# Multiverse would otherwise reset builders from creative and flight on every world change.
multiverse() {
  awk '
    { sub(/\r$/, "") } # some plugins write CRLF
    /^[^ #]/ { top = $1 }
    top == "world:" && /^  enforce-gamemode:/ { print "  enforce-gamemode: false"; next }
    top == "world:" && /^  enforce-flight:/ { print "  enforce-flight: false"; next }
    { print }
  '
}

# ClearLaggEnhanced only clears on /lagg clear: no timer and no entity limits.
clearlagg_modules() {
  awk '
    { sub(/\r$/, "") } # some plugins write CRLF
    /^[^ #]/ { top = $1 }
    top == "modules:" && /^  (mob-limiter|spawner-limiter|misc-entity-limiter):/ { sub(/:.*/, ": false") }
    top == "modules:" && /^  entity-clearing:/ { sub(/:.*/, ": true") }
    { print }
  '
}

clearlagg_clearing() {
  awk '
    { sub(/\r$/, "") } # some plugins write CRLF
    /^[^ #]/ { top = $1 }
    /^interval:/ { print "interval: 2147483647"; next }
    top == "adaptive-interval:" && /^  enabled:/ { print "  enabled: false"; next }
    { print }
  '
}

edit Essentials/config.yml essentials
edit Multiverse-Core/config.yml multiverse
edit ClearLaggEnhanced/config.yml clearlagg_modules
edit ClearLaggEnhanced/module/entity-clearing/config.yml clearlagg_clearing
edit BlueMap/core.conf sed 's/^accept-download:.*/accept-download: true/'

exit 0
