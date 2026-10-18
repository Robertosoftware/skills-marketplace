#!/usr/bin/env bash
# Run as root on the Linux test machine. Installs the managed policy that registers
# skills-marketplace and force-enables its plugins for every user on the machine.
set -euo pipefail
src="$(dirname "$0")/managed-settings.json"
grep -q Robertosoftware "$src" && { echo "Replace Robertosoftware in $src first" >&2; exit 1; }
python3 -m json.tool "$src" >/dev/null  # an unparsable managed file stops Claude Code from starting
install -d -m 755 /etc/claude-code
install -m 644 "$src" /etc/claude-code/managed-settings.json
echo "Installed /etc/claude-code/managed-settings.json"
echo
echo "Each user still needs a non-prompting git credential for github.com (private repo), e.g.:"
echo "  gh auth login && gh auth setup-git"
echo "The policy sets CLAUDE_CODE_PLUGIN_PREFER_HTTPS=1, so clones and background updates use"
echo "HTTPS through that credential helper instead of probing for an SSH key."
