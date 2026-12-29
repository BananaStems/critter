#!/usr/bin/env bash
# Runs OpenCode in a macOS sandbox (scripts/agent.sb). Plain `opencode` is unsandboxed: always start with this.
#   scripts/agent.sh [opencode args]                  kit mode: works on this folder
#   scripts/agent.sh projects/<name> [opencode args]  project mode: that project only, with its own brain and sessions
#   scripts/agent.sh --tor [projects/<name>] [args]   Tor mode: all egress via Tor, web via the Tor browser
#   scripts/agent.sh [--tor] --proxy [projects/<name>] [args]   the same through the owner's SOCKS5 proxy, straight or through Tor first;
#                                                     UDP, with scripts/udp, always goes straight to the proxy
# CRITTER_SANDBOX=off (set by the launcher) opens a project without the sandbox; never with --tor or --proxy.
# E.g. scripts/agent.sh --tor projects/client-site run --auto "task"
ROOT=$(cd "$(dirname "$0")/.." && pwd -P)
[ "$0" = "$ROOT/scripts/agent.sh" ] || exec "$ROOT/scripts/agent.sh" "$@"   # by its full path, or end_tor would not see one started by hand
cd "$ROOT" || exit 1
TOR_CHECK="${TOR_CHECK:-$ROOT/scripts/tor-check}"
TOR_BROWSER="${TOR_BROWSER:-$ROOT/scripts/tor-browser}"

# Strip --tor / --proxy from anywhere in the args; the rest are opencode's.
TOR=0; PROXY=0; ARGS=()
for a in "$@"; do
  case "$a" in
    --tor) TOR=1 ;;
    --proxy) PROXY=1 ;;
    *) ARGS+=("$a") ;;
  esac
done
set -- "${ARGS[@]}"

# The route, its name on screen, and its flag for scripts/tor-browser. Tor mode needs no flag there.
case "$TOR$PROXY" in
  00) NET=open; HOW=""; FLAG=--open ;;
  10) NET=tor; HOW=Tor; FLAG="" ;;
  01) NET=proxy; HOW=Proxy; FLAG=--proxy ;;
  *) NET=tor-proxy; HOW="Tor + Proxy"; FLAG=--tor-proxy ;;
esac
ROUTED=1; [ "$NET" != open ] || ROUTED=0
export CRITTER_NET="$NET"   # always set, over one in the user's shell

# One EXIT trap from here on, so every early exit below still restores Low Power Mode; each browser started later adds its stop.
STOP_TOR=0; STOP_OPEN=0; TITLE_PID=""; MARK=""; KEEPER=""; LEFT=0
on_exit() {
  [ -z "$TITLE_PID" ] || { kill "$TITLE_PID"; wait "$TITLE_PID"; } 2>/dev/null
  # Test servers, tunnels and the like: left running, they would go on in the old mode after a switch.
  # shortcut: a session ended by kill -9 skips this; when that happens in practice, save the mark in a file and stop it at the next start.
  # Its own streams: Python does not start on those of a window that was closed. The trap: neither that nor Ctrl-C ends it half way.
  local said i; [ -z "$MARK" ] || said=$(trap '' HUP INT; exec "$ROOT/scripts/stop-leftovers" "$MARK" </dev/null 2>&1) || { LEFT=1; echo "$said" >&2; }
  if [ -n "$KEEPER" ]; then   # after the AI's programs: it reads once more what they did. That takes under a second; one that hangs is ended.
    kill "$KEEPER"; for i in {1..150}; do kill -0 "$KEEPER" || break; [ "$i" != 150 ] || kill -9 "$KEEPER"; sleep 0.1; done
  fi 2>/dev/null
  [ "$STOP_TOR" = 1 ] && "$TOR_BROWSER" stop "$SCRATCH" >/dev/null 2>&1
  [ "$STOP_OPEN" = 1 ] && "$TOR_BROWSER" stop "$SCRATCH" --open >/dev/null 2>&1
  # Not ended half way either (the trap). It needs the model stopped, which can take 30 s.
  [ -n "${AGENT_DRYRUN:-}" ] || [ ! -e "$HOME/Library/Caches/critter/tor-session" ] || (trap '' HUP INT TERM; exec "$ROOT/scripts/start.sh" --end-tor-chats </dev/null) || LEFT=1
  [ -n "${AGENT_DRYRUN:-}" ] || [ ! -e "$HOME/Library/Caches/critter/tor-started" ] || (trap '' HUP INT TERM; exec "$ROOT/scripts/start.sh" --end-tor $$ </dev/null)
  "$ROOT/scripts/start.sh" --lpm-restore   # last: this may wait for a password, and the browsers must be gone by then
  [ "$LEFT" = 0 ] || exit 1   # the launcher shows the reason and does not switch
  return 0
}
trap on_exit EXIT

PROJECT=0; [[ "${1:-}" == projects/* || ( -d "${1:-}" && "$(cd "$1" && pwd -P)/" == "$ROOT/projects/"?* ) ]] && PROJECT=1
# Only this exact value turns the sandbox off: any other leaves it on.
OFF=0; [ "${CRITTER_SANDBOX:-}" != off ] || OFF=1
if [ "$OFF" = 1 ]; then
  [ "$ROUTED" = 0 ] || { echo "refusing: $HOW mode needs the sandbox. Turn $HOW off first." >&2; exit 1; }
  [ "$PROJECT" = 1 ] || { echo "refusing: only a project can be opened without the sandbox." >&2; exit 1; }
fi

# local.env CTX (the model's context size) goes into OPENCODE_CONFIG_CONTENT as a providers override; digits only.
LOCAL_ENV="${LOCAL_ENV:-$ROOT/local.env}"; SEC=""
# The browser's tools, on this mode's port (scripts/tor-browser).
PORT=9223; [ "$ROUTED" = 1 ] && PORT=9222
PROV="\"mcp\":{\"servers\":{\"obscura\":{\"type\":\"remote\",\"url\":\"http://127.0.0.1:$PORT/mcp\"}}}"
unset NGROK_AUTHTOKEN   # one set in the user's own shell is not for the agent, nor for what it starts
MODEL=$("$ROOT/scripts/serve.sh" --name 2>/dev/null) || MODEL=""   # the name on screen, on a Mac with a smaller model
[ -z "$MODEL" ] || MODEL="\"name\":\"$MODEL\""
if [ -f "$LOCAL_ENV" ]; then
  CTX=$(grep -E '^CTX=' "$LOCAL_ENV" | tail -1); CTX=${CTX#CTX=}  # parsed, never sourced
  case "$CTX" in
    "") ;;
    0*|*[!0-9]*) echo "ignoring CTX in $LOCAL_ENV: it must be a number without leading zeros" >&2 ;;
    *) MODEL="${MODEL:+$MODEL,}\"limit\":{\"context\":$CTX}"
       # A smaller context has almost no room beside opencode.jsonc's buffer of 62,144. The sidebar has the same rule (critter-status/tui.tsx).
       [ "$CTX" -ge 262144 ] || PROV="$PROV,\"compaction\":{\"buffer\":26000}" ;;
  esac
fi
[ -z "$MODEL" ] || PROV="$PROV,\"providers\":{\"llamacpp\":{\"models\":{\"qwen4-heretic\":{$MODEL}}}}"

CRITTERS="${CRITTER_CRITTERS:-$HOME/Library/Application Support/critter/critters}"; unset CRITTER_CRITTERS   # for tests; the AI need not know where they are
unset CRITTER_ROUTE CRITTER_UDP   # only a routed session has a route, and only one with the proxy has UDP
LOCAL_PROXY="${CRITTER_TEST_LOCAL_PROXY:-}"; unset CRITTER_TEST_LOCAL_PROXY   # for tests: goes to scripts/tor-browser only, never to the AI
LIST=$NET   # each route has a chat list of its own under .sessions, so turning Tor or the proxy off never resumes one of its chats (and vice versa)
case "${CRITTER_LIST:-}" in open|tor|proxy|tor-proxy) LIST=$CRITTER_LIST ;; esac   # after a switch the chat goes on in the list it began in
[ "$OFF" = 0 ] || LIST=open   # never without the sandbox: a private chat would be carried on with no protection
SEG=""; [ "$LIST" = open ] || SEG="/$LIST"
# The kit's path goes into JSON as it is.
quotable() { case "$ROOT" in *[\"\\]*) echo "refusing to start: the kit path contains a quote or backslash: $ROOT" >&2; exit 1 ;; esac; }
if [ "$PROJECT" = 1 ]; then
  [ "${CRITTER_UI:-}" != 1 ] || [ -d "$1" ] || { echo "$1 is not there any more" >&2; exit 1; }   # deleted while start.sh waited; by hand, a new name makes a project
  "$ROOT/scripts/new-project.sh" "$1" || exit $?
  PROJ=$(cd "$1" && pwd -P); shift
  cd "$PROJ" || exit 1
  # Kit config and project rules; the project's own AGENTS.md/CLAUDE.md and ~/.claude/CLAUDE.md stay out; sessions stay in the project.
  export OPENCODE_CONFIG="$ROOT/opencode.jsonc" OPENCODE_DISABLE_PROJECT_CONFIG=1 \
    XDG_DATA_HOME="$PROJ/.sessions$SEG/data" XDG_STATE_HOME="$PROJ/.sessions$SEG/state" \
    XDG_CACHE_HOME="$PROJ/.sessions$SEG/cache" TMPDIR="$PROJ/.sessions$SEG/tmp" TMPPREFIX="$PROJ/.sessions$SEG/tmp/zsh"  # zsh here-documents ignore TMPDIR
  mkdir -p "$TMPDIR"
  # opencode.jsonc hides the security skills; this later rule shows them, in security projects only, and never with the proxy on:
  # the proxy company forbids security testing.
  PERMS=""   # one list: JSON keeps only the last of two equal keys
  case "$PROXY${PROJ##*/}" in 0*pentest*)
    SEC=-pentest; PERMS='{"action":"skill","resource":"offensive-*","effect":"allow"}' ;;
  esac
  if [ "$OFF" = 1 ]; then
    quotable
    # Else OpenCode's file tools refuse what the shell can do.
    PERMS="$PERMS${PERMS:+,}"'{"action":"external_directory","resource":"*","effect":"allow"}'
    PROV="$PROV,\"instructions\":[\"$ROOT/scripts/no-sandbox.md\"]"
    SEC="$SEC-no-sandbox"   # the changed rules never get into the shared saved start
    PROV="$PROV,\"automations\":false"   # a planned one in the chat store would run its command by itself
    NEW="$PROJ/.sessions/off"; export XDG_DATA_HOME="$NEW/data" XDG_CACHE_HOME="$NEW/cache" TMPDIR="$NEW/tmp" TMPPREFIX="$NEW/tmp/zsh"   # made below
  fi
  [ -z "$PERMS" ] || PROV="$PROV,\"permissions\":[$PERMS]"
  export OPENCODE_CONFIG_CONTENT="{$PROV}"
  CFGDIR="$ROOT/scripts/project"; CFGDIR_TOR="$ROOT/scripts/project-tor"; CFGDIR_PROXY="$ROOT/scripts/project-proxy"; SCRATCH="$TMPDIR"
  KITW=/nonexistent-kit PTMP=/private/tmp UTMP=$(cd "$(getconf DARWIN_USER_TEMP_DIR)/.." && pwd -P) OCHOME=$HOME
else
  CFGDIR="$ROOT/scripts/kit"; CFGDIR_TOR="$ROOT/scripts/kit-tor"; CFGDIR_PROXY="$ROOT/scripts/kit-proxy"; SCRATCH="$ROOT/.sessions$SEG/tmp"
  # Kit config by variable; folder discovery is off, so no .opencode/.agents/.claude folder above the kit is read.
  # With discovery off, OpenCode no longer walks up to the root AGENTS.md, so name it. One JSON object: later keys go in here.
  quotable
  CONTENT="{\"instructions\":[\"$ROOT/AGENTS.md\"],$PROV}"
  export OPENCODE_CONFIG="$ROOT/opencode.jsonc" OPENCODE_DISABLE_PROJECT_CONFIG=1 OPENCODE_CONFIG_CONTENT="$CONTENT" \
    XDG_DATA_HOME="$ROOT/.sessions$SEG/data" XDG_STATE_HOME="$ROOT/.sessions$SEG/state" XDG_CACHE_HOME="$ROOT/.sessions$SEG/cache"
  PROJ=/nonexistent-project KITW=$ROOT PTMP=/nonexistent-ptmp UTMP=/nonexistent-utmp OCHOME=/nonexistent-ochome
fi

PROFILE="$ROOT/scripts/agent.sb"; PROFILE_ARGS=()
export OPENCODE_DISABLE_MODELS_FETCH=1   # else every start contacts OpenCode's maker for a model list the kit never uses
export OPENCODE_DISABLE_AUTOUPDATE=1   # Homebrew updates it, through the installer; the sandbox would refuse anyway
export OPENCODE_CLI_CONFIG_CONTENT='{"plugins":["-opencode.sidebar.context","-opencode.sidebar.mcp","-opencode.sidebar.footer"]}'   # critter's sidebar shows the first two itself, and no project path
export PIP_CACHE_DIR="${SCRATCH%/tmp}/cache/pip" npm_config_cache="${SCRATCH%/tmp}/cache/npm"   # their own places in the home folder are closed
# The sandbox hides the user's git settings, which name them. Without a name here git would take the one of the Mac's account; without the last, complain at each call.
[ "$OFF" = 1 ] || export GIT_CONFIG_GLOBAL=/dev/null GIT_AUTHOR_NAME=critter GIT_AUTHOR_EMAIL=critter@localhost GIT_COMMITTER_NAME=critter GIT_COMMITTER_EMAIL=critter@localhost \
  GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.excludesFile GIT_CONFIG_VALUE_0=/dev/null
[ "$TOR" = 0 ] || "$TOR_CHECK" status || exit 1      # refuse if Tor is not bootstrapped (message from tor-check)
if [ "$ROUTED" = 1 ]; then
  # Tor gives each SOCKS user name a route of its own, apart from earlier sessions and from other programs that use Tor.
  export CRITTER_ROUTE="critter-$(uuidgen | tr A-F a-f)"
  # Tools go to the session's filter, which signs in: a name in the address reaches websites (Python after a redirect) and git's password helper.
  FILTER="socks5h://127.0.0.1:9224"
  # curl, npm and others take these from the user's shell over the ones below.
  for v in $(compgen -e | grep -iE '^(npm_config_(proxy|https_proxy|noproxy)|(http|https|ftp|all|no)_proxy)$'); do unset "$v"; done
  export HTTPS_PROXY="$FILTER" HTTP_PROXY="$FILTER" ALL_PROXY="$FILTER" NO_PROXY="127.0.0.1,localhost"
  export OPENCODE_CONFIG_DIR="$CFGDIR_TOR"
  [ "$PROXY" = 0 ] || export OPENCODE_CONFIG_DIR="$CFGDIR_PROXY" CRITTER_UDP="$ROOT/scripts/udp"
  PROFILE="$ROOT/scripts/agent-tor.sb"; PROFILE_ARGS=(-D BASE="$ROOT/scripts/agent.sb")
else
  export OPENCODE_CONFIG_DIR="$CFGDIR"               # its AGENTS.md stops the ~/.claude/CLAUDE.md fallback
fi

if [ -n "${AGENT_DRYRUN:-}" ]; then
  echo "NET=$NET"
  if [ "$OFF" = 1 ]; then echo SANDBOX=off; else echo SANDBOX=on; fi
  echo "BROWSER=$NET"
  echo "OPENCODE_CONFIG_DIR=$OPENCODE_CONFIG_DIR"
  echo "XDG_DATA_HOME=${XDG_DATA_HOME:-}"
  echo "PIP_CACHE_DIR=$PIP_CACHE_DIR"; echo "npm_config_cache=$npm_config_cache"
  echo "would run: env -u XDG_STATE_HOME -u XDG_DATA_HOME -u XDG_CACHE_HOME opencode service stop"
  echo "OPENCODE_DISABLE_PROJECT_CONFIG=${OPENCODE_DISABLE_PROJECT_CONFIG:-}"; echo "OPENCODE_CONFIG_CONTENT=${OPENCODE_CONFIG_CONTENT:-}"
  [ "$ROUTED" = 1 ] && { echo "ALL_PROXY=$ALL_PROXY"; echo "NO_PROXY=$NO_PROXY"; }
  exit 0
fi

# The agent could drive that browser and read the other session's pages, so do not start beside it.
no_other_browser() {
  local h; h=$(lsof -nP -t -iTCP:9223 -iTCP:9225 -sTCP:LISTEN 2>/dev/null | xargs); [ -n "$h" ] || return 0
  echo "refusing to start: another session's browser is running (pid $h). Close that session, or run: kill $h" >&2; exit 1
}

# A sandboxed session may have left something that would run here with the user's rights (git settings in the undo store, a sign-in
# that brings its own programs). So OpenCode gets new, empty folders, and of the project's old ones only the chats and their pictures.
if [ "$OFF" = 1 ]; then
  no() { echo "refusing to start without the sandbox: $1. Open the project with the sandbox, or make a new project." >&2; exit 1; }
  for d in "$PROJ/.sessions/data" "$PROJ/.sessions/state"; do   # OpenCode would write through a link; find also reports a folder it cannot look into
    { [ ! -e "$d" ] && [ ! -L "$d" ]; } || [ -z "$(find "$d" -type l 2>&1)" ] || no "there is a link or a closed folder in $d"
  done
  no_other_browser
  OLD="$PROJ/.sessions/data/opencode"
  # OpenCode keeps no such file; sqlite would act on it, and it can name another file to delete.
  [ ! -e "$OLD/opencode.db-journal" ] || no "the chat store was changed"
  if [ -e "$OLD/opencode.db" ]; then
    # The clean-up below goes by the names of the tables, so only versions it was tried with: another one may keep an account elsewhere.
    V=$(env -u XDG_STATE_HOME -u XDG_DATA_HOME -u XDG_CACHE_HOME opencode --version 2>/dev/null); V=${V##*v}
    awk -v v="$V" '$1 == "opencode" {for (i = 2; i <= NF; i++) if ($i == v) ok = 1} END {exit !ok}' "$ROOT/scripts/tested-versions" || no "critter was not tested with OpenCode ${V:-of an unknown version}"
    in_use() { echo "refusing to start: this project is open in another window. Close it first." >&2; exit 1; }
    # Another window could put back what is taken out below. lsof ends with 1 both for "nobody" and for an error, which it then prints.
    case "$(/usr/sbin/lsof -wt -- "$OLD/opencode.db" 2>&1; echo "=$?")" in =1) ;; *=0) in_use ;; *) no "lsof cannot check whether the project is open in another window" ;; esac
    # -bail ends at the first line with an error, so each statement has a line of its own; what a transaction did until then is undone.
    sql() { OUT=$(printf '%s\n' "PRAGMA trusted_schema = OFF;" "$@" | /usr/bin/sqlite3 -batch -bail -init /dev/null "$OLD/opencode.db" 2>&1) && return; case "$OUT" in *"database is locked"*) in_use ;; esac; return 1; }
    # trusted_schema: the sqlite3 of older macOS versions would run a program that a rule of the store names (CHECK with edit()).
    # rootpage 0: a virtual table, which can hide its rows from the clean-up.
    sql "SELECT count(*) FROM sqlite_master WHERE type NOT IN ('table', 'index') OR (type = 'table' AND rootpage = 0);" && [ "$OUT" = 0 ] || no "the chat store cannot be read or was changed"
    # Out goes only what brings in settings or programs from outside. Of kv stay the goals of the chats (the plugin opencode.goal) and the notes of
    # finished migrations: without those OpenCode imports old chats again, over the newer ones.
    # Planned tasks stay, paused and without the link to their last message: at its start OpenCode answers one that waits, "automations" off or not. /automation resumes them.
    # A chat's own permissions come after our refusals and would lift them. OpenCode writes them only for the helpers of a running script, and drops them itself when it imports old chats.
    # xinfo also lists generated columns, OR ABORT overrules a table that ignores what it refuses, REINDEX an index that was tampered with.
    # shortcut: the tables of OpenCode 2.5.1 and 2.6.7; look again when scripts/tested-versions changes
    sql "SELECT 'DELETE FROM ' || name || CASE lower(name) WHEN 'kv' THEN ' WHERE key NOT LIKE ''migration.%''
      AND key NOT LIKE ''plugin:006f00700065006e0063006f00640065002e0067006f0061006c:session:%''' ELSE '' END || ';' FROM sqlite_master
      WHERE type = 'table' AND lower(name) IN ('account', 'account_state', 'control_account', 'credential', 'env_secret', 'kv', 'workspace')
      UNION ALL SELECT 'UPDATE OR ABORT ' || m.name || ' SET ' || c.name || CASE lower(c.name) WHEN 'status' THEN ' = ''paused'' WHERE status = ''active'';' ELSE ' = NULL;' END
      FROM sqlite_master m, pragma_table_xinfo(m.name) c WHERE m.type = 'table' AND (lower(m.name), lower(c.name)) IN (VALUES ('automation', 'status'), ('automation', 'last_message_id'),
      ('schedule', 'status'), ('schedule', 'last_message_id'), ('session', 'permission'), ('session_v2', 'permission'));" && sql "BEGIN IMMEDIATE;" "REINDEX;" "$OUT" "COMMIT;" || no "the chat store cannot be cleaned"
  fi
  rm -rf "$PROJ/.sessions/off" && mkdir "$NEW" && mkdir -p "$NEW/data/opencode" "$NEW/cache" "$NEW/tmp" "$OLD/blobs" &&
    ln -s "$OLD/opencode.db" "$OLD/blobs" "$NEW/data/opencode/" || no "$NEW cannot be made"
fi

# The agent cannot create brain/ itself: the sandbox protects the folder.
if [ "$KITW" = "$ROOT" ]; then "$ROOT/scripts/init-brain.sh" "$ROOT/brain" || exit $?; fi

# Its tools run unsandboxed; nothing in here should be able to reach it. Without the project's XDG_* it finds the real
# service, and never reads a service.json the agent could have written.
env -u XDG_STATE_HOME -u XDG_DATA_HOME -u XDG_CACHE_HOME opencode service stop >/dev/null 2>&1

# start.sh has done this already. Here for a session opened by hand, and in case another window has taken the note away since.
if [ "$ROUTED" = 1 ] || [ -n "$SEG" ]; then "$ROOT/scripts/start.sh" --note-tor-chats $$ || exit 1; fi

if [ "$ROUTED" = 1 ]; then
  mkdir -p "$SCRATCH"
  case "$NET" in
    proxy) echo "Connecting to the proxy." >&2 ;;
    tor-proxy) echo "Connecting to the proxy through Tor. This can take over a minute." >&2 ;;
  esac
  CRITTER_TEST_LOCAL_PROXY="$LOCAL_PROXY" "$TOR_BROWSER" start "$SCRATCH" ${FLAG:+"$FLAG"} >/dev/null || exit 1
  STOP_TOR=1   # only after a successful start: a failed one may mean another session holds the port
  LABEL=kit; [ "$PROJ" = /nonexistent-project ] || LABEL=$(basename "$PROJ")
  # shortcut: the title is set every 30 s; if OpenCode overwrites it in between, use its status slot instead.
  [ -w /dev/tty ] && { while :; do kill -0 $$ 2>/dev/null || break; printf '\033]0;%s\007' "$("$ROOT/scripts/tor-title" "$LABEL")" >/dev/tty 2>/dev/null; sleep 30; done & TITLE_PID=$!; }
else
  mkdir -p "$SCRATCH"
  if "$TOR_BROWSER" start "$SCRATCH" "$FLAG" >/dev/null; then STOP_OPEN=1
  else no_other_browser; echo "Browser not started; this session has no web browser." >&2; fi
fi
export CRITTER_START="$(basename "$OPENCODE_CONFIG_DIR")$SEC.bin"   # the saved start of this mode: scripts/session-start
[ "${AGENT_PERF:-}" = 1 ] && { caffeinate -i -w $$ >/dev/null 2>&1 & }
MARK=critter.session.$(uuidgen)
if [ "$(defaults read com.apple.universalaccess reduceMotion 2>/dev/null)" = 1 ]; then export CRITTER_STILL=1; else unset CRITTER_STILL; fi
# The project's critter. Its keeper runs outside the sandbox; OpenCode gets two of its files already open, for the sidebar: 9 with what it shows,
# 8 for the last evolution watched. Without a critter both are empty: a number left closed would become some file of OpenCode's own.
SEEN=/dev/null LIVE=/dev/null LOG="$CRITTERS/error.log"
if [ "$PROJECT" = 1 ]; then
  (umask 077; mkdir -p "$CRITTERS" && : >>"$LOG") 2>/dev/null || LOG=/dev/null
  keep() { CRITTER_CRITTERS="$CRITTERS" exec "$ROOT/scripts/critters/keep.py" "$PROJ" "$@" </dev/null 2>>"$LOG"; }
  KEY=$(keep --open)
  if [ -n "$KEY" ]; then
    keep >/dev/null & KEEPER=$!
    if { true 8<>"$CRITTERS/$KEY.seen" 9<"$CRITTERS/$KEY.live.json"; } 2>/dev/null; then SEEN="$CRITTERS/$KEY.seen" LIVE="$CRITTERS/$KEY.live.json"; fi
  fi
fi
if [ "$OFF" = 1 ]; then
  # Restricts nothing real: the mark lets stop-leftovers find the session, and the skill folders stay closed because OpenCode would load them.
  # The private chat lists, the proxy's login, the projects' Tor and proxy switches and the critters stay closed to an ordinary read; a program without a sandbox can still find a way round that.
  # The sandbox checks resolved paths: with ~/.claude or ~/.agents a symlink, the rules on HOME miss the folder.
  sandbox-exec -D MARK="$MARK" -D HOME="$HOME" -D LISTS="$PROJ/.sessions" -D CRITTERS="$(cd "$CRITTERS" 2>/dev/null && pwd -P || echo "$CRITTERS")" -D C="$(cd "$HOME/.claude/skills" 2>/dev/null && pwd -P || echo /nonexistent)" \
    -D A="$(cd "$HOME/.agents/skills" 2>/dev/null && pwd -P || echo /nonexistent)" -p '(version 1)(allow default)
    (deny mach-lookup (global-name (param "MARK")))
    (deny file-read* file-write* (literal (string-append (param "HOME") "/Library/Application Support/critter/proxy-login"))
      (literal (string-append (param "HOME") "/Library/Application Support/critter/proxy-login.new"))
      (subpath (string-append (param "HOME") "/Library/Application Support/critter/switches"))
      (subpath (param "CRITTERS")) (require-all (regex #"^/dev/fd/") (require-not (regex #"^/dev/fd/([0-7]|[1-9][0-9][0-9]?[0-9]?)$")))
      (subpath (string-append (param "LISTS") "/tor")) (subpath (string-append (param "LISTS") "/proxy")) (subpath (string-append (param "LISTS") "/tor-proxy")))
    (deny file-read* (subpath (string-append (param "HOME") "/.claude/skills")) (subpath (string-append (param "HOME") "/.agents/skills")) (subpath (param "C")) (subpath (param "A")))' \
    opencode --standalone "$@" 8<>"$SEEN" 9<"$LIVE"
  exit
fi
LISTS="$PROJ/.sessions"; [ "$PROJECT" = 1 ] || LISTS="$ROOT/.sessions"   # agent.sb closes the lists that this session does not use
OTHERS=(); [ -z "$SEG" ] || OTHERS=("$LISTS/data" "$LISTS/state" "$LISTS/cache" "$LISTS/tmp")
for l in tor proxy tor-proxy; do [ "$l" = "$LIST" ] || OTHERS+=("$LISTS/$l"); done
for i in "" 2 3 4 5 6; do PROFILE_ARGS+=(-D "OTHER$i=${OTHERS[${i:-1} - 1]:-/nonexistent-other}"); done
PROFILE=(-f "$PROFILE")
if [ "$ROUTED" = 1 ]; then
  # Any program that listens on this Mac could pass traffic on past the route, so the AI reaches only critter's own and what it starts itself.
  # With the proxy on Tor is closed by name too: past the proxy a website would see Tor, also when Tor starts later. UDP reaches the filter only.
  SHUT=9051 OURS=9050 UDP=""
  [ "$PROXY" = 0 ] || SHUT="9051 9050" OURS="" UDP='(allow network-outbound (remote udp "localhost:9224"))'
  LISTEN=$("$ROOT/scripts/busy-ports" 8080 $OURS 9222 9224) || { echo "refusing $HOW mode: the programs that listen on this Mac could not be listed." >&2; exit 1; }
  # 9051, Tor's control port: always named, as a deny without any port would close everything.
  SHUT=$(printf '%s\n' $SHUT $LISTEN | sed 's/.*/(remote ip "*:&")/')
  PROFILE=(-p "(version 1)(import (param \"TORSB\"))(deny network-outbound $SHUT)$UDP" -D TORSB="${PROFILE[1]}")
fi
sandbox-exec "${PROFILE[@]}" "${PROFILE_ARGS[@]}" -D ROOT="$ROOT" -D UP="$("$ROOT/scripts/up-regex" "$ROOT")" -D HOME="$HOME" -D PROJ="$PROJ" -D KITW="$KITW" \
  -D PTMP="$PTMP" -D UTMP="$UTMP" -D OCHOME="$OCHOME" -D MARK="$MARK" opencode --standalone "$@" 8<>"$SEEN" 9<"$LIVE"
