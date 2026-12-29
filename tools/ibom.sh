#!/bin/sh
# SPDX-FileCopyrightText: 2026 Greg Davill
# SPDX-License-Identifier: CERN-OHL-P-2.0
# Write an interactive BOM for a KiCad 11 board: ibom.sh board.kicad_pcb output_dir
# The first run installs a pinned InteractiveHtmlBom into .venv (needs network).
set -eu
export INTERACTIVE_HTML_BOM_NO_DISPLAY=1
here=$(cd "$(dirname "$0")" && pwd)
venv=$here/../.venv
board=$1
out=$(cd "$2" && pwd)

# Look the package up without importing it: importing it outside its CLI loads pcbnew.
if ! "$venv/bin/python" -c 'import jsonschema, importlib.util as u, sys; sys.exit(not u.find_spec("InteractiveHtmlBom"))' 2>/dev/null; then
	/usr/bin/env python3 -m venv --clear "$venv"
	"$venv/bin/python" -m pip -q --disable-pip-version-check install 'jsonschema>=4.1'
	# --no-deps leaves out wxPython, which only the dialogs need
	"$venv/bin/python" -m pip -q --disable-pip-version-check install --no-deps InteractiveHtmlBom==2.13.0
fi

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
json=$tmp/$(basename "$board" .kicad_pcb).json
PYTHONDONTWRITEBYTECODE=1 "$venv/bin/python" "$here/ibom_json.py" "$board" "$json"
"$venv/bin/python" -m InteractiveHtmlBom.generate_interactive_bom \
	--no-browser --dest-dir "$out" --name-format '%f-%r-ibom' \
	--dark-mode --include-tracks --include-nets --blacklist-virtual \
	--show-fields 'Value,Footprint,MPN,Manufacturer' --group-fields 'Value,Footprint' \
	--checkboxes 'Sourced,Placed' "$json"
