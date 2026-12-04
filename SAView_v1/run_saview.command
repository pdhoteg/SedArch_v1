#!/bin/sh
# Double-click in Finder to start SAView (macOS).
exec "$(dirname "$0")/run_saview.sh" "$@"
