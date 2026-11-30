# Security

Please report security problems privately with GitHub's **Report a vulnerability**
button on this repository's Security tab, not in a public issue.

`minaki` runs as root to read `/boot/grub/grub.cfg`. By design it writes only to
`/var/lib/minaki/` (mode 0700, files 0600, since a GRUB config can hold password
hashes), refuses to write under `/boot`, and makes no network connections.
