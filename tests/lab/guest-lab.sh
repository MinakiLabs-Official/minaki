#!/bin/sh
# Copyright 2026 MinakiLabs LLC
# SPDX-License-Identifier: Apache-2.0
#
# Lab test for `minaki grub` on a real system.
#
# RUN THIS ONLY ON A THROWAWAY VM. The harness (this script, not the tool)
# deliberately empties, truncates and corrupts /boot/grub/grub.cfg to prove the
# tool catches it, then puts the original back and checks it is byte-identical.
#
# Usage (as root, with minaki installed):  sh guest-lab.sh [grub|sdboot]
# Prints one "CASE <name> want=<n> got=<n> PASS|FAIL" line per case and exits
# non-zero if any case failed.
set -u
MODE="${1:-grub}"
CFG=/boot/grub/grub.cfg
STATE=/var/lib/minaki
G="minaki grub"
FAILS=0
OUT=$(mktemp)

case_() { # name want cmd...
    name=$1 want=$2; shift 2
    "$@" >"$OUT" 2>&1
    got=$?
    if [ "$got" = "$want" ]; then r=PASS; else r=FAIL; FAILS=$((FAILS + 1)); fi
    echo "CASE $name want=$want got=$got $r"
    sed 's/^/    | /' "$OUT"
}
expect_text() { # name pattern  (checks the output of the last case)
    if grep -q -- "$2" "$OUT"; then echo "CASE $1 PASS"; else echo "CASE $1 FAIL (no '$2')"; FAILS=$((FAILS + 1)); fi
}
boot_fingerprint() { find /boot -xdev -printf '%p %s %T@ %m\n' 2>/dev/null | sort | sha256sum | cut -c1-16; }

. /etc/os-release
echo "SYSTEM $PRETTY_NAME | kernel $(uname -r) | python $(python3 -c 'import platform;print(platform.python_version())') | minaki $(minaki --version | cut -d' ' -f2) | firmware $( [ -d /sys/firmware/efi ] && echo UEFI || echo BIOS)"

if [ "$MODE" = sdboot ]; then
    echo "BOOTLOADER $(bootctl status 2>/dev/null | sed -n 's/^ *Product: //p' | head -1)"
    case_ sdboot-not-applicable 2 $G check
    expect_text sdboot-says-not-applicable "NOT APPLICABLE"
    case_ sdboot-not-applicable-json 2 $G check --json
    expect_text sdboot-json-status '"status": "not_applicable"'
    case_ sdboot-pin-refuses 2 $G pin
    [ -e $STATE/grub.cfg.last ] && { echo "CASE sdboot-nothing-pinned FAIL"; FAILS=$((FAILS + 1)); } \
        || echo "CASE sdboot-nothing-pinned PASS"
    echo "RESULT failures=$FAILS"
    exit $FAILS
fi

cp -p $CFG /root/grub.cfg.orig
ORIG_SHA=$(sha256sum $CFG | cut -d' ' -f1)
restore() { cat /root/grub.cfg.orig > $CFG; rm -f $CFG.new; }
trap restore EXIT

# 0. The command itself.
case_ minaki-help 0 minaki --help
expect_text help-lists-grub "grub "
case_ minaki-bad-usage 2 minaki nope

# 1. The real, generated file passes, and the tool changes nothing under /boot.
before=$(boot_fingerprint)
case_ real-config-ok 0 $G check
case_ real-config-json 0 $G check --json
expect_text json-ok '"status": "ok"'
case_ pin-ok 0 $G pin
case_ pin-again-unchanged 0 $G pin
expect_text pin-unchanged "unchanged"
after=$(boot_fingerprint)
[ "$before" = "$after" ] && echo "CASE boot-untouched-by-tool PASS ($before)" \
    || { echo "CASE boot-untouched-by-tool FAIL ($before -> $after)"; FAILS=$((FAILS + 1)); }
mode=$(stat -c %a $STATE/grub.cfg.last)
[ "$mode" = 600 ] && echo "CASE pinned-copy-mode-600 PASS" || { echo "CASE pinned-copy-mode-600 FAIL ($mode)"; FAILS=$((FAILS + 1)); }
cmp -s $STATE/grub.cfg.last /root/grub.cfg.orig && echo "CASE pinned-copy-identical PASS" \
    || { echo "CASE pinned-copy-identical FAIL"; FAILS=$((FAILS + 1)); }

# 2. Breakage the harness makes on purpose.
: > $CFG
case_ empty 1 $G check
expect_text empty-shows-last-good "Last good copy: $STATE/grub.cfg.last"
case_ empty-pin-refused 1 $G pin
cmp -s $STATE/grub.cfg.last /root/grub.cfg.orig && echo "CASE last-good-kept PASS" \
    || { echo "CASE last-good-kept FAIL"; FAILS=$((FAILS + 1)); }
restore

size=$(stat -c %s /root/grub.cfg.orig)
head -c $((size / 2)) /root/grub.cfg.orig > $CFG
case_ truncated-half 1 $G check
restore

# Cut at a line boundary inside 10_linux: grub-script-check alone passes this.
line=$(grep -n '^submenu ' /root/grub.cfg.orig | head -1 | cut -d: -f1)
if [ -n "$line" ]; then
    head -n $((line - 1)) /root/grub.cfg.orig > $CFG
    grub-script-check $CFG >/dev/null 2>&1 && echo "NOTE grub-script-check alone passes the clean-line cut"
    case_ truncated-clean-line 1 $G check
    expect_text truncated-clean-line-sections "FAIL   sections"
    restore
fi

sed '0,/^}/s/^}$//' /root/grub.cfg.orig > $CFG   # drop the first closing brace
case_ syntax-error 1 $G check
expect_text syntax-error-script-check "FAIL   grub-script-check"
restore

head -c "$size" /dev/zero > $CFG
case_ nul-filled 1 $G check
restore

rm -f $CFG
case_ missing-with-grub-installed 1 $G check
restore

: > $CFG.new
case_ dot-new-present-still-ok 0 $G check
expect_text dot-new-warning "WARN"
rm -f $CFG.new

# 3. Tool errors.
SC=$(command -v grub-script-check)
mv "$SC" "$SC.lab-aside"
case_ script-check-missing 2 $G check
mv "$SC.lab-aside" "$SC"

# 4. A normal user (grub.cfg is often root-only; either outcome is reported, never a crash).
if id nobody >/dev/null 2>&1; then
    su -s /bin/sh nobody -c "$(command -v minaki) grub check --state-dir /tmp/nobody-state" >"$OUT" 2>&1
    got=$?
    case $got in 0|2) echo "CASE non-root-no-crash got=$got PASS";; *) echo "CASE non-root-no-crash got=$got FAIL"; FAILS=$((FAILS + 1));; esac
    sed 's/^/    | /' "$OUT"
fi

# 5. One normal update-grub run (a single writer), then check again.
if command -v update-grub >/dev/null 2>&1; then
    update-grub >/dev/null 2>&1 && echo "NOTE update-grub ran once"
    case_ after-update-grub 0 $G check
    cp -p $CFG /root/grub.cfg.orig   # keep the fresh one as the file to restore
    ORIG_SHA=$(sha256sum $CFG | cut -d' ' -f1)
fi

trap - EXIT
restore
[ "$(sha256sum $CFG | cut -d' ' -f1)" = "$ORIG_SHA" ] && echo "CASE restored-identical PASS" \
    || { echo "CASE restored-identical FAIL"; FAILS=$((FAILS + 1)); }
case_ final-ok 0 $G check
echo "RESULT failures=$FAILS"
exit $FAILS
