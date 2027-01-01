# M9 VPN

A sua própria VPN, usando o [WireGuard](https://www.wireguard.com/): um
instalador para o servidor e um programa simples para ligar e desligar a
conexão no notebook, com um botão.

> **Importante:** o GitHub guarda só o código deste projeto. A VPN em si
> roda num **servidor seu** — um servidor alugado (em torno de US$ 5 por
> mês) ou um computador em casa. Não existe VPN rodando dentro do GitHub.

## O que é a M9 VPN

Numa VPN comercial (como a Proton), o servidor é da empresa e você paga
para usar. Na M9 VPN, o servidor é **seu**: você contrata um servidor
barato, roda o instalador deste projeto nele e pronto — seu notebook e
seu celular passam a sair para a internet pelo IP desse servidor, com o
tráfego criptografado no caminho.

O projeto tem duas partes:

| Parte | Onde roda | O que faz |
|---|---|---|
| `servidor/instalar-servidor.sh` | No seu servidor (Debian/Ubuntu) | Instala o WireGuard, gera as chaves e as configurações do notebook e do celular |
| Programa **M9 VPN** (`.deb`) | No seu notebook PikaOS | Importa a configuração e liga/desliga a VPN com um botão |

No celular, você usa o aplicativo oficial do WireGuard, escaneando o QR
code que o instalador mostra.

## Passo a passo

### 1. Contrate e prepare o servidor

Você precisa de um servidor com **Debian 12** ou **Ubuntu 24.04** (ou
parecido) e acesso root por SSH. Provedores baratos e conhecidos:
Hetzner, Contabo, DigitalOcean, Vultr, entre outros. O plano mais
barato já basta para uso pessoal.

Na hora de contratar, escolha o **país** pensando no que você quer: os
sites vão ver o IP daquele país. Servidor mais perto do Brasil = menos
atraso (ping menor); servidor nos Estados Unidos ou na Europa = IP
daquele lugar, com um pouco mais de atraso.

Também dá para usar um computador em casa ligado direto, mas aí o IP
continua sendo o da sua casa, você precisa liberar a porta UDP 51820 no
roteador e, se a sua internet for CGNAT (IP compartilhado), pode nem
funcionar. Para a maioria dos casos, o servidor alugado é o caminho.

### 2. Rode o instalador no servidor

Copie o instalador para o servidor e rode como root. Do seu notebook:

```bash
scp servidor/instalar-servidor.sh root@IP_DO_SERVIDOR:/root/
ssh root@IP_DO_SERVIDOR
chmod +x instalar-servidor.sh
./instalar-servidor.sh
```

O instalador:

- instala o WireGuard;
- gera as chaves do servidor e de dois clientes (notebook e celular) —
  nenhuma chave é fixa no código, tudo nasce na hora, no servidor;
- configura a rede da VPN (`10.66.66.0/24`) com NAT, para o tráfego
  dos clientes sair pela internet do servidor;
- abre a porta **UDP 51820** no firewall, se o `ufw` estiver ativo;
- ativa o serviço para a VPN subir sozinha quando o servidor ligar;
- no fim, mostra a **configuração do notebook** na tela e o **QR code
  do celular**.

Se já houver uma instalação, o instalador **não sobrescreve nada**: ele
avisa e para. Para refazer do zero, use `./instalar-servidor.sh
--forcar` (as configurações antigas param de funcionar e ficam numa
cópia de segurança).

> Se o provedor tiver firewall próprio no painel (security group, como
> na Oracle Cloud), libere a porta **UDP 51820** lá também, senão
> ninguém consegue conectar.

### 3. Guarde a configuração do notebook

A configuração mostrada no fim da instalação contém uma **chave
privada**. Salve num arquivo chamado `notebook.conf` e traga para o
notebook por um caminho seguro (pendrive, por exemplo). Não mande por
e-mail nem por mensagem, e nunca suba no GitHub.

Ela também fica guardada no servidor em
`/etc/wireguard/clientes/notebook.conf`, só para o root.

### 4. Instale o programa no notebook (PikaOS)

Baixe o pacote `m9-vpn_1.0.0_all.deb` e instale:

```bash
sudo apt install ~/Downloads/m9-vpn_1.0.0_all.deb
```

(ajuste a pasta onde você salvou o arquivo). Depois abra **M9 VPN** no
menu de aplicativos.

O pacote pede `python3` e `python3-tk` e recomenda `wireguard-tools`
(o WireGuard em si) e `policykit-1` (a janela de senha do sistema); o
apt instala tudo junto. Se o ícone não aparecer no menu de primeira,
saia e entre na sessão de novo, ou copie o atalho para a sua pasta:

```bash
cp /usr/share/applications/m9-vpn.desktop ~/.local/share/applications/
update-desktop-database ~/.local/share/applications
```

### 5. Importe a configuração e ligue

1. No programa, clique em **Importar configuração** e escolha o
   `notebook.conf`. Ele fica guardado só no seu usuário
   (`~/.config/m9-vpn/m9-vpn.conf`, permissão 600).
2. Clique em **Ligar**. O sistema pede sua senha de administrador na
   janela normal dele; o programa não guarda senha nenhuma.
3. Clique em **Ver meu IP** para conferir: com a VPN ligada, o IP
   mostrado tem que ser o do servidor. Compare com o IP de antes de
   ligar.
4. Clique em **Desligar** para voltar à conexão normal.

Fechar o programa **não** desliga a VPN: ela continua ligada até você
clicar em Desligar (ou reiniciar o computador). O status na janela
mostra se está conectada.

Depois de importar, apague a cópia do `notebook.conf` que você trouxe
(pendrive, Downloads): ela contém uma chave privada.

### 6. Celular

Instale o aplicativo oficial **WireGuard**, toque em **+** e escaneie
o QR code que o instalador mostrou no servidor. Cada aparelho tem a sua
própria configuração: nunca use a mesma em dois aparelhos ao mesmo
tempo.

### Adicionar outro aparelho depois

No servidor:

```bash
./instalar-servidor.sh novo-cliente tablet
```

Ele gera uma configuração nova (e o QR code), sem derrubar quem já está
conectado.

## Cuidados de segurança

- **Chave privada é senha.** A configuração de cada aparelho contém
  uma. Nunca compartilhe, nunca suba no GitHub (o `.gitignore` deste
  projeto já bloqueia `*.conf` e `*.key`), nunca mande por e-mail ou
  mensagem.
- **Perdeu um aparelho ou vazou uma configuração?** No servidor, apague
  o bloco `[Peer]` daquele aparelho em `/etc/wireguard/wg0.conf` e
  reinicie o serviço:

  ```bash
  systemctl restart wg-quick@wg0
  ```

  Depois gere uma configuração nova com `novo-cliente`.
- **Mantenha o servidor atualizado:**

  ```bash
  apt-get update && apt-get upgrade
  ```

- Use chave SSH para entrar no servidor e, se puder, desligue o login
  por senha. O servidor é seu: a segurança dele é sua responsabilidade.
- A VPN protege o caminho entre você e o servidor (ótimo em Wi-Fi de
  rua, hotel, aeroporto). Ela **não torna você anônimo**: o servidor
  está no seu nome, e os sites continuam sabendo quem você é quando
  você faz login.

## Limites, com honestidade

- É **um servidor só, num país só**: o país onde o servidor estiver.
  Não tem troca de país com um clique como numa VPN comercial.
- A **velocidade depende do servidor** e da distância até ele. Servidor
  longe = mais atraso (ping maior), o que pesa em jogo online.
- Se o servidor cair ou você esquecer de pagar, a VPN para até ele
  voltar. Sua internet normal continua funcionando com a VPN desligada.
- O instalador configura o tráfego **IPv4** pelo túnel. Se a sua rede
  usa IPv6, esse tráfego pode sair por fora da VPN; se isso te
  preocupa, desligue o IPv6 da conexão enquanto usa a VPN.
- Alguns sites e bancos bloqueiam IP de servidor alugado. Se um site
  não abrir com a VPN ligada, desligue para aquele uso.

## Se algo der errado

- **"wg-quick não encontrado"** no notebook: instale o WireGuard com
  `sudo apt install wireguard-tools` e abra o programa de novo.
- **Erro falando de "resolvconf"** ao ligar: instale o pacote
  `openresolv` (`sudo apt install openresolv`) e tente de novo.
- **Liga, mas não navega:** confira se a porta UDP 51820 está liberada
  no firewall do provedor (painel/security group) e se o servidor está
  ligado. No servidor, `wg show` mostra se o seu aparelho já conectou
  (linha `latest handshake`); sem handshake, o tráfego não está
  chegando ao servidor.
- **O serviço não sobe no servidor:** veja o erro com
  `journalctl -u wg-quick@wg0 -n 50`.
- **Senha cancelada** no notebook: nada foi alterado, é só clicar em
  Ligar de novo.

## Para quem quer mexer no código

- `servidor/instalar-servidor.sh` — instalador do servidor (bash).
- `src/m9_vpn.py` — programa cliente (Python 3 + Tkinter).
- `build-deb.sh` — monta o pacote `.deb` na pasta acima do projeto:

  ```bash
  ./build-deb.sh
  ```

## Chave Pix (observação de ajuda)

O rodapé do programa e a janela de Ajuda têm uma observação de ajuda
via Pix, com botão **Copiar chave Pix** (e o texto da Ajuda é
selecionável, dá para copiar com Ctrl+C). A chave fica numa constante
no começo de `src/m9_vpn.py`:

```python
CHAVE_PIX = '8166544e-ac3c-4b39-8a8c-fb4273eed94f'
```

Para trocar, substitua o valor entre as aspas e gere o pacote de novo
com `./build-deb.sh`.

## Licença

MIT — veja o arquivo [LICENSE](LICENSE).

---

💚 PIX: 8166544e-ac3c-4b39-8a8c-fb4273eed94f

Se este programa te ajudou, considere ajudar via Pix.
