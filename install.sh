#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_USER="${SUDO_USER:-$USER}"
TARGET_HOME="$(getent passwd "$TARGET_USER" | cut -d: -f6)"

if [[ -z "$TARGET_HOME" ]]; then
    echo "Hedef kullanıcı bulunamadı: $TARGET_USER" >&2
    exit 1
fi

chmod +x "$PROJECT_DIR/ghelper-linux" "$PROJECT_DIR/helper/ghelper-helper" "$PROJECT_DIR/install.sh" "$PROJECT_DIR/uninstall.sh"

# Privileged system installation (runs once via pkexec or sudo)
install_root_files() {
    local root_cmd=(
        bash -c '
set -euo pipefail
PROJECT_DIR="$1"
TARGET_USER="$2"

install -d -m 0755 /usr/local/libexec
install -m 0755 -o root -g root "$PROJECT_DIR/helper/ghelper-helper" /usr/local/libexec/ghelper-helper
ln -sf "$PROJECT_DIR/ghelper-linux" /usr/local/bin/ghelper-linux

install -m 0644 -o root -g root "$PROJECT_DIR/system/com.ghelper.linux.policy" /usr/share/polkit-1/actions/com.ghelper.linux.policy
install -d -m 0755 /etc/polkit-1/rules.d
install -m 0644 -o root -g root "$PROJECT_DIR/system/49-ghelper-linux.rules" /etc/polkit-1/rules.d/49-ghelper-linux.rules

sed "s/__TARGET_USER__/$TARGET_USER/g" "$PROJECT_DIR/system/ghelper-linux-apply.service" > /etc/systemd/system/ghelper-linux-apply.service
chmod 0644 /etc/systemd/system/ghelper-linux-apply.service

install -d -m 0755 /lib/systemd/system-sleep
sed "s/__TARGET_USER__/$TARGET_USER/g" "$PROJECT_DIR/system/ghelper-linux-resume" > /lib/systemd/system-sleep/ghelper-linux-resume
chmod 0755 /lib/systemd/system-sleep/ghelper-linux-resume

systemctl daemon-reload
systemctl enable ghelper-linux-apply.service
' _ "$PROJECT_DIR" "$TARGET_USER"
    )

    if [[ $EUID -eq 0 ]]; then
        "${root_cmd[@]}"
    elif command -v pkexec >/dev/null 2>&1; then
        pkexec "${root_cmd[@]}"
    else
        sudo "${root_cmd[@]}"
    fi
}

install_root_files

# User desktop launcher & autostart entry
mkdir -p "$TARGET_HOME/.local/share/applications" "$TARGET_HOME/.config/autostart"

cat > "$TARGET_HOME/.local/share/applications/ghelper-linux.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=G-Helper Linux
Comment=ASUS TUF/ROG Performans, Fan, GPU ve Klavye RGB Kontrol Merkezi
Exec=$PROJECT_DIR/ghelper-linux
Icon=$PROJECT_DIR/assets/ghelper-linux.svg
Terminal=false
Categories=System;Settings;HardwareSettings;
Keywords=asus;tuf;rog;fan;gpu;rgb;battery;ghelper;
EOF

cat > "$TARGET_HOME/.config/autostart/ghelper-linux.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=G-Helper Linux
Comment=ASUS TUF/ROG Kontrol Merkezi (Sistem Çekmecesi)
Exec=$PROJECT_DIR/ghelper-linux --minimized
Icon=$PROJECT_DIR/assets/ghelper-linux.svg
Terminal=false
X-GNOME-Autostart-enabled=true
EOF

chmod +x "$TARGET_HOME/.local/share/applications/ghelper-linux.desktop"
chmod +x "$TARGET_HOME/.config/autostart/ghelper-linux.desktop"

# Bind ASUS Armoury Crate / ROG hotkey in Cinnamon (XF86Launch1 / XF86Launch3)
# Note: Cinnamon requires custom IDs to contain "custom" and only reloads when custom-list changes LAST.
if command -v gsettings >/dev/null 2>&1 && [[ $EUID -ne 0 ]]; then
    SCHEMA="org.cinnamon.desktop.keybindings.custom-keybinding:/org/cinnamon/desktop/keybindings/custom-keybindings/custom-ghelper/"
    gsettings set "$SCHEMA" name "G-Helper Linux" 2>/dev/null || true
    gsettings set "$SCHEMA" command "/usr/local/bin/ghelper-linux --toggle" 2>/dev/null || true
    gsettings set "$SCHEMA" binding "['XF86Launch1', 'XF86Launch3']" 2>/dev/null || true

    CUR_LIST="$(gsettings get org.cinnamon.desktop.keybindings custom-list 2>/dev/null || echo "@as []")"
    NEW_LIST="$(python3 -c "import ast, sys
raw = sys.argv[1].strip()
lst = [] if raw in ('@as []', '[]', '') else [x for x in ast.literal_eval(raw) if x not in ('__dummy__', 'ghelper', 'custom-ghelper')]
lst.append('custom-ghelper')
print(repr(lst))" "$CUR_LIST" 2>/dev/null || echo "['custom-ghelper']")"
    gsettings set org.cinnamon.desktop.keybindings custom-list "['__dummy__']" 2>/dev/null || true
    gsettings set org.cinnamon.desktop.keybindings custom-list "$NEW_LIST" 2>/dev/null || true
fi

echo "G-Helper Linux başarıyla kuruldu!"
echo "Başlatmak için: ghelper-linux (veya Uygulama Menüsü -> G-Helper Linux)"
