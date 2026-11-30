#!/bin/sh
# Copyright 2026 MinakiLabs LLC
# SPDX-License-Identifier: Apache-2.0
#
# Turn a THROWAWAY Debian or Ubuntu UEFI VM into a systemd-boot system with no GRUB,
# so `minaki grub check` can be tested where it does not apply.
# Run as root, then reboot, then: sh guest-lab.sh sdboot
#
# This removes GRUB. Never run it on a machine you care about.
set -eu
[ -d /sys/firmware/efi ] || { echo "not booted with UEFI"; exit 1; }
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq systemd-boot >/dev/null
bootctl install
ESP=$(bootctl --print-esp-path)
# The kernel and its entry must live on the ESP: systemd-boot cannot read the
# ext4 root. Written by hand, since kernel-install picks /boot on some releases.
MID=$(cat /etc/machine-id); K=$(uname -r)
mkdir -p "$ESP/$MID/$K" "$ESP/loader/entries"
cp "/boot/vmlinuz-$K" "$ESP/$MID/$K/linux"
cp "/boot/initrd.img-$K" "$ESP/$MID/$K/initrd"
cat > "$ESP/loader/entries/$MID-$K.conf" <<ENTRY
title   Linux $K (minaki lab)
linux   /$MID/$K/linux
initrd  /$MID/$K/initrd
options $(sed 's/BOOT_IMAGE=[^ ]* //' /proc/cmdline)
ENTRY
rm -rf /boot/loader "/boot/$MID"   # entries kernel-install may have put on the root fs
bootctl list --no-pager | head -8
# Remove every GRUB package and file, as a systemd-boot-only system would be.
pkgs=$(dpkg-query -W -f '${Package} ${Status}\n' 'grub*' 'shim*' 2>/dev/null | awk '/ installed$/{print $1}')
# Ubuntu marks GRUB and shim as protected; on a throwaway VM we override that.
[ -z "$pkgs" ] || apt-get purge -y -qq --allow-remove-essential $pkgs >/dev/null
rm -rf /boot/grub /boot/efi/EFI/debian /boot/efi/EFI/ubuntu
bootctl status --no-pager 2>/dev/null | sed -n '1,12p'
echo "converted; reboot now"
