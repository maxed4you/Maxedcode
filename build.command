#!/bin/sh
# One click on macOS and Linux: builds maxedcode into the build folder (on Windows: build.cmd)
cd "$(dirname "$0")" || exit 1
python3 installer/build.py
code=$?
[ $code -eq 0 ] || echo "The build did not finish. It needs Python 3.10+ (python.org) and Node.js (nodejs.org)."
if [ -t 0 ]; then
    printf 'Press Enter to close '
    read -r _
fi
exit $code
