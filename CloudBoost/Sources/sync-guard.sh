#!/bin/bash
# Own only the explicitly selected user app processes. Resume on parent death.
set -u
owner="$1"; shift
[[ "$owner" =~ ^[0-9]+$ ]] || exit 2
declare -a paused=()
declare -a identities=()
identity() { /bin/ps -p "$1" -o lstart= -o comm= 2>/dev/null; }
restore() {
  local i current
  for ((i=0; i<${#paused[@]}; i++)); do
    current="$(identity "${paused[i]}")"
    if [[ -n "$current" && "$current" == "${identities[i]}" ]]; then /bin/kill -CONT "${paused[i]}" 2>/dev/null || :; fi
  done
}
trap 'exit 0' HUP INT TERM
trap restore EXIT
for pid in "$@"; do
  [[ "$pid" =~ ^[0-9]+$ ]] || continue
  /bin/kill -0 "$owner" 2>/dev/null || exit 0
  state="$(/bin/ps -p "$pid" -o state= 2>/dev/null)"
  [[ "$state" == *T* ]] && continue
  ident="$(identity "$pid")"
  [[ -n "$ident" ]] || continue
  paused+=("$pid"); identities+=("$ident")
  /bin/kill -STOP "$pid" 2>/dev/null || :
done
while /bin/kill -0 "$owner" 2>/dev/null && [[ "$(/bin/ps -p "$$" -o ppid= | /usr/bin/tr -d ' ')" == "$owner" ]]; do /bin/sleep 2; done
