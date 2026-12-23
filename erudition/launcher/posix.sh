#!/bin/sh
''':'
# Erudition's launcher, written by `erudition upgrade`: it becomes the version that `current` names.
e_home=@HOME@

is_version() {
  case $1 in
  *[!0-9.]* | .* | *. | *..* | *.*.*.* | 0[0-9]* | *.0[0-9]*) return 1 ;;
  *.*.*) return 0 ;;
  *) return 1 ;;
  esac
}

is_whole() { [ -x "$e_home/versions/$1/bin/python" ] && [ -f "$e_home/versions/$1/bin/erudition" ]; }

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
  e_version=$1
  shift
  exec "$e_home/versions/$e_version/bin/python" -P "$e_home/versions/$e_version/bin/erudition" "$@"
}

e_version=''
if { read -r e_version <"$e_home/current"; } 2>/dev/null && is_version "$e_version" && is_whole "$e_version"; then
  become "$e_version" "$@"
fi

e_newest=''
for e_folder in "$e_home"/versions/*; do
  e_version=${e_folder##*/}
  if is_version "$e_version" && is_whole "$e_version"; then
    if [ -z "$e_newest" ] || is_newer "$e_version" "$e_newest"; then e_newest=$e_version; fi
  fi
done
if [ -n "$e_newest" ]; then
  echo "erudition: $e_home/current names no installed version; running $e_newest" >&2
  become "$e_newest" "$@"
fi
echo "erudition: no version under $e_home/versions can run; install one: uv tool install --force erudition-mcp" >&2

e_hook='' e_guard='' e_scope=''
for e_word in "$@"; do
  case $e_word in
  hook) e_hook=x ;;
  git-guard) e_guard=x ;;
  --scope | --scope=*) e_scope=x ;;
  esac
done
# platform: Claude Code lets a command through unless its hook exits 2, whatever else went wrong.
[ "$e_hook$e_guard$e_scope" = xxx ] && exit 2
exit 127
'''
# platform: a start that began with uv's program while this file took its place has Python open the file again.
import sys
from erudition.cli import main
sys.exit(main())
