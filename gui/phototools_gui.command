#!/bin/zsh
#
# phototools_gui.command — double-click to open the Photo Tools window.
#
# Starts phototools_gui.py from the folder this launcher is in (the repository's
# gui/ folder, or the install folder such as /usr/local/bin).

dir="${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
exec python3 "$dir/phototools_gui.py" "$@"
