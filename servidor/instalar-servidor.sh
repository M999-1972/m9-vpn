#!/bin/bash
# =============================================================================
# M9 VPN — instalador do servidor WireGuard
# =============================================================================
# Rode este script como root num servidor Debian ou Ubuntu limpo:
#
#     chmod +x instalar-servidor.sh
#     ./instalar-servidor.sh
#
# O que ele faz:
#   * instala o WireGuard;
#   * gera as chaves do servidor e de dois clientes (notebook e celular);
#   * configura a interface wg0 com NAT, para o tráfego dos clientes sair
#     pela internet do servidor;
#   * abre a porta UDP 51820 no firewall, se o ufw estiver ativo;
#   * ativa o serviço para subir sozinho quando o servidor ligar;
#   * mostra no fim a configuração do notebook e o QR code do celular.
#
# Segurança:
#   * nenhuma chave é fixa no código: tudo é gerado na hora, no servidor;
#   * as chaves e configurações ficam com permissão 600 (só o root lê);
#   * se já houver uma instalação, o script NÃO sobrescreve nada: ele
#     avisa e para. Para refazer do zero, use --forcar (as configurações
#     antigas param de funcionar e são guardadas numa cópia de segurança).
#
# Adicionar outro aparelho depois:
#
#     ./instalar-servidor.sh novo-cliente tablet
#
# Opções:
#     --endpoint IP_OU_DOMINIO   endereço público do servidor
#                                (sem isso, o script tenta detectar)
#     --forcar                   refaz a instalação do zero, com cópia
#                                de segurança da instalação anterior
#     -h, --ajuda                mostra esta ajuda
#
# Licença: MIT (veja o arquivo LICENSE do projeto).
# =============================================================================

set -euo pipefail
umask 077

# ---------------------------------------------------------------------------
# Configuração (pode ser ajustada por variáveis de ambiente, se precisar)
# ---------------------------------------------------------------------------
WG_IF="${M9VPN_INTERFACE:-wg0}"
WG_PORTA="${M9VPN_PORTA:-51820}"
WG_DIR="${M9VPN_WG_DIR:-/etc/wireguard}"
CLIENTES_DIR="$WG_DIR/clientes"
REDE="10.66.66"
IP_SERVIDOR="$REDE.1"
DNS_CLIENTE="${M9VPN_DNS:-1.1.1.1}"
SYSCTL_ARQUIVO="${M9VPN_SYSCTL_ARQUIVO:-/etc/sysctl.d/99-m9-vpn.conf}"
ENDPOINT="${M9VPN_ENDPOINT:-}"
FORCAR=0
NOVO_CLIENTE=""

info() { echo "==> $*"; }
aviso() { echo "AVISO: $*" >&2; }
erro() { echo "ERRO: $*" >&2; exit 1; }

uso() {
    sed -n '2,45p' "$0" | sed 's/^# \{0,1\}//'
}

# ---------------------------------------------------------------------------
# Argumentos
# ---------------------------------------------------------------------------
while [ $# -gt 0 ]; do
    case "$1" in
        --forcar)
            FORCAR=1
            shift
            ;;
        --endpoint)
            [ $# -ge 2 ] || erro "--endpoint precisa do IP ou domínio do servidor."
            ENDPOINT="$2"
            shift 2
            ;;
        novo-cliente)
            [ $# -ge 2 ] || erro "novo-cliente precisa de um nome, ex.: novo-cliente tablet"
            NOVO_CLIENTE="$2"
            shift 2
            ;;
        -h|--ajuda)
            uso
            exit 0
            ;;
        *)
            erro "Opção desconhecida: $1 (use --ajuda para ver as opções)"
            ;;
    esac
done

# ---------------------------------------------------------------------------
# Conferências iniciais
# ---------------------------------------------------------------------------
# M9VPN_TESTE=1 existe só para testar o script sem ser root; no uso normal,
# rode como root (ou com sudo).
if [ "$(id -u)" -ne 0 ] && [ -z "${M9VPN_TESTE:-}" ]; then
    erro "Rode como root: sudo ./instalar-servidor.sh"
fi

# ---------------------------------------------------------------------------
# Funções
# ---------------------------------------------------------------------------
gerar_chaves() {
    # gerar_chaves NOME -> cria $WG_DIR/NOME.key e $WG_DIR/NOME.pub
    local nome="$1"
    wg genkey > "$WG_DIR/$nome.key"
    chmod 600 "$WG_DIR/$nome.key"
    wg pubkey < "$WG_DIR/$nome.key" > "$WG_DIR/$nome.pub"
    chmod 600 "$WG_DIR/$nome.pub"
}

escrever_cliente() {
    # escrever_cliente NOME IP -> cria $CLIENTES_DIR/NOME.conf
    local nome="$1" ip="$2"
    cat > "$CLIENTES_DIR/$nome.conf" <<EOF
[Interface]
PrivateKey = $(cat "$WG_DIR/$nome.key")
Address = $ip/32
DNS = $DNS_CLIENTE

[Peer]
PublicKey = $(cat "$WG_DIR/servidor.pub")
Endpoint = $ENDPOINT:$WG_PORTA
AllowedIPs = 0.0.0.0/0
PersistentKeepalive = 25
EOF
    chmod 600 "$CLIENTES_DIR/$nome.conf"
}

mostrar_qr() {
    # mostrar_qr ARQUIVO_CONF -> QR code no terminal, se der
    if command -v qrencode >/dev/null 2>&1; then
        qrencode -t ansiutf8 < "$1"
    else
        echo "(qrencode não instalado: copie o arquivo $1 para o celular"
        echo " e importe no aplicativo WireGuard, ou instale com:"
        echo " apt-get install -y qrencode)"
    fi
}

proximo_ip_livre() {
    # Procura o primeiro final de IP livre na rede da VPN (a partir do .2).
    local usados=" " arquivo final
    for arquivo in "$CLIENTES_DIR"/*.conf; do
        [ -e "$arquivo" ] || continue
        final="$(sed -n 's/^Address[[:space:]]*=[[:space:]]*10\.66\.66\.\([0-9]*\).*/\1/p' \
                 "$arquivo" | head -n 1)"
        [ -n "$final" ] && usados="$usados$final "
    done
    final=2
    while [ "$final" -le 254 ]; do
        case "$usados" in
            *" $final "*) final=$((final + 1)) ;;
            *) echo "$REDE.$final"; return 0 ;;
        esac
    done
    return 1
}

# ---------------------------------------------------------------------------
# Modo: adicionar um cliente novo a uma instalação que já existe
# ---------------------------------------------------------------------------
if [ -n "$NOVO_CLIENTE" ]; then
    nome="$NOVO_CLIENTE"
    case "$nome" in
        *[!a-zA-Z0-9_-]*|"")
            erro "Nome de cliente inválido: use só letras, números, - e _."
            ;;
    esac
    [ -f "$WG_DIR/$WG_IF.conf" ] || \
        erro "Não achei $WG_DIR/$WG_IF.conf. Rode o instalador sem argumentos primeiro."
    [ ! -e "$CLIENTES_DIR/$nome.conf" ] || \
        erro "Já existe um cliente chamado '$nome'. Escolha outro nome."
    command -v wg >/dev/null 2>&1 || \
        erro "O comando wg não foi encontrado. O WireGuard está instalado?"

    # Endpoint: o informado, ou o que já está numa configuração existente.
    if [ -z "$ENDPOINT" ]; then
        for arquivo in "$CLIENTES_DIR"/*.conf; do
            [ -e "$arquivo" ] || continue
            ENDPOINT="$(sed -n 's/^Endpoint[[:space:]]*=[[:space:]]*\([^:]*\):.*/\1/p' \
                        "$arquivo" | head -n 1)"
            [ -n "$ENDPOINT" ] && break
        done
    fi
    [ -n "$ENDPOINT" ] || \
        erro "Não consegui descobrir o endereço do servidor. Use --endpoint IP_OU_DOMINIO."

    ip_cliente="$(proximo_ip_livre)" || erro "A rede da VPN está cheia (253 clientes)."
    info "Criando o cliente '$nome' com o IP $ip_cliente..."
    gerar_chaves "$nome"
    escrever_cliente "$nome" "$ip_cliente"

    # Acrescenta o aparelho como Peer no servidor, sem apagar nada.
    cat >> "$WG_DIR/$WG_IF.conf" <<EOF

# Cliente: $nome
[Peer]
PublicKey = $(cat "$WG_DIR/$nome.pub")
AllowedIPs = $ip_cliente/32
EOF
    chmod 600 "$WG_DIR/$WG_IF.conf"

    # Aplica na interface que já está no ar, sem derrubar quem está conectado.
    if wg show "$WG_IF" >/dev/null 2>&1; then
        wg syncconf "$WG_IF" <(wg-quick strip "$WG_IF")
        info "Cliente '$nome' liberado na VPN que já estava no ar."
    else
        aviso "A interface $WG_IF não está no ar. Reinicie o serviço:"
        aviso "    systemctl restart wg-quick@$WG_IF"
    fi

    echo
    echo "Configuração do cliente '$nome' (guarde como senha, não compartilhe):"
    echo "-------------------------------------------------------------------"
    cat "$CLIENTES_DIR/$nome.conf"
    echo "-------------------------------------------------------------------"
    echo "QR code para importar no celular (aplicativo WireGuard):"
    mostrar_qr "$CLIENTES_DIR/$nome.conf"
    exit 0
fi

# ---------------------------------------------------------------------------
# Instalação principal
# ---------------------------------------------------------------------------
if [ -f "$WG_DIR/$WG_IF.conf" ] && [ "$FORCAR" -ne 1 ]; then
    info "Já existe uma instalação da M9 VPN em $WG_DIR/$WG_IF.conf."
    echo "Nada foi alterado. Clientes existentes:"
    ls -1 "$CLIENTES_DIR" 2>/dev/null | sed 's/\.conf$//' | sed 's/^/  - /' || true
    echo
    echo "Para adicionar outro aparelho:"
    echo "    ./instalar-servidor.sh novo-cliente NOME_DO_APARELHO"
    echo "Para refazer tudo do zero (as configurações atuais param de"
    echo "funcionar):"
    echo "    ./instalar-servidor.sh --forcar"
    exit 0
fi

if [ -f "$WG_DIR/$WG_IF.conf" ] && [ "$FORCAR" -eq 1 ]; then
    carimbo="$(date +%Y%m%d%H%M%S)"
    aviso "Refazendo a instalação. As configurações antigas param de funcionar."
    cp -a "$WG_DIR/$WG_IF.conf" "$WG_DIR/$WG_IF.conf.bak-$carimbo"
    if [ -d "$CLIENTES_DIR" ]; then
        # Move (não copia) a pasta de clientes: nenhuma configuração
        # antiga pode sobrar valendo na instalação nova.
        for arquivo in "$CLIENTES_DIR"/*.conf; do
            [ -e "$arquivo" ] || continue
            nome_antigo="$(basename "$arquivo" .conf)"
            rm -f "$WG_DIR/$nome_antigo.key" "$WG_DIR/$nome_antigo.pub"
        done
        mv "$CLIENTES_DIR" "$CLIENTES_DIR.bak-$carimbo"
    fi
    info "Cópia de segurança guardada com o sufixo .bak-$carimbo"
    systemctl stop "wg-quick@$WG_IF" 2>/dev/null || true
fi

command -v apt-get >/dev/null 2>&1 || \
    erro "apt-get não encontrado. Este instalador é para Debian/Ubuntu."

info "Instalando o WireGuard (pode demorar um pouco)..."
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y wireguard iptables iproute2
# qrencode é só para mostrar o QR code do celular; se falhar, segue sem ele.
apt-get install -y qrencode || aviso "Não consegui instalar o qrencode; o QR code não será mostrado."

command -v wg >/dev/null 2>&1 || erro "O WireGuard não instalou direito (comando wg ausente)."

# Interface de rede que sai para a internet (para o NAT).
INTERFACE_SAIDA="$(ip route show default 2>/dev/null | awk '{print $5; exit}')"
if [ -z "$INTERFACE_SAIDA" ]; then
    INTERFACE_SAIDA="$(ip route get 1.1.1.1 2>/dev/null \
                       | sed -n 's/.* dev \([^ ]*\).*/\1/p' | head -n 1)"
fi
[ -n "$INTERFACE_SAIDA" ] || \
    erro "Não consegui descobrir a interface de rede de saída do servidor."
info "Interface de saída para a internet: $INTERFACE_SAIDA"

# Endereço público do servidor (o que os clientes usam para conectar).
if [ -z "$ENDPOINT" ]; then
    ENDPOINT="$(curl -fsS --max-time 5 https://api.ipify.org 2>/dev/null || true)"
fi
if [ -z "$ENDPOINT" ]; then
    ENDPOINT="$(curl -fsS --max-time 5 https://ifconfig.me 2>/dev/null || true)"
fi
if [ -z "$ENDPOINT" ]; then
    ENDPOINT="$(hostname -I 2>/dev/null | awk '{print $1}')"
fi
[ -n "$ENDPOINT" ] || \
    erro "Não consegui detectar o IP público. Rode de novo com --endpoint IP_OU_DOMINIO."
info "Endereço público do servidor: $ENDPOINT"

mkdir -p "$CLIENTES_DIR"
chmod 700 "$WG_DIR" "$CLIENTES_DIR"

info "Gerando as chaves do servidor e dos clientes (notebook e celular)..."
gerar_chaves servidor
gerar_chaves notebook
gerar_chaves celular

# Liberar o encaminhamento de pacotes (forwarding), agora e a cada boot.
mkdir -p "$(dirname "$SYSCTL_ARQUIVO")"
echo "net.ipv4.ip_forward=1" > "$SYSCTL_ARQUIVO"
sysctl -p "$SYSCTL_ARQUIVO" >/dev/null

info "Escrevendo a configuração do servidor em $WG_DIR/$WG_IF.conf..."
cat > "$WG_DIR/$WG_IF.conf" <<EOF
[Interface]
PrivateKey = $(cat "$WG_DIR/servidor.key")
Address = $IP_SERVIDOR/24
ListenPort = $WG_PORTA
PostUp = iptables -A FORWARD -i %i -j ACCEPT; iptables -A FORWARD -o %i -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT; iptables -t nat -A POSTROUTING -o $INTERFACE_SAIDA -j MASQUERADE
PostDown = iptables -D FORWARD -i %i -j ACCEPT; iptables -D FORWARD -o %i -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT; iptables -t nat -D POSTROUTING -o $INTERFACE_SAIDA -j MASQUERADE

# Cliente: notebook
[Peer]
PublicKey = $(cat "$WG_DIR/notebook.pub")
AllowedIPs = $REDE.2/32

# Cliente: celular
[Peer]
PublicKey = $(cat "$WG_DIR/celular.pub")
AllowedIPs = $REDE.3/32
EOF
chmod 600 "$WG_DIR/$WG_IF.conf"

escrever_cliente notebook "$REDE.2"
escrever_cliente celular "$REDE.3"

# Firewall: abrir a porta da VPN se o ufw estiver ativo.
if command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -qi "Status: active"; then
    info "ufw ativo: abrindo a porta UDP $WG_PORTA..."
    ufw allow "$WG_PORTA/udp"
    ufw route allow in on "$WG_IF" out on "$INTERFACE_SAIDA" || true
fi

info "Ativando a VPN e ligando para subir sozinha no boot..."
if ! systemctl enable --now "wg-quick@$WG_IF"; then
    erro "O serviço wg-quick@$WG_IF não subiu. Veja o erro com: journalctl -u wg-quick@$WG_IF -n 50"
fi

if wg show "$WG_IF" >/dev/null 2>&1; then
    info "VPN no ar: interface $WG_IF, porta UDP $WG_PORTA."
else
    aviso "O serviço foi ativado, mas a interface $WG_IF não respondeu."
    aviso "Confira com: systemctl status wg-quick@$WG_IF"
fi

echo
echo "==================================================================="
echo "M9 VPN instalada no servidor."
echo "Endereço para conectar: $ENDPOINT (porta UDP $WG_PORTA)"
echo "==================================================================="
echo
echo "1) NOTEBOOK — copie a configuração abaixo para um arquivo chamado"
echo "   notebook.conf no seu notebook e importe no programa M9 VPN."
echo "   Ela contém uma chave privada: guarde como senha, nunca"
echo "   compartilhe e nunca suba no GitHub."
echo "-------------------------------------------------------------------"
cat "$CLIENTES_DIR/notebook.conf"
echo "-------------------------------------------------------------------"
echo
echo "2) CELULAR — abra o aplicativo oficial WireGuard, toque em + e"
echo "   escaneie este QR code:"
mostrar_qr "$CLIENTES_DIR/celular.conf"
echo
echo "As configurações também ficaram guardadas no servidor em:"
echo "    $CLIENTES_DIR/notebook.conf"
echo "    $CLIENTES_DIR/celular.conf"
echo
echo "Para adicionar outro aparelho depois:"
echo "    ./instalar-servidor.sh novo-cliente NOME_DO_APARELHO"
echo
echo "Lembrete: se o provedor do servidor tiver firewall próprio no"
echo "painel (security group), libere a porta UDP $WG_PORTA lá também."
