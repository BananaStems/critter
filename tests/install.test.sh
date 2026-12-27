#!/usr/bin/env bash
# install.sh over an existing kit, with stand-ins for Homebrew, the download and the model: no network, nothing outside a temp folder. Run: bash tests/install.test.sh
ROOT=$(cd "$(dirname "$0")/.." && pwd -P); T=$(mktemp -d) && T=$(cd "$T" && pwd -P) || exit 1; trap 'rm -rf "$T"' EXIT; fails=0
check() { local what=$1; shift; if "$@"; then echo "PASS $what"; else echo "FAIL $what"; sed 's/^/     /' "$T/out" | tail -5; fails=$((fails + 1)); fi; }
prog() { printf '#!/bin/bash\n%s\n' "$2" > "$1"; chmod +x "$1"; }
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t GIT_CONFIG_GLOBAL=/dev/null
PUB=$T/github.com/BananaStems/critter.git KIT="$T/home/my critter" MODEL=$(sed -n 's/^MODEL_BASE=//p' "$ROOT/install.sh")
mkdir -p "$T/bin" "$T/tmp" "$T/home/Desktop" "$T/brew/etc/tor" "$T/brew/bin"
git init -q -b stable "$PUB"; cp -R "$ROOT/scripts" "$ROOT/install.sh" "$ROOT/.gitignore" "$PUB/"; prog "$PUB/scripts/tor-browser" 'exit 0'; prog "$PUB/scripts/serve.sh" 'exec sleep 20'
echo old > "$PUB/CHANGELOG.md"; git -C "$PUB" add -A; git -C "$PUB" commit -qm old; git clone -q -b stable "$PUB" "$KIT"; echo new > "$PUB/CHANGELOG.md"; git -C "$PUB" commit -qam new
prog "$T/brew/bin/brew" "case \"\$1 \$2\" in shellenv*) echo 'export PATH=$T/brew/bin:\$PATH' ;; --prefix*) echo '$T/brew' ;; 'list --versions') echo \"\$3 1.0\" ;; 'info --formula') echo \"==> \$3: stable 1.1 (bottled)\" ;; upgrade*) [ ! -e '$T/pinned' ] ;; esac"
prog "$T/brew/bin/hf" "case \"\$1\" in download) [ \"\$3\" != --include ] || { mkdir -p \"\$6\"; echo x >> '$T/downloads'; for n in 1 2; do echo x > \"\$6/$MODEL-0000\$n-of-00002.gguf\"; done; } ;; esac"
printf '[url "%s/github.com/"]\n\tinsteadOf = https://github.com/\n' "$T" > "$T/gitconfig"; prog "$T/bin/tmutil" 'echo "[Excluded]"'; prog "$T/bin/osascript" ''; prog "$T/bin/curl" 'case "$*" in *health*|*completions*) echo ok ;; *) exit 22 ;; esac'
# install <install.sh given on stdin, as from the network>, or: install kit   (as start.sh and update.sh run it)
install() { (cd "$KIT" && env -i HOME="$T/home" TMPDIR="$T/tmp" GIT_CONFIG_GLOBAL="$T/gitconfig" PATH="$T/bin:/usr/bin:/bin:/usr/sbin:/sbin" INSTALL_DIR="$KIT" INSTALL_BREW="$T/brew/bin/brew" INSTALL_ANSWERS="update=y" INSTALL_PORT=28482 \
  INSTALL_POLL_SECS=1 INSTALL_ARCH=arm64 INSTALL_MACOS=15 INSTALL_MEM_GB=36 INSTALL_FREE_GB="${FREE:-50}" bash ${1:+install.sh}) > "$T/out" 2>&1; }
version() { cat "$KIT/CHANGELOG.md"; }

: > "$T/downloads"
install kit < /dev/null; check "started by critter it finishes and leaves the version alone" [ "$? $(version) $(wc -l < "$T/downloads" | tr -d ' ')" = "0 old 1" ]
printf 'CTX=65536\nOTHER=1\n' > "$KIT/local.env"; install kit < /dev/null; check "a smaller context set earlier goes when the full one fits, and it says so" [ "$(cat "$KIT/local.env") $(grep -c 'removed CTX=65536' "$T/out")" = "OTHER=1 1" ]; rm "$KIT/local.env"
check "and puts the icon on the Desktop" [ -x "$T/home/Desktop/critter.command" ]
rm -rf "$KIT/models"; prog "$T/bin/du" 'echo "25165824 x"'; FREE=21 install kit < /dev/null; check "a download that stopped goes on: 24 of 31 GB here, 21 GB free" [ $? = 0 ]
prog "$T/bin/du" 'echo "0 x"'; rm -rf "$KIT/models"; FREE=21 install kit < /dev/null; check "with nothing downloaded 21 GB is too little" [ $? = 1 ]; rm "$T/bin/du"; install kit < /dev/null
# Tor runs and its settings change: it is started again, and not made to start at login.
cp "$T/brew/bin/brew" "$T/brew.was"; rm -f "$T/brew/etc/tor/torrc"
{ echo '#!/bin/bash'; echo "case \"\$1 \$2\" in 'services list') echo 'tor started'; exit ;; services*) echo \"\$*\" >> '$T/services'; exit ;; esac"; tail -n +2 "$T/brew.was"; } > "$T/brew/bin/brew"
install kit < /dev/null; check "new settings for a running Tor do not make it start at login" [ "$(xargs < "$T/services")" = "services stop tor --keep services run tor" ]; cp "$T/brew.was" "$T/brew/bin/brew"
# With an older tested OpenCode here and a newer one at Homebrew, an update is offered only to a version that critter was tried with.
cp "$T/brew/bin/brew" "$T/brew.was"; row() { install kit < /dev/null; grep '^ *opencode ' "$T/out" | tr -s ' '; }
for v in 2.6.7:"update available" 2.6.8:"newer than tested, left as is"; do
  { echo '#!/bin/bash'; echo "case \"\$1 \$2 \$3\" in 'list --versions opencode') echo opencode 2.5.1; exit ;; 'info --formula opencode') echo '==> opencode: stable ${v%%:*} (bottled)'; exit ;; esac"; tail -n +2 "$T/brew.was"; } > "$T/brew/bin/brew"
  check "OpenCode 2.5.1 here, ${v%%:*} at Homebrew: ${v#*:}" grep -q "${v#*:}" <<<"$(row)"
done; cp "$T/brew.was" "$T/brew/bin/brew"
echo mine >> "$KIT/CHANGELOG.md"; rm -rf "$KIT/models"; : > "$T/downloads"; install < "$ROOT/install.sh"; check "a kit changed by hand is kept, and nothing is downloaded for the version it did not get" [ "$? $(version | tail -1) $(cat "$T/downloads")" = "1 mine " ]
git -C "$KIT" checkout -q CHANGELOG.md; touch "$T/pinned"; echo "$(git -C "$KIT" rev-parse HEAD) 1" > "$KIT/.git/critter-update"
install < "$ROOT/install.sh"; check "the install line updates, also when Homebrew cannot update a tool" [ "$? $(version)" = "0 new" ]
check "and an update that broke off before is not undone later" [ ! -e "$KIT/.git/critter-update" ]
rm -rf "$KIT"; git init -q "$KIT"; git -C "$KIT" remote add origin "$PUB"; install < "$ROOT/install.sh"; check "a first download of the kit that broke off is done again" [ "$? $(version)" = "0 new" ]
git -C "$KIT" branch -q mine; git -C "$KIT" symbolic-ref HEAD refs/heads/gone; install < "$ROOT/install.sh"; check "but not when it holds a version" git -C "$KIT" show-ref -q --verify refs/heads/mine; git -C "$KIT" symbolic-ref HEAD refs/heads/stable
prog "$KIT/scripts/serve.sh" 'exit 1'; prog "$T/bin/curl" 'exit 22'; install kit < /dev/null; check "a model that does not start: it says how to get the model again" grep -q 'move the folder ".*/models/.*" to the Trash' "$T/out"
# `critter`, the command from Homebrew: opens a finished critter, else fetches the installer and runs it.
critter() { env -i HOME="$T/brewed home" PATH="$T/bin:/usr/bin:/bin" "$ROOT/scripts/critter" "$@" > "$T/out" 2>&1; }
K="$T/brewed home/critter"; prog "$T/bin/curl" 'case "$*" in *BananaStems/critter/stable/install.sh) echo "echo installer ran; exit 7" ;; *) exit 22 ;; esac'
critter; check "critter: nothing installed yet, so it runs the installer" [ "$? $(cat "$T/out")" = "7 installer ran" ]
mkdir -p "$K/scripts" "$K/models/m"; prog "$K/scripts/launch" 'echo "opened $# $1"'; touch "$K/models/m/x-00001-of-00002.gguf"
critter; check "critter: half a model, so it runs the installer again" [ "$? $(cat "$T/out")" = "7 installer ran" ]
touch "$K/models/m/x-00002-of-00002.gguf"; critter "projects/a b"; check "critter: opens a finished critter with its arguments" [ "$? $(cat "$T/out")" = "0 opened 1 projects/a b" ]
rm -rf "$K"; prog "$T/bin/curl" 'echo "echo half an installer ran"; exit 56'
critter; check "critter: a download that breaks off runs nothing and says so" [ "$? $(grep -c ran "$T/out") $(grep -c "type critter again" "$T/out")" = "1 0 1" ]
[ "$fails" = 0 ]
