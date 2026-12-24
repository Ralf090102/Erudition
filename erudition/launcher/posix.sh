#!/bin/sh
''':'
# Erudition's launcher, written by `erudition upgrade`: it becomes the version that `current` names.
e_home=@HOME@
e_ask=@ASK@

e_hook='' e_guard='' e_scope=''
for e_word in "$@"; do
  case $e_word in
  hook) e_hook=x ;;
  git-guard) e_guard=x ;;
  --scope | --scope=*) e_scope=x ;;
  esac
done
is_guard() { case $e_hook$e_guard$e_scope in xxx) return 0 ;; *) return 1 ;; esac; }

is_version() {
  case $1 in
  *[!0123456789.]* | .* | *. | *..* | *.*.*.* | 0[0-9]* | *.0[0-9]*) return 1 ;;
  *[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]*) return 1 ;;
  *.*.*) return 0 ;;
  *) return 1 ;;
  esac
}

has() { [ -f "$1" ] && [ -s "$1" ]; }
is_whole() { has "$e_home/versions/$1/bin/python" && [ -x "$e_home/versions/$1/bin/python" ] && has "$e_home/versions/$1/bin/erudition"; }

is_newer() {
  e_mine=$1. e_best=$2.
  while [ -n "$e_mine" ]; do
    [ "${e_mine%%.*}" -gt "${e_best%%.*}" ] && return 0
    [ "${e_mine%%.*}" -lt "${e_best%%.*}" ] && return 1
    e_mine=${e_mine#*.} e_best=${e_best#*.}
  done
  return 1
}

become() {
  e_bin=$e_home/versions/$1/bin
  shift
  is_guard || exec "$e_bin/python" -P "$e_bin/erudition" "$@"
  # platform: bash 3.2, which is macOS' sh, ends the script with 128 when it can't start another process.
  trap 'exit 2' 0
  # platform: a shell says on stderr that its child was killed, and a write to a pipe that nobody reads kills the shell.
  trap '' PIPE
  e_said=0
  "$e_bin/python" -P -c "$e_ask" "$e_bin/erudition" "$@" || e_said=$?
  # platform: Claude Code lets a command through unless its hook exits 2, whatever else went wrong.
  case $e_said in @YES@) trap - 0 && exit 0 ;; *) exit 2 ;; esac
}

e_version='' e_more=''
if [ -f "$e_home/current" ] && { { IFS= read -r e_version && ! IFS= read -r e_more; } <"$e_home/current"; } 2>/dev/null &&
  [ -z "$e_more" ] && is_version "$e_version" && is_whole "$e_version"; then
  become "$e_version" "$@"
fi

trap '' PIPE
e_state='' e_held='' e_left=''
if [ -f "$e_home/state.json" ]; then { IFS= read -r e_state <"$e_home/state.json"; } 2>/dev/null; fi
case $e_state in *'"held": "'*'"}') e_held=${e_state##*'"held": "'} e_held=${e_held%'"}'} ;; esac
e_newest=''
for e_folder in "$e_home"/versions/*; do
  e_version=${e_folder##*/}
  if is_version "$e_version" && is_whole "$e_version"; then
    if [ "$e_version" = "$e_held" ]; then
      e_left=$e_version
    elif [ -z "$e_newest" ] || is_newer "$e_version" "$e_newest"; then e_newest=$e_version; fi
  fi
done
e_newest=${e_newest:-$e_left}
if [ -n "$e_newest" ]; then
  echo "erudition: $e_home/current names no installed version; running $e_newest" >&2
  become "$e_newest" "$@"
fi
echo "erudition: no version under $e_home/versions can run; install one: uv tool install --force erudition-mcp" >&2
is_guard && exit 2
exit 127
'''
# platform: a start that began with uv's program while this file took its place has Python open the file again.
import sys
from erudition.cli import main
sys.exit(main())
