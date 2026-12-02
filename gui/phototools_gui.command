#!/bin/zsh
#
# phototools_gui.command — double-click to open the Photo Tools window.
#
# Starts phototools_gui.py from the folder this launcher is in (the repository's
# gui/ folder, or the install folder such as /usr/local/bin).

dir="${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

# Homebrew installs versioned Python executables even when python3 is absent.
for folder in $path; do
    for python in "$folder"/python3 "$folder"/python3.<->(N.On); do
        if [[ -x "$python" ]] && "$python" -c \
            'import tkinter, sys; sys.exit(0 if tkinter.TkVersion >= 8.6 else 1)' 2>/dev/null; then
            exec "$python" "$dir/phototools_gui.py" "$@"
        fi
    done
done

exec python3 "$dir/phototools_gui.py" "$@"
