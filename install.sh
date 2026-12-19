#!/bin/sh
# Link the remote script into Live's User Library. macOS only.
# The library's place is read from the newest Live preferences, as it can be moved (iCloud, another disk).
set -e
# shellcheck disable=SC2012 # ls -t picks the newest Live version; these names have no odd characters
cfg=$(ls -t "$HOME/Library/Preferences/Ableton"/Live\ */Library.cfg | head -1)
lib=$(grep -a -A1 'ProjectName Value="User Library"' "$cfg" | sed -n 's/.*ProjectPath Value="\([^"]*\)".*/\1/p')
dest="${lib:-$HOME/Music/Ableton}/User Library/Remote Scripts"
mkdir -p "$dest"
# The helper that reads MIDI ports is built here, so that no program has to be downloaded.
# Without it the script logs everything but the ports. Homebrew has built it already.
here=$(cd "$(dirname "$0")" && pwd -L)/abledump
if [ "$here/midi-helper" -nt "$here/midi.swift" ]; then
  :
elif xcode-select -p >/dev/null 2>&1 && swiftc -O "$here/midi.swift" -o "$here/midi-helper"; then
  echo "Built $here/midi-helper"
else
  echo "MIDI ports will not be read: the helper needs Apple's developer tools (xcode-select --install), then run this again."
fi
# pwd -L: the path as it was given, links not followed. Run from Homebrew's opt folder, the link
# then goes through opt and still reaches the script after an upgrade.
ln -sfn "$(cd "$(dirname "$0")" && pwd -L)/abledump" "$dest/abledump"
echo "Linked $dest/abledump"
echo "Restart Live, then Settings > Link, Tempo & MIDI > Control Surface: abledump"
