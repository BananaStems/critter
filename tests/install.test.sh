#!/usr/bin/env bash
# install.sh over an existing kit, with stand-ins for Homebrew, the download and the model: no network, nothing outside a temp folder. Run: bash tests/install.test.sh
ROOT=$(cd "$(dirname "$0")/.." && pwd -P); T=$(mktemp -d) && T=$(cd "$T" && pwd -P) || exit 1; trap 'rm -rf "$T"' EXIT; fails=0
check() { local what=$1; shift; if "$@"; then echo "PASS $what"; else echo "FAIL $what"; sed 's/^/     /' "$T/out" | tail -5; fails=$((fails + 1)); fi; }
prog() { printf '#!/bin/bash\n%s\n' "$2" > "$1"; chmod +x "$1"; }
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t GIT_CONFIG_GLOBAL=/dev/null
PUB=$T/github.com/BananaStems/critter.git KIT="$T/home/my critter"
mkdir -p "$T/bin" "$T/tmp" "$T/home/Desktop" "$T/brew/etc/tor" "$T/brew/bin"
git init -q -b stable "$PUB"; cp -R "$ROOT/scripts" "$ROOT/install.sh" "$ROOT/.gitignore" "$PUB/"; prog "$PUB/scripts/tor-browser" 'exit 0'; prog "$PUB/scripts/serve.sh" 'exec sleep 20'
echo old > "$PUB/CHANGELOG.md"; git -C "$PUB" add -A; git -C "$PUB" commit -qm old; git clone -q -b stable "$PUB" "$KIT"; echo new > "$PUB/CHANGELOG.md"; git -C "$PUB" commit -qam new
prog "$T/brew/bin/brew" "case \"\$1 \$2\" in shellenv*) echo 'export PATH=$T/brew/bin:\$PATH' ;; --prefix*) echo '$T/brew' ;; 'list --versions') echo \"\$3 1.0\" ;; 'info --formula') echo \"==> \$3: stable 1.1 (bottled)\" ;; upgrade*) [ ! -e '$T/pinned' ] ;; esac"
# hf download <repo> --include <pattern> --local-dir <folder> ...: the files of that name, and a line in downloads. With one file name instead: that file (the image reader).
prog "$T/brew/bin/hf" "[ \"\$1 \$4\" != 'download --local-dir' ] || echo x > \"\$5/\$3\"; [ \"\$1 \$3\" = 'download --include' ] || exit 0; mkdir -p \"\$6\"; echo \"\$*\" >> '$T/downloads'
case \"\$4\" in *-\\*) for n in 1 2; do echo x > \"\$6/\${4%-\\*}-0000\$n-of-00002.gguf\"; done ;; *) echo x > \"\$6/\$4\" ;; esac"
printf '[url "%s/github.com/"]\n\tinsteadOf = https://github.com/\n' "$T" > "$T/gitconfig"; prog "$T/bin/tmutil" 'echo "[Excluded]"'; prog "$T/bin/osascript" ''; prog "$T/bin/curl" 'case "$*" in *health*|*completions*) echo ok ;; *) exit 22 ;; esac'
# install <install.sh given on stdin, as from the network>, or: install kit   (as start.sh and update.sh run it)
install() { (cd "$KIT" && env -i HOME="$T/home" TMPDIR="$T/tmp" GIT_CONFIG_GLOBAL="$T/gitconfig" PATH="$T/bin:/usr/bin:/bin:/usr/sbin:/sbin" INSTALL_DIR="$KIT" INSTALL_BREW="$T/brew/bin/brew" INSTALL_ANSWERS="update=y" INSTALL_PORT=28482 \
  INSTALL_POLL_SECS=1 INSTALL_ARCH=arm64 INSTALL_MACOS=15 INSTALL_MEM_GB="${MEM:-36}" INSTALL_FREE_GB="${FREE:-50}" bash ${1:+install.sh}) > "$T/out" 2>&1; }
version() { cat "$KIT/CHANGELOG.md"; }

: > "$T/downloads"
install kit < /dev/null; check "started by critter it finishes and leaves the version alone" [ "$? $(version) $(wc -l < "$T/downloads" | tr -d ' ')" = "0 old 1" ]
printf 'CTX=65536\nOTHER=1\n' > "$KIT/local.env"; install kit < /dev/null; check "a smaller context set earlier goes when the full one fits, and it says so" [ "$(cat "$KIT/local.env") $(grep -c 'removed CTX=65536' "$T/out")" = "OTHER=1 1" ]; rm "$KIT/local.env"
check "and puts the icon on the Desktop" [ -x "$T/home/Desktop/critter.command" ]
rm -rf "$KIT/models"; prog "$T/bin/du" 'echo "25165824 x"'; FREE=21 install kit < /dev/null; check "a download that stopped goes on: 24 of 31 GB here, 21 GB free" [ $? = 0 ]
prog "$T/bin/du" 'echo "0 x"'; rm -rf "$KIT/models"; FREE=21 install kit < /dev/null; check "with nothing downloaded 21 GB is too little" [ $? = 1 ]; rm "$T/bin/du"; install kit < /dev/null
# Every size of Mac gets the model that fits it, always an uncensored one. serve.sh, the real one, must find what the installer put there.
mkdir "$T/mem"; prog "$T/mem/sysctl" "echo \$((\$(cat '$T/gb') << 30))"; prog "$T/mem/llama-server" 'echo "$*"'
finds() { # the model and its image reader, in the folder that hf was given
  cp "$ROOT/scripts/serve.sh" "$KIT/scripts/real-serve.sh"; echo "$MEM" > "$T/gb"
  env -i HOME="$T/home" PATH="$T/mem:/usr/bin:/bin" CRITTER_BREW=/nonexistent "$KIT/scripts/real-serve.sh" > "$T/served"; grep -qF -e "-m $1/" "$T/served" && grep -qF -e "--mmproj $1/mmproj-" "$T/served"
}
gets() { # gets <GB of memory> <GB of free disk it needs> <what hf is asked for> <local.env>
  local MEM=$1 what="a Mac with $1 GB"; rm -rf "$KIT/models" "$KIT/local.env"; : > "$T/downloads"
  FREE=$(($2 - 1)) install kit < /dev/null; check "$what: $(($2 - 1)) GB of free disk is too little" [ "$? $(grep -c "needs $2 GB of free disk" "$T/out") $(wc -l < "$T/downloads" | tr -d ' ')" = "1 1 0" ]
  FREE=$2 install kit < /dev/null; check "$what gets its model" [ "$? $(cat "$T/downloads")" = "0 download $3" ]
  check "$what: its context is noted for the chats" [ "$(cat "$KIT/local.env" 2>/dev/null)" = "$4" ]
  check "$what: the model server finds it and its image reader" finds "$(sed 's/.*--local-dir //; s/ --revision.*//' "$T/downloads")"
  install kit < /dev/null; check "$what: a second run downloads nothing" [ "$? $(wc -l < "$T/downloads" | tr -d ' ')" = "0 1" ]
}
R=OS-Software/Swift-Qwen4-35B-A3B-Uncensored-Heretic-GGUF Q=Swift-Qwen4-35B-A3B-Uncensored-Heretic
NINE="DanMurdoch/ornith-1.5-9b-heretic-GGUF --include Ornith-1.5-9B-Heretic-Q4_K_M.gguf --local-dir $KIT/models/ornith-9b --revision 9765132b126c905d51a040ede2fe14db8f9efb47"
for m in 16 23; do gets $m 15 "$NINE" CTX=98304; done
for m in 24 31; do gets $m 35 "$R --include $Q-GSQ-RCO-IQ2_S-* --local-dir $KIT/models/qwen4-swift-small" CTX=98304; done
for m in 32 36; do gets $m 40 "$R --include $Q-UD-IQ4_XS-* --local-dir $KIT/models/qwen4-swift-heretic" ""; done
MEM=8 install kit < /dev/null; check "a Mac with 8 GB is refused" [ "$? $(grep -c 'needs 16 GB of memory or more. This Mac has 8 GB' "$T/out")" = "1 1" ]
rm -rf "$KIT/models"; nc -lk 127.0.0.1 28482 > /dev/null 2>&1 & NC=$!; sleep .5
MEM=16 install kit < /dev/null; check "with the self-test skipped the context is noted all the same" [ "$? $(cat "$KIT/local.env") $(grep -c 'skipping the model self-test' "$T/out")" = "0 CTX=98304 1" ]
echo CTX=65536 > "$KIT/local.env"; MEM=16 install kit < /dev/null; check "and a smaller one that was there stays" [ "$(cat "$KIT/local.env")" = CTX=65536 ]; kill $NC; wait $NC 2>/dev/null
install kit < /dev/null; check "a kit moved to a bigger Mac gets the big model and its full context" [ "$? $(ls "$KIT/models" | xargs) $(cat "$KIT/local.env")" = "0 ornith-9b qwen4-swift-heretic " ]
rm -rf "$KIT/models" "$KIT/scripts/real-serve.sh" "$KIT/local.env"; install kit < /dev/null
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
mkdir -p "$K/scripts"; prog "$K/scripts/launch" 'echo "opened $# $1"'; prog "$K/scripts/serve.sh" 'echo missing; exit 1'
critter; check "critter: half a model, so it runs the installer again" [ "$? $(cat "$T/out")" = "7 installer ran" ]
prog "$K/scripts/serve.sh" '[ "$*" = --check ]'; critter "projects/a b"; check "critter: opens a finished critter with its arguments" [ "$? $(cat "$T/out")" = "0 opened 1 projects/a b" ]
rm -rf "$K"; prog "$T/bin/curl" 'echo "echo half an installer ran"; exit 56'
critter; check "critter: a download that breaks off runs nothing and says so" [ "$? $(grep -c ran "$T/out") $(grep -c "type critter again" "$T/out")" = "1 0 1" ]
[ "$fails" = 0 ]
