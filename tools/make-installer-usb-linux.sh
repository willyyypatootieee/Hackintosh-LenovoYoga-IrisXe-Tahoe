#!/usr/bin/env bash
# Build the Tahoe USB from the Olarila raw image and add the APFS partition macOS
# installs into. Run from Linux on the host, not from macOS.
#
#   sudo tools/make-installer-usb-linux.sh [/dev/sda] [raw image]
#
# Destroys the whole target disk. Result:
#   p1  200 MiB  EFI, OpenCore from the image
#   p2  19.2 GiB HFS+, the installer
#   p3  ~219 GiB APFS, empty: erase it as APFS in Disk Utility, install there
set -euo pipefail

DEV=${1:-/dev/sda}
RAW=${2:-}

die() { echo "error: $*" >&2; exit 1; }

[[ $EUID -eq 0 ]] || die "run as root: sudo $0 $DEV"
[[ $DEV =~ ^/dev/sd[a-z]+$ ]] || die "$DEV: this script expects an sd* disk"
[[ -b $DEV ]] || die "$DEV is not a block device"
if [[ -z $RAW ]]; then
	# sudo resets HOME to /root; look in the invoking user's Downloads instead
	user_home=$(getent passwd "${SUDO_USER:-$USER}" | cut -d: -f6)
	RAW="$user_home/Downloads/Olarila Tahoe 26.7.1.raw"
fi
[[ -f $RAW ]] || die "image not found: $RAW (pass it as the second argument)"

# partition offsets taken from the image's own GPT (sfdisk -d "$RAW")
p1_start=40      p1_size=409600
p2_start=409640  p2_size=40343808
img_bytes=$(( (p2_start + p2_size) * 512 ))
[[ $(stat -c %s "$RAW") -ge $img_bytes ]] || die "image is shorter than its GPT says"

dev_bytes=$(blockdev --getsize64 "$DEV")
(( dev_bytes > img_bytes + 20*1024*1024*1024 )) || die "$DEV is too small for installer + macOS"

# never touch the disk we booted from
root_src=$(findmnt -no SOURCE / || true)
case "$root_src" in "$DEV"*) die "refusing: $DEV holds the running root filesystem";; esac

echo "target:"
lsblk -d -o NAME,SIZE,TRAN,MODEL "$DEV"
printf 'image:  %s (%.1f GiB)\n' "$RAW" "$(awk "BEGIN{print $img_bytes/1024^3}")"
read -r -p "Everything on $DEV will be erased. Type ERASE: " answer
[[ $answer == ERASE ]] || die "aborted"

# unmount / unswap every partition of the target
for part in $(lsblk -lnpo NAME "$DEV" | tail -n +2); do
	swapoff "$part" 2>/dev/null || true
	umount "$part" 2>/dev/null || true
done
if lsblk -lnpo MOUNTPOINTS "$DEV" | grep -qv '^$'; then
	die "still mounted; close whatever is using it and retry"
fi

wipefs -a "$DEV"
dd if=/dev/zero of="$DEV" bs=1M count=16 conv=fsync status=none
sz=$(blockdev --getsz "$DEV")
dd if=/dev/zero of="$DEV" bs=512 seek=$(( sz - 32768 )) count=32768 conv=fsync status=none

# fresh GPT: image offsets verbatim, then the macOS target in the free space
sfdisk --wipe always "$DEV" <<EOF
label: gpt
first-lba: 34
start=$p1_start, size=$p1_size, type=C12A7328-F81F-11D2-BA4B-00A0C93EC93B, name="EFI System Partition"
start=$p2_start, size=$p2_size, type=48465300-0000-11AA-AA11-00306543ECAC, name="Install macOS Tahoe"
start=$(( p2_start + p2_size )), type=7C3457EF-0000-11AA-AA11-00306543ECAC, name="macOS"
EOF
partprobe "$DEV"
udevadm settle

# copy the EFI and installer partitions out of the image
dd if="$RAW" of="${DEV}1" bs=8M iflag=skip_bytes,count_bytes \
	skip=$(( p1_start * 512 )) count=$(( p1_size * 512 )) conv=fsync status=progress
dd if="$RAW" of="${DEV}2" bs=8M iflag=skip_bytes,count_bytes \
	skip=$(( p2_start * 512 )) count=$(( p2_size * 512 )) conv=fsync status=progress
sync

lsblk -f "$DEV"
echo
echo "done. Boot the USB, then in Disk Utility erase the 'macOS' partition as APFS"
echo "and install Tahoe into it. The installer partition stays untouched."
