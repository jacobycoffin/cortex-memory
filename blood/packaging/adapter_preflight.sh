#!/bin/sh
# Never search home directories, start a launcher or report a live provider.
set -eu
[ "$#" -eq 2 ] || exit 2
home=$1
explicit=$2
case "$home" in /*) ;; *) exit 2;; esac
[ "$(cd -P -- "$home" && pwd -P)" = "$home" ] || exit 2
[ "$(stat -c '%a:%u' "$home" 2>/dev/null || stat -f '%Lp:%u' "$home")" = "700:$(id -u)" ] || exit 2
for name in .cortex-test-root config.yaml; do
    [ ! -L "$home/$name" ] && [ -f "$home/$name" ] && [ "$(stat -c '%h' "$home/$name" 2>/dev/null || stat -f '%l' "$home/$name")" = 1 ] || exit 2
done
printf 'synthetic disposable root\n' | cmp -s - "$home/.cortex-test-root" || exit 2
for part in plugins plugins/cortex plugins/cortex/plugin.yaml hermes-agent hermes-agent/venv hermes-agent/.venv venv; do
    [ ! -L "$home/$part" ] || exit 2
done
source=missing
if [ -n "$explicit" ]; then
    source=explicit
else
    for path in hermes-agent/venv hermes-agent/.venv venv; do
        [ ! -L "$home/$path/bin" ] && [ ! -L "$home/$path/bin/python" ] || exit 2
        if [ -f "$home/$path/bin/python" ] && [ -x "$home/$path/bin/python" ]; then source=$path; break; fi
    done
fi
here=$(CDPATH= cd -P -- "$(dirname -- "$0")" && pwd -P)
settings=$("$here/../cortex-bin" --adapter-preview < "$home/config.yaml")
preload=false
case "$settings" in *'"background_preload":true'*) preload=true;; esac
plugin=false
if [ -f "$home/plugins/cortex/plugin.yaml" ]; then plugin=true; fi
# Only support a plain, unambiguous two-space memory.provider stanza.
provider=$(awk '
  /^memory:$/ {n++; inside=1; next}
  /^[^ ]/ {inside=0}
  inside && /^  provider: / {p++; if ($0=="  provider: cortex") selected=1}
  END {print (n==1 && p==1 && selected) ? "true" : "false"}
' "$home/config.yaml")
printf '{"python_source":"%s","config_selects_cortex":%s,"plugin_files_present":%s,"background_preload_enabled":%s,"loader_verified":false}\n' "$source" "$provider" "$plugin" "$preload"
