set positional-arguments := true
set shell := ["bash", "-euco", "pipefail"]

# Flash recipes (run on the host, not in the devcontainer).
# .uf2 files are built into firmware/outputs/ by the build recipes.

fw := justfile_dir()
out := fw / "outputs"

# Reset both halves. The half name makes the two calls differ: just runs a
# dependency only once per identical argument set.
[no-cd]
reset-firmware: (_flash_one "settings_reset-nice_nano-zmk.uf2" "left") (_flash_one "settings_reset-nice_nano-zmk.uf2" "right")

# Flash left then right.
[no-cd]
firmware: (_flash_one "ergogenesis_left-nice_nano-zmk.uf2" "left") (_flash_one "ergogenesis_right-nice_nano-zmk.uf2" "right")

[no-cd]
_flash_one firmware half:
    #!/usr/bin/env bash
    set -euxo pipefail

    firmware="{{ firmware }}"

    # ref: https://github.com/lilyinstarlight/zmk-nix/blob/f02a78c8c06d283ea1399c14aaec308bfb77dc1b/nix/flash.nix#L8
    # TODO: check for darwin
    # kb_dir="/media/$USER"
    kb_dir="/Volumes/"

    uf2="{{ out }}/${firmware}"
    [ ! -f "${uf2}" ] && exit 1

    printf 'Bootloader %s half: %s\n' "{{ half }}" "${firmware}"
    res=""
    while [[ -z ${res} ]]; do
      printf "."
      sleep 1
      # Only accept UF2 bootloader volumes (they contain INFO_UF2.TXT). One that
      # is already mounted counts: the half may be in its bootloader beforehand.
      res=$(find "${kb_dir}" -mindepth 1 -maxdepth 1 -type d -exec sh -c 'test -f "$1/INFO_UF2.TXT"' _ {} \; -print);
    done
    bl_dir=$(head -n 1 <<< "${res}" )
    : sudo is required in macOS to not get a permission error copying to the removable drive...
    : could not copy extended attributes permission denied, use rsync
    sudo rsync -azP --no-owner --no-group "${uf2}" "${bl_dir}/"

    : The board reboots and its volume disappears once it accepts the image.
    : Wait for that, so the next half is never copied to this one.
    for _ in $(seq 30); do
      [ -d "${bl_dir}" ] || exit 0
      sleep 1
    done
    printf '%s is still mounted after 30 s: the board did not accept %s\n' "${bl_dir}" "${firmware}" >&2
    exit 1
