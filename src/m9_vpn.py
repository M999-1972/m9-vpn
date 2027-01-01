#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
M9 VPN — ligue e desligue a sua própria VPN (WireGuard) com um botão.

A M9 VPN é uma VPN pessoal: o servidor é seu (um servidor alugado ou um
computador em casa rodando o instalador da pasta servidor/ do projeto) e
este programa é o cliente no seu notebook PikaOS. Por dentro ele usa o
WireGuard (comando wg-quick).

Como funciona:
  1. No servidor, o instalador gera uma configuração para o notebook
     (arquivo notebook.conf).
  2. Aqui no programa, clique em "Importar configuração" e escolha esse
     arquivo. Ele fica guardado só no seu usuário, com permissão 600.
  3. Clique em "Ligar" para conectar e em "Desligar" para desconectar.
     O sistema pede sua senha de administrador na janela normal dele;
     o programa não guarda senha nenhuma.

Licença: MIT (veja o arquivo LICENSE do projeto).
"""

import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import tkinter as tk
import urllib.request
from tkinter import filedialog, messagebox, scrolledtext

# ---------------------------------------------------------------------------
# CONFIGURAÇÃO
# ---------------------------------------------------------------------------
# Chave Pix para a observação de ajuda no rodapé do programa.
# É a chave Pix aleatória do canal do M9. Para trocar, basta substituir
# o valor entre as aspas abaixo e gerar o pacote de novo.
CHAVE_PIX = '8166544e-ac3c-4b39-8a8c-fb4273eed94f'

VERSAO = "1.0.0"

# Nome da interface de rede que o WireGuard cria ao conectar. Vem do nome
# do arquivo de configuração guardado (m9-vpn.conf -> interface m9-vpn).
NOME_INTERFACE = "m9-vpn"

# Onde a configuração importada fica guardada (só no seu usuário).
PASTA_CONFIG = os.path.expanduser("~/.config/m9-vpn")
ARQUIVO_CONFIG = os.path.join(PASTA_CONFIG, "m9-vpn.conf")

TEXTO_AJUDA = """\
M9 VPN — AJUDA

O QUE É A M9 VPN
A M9 VPN é a sua própria VPN, usando o WireGuard. Diferente de uma VPN
comercial (como a Proton), aqui o servidor é seu: um servidor alugado
(em torno de US$ 5 por mês) ou um computador em casa, rodando o
instalador que vem na pasta servidor/ do projeto. Todo o seu tráfego
passa criptografado até esse servidor e sai para a internet por ele,
então os sites veem o IP do servidor, não o da sua casa.

O GitHub guarda só o código do projeto. A VPN em si roda no seu
servidor, não no GitHub.

COMO USAR, PASSO A PASSO
1. Prepare o servidor (uma vez só): contrate um servidor Debian ou
   Ubuntu, copie o arquivo servidor/instalar-servidor.sh para ele e
   rode como root. No fim, ele mostra a configuração do notebook e um
   QR code para o celular. O passo a passo completo está no README do
   projeto.
2. Salve a configuração do notebook num arquivo notebook.conf e traga
   para cá (pendrive, por exemplo). Não mande por e-mail nem por
   mensagem: ela contém uma chave privada, que é como uma senha.
3. Neste programa, clique em "Importar configuração" e escolha o
   notebook.conf. A configuração fica guardada só no seu usuário, num
   arquivo que só você lê.
4. Clique em "Ligar". O sistema pede sua senha de administrador na
   janela normal dele; o programa não guarda senha nenhuma.
5. Para conferir se funcionou, clique em "Ver meu IP": com a VPN
   ligada, o IP mostrado tem que ser o do servidor. Compare com o IP
   de antes de ligar.
6. Clique em "Desligar" para voltar à conexão normal. Fechar este
   programa NÃO desliga a VPN: ela continua ligada até você clicar em
   Desligar (ou reiniciar o computador).

NO CELULAR
Instale o aplicativo oficial WireGuard, toque em + e escaneie o QR
code que o instalador do servidor mostrou. Cada aparelho tem a sua
própria configuração: nunca use a mesma em dois aparelhos ao mesmo
tempo.

ADICIONAR OUTRO APARELHO
No servidor, rode:
    ./instalar-servidor.sh novo-cliente NOME_DO_APARELHO
Ele gera uma configuração nova, sem derrubar quem já está conectado.

CUIDADOS DE SEGURANÇA
- A configuração de cada aparelho contém uma chave privada. Trate como
  senha: nunca compartilhe, nunca suba no GitHub, nunca mande por
  e-mail ou mensagem.
- Se perder um aparelho ou suspeitar que uma configuração vazou, apague
  o bloco [Peer] daquele aparelho no servidor
  (/etc/wireguard/wg0.conf) e reinicie o serviço:
      systemctl restart wg-quick@wg0
  Depois gere uma configuração nova com novo-cliente.
- Mantenha o servidor atualizado:
      apt-get update && apt-get upgrade
- A VPN protege o caminho entre você e o servidor. Ela não torna você
  anônimo: o servidor é seu e está no seu nome, e os sites continuam
  sabendo quem você é quando você faz login.

LIMITES, COM HONESTIDADE
- É um servidor só, num país só: o país onde o servidor estiver. Não
  tem troca de país com um clique como numa VPN comercial.
- A velocidade depende do servidor e da distância até ele. Servidor
  longe = mais atraso (ping maior).
- Se o servidor cair ou você esquecer de pagar, a VPN para até ele
  voltar. Sua internet normal continua funcionando com a VPN desligada.
- O instalador configura o tráfego IPv4 pelo túnel. Se a sua rede usa
  IPv6, esse tráfego pode sair por fora da VPN; se isso te preocupa,
  desligue o IPv6 da conexão enquanto usa a VPN.

SE ALGO DER ERRADO
- "wg-quick não encontrado": instale o WireGuard no notebook com
      sudo apt install wireguard-tools
- Erro falando de "resolvconf" ao ligar: instale o pacote openresolv:
      sudo apt install openresolv
  e tente ligar de novo.
- Liga, mas não navega: confira se a porta UDP 51820 está liberada no
  firewall do provedor do servidor (no painel dele, security group) e
  se o servidor está ligado. No servidor, o comando abaixo mostra se o
  seu aparelho já conectou alguma vez (linha "latest handshake"):
      wg show
- Senha cancelada: nada foi alterado, é só clicar em Ligar de novo.
"""


def texto_ajuda():
    """Texto completo da janela de Ajuda, com a chave Pix por extenso."""
    texto = TEXTO_AJUDA
    if CHAVE_PIX.strip():
        texto += (
            "\nAJUDA VIA PIX\n"
            "Se este programa te ajudou, considere ajudar via Pix.\n"
            "A chave Pix aleatória é esta, numa linha só:\n"
            "\n"
            + CHAVE_PIX.strip() + "\n"
            "\n"
            "Você pode selecionar a chave com o mouse e copiar com "
            "Ctrl+C, ou clicar no botão \"Copiar chave Pix\" aqui "
            "embaixo, que copia a chave inteira de uma vez.\n")
    return texto


def texto_rodape_pix():
    """Texto do rodapé com a observação de ajuda via Pix."""
    if CHAVE_PIX.strip():
        return ("Se este programa te ajudou, considere ajudar via Pix: "
                + CHAVE_PIX.strip())
    return "Se este programa te ajudou, considere ajudar via Pix"


def tornar_somente_leitura(caixa):
    """Deixa o texto selecionável e copiável, mas sem edição.

    Um Text com state="disabled" não deixa selecionar com o mouse em
    vários sistemas. Então a caixa fica "normal" e as teclas que
    alterariam o texto são bloqueadas, liberando seleção, Ctrl+C,
    Ctrl+A e navegação.
    """
    teclas_livres = {
        "Left", "Right", "Up", "Down", "Home", "End",
        "Prior", "Next", "Tab", "ISO_Left_Tab",
    }

    def ao_teclar(evento):
        # Ctrl+C (copiar) e Ctrl+A (selecionar tudo) passam.
        if evento.state & 0x4 and evento.keysym.lower() in ("c", "a"):
            return None
        if evento.keysym in teclas_livres:
            return None
        return "break"

    def selecionar_tudo(evento):
        caixa.tag_add("sel", "1.0", "end-1c")
        caixa.mark_set("insert", "1.0")
        caixa.see("insert")
        return "break"

    caixa.bind("<Key>", ao_teclar)
    caixa.bind("<Control-a>", selecionar_tudo)
    caixa.bind("<Control-A>", selecionar_tudo)
    caixa.bind("<<Paste>>", lambda evento: "break")
    caixa.bind("<<Cut>>", lambda evento: "break")
    caixa.bind("<Button-2>", lambda evento: "break")


# ---------------------------------------------------------------------------
# Configuração do cliente
# ---------------------------------------------------------------------------
def validar_config(texto):
    """Confere se o texto parece uma configuração de cliente WireGuard.

    Devolve (True, "") se estiver tudo certo, ou (False, motivo).
    Não mostra nem devolve a chave privada em nenhum caso.
    """
    obrigatorios = [
        (r"(?im)^\s*\[Interface\]", "a seção [Interface]"),
        (r"(?im)^\s*PrivateKey\s*=\s*\S+", "a linha PrivateKey"),
        (r"(?im)^\s*\[Peer\]", "a seção [Peer]"),
        (r"(?im)^\s*PublicKey\s*=\s*\S+", "a linha PublicKey"),
        (r"(?im)^\s*Endpoint\s*=\s*\S+", "a linha Endpoint"),
    ]
    for padrao, descricao in obrigatorios:
        if not re.search(padrao, texto):
            return False, "não achei %s no arquivo" % descricao
    return True, ""


def ler_endpoint(texto):
    """Endereço do servidor (Endpoint) da configuração, ou None."""
    achado = re.search(r"(?im)^\s*Endpoint\s*=\s*(\S+)", texto)
    return achado.group(1) if achado else None


def config_importada():
    """Endpoint da configuração já importada, ou None se não houver."""
    try:
        with open(ARQUIVO_CONFIG, "r", encoding="utf-8") as arquivo:
            return ler_endpoint(arquivo.read())
    except OSError:
        return None


def importar_arquivo(origem):
    """Valida e guarda a configuração escolhida, só para o seu usuário.

    Devolve o Endpoint da configuração importada. Levanta ValueError com
    o motivo se o arquivo não for uma configuração válida, e OSError se
    não der para ler ou gravar.
    """
    with open(origem, "r", encoding="utf-8", errors="strict") as arquivo:
        texto = arquivo.read()
    valido, motivo = validar_config(texto)
    if not valido:
        raise ValueError(motivo)
    os.makedirs(PASTA_CONFIG, mode=0o700, exist_ok=True)
    try:
        os.chmod(PASTA_CONFIG, 0o700)
    except OSError:
        pass
    # Grava já com permissão 600: a configuração contém uma chave privada.
    descritor = os.open(ARQUIVO_CONFIG,
                        os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(descritor, texto.encode("utf-8"))
    finally:
        os.close(descritor)
    os.chmod(ARQUIVO_CONFIG, 0o600)
    return ler_endpoint(texto)


def interface_ativa(nome=NOME_INTERFACE):
    """True se a interface da VPN existe (ou seja, a VPN está ligada)."""
    try:
        resultado = subprocess.run(
            ["ip", "-o", "link", "show", "dev", nome],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=5)
    except (OSError, subprocess.SubprocessError):
        return os.path.exists("/sys/class/net/" + nome)
    return resultado.returncode == 0


def comando_wg(acao):
    """Comando do WireGuard para ligar ("up") ou desligar ("down")."""
    return ["wg-quick", acao, ARQUIVO_CONFIG]


class Aplicativo(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("M9 VPN")
        self.minsize(680, 620)
        self.geometry("740x680")

        self.ocupado = False
        self.fila_saida = queue.Queue()

        self._montar_interface()
        self._atualizar_status()
        self.after(100, self._ler_fila_saida)
        self.after(4000, self._vigiar_status)

    # ------------------------------------------------------------------
    # Interface
    # ------------------------------------------------------------------
    def _montar_interface(self):
        margem = {"padx": 16, "pady": 6}

        titulo = tk.Label(self, text="M9 VPN",
                          font=("Sans", 20, "bold"))
        titulo.pack(anchor="w", **margem)

        subtitulo = tk.Label(
            self,
            text="A sua própria VPN (WireGuard), rodando no seu servidor. "
                 "Importe a configuração do notebook e clique em Ligar.",
            wraplength=680, justify="left")
        subtitulo.pack(anchor="w", **margem)

        quadro_status = tk.LabelFrame(self, text="Conexão")
        quadro_status.pack(fill="x", **margem)

        self.rotulo_estado = tk.Label(
            quadro_status, text="● Verificando...",
            font=("Sans", 14, "bold"), anchor="w")
        self.rotulo_estado.pack(fill="x", padx=10, pady=(8, 0))

        self.rotulo_servidor = tk.Label(
            quadro_status, text="", anchor="w", wraplength=640,
            justify="left")
        self.rotulo_servidor.pack(fill="x", padx=10, pady=(0, 8))

        quadro_botoes = tk.Frame(self)
        quadro_botoes.pack(fill="x", **margem)

        self.botao_ligar = tk.Button(
            quadro_botoes, text="Ligar", font=("Sans", 12, "bold"),
            command=lambda: self._ao_clicar_wg("up"))
        self.botao_ligar.pack(side="left")

        self.botao_desligar = tk.Button(
            quadro_botoes, text="Desligar", font=("Sans", 12, "bold"),
            command=lambda: self._ao_clicar_wg("down"))
        self.botao_desligar.pack(side="left", padx=10)

        tk.Button(quadro_botoes, text="Importar configuração",
                  command=self._ao_importar).pack(side="left")
        tk.Button(quadro_botoes, text="Remover configuração",
                  command=self._ao_remover).pack(side="left", padx=10)
        tk.Button(quadro_botoes, text="Ver meu IP",
                  command=self._ao_ver_ip).pack(side="left")
        tk.Button(quadro_botoes, text="Ajuda",
                  command=self._mostrar_ajuda).pack(side="left", padx=10)

        self.rotulo_status = tk.Label(self, text="", anchor="w")
        self.rotulo_status.pack(fill="x", padx=16)

        self.saida = scrolledtext.ScrolledText(
            self, height=13, wrap="word", state="disabled",
            font=("Monospace", 9))
        self.saida.pack(fill="both", expand=True, **margem)

        quadro_rodape = tk.Frame(self)
        quadro_rodape.pack(fill="x", padx=16, pady=(0, 10))
        rodape = tk.Label(quadro_rodape, text=texto_rodape_pix(),
                          font=("Sans", 10, "italic"), wraplength=520,
                          justify="left")
        rodape.pack(side="left")
        if CHAVE_PIX.strip():
            tk.Button(
                quadro_rodape, text="Copiar chave Pix",
                command=lambda: self._copiar_chave_pix(
                    self.rotulo_status)).pack(side="right")

        if config_importada():
            self._escrever(
                "Configuração já importada. Clique em Ligar para conectar "
                "na sua VPN.")
        else:
            self._escrever(
                "Nenhuma configuração importada ainda.\n"
                "No servidor, o instalador gera o arquivo notebook.conf. "
                "Traga ele para cá e clique em \"Importar configuração\".")
        self._escrever(
            "Fechar este programa não desliga a VPN: ela continua ligada "
            "até você clicar em Desligar.")

    def _escrever(self, texto):
        self.saida.configure(state="normal")
        self.saida.insert("end", texto + "\n")
        self.saida.see("end")
        self.saida.configure(state="disabled")

    def _copiar_chave_pix(self, rotulo_confirmacao=None):
        """Copia a chave Pix inteira para a área de transferência."""
        chave = CHAVE_PIX.strip()
        if not chave:
            return
        self.clipboard_clear()
        self.clipboard_append(chave)
        # update() garante que a cópia fica valendo mesmo se a janela
        # de Ajuda for fechada logo em seguida.
        self.update()
        if rotulo_confirmacao is not None:
            rotulo_confirmacao.configure(text="Chave Pix copiada ✓")

    def _mostrar_ajuda(self):
        janela = tk.Toplevel(self)
        janela.title("Ajuda — M9 VPN")
        janela.geometry("680x560")
        janela.minsize(560, 420)
        texto = scrolledtext.ScrolledText(janela, wrap="word",
                                          font=("Sans", 10))
        texto.insert("1.0", texto_ajuda())
        texto.mark_set("insert", "1.0")
        texto.see("1.0")
        # Selecionável e copiável com Ctrl+C, sem deixar editar.
        tornar_somente_leitura(texto)
        texto.pack(fill="both", expand=True, padx=10, pady=10)

        quadro_botoes = tk.Frame(janela)
        quadro_botoes.pack(fill="x", padx=10, pady=(0, 10))
        rotulo_copiado = tk.Label(quadro_botoes, text="", anchor="w")
        rotulo_copiado.pack(side="left")
        tk.Button(janela, text="Fechar",
                  command=janela.destroy).pack(
                      in_=quadro_botoes, side="right")
        if CHAVE_PIX.strip():
            tk.Button(
                janela, text="Copiar chave Pix",
                command=lambda: self._copiar_chave_pix(
                    rotulo_copiado)).pack(
                        in_=quadro_botoes, side="right", padx=(0, 10))

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------
    def _atualizar_status(self):
        ligada = interface_ativa()
        endpoint = config_importada()
        if ligada:
            self.rotulo_estado.configure(
                text="● Conectada", foreground="#1e7d32")
        else:
            self.rotulo_estado.configure(
                text="● Desconectada", foreground="#b71c1c")
        if endpoint:
            self.rotulo_servidor.configure(
                text="Servidor: %s" % endpoint)
        else:
            self.rotulo_servidor.configure(
                text="Nenhuma configuração importada ainda.")
        if not self.ocupado:
            self.botao_ligar.configure(
                state="disabled" if ligada or not endpoint else "normal")
            self.botao_desligar.configure(
                state="normal" if ligada else "disabled")
        return ligada

    def _vigiar_status(self):
        if not self.ocupado:
            self._atualizar_status()
        self.after(4000, self._vigiar_status)

    # ------------------------------------------------------------------
    # Importar e remover a configuração
    # ------------------------------------------------------------------
    def _ao_importar(self):
        if interface_ativa():
            messagebox.showwarning(
                "VPN ligada",
                "Desligue a VPN antes de importar outra configuração.")
            return
        caminho = filedialog.askopenfilename(
            title="Escolha a configuração do notebook (notebook.conf)",
            filetypes=[("Configuração WireGuard", "*.conf"),
                       ("Todos os arquivos", "*.*")])
        if not caminho:
            return
        self._importar_arquivo(caminho)

    def _importar_arquivo(self, caminho):
        try:
            endpoint = importar_arquivo(caminho)
        except (OSError, ValueError, UnicodeDecodeError) as erro:
            mensagem = ("Não consegui importar essa configuração: %s.\n\n"
                        "Confira se o arquivo é o notebook.conf gerado "
                        "pelo instalador no servidor." % erro)
            self._escrever("ERRO: " + mensagem)
            messagebox.showerror("Configuração inválida", mensagem)
            return False
        self._escrever(
            "Configuração importada e guardada só no seu usuário.\n"
            "Servidor: %s\n"
            "Agora clique em Ligar. Apague a cópia que você trouxe "
            "(pendrive, Downloads): ela contém uma chave privada."
            % endpoint)
        self.rotulo_status.configure(text="Configuração importada.")
        self._atualizar_status()
        return True

    def _ao_remover(self):
        if interface_ativa():
            messagebox.showwarning(
                "VPN ligada",
                "Desligue a VPN antes de remover a configuração.")
            return
        if not os.path.exists(ARQUIVO_CONFIG):
            messagebox.showinfo(
                "Sem configuração",
                "Não há nenhuma configuração importada para remover.")
            return
        confirmar = messagebox.askyesno(
            "Remover configuração?",
            "A configuração guardada neste notebook será apagada.\n"
            "Para conectar de novo, você precisará importar o arquivo "
            "notebook.conf outra vez.\n\nRemover mesmo assim?")
        if not confirmar:
            return
        try:
            os.remove(ARQUIVO_CONFIG)
        except OSError as erro:
            messagebox.showerror(
                "Não consegui remover", "Erro ao apagar: %s" % erro)
            return
        self._escrever("Configuração removida deste notebook.")
        self.rotulo_status.configure(text="Configuração removida.")
        self._atualizar_status()

    # ------------------------------------------------------------------
    # Ligar e desligar
    # ------------------------------------------------------------------
    def _ao_clicar_wg(self, acao):
        if self.ocupado:
            return
        verbo = "Ligar" if acao == "up" else "Desligar"

        if not os.path.exists(ARQUIVO_CONFIG):
            messagebox.showwarning(
                "Sem configuração",
                "Importe primeiro a configuração do notebook "
                "(notebook.conf), gerada pelo instalador no servidor.")
            return

        if shutil.which("wg-quick") is None:
            mensagem = (
                "O WireGuard (comando wg-quick) não foi encontrado "
                "neste sistema.\n\n"
                "Instale com:\n\n"
                "    sudo apt install wireguard-tools\n\n"
                "Depois abra o M9 VPN de novo.")
            self._escrever("ERRO: wg-quick não encontrado.\n" + mensagem)
            messagebox.showerror("WireGuard não encontrado", mensagem)
            return

        if shutil.which("pkexec") is None:
            mensagem = (
                "O comando pkexec não foi encontrado, então o programa "
                "não consegue pedir sua senha de administrador pela "
                "janela do sistema.\n\n"
                "Instale o pacote policykit-1 ou ligue pelo terminal:\n\n"
                "    sudo wg-quick %s %s" % (acao, ARQUIVO_CONFIG))
            self._escrever("ERRO: pkexec não encontrado.\n" + mensagem)
            messagebox.showerror("pkexec não encontrado", mensagem)
            return

        self.ocupado = True
        self.botao_ligar.configure(state="disabled")
        self.botao_desligar.configure(state="disabled")
        self.rotulo_status.configure(
            text="%s a VPN... o sistema vai pedir sua senha." % verbo)
        self._escrever("\n=== %s a VPN ===" % verbo)

        comando = ["pkexec"] + comando_wg(acao)
        processo_thread = threading.Thread(
            target=self._executar, args=(comando, acao), daemon=True)
        processo_thread.start()

    def _executar(self, comando, acao):
        """Roda o comando numa thread e manda a saída para a janela."""
        try:
            processo = subprocess.Popen(
                comando, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1)
        except OSError as erro:
            self.fila_saida.put(
                ("erro", "Não consegui iniciar o comando: %s" % erro))
            self.fila_saida.put(("fim", (acao, None)))
            return

        for linha in processo.stdout:
            self.fila_saida.put(("linha", linha.rstrip("\n")))
        codigo = processo.wait()
        self.fila_saida.put(("fim", (acao, codigo)))

    def _ler_fila_saida(self):
        try:
            while True:
                tipo_msg, conteudo = self.fila_saida.get_nowait()
                if tipo_msg == "linha":
                    self._escrever(conteudo)
                elif tipo_msg == "erro":
                    self._escrever("ERRO: " + conteudo)
                elif tipo_msg == "ip":
                    self._escrever(conteudo)
                elif tipo_msg == "fim":
                    acao, codigo = conteudo
                    self._ao_terminar(acao, codigo)
        except queue.Empty:
            pass
        self.after(100, self._ler_fila_saida)

    def _ao_terminar(self, acao, codigo):
        self.ocupado = False
        ligada = self._atualizar_status()

        if codigo == 0 and acao == "up" and ligada:
            mensagem = ("VPN ligada. Clique em \"Ver meu IP\" para "
                        "conferir: o IP tem que ser o do servidor.")
            self._escrever(mensagem)
            self.rotulo_status.configure(text="VPN conectada.")
        elif codigo == 0 and acao == "down" and not ligada:
            mensagem = "VPN desligada. Você voltou à conexão normal."
            self._escrever(mensagem)
            self.rotulo_status.configure(text="VPN desconectada.")
        elif codigo in (126, 127):
            mensagem = ("Nada foi alterado: a senha de administrador foi "
                        "cancelada ou recusada.")
            self._escrever(mensagem)
            self.rotulo_status.configure(text=mensagem)
            messagebox.showwarning("Cancelado", mensagem)
        else:
            verbo = "ligar" if acao == "up" else "desligar"
            mensagem = (
                "Não consegui %s a VPN (código %s). Leia a saída acima.\n"
                "Erros comuns: resolvconf ausente (instale o pacote "
                "openresolv) ou servidor fora do ar / porta UDP 51820 "
                "fechada no provedor." % (verbo, codigo))
            self._escrever("ERRO: " + mensagem)
            self.rotulo_status.configure(text=mensagem)
            messagebox.showerror("Erro na VPN", mensagem)

    # ------------------------------------------------------------------
    # Ver o IP público atual
    # ------------------------------------------------------------------
    def _ao_ver_ip(self):
        self._escrever("Consultando seu IP público atual...")
        processo_thread = threading.Thread(
            target=self._consultar_ip, daemon=True)
        processo_thread.start()

    def _consultar_ip(self):
        try:
            with urllib.request.urlopen(
                    "https://api.ipify.org", timeout=8) as resposta:
                ip = resposta.read().decode("utf-8", "replace").strip()
            estado = "ligada" if interface_ativa() else "desligada"
            self.fila_saida.put(
                ("ip", "Seu IP público agora (VPN %s): %s" % (estado, ip)))
        except Exception as erro:  # sem internet, DNS, tempo esgotado...
            self.fila_saida.put(
                ("ip", "Não consegui consultar o IP: %s" % erro))


def main():
    if "--version" in sys.argv:
        print("M9 VPN %s" % VERSAO)
        return 0
    aplicativo = Aplicativo()
    aplicativo.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
