#!/bin/bash
# Monta o pacote .deb do M9 VPN (cliente para o PikaOS).
# O arquivo .deb sai na pasta acima da pasta do projeto.
set -euo pipefail

VERSAO="1.0.0"
PACOTE="m9-vpn"

cd "$(dirname "$0")"
PROJETO="$(pwd)"
SAIDA="$(dirname "$PROJETO")/${PACOTE}_${VERSAO}_all.deb"
RAIZ="$PROJETO/build/pacote"

rm -rf "$PROJETO/build"
mkdir -p "$RAIZ/DEBIAN" \
         "$RAIZ/usr/bin" \
         "$RAIZ/usr/share/applications" \
         "$RAIZ/usr/share/icons/hicolor/scalable/apps" \
         "$RAIZ/usr/share/icons/hicolor/128x128/apps" \
         "$RAIZ/usr/share/doc/$PACOTE"

# Programa
install -m 0755 src/m9_vpn.py "$RAIZ/usr/bin/$PACOTE"

# Entrada do menu e ícone
install -m 0644 data/m9-vpn.desktop \
        "$RAIZ/usr/share/applications/$PACOTE.desktop"
install -m 0644 data/m9-vpn.svg \
        "$RAIZ/usr/share/icons/hicolor/scalable/apps/$PACOTE.svg"

# Ícone PNG 128x128 desenhado na hora (para temas que não leem SVG)
python3 - "$RAIZ/usr/share/icons/hicolor/128x128/apps/$PACOTE.png" <<'PYEOF'
import sys
from PIL import Image, ImageDraw, ImageFont

img = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
# Escudo azul simples
d.polygon([(64, 6), (112, 22), (112, 60), (96, 96), (64, 122),
           (32, 96), (16, 60), (16, 22)],
          fill=(47, 111, 178, 255), outline=(29, 78, 126, 255), width=4)
# Buraco de fechadura branco
d.ellipse([51, 41, 77, 67], fill=(255, 255, 255, 255))
d.polygon([(57, 62), (71, 62), (76, 88), (52, 88)],
          fill=(255, 255, 255, 255))
try:
    fonte = ImageFont.truetype(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 15)
except OSError:
    fonte = ImageFont.load_default()
d.text((64, 104), "VPN", anchor="ma", font=fonte,
       fill=(255, 255, 255, 255))
img.save(sys.argv[1])
PYEOF

# Documentação do pacote
install -m 0644 README.md "$RAIZ/usr/share/doc/$PACOTE/README.md"
cat > "$RAIZ/usr/share/doc/$PACOTE/copyright" <<'EOF'
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: m9-vpn
Source: https://github.com/M999-1972/m9-vpn

Files: *
Copyright: 2027 M9
License: MIT

License: MIT
 Permission is hereby granted, free of charge, to any person obtaining a
 copy of this software and associated documentation files (the
 "Software"), to deal in the Software without restriction, including
 without limitation the rights to use, copy, modify, merge, publish,
 distribute, sublicense, and/or sell copies of the Software, and to
 permit persons to whom the Software is furnished to do so, subject to
 the following conditions:
 .
 The above copyright notice and this permission notice shall be included
 in all copies or substantial portions of the Software.
 .
 THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS
 OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
 MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
 IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY
 CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT,
 TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE
 SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
EOF

# Controle do pacote
# wireguard-tools e policykit-1 são Recommends (o apt instala junto, mas a
# falta deles não trava a instalação; o programa avisa se não existirem).
cat > "$RAIZ/DEBIAN/control" <<EOF
Package: $PACOTE
Version: $VERSAO
Section: net
Priority: optional
Architecture: all
Depends: python3, python3-tk
Recommends: wireguard-tools, policykit-1
Suggests: openresolv
Maintainer: M9
Description: Ligue e desligue a sua própria VPN (WireGuard)
 O M9 VPN é o cliente da sua VPN pessoal: o servidor é seu (alugado
 ou um computador em casa, com o instalador da pasta servidor/ do
 projeto) e este programa, com uma janela simples, importa a
 configuração do notebook e liga/desliga a conexão WireGuard com um
 botão. A configuração fica guardada só no seu usuário. O sistema
 pede a senha de administrador na janela normal dele; o programa não
 guarda senha nenhuma.
EOF

# Pós-instalação: atualizar menu e cache de ícones (sem falhar se faltar)
cat > "$RAIZ/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
exit 0
EOF
chmod 0755 "$RAIZ/DEBIAN/postinst"

# Permissões normais nas pastas do pacote (o dpkg-deb exige)
find "$RAIZ" -type d -exec chmod 0755 {} +

dpkg-deb --root-owner-group --build "$RAIZ" "$SAIDA"
echo "Pacote criado: $SAIDA"
