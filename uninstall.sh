#!/usr/bin/env bash
set -euo pipefail

TARGET_USER="${SUDO_USER:-$USER}"
TARGET_HOME="$(getent passwd "$TARGET_USER" | cut -d: -f6)"

remove_root_files() {
    local root_cmd=(
        bash -c '
set -euo pipefail
systemctl disable ghelper-linux-apply.service 2>/dev/null || true
rm -f /etc/systemd/system/ghelper-linux-apply.service
rm -f /lib/systemd/system-sleep/ghelper-linux-resume
rm -f /usr/local/libexec/ghelper-helper
rm -f /usr/local/bin/ghelper-linux
rm -f /usr/share/polkit-1/actions/com.ghelper.linux.policy
rm -f /etc/polkit-1/rules.d/49-ghelper-linux.rules
systemctl daemon-reload
'
    )

    if [[ $EUID -eq 0 ]]; then
        "${root_cmd[@]}"
    elif command -v pkexec >/dev/null 2>&1; then
        pkexec "${root_cmd[@]}"
    else
        sudo "${root_cmd[@]}"
    fi
}

remove_root_files

rm -f "$TARGET_HOME/.local/share/applications/ghelper-linux.desktop"
rm -f "$TARGET_HOME/.config/autostart/ghelper-linux.desktop"

if command -v gsettings >/dev/null 2>&1 && [[ $EUID -ne 0 ]]; then
    CUR_LIST="$(gsettings get org.cinnamon.desktop.keybindings custom-list 2>/dev/null || echo "@as []")"
    NEW_LIST="$(python3 -c "import ast, sys
raw = sys.argv[1].strip()
lst = [] if raw in ('@as []', '[]', '') else [x for x in ast.literal_eval(raw) if x not in ('ghelper', 'custom-ghelper')]
print(repr(lst) if lst else '@as []')" "$CUR_LIST" 2>/dev/null || echo "@as []")"
    gsettings set org.cinnamon.desktop.keybindings custom-list "$NEW_LIST" 2>/dev/null || true
fi

echo "G-Helper Linux sistem entegrasyonu temizlendi."
echo "İsterseniz ~/.config/ghelper-linux klasörünü de manuel silebilirsiniz."
