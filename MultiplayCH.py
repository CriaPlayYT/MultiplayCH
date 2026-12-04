"""
MultiplayCH 1.0
Junta os chats da Twitch, YouTube e Kick em uma janela (para Chroma Key) ou em uma
Fonte Navegador do OBS.

Instalar (uma vez):   py -m pip install pytchat websocket-client
Rodar:                py MultiplayCH.py
"""
import base64
import hashlib
import hmac
import importlib
import json
import os
import queue
import random
import re
import secrets
import shutil
import socket
import subprocess
import sys
import textwrap
import threading
import time
import traceback
def _avisar_sem_tkinter():
    texto = ("Este Python nao tem o Tkinter (a parte grafica).\n"
             "Reinstale o Python marcando a opcao 'tcl/tk and IDLE' "
             "(ou rode o 0_instalar_python.bat).")
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, texto, "MultiplayCH", 0x10)
    except Exception:
        print(texto)


try:
    import tkinter as tk
    import tkinter.font as tkfont
    from tkinter import colorchooser, messagebox, ttk
except ImportError:
    _avisar_sem_tkinter()
    sys.exit(1)
import urllib.error
import urllib.request
import uuid
from collections import deque
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


try:
    import pytchat  # leitor do chat do YouTube
except ImportError:
    pytchat = None
try:
    import websocket  # websocket-client: leitor do chat do Kick
except ImportError:
    websocket = None

# Sem console (.exe) o Python nao tem stdout/stderr: cria saidas "vazias" para nao dar erro.
for _nome in ("stdout", "stderr"):
    if getattr(sys, _nome) is None:
        setattr(sys, _nome, open(os.devnull, "w"))

# ============================================================ constantes
PLATAFORMAS = ("twitch", "youtube", "kick")
ROTULOS = {"twitch": "Twitch", "youtube": "YouTube", "kick": "Kick", "obs": "OBS"}
PASTA = (os.path.dirname(sys.executable) if getattr(sys, "frozen", False)
         else os.path.dirname(os.path.abspath(__file__)))
ARQUIVO_CONFIG = os.path.join(PASTA, "multiplaych_config.json")
ARQUIVO_CONFIG_ANTIGO = os.path.join(PASTA, "multichat_config.json")  # nome das versoes anteriores
TEXTO_DIRECAO = {
    "baixo": "↑  De baixo para cima  (novas mensagens embaixo)  -  clique para alternar",
    "cima": "↓  De cima para baixo  (novas mensagens em cima)  -  clique para alternar",
}

PADRAO = {
    "links": {"twitch": "", "youtube": "", "kick": ""},
    "plataformas": {
        "twitch": {"nome": "#9D00FF", "texto": "#FFFFFF", "arroba": True, "emoji": True},
        "youtube": {"nome": "#FF0000", "texto": "#FFFFFF", "arroba": True, "emoji": True},
        "kick": {"nome": "#00FF00", "texto": "#FFFFFF", "arroba": True, "emoji": True},
    },
    "fundo": "#000000",  # cor do Chroma Key (qualquer cor, escolhida no painel)
    "direcao": "baixo",  # baixo = novas embaixo | cima = novas em cima
    "fonte": 16,
    "negrito": True,
    "max_msgs": 25,
    "quebra": 0,  # letras por linha na mensagem (0 = largura da janela)
    "topo": True,
    "auto": True,
    "transparente": True,  # Fonte Navegador: fundo transparente
    "contorno": True,  # Fonte Navegador: contorno preto no texto
    "obs": {"host": "127.0.0.1", "porta": 4455, "senha": ""},  # WebSocket do OBS (no mesmo PC)
    "token": "",  # codigo para abrir o painel no celular (gerado sozinho na primeira vez)
    "senha_celular": "0",  # 0 = sem senha
    "tema": "escuro",  # escuro | claro (janela de controle)
    "atualizacao": {"url": ""},
    "resolucao": "420x700",  # tamanho da janela do chat
    "resolucao_painel": "700x780",  # tamanho da janela de controle  # endereco do arquivo de versao (opcional)
}

FILA = queue.Queue()  # eventos das threads para a interface


# ============================================================ utilidades
def normalizar_cor(texto):
    """Aceita '#RRGGBB', 'RRGGBB' ou '#RGB'. Devolve '#RRGGBB' em maiusculas, ou None."""
    t = str(texto).strip().lstrip("#")
    if re.fullmatch(r"[0-9a-fA-F]{3}", t):
        t = "".join(c * 2 for c in t)
    if re.fullmatch(r"[0-9a-fA-F]{6}", t):
        return "#" + t.upper()
    return None


def cores_parecidas(a, b, limite=80):
    ra = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    rb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return sum((x - y) ** 2 for x, y in zip(ra, rb)) ** 0.5 < limite


def limpar_nick(nick):
    return str(nick).strip().lstrip("@").strip()


def nome_exibido(nick, com_arroba):
    return ("@" if com_arroba else "") + nick


def quebrar(texto, n):
    """Quebra o texto a cada n letras (espacos contam), sem cortar palavras."""
    if n > 0:
        linhas = textwrap.wrap(texto, width=n, break_long_words=True, break_on_hyphens=False)
        if linhas:
            return "\n".join(linhas)
    return texto


def ip_da_rede():
    """IP do PC na rede local (o que o celular precisa usar). Sem rede, devolve 127.0.0.1."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))  # UDP: nao envia nada, so descobre por qual placa o PC sai
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def inteiro(var, padrao, minimo, maximo):
    try:
        return max(minimo, min(maximo, int(var.get())))
    except (tk.TclError, ValueError):
        return padrao


def extrair_id(plat, texto):
    t = texto.strip()
    if not t:
        return None
    if plat == "twitch":
        m = re.search(r"twitch\.tv/(?:popout/)?([A-Za-z0-9_]+)", t)
        return m.group(1) if m else (t if re.fullmatch(r"[A-Za-z0-9_]+", t) else None)
    if plat == "kick":
        m = re.search(r"kick\.com/(?:popout/)?([A-Za-z0-9_\-]+)", t)
        return m.group(1) if m else (t if re.fullmatch(r"[A-Za-z0-9_\-]+", t) else None)
    m = re.search(r"(?:[?&]v=|youtu\.be/|/live/|/embed/|/shorts/)([A-Za-z0-9_\-]{11})", t)
    return m.group(1) if m else (t if re.fullmatch(r"[A-Za-z0-9_\-]{11}", t) else None)


# ============================================================ configuracao
def mesclar(base, novo):
    """Copia para 'base' so as chaves que ja existem nela e que tem o mesmo tipo."""
    for k, v in novo.items():
        if k not in base:
            continue
        if isinstance(base[k], dict) and isinstance(v, dict):
            mesclar(base[k], v)
        elif isinstance(v, type(base[k])) and (isinstance(base[k], bool) == isinstance(v, bool)):
            base[k] = v


def carregar_config():
    cfg = json.loads(json.dumps(PADRAO))
    try:
        origem = ARQUIVO_CONFIG if os.path.exists(ARQUIVO_CONFIG) else ARQUIVO_CONFIG_ANTIGO
        with open(origem, encoding="utf-8") as f:
            mesclar(cfg, json.load(f))
    except (OSError, ValueError):
        pass
    cfg["fundo"] = normalizar_cor(cfg["fundo"]) or PADRAO["fundo"]
    for p in PLATAFORMAS:
        for k in ("nome", "texto"):
            cfg["plataformas"][p][k] = normalizar_cor(cfg["plataformas"][p][k]) or PADRAO["plataformas"][p][k]
    if cfg["direcao"] not in ("baixo", "cima"):
        cfg["direcao"] = "baixo"
    if not cfg["token"]:
        cfg["token"] = secrets.token_urlsafe(6)
        try:
            with open(ARQUIVO_CONFIG, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2, ensure_ascii=False)
        except OSError:
            pass
    return cfg


# ============================================================ versao, bibliotecas, atualizacao, emojis e senha
VERSAO_APP = "1.0"
DEPENDENCIAS = (("pytchat", "pytchat"), ("websocket", "websocket-client"), ("qrcode", "qrcode"))  # (modulo, pacote)
TEMAS = {
    "escuro": {"fundo": "#1e1e1e", "campo": "#2b2b2b", "texto": "#e6e6e6", "cinza": "#9a9a9a",
               "destaque": "#3a3a3a", "log": "#1e1e1e", "fundo_olho": "#1e1e1e"},
    "claro": {"fundo": "#f0f0f0", "campo": "#ffffff", "texto": "#111111", "cinza": "#555555",
              "destaque": "#d4d4d4", "log": "#ffffff", "fundo_olho": "#f0f0f0"},
}
RE_EMOJI = re.compile("[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002B00-\U00002BFF"
                      "\U0001F1E6-\U0001F1FF\U0000FE0F\U0000200D]+")


def sem_emoji(texto):
    """Tira os emojis do texto (usado quando 'Mostrar emojis' esta desligado para a plataforma)."""
    return RE_EMOJI.sub("", texto).strip()


def precisa_senha(cfg):
    """Senha do celular: vazia ou '0' quer dizer sem senha (esse e o padrao)."""
    return str(cfg.get("senha_celular", "0")) not in ("", "0")


def mascarar_link(link):
    """Esconde o codigo (?t=...) do link, para ele nao aparecer na transmissao."""
    if "?t=" not in link:
        return link
    base, codigo = link.split("?t=", 1)
    return base + "?t=" + "\u2022" * len(codigo)


def versao_mais_nova(atual, nova):
    """True se 'nova' for maior que 'atual' (3.10 e maior que 3.9)."""
    def numeros(v):
        return tuple(int(n) for n in re.findall(r"\d+", str(v))) or (0,)
    return numeros(nova) > numeros(atual)


URL_ATUALIZACAO_PADRAO = ""  # COLOQUE AQUI o endereco do arquivo de versao (JSON). Vazio = sem atualizacao automatica.


def _versao_no_arquivo(caminho):
    """Le VERSAO_APP = "3.3" de dentro do MultiplayCH.py que esta instalado na pasta."""
    try:
        with open(caminho, encoding="utf-8", errors="replace") as f:
            achou = re.search(r'VERSAO_APP\s*=\s*["\']([^"\']+)["\']', f.read())
    except OSError:
        return VERSAO_APP
    return achou.group(1) if achou else "0"


def buscar_atualizacao(url, pasta, tempo_limite=15):
    """Baixa a versao nova do MultiplayCH.py se o endereco de versao mostrar uma maior.
    A versao antiga fica guardada como MultiplayCH.py.antigo. Devolve a frase para o log."""
    caminho = os.path.join(pasta, "MultiplayCH.py")
    local = _versao_no_arquivo(caminho)
    with urllib.request.urlopen(url, timeout=tempo_limite) as r:
        dados = json.loads(r.read().decode("utf-8"))
    nova, arquivo = str(dados["versao"]), str(dados["arquivo"])
    if not versao_mais_nova(local, nova):
        return f"Você já está na última versão ({local})."
    with urllib.request.urlopen(arquivo, timeout=60) as r:
        codigo = r.read()
    compile(codigo, "MultiplayCH.py", "exec")  # so instala se for Python valido
    temporario = caminho + ".baixando"
    with open(temporario, "wb") as f:
        f.write(codigo)
    if os.path.exists(caminho):
        shutil.copy2(caminho, caminho + ".antigo")
    os.replace(temporario, caminho)
    return f"Atualizado da versão {local} para a {nova}. Feche e abra o programa para usar."


def dependencias_faltando():
    """Pacotes que ainda nao conseguem ser importados."""
    faltando = []
    for modulo, pacote in DEPENDENCIAS:
        try:
            importlib.import_module(modulo)
        except ImportError:
            faltando.append(pacote)
    return faltando


def instalar_dependencias(faltando):
    """Instala com o pip do mesmo Python que esta rodando o programa."""
    r = subprocess.run([sys.executable, "-m", "pip", "install", *faltando],
                       capture_output=True, text=True, timeout=900)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[-300:] or "o pip nao conseguiu instalar")
    return faltando


# ============================================================ eventos (threads -> interface)
def publicar_msg(plat, nick, texto):
    texto = str(texto).replace("\r", " ").replace("\n", " ").strip()
    nick = limpar_nick(nick)
    if texto and nick:
        FILA.put(("msg", plat, nick, texto))


def publicar_log(plat, nivel, texto):  # nivel: "ok" ou "erro"
    FILA.put(("log", plat, nivel, str(texto)))


@dataclass
class Msg:
    id: int
    plat: str
    nick: str
    texto: str


# ============================================================ fontes de chat (uma thread por plataforma)
class Fonte(threading.Thread):
    plat = ""

    def __init__(self, ident):
        super().__init__(daemon=True)
        self.alvo = ident
        self.parar = threading.Event()

    def encerrar(self):
        self.parar.set()

    def msg(self, nick, texto):
        if not self.parar.is_set():  # depois de Desconectar, nenhuma mensagem entra no chat
            publicar_msg(self.plat, nick, texto)

    def log(self, nivel, texto):
        if not self.parar.is_set():
            publicar_log(self.plat, nivel, texto)


RE_PRIVMSG = re.compile(r"^(?:@(?P<tags>\S+) )?:(?P<usuario>[^!\s]+)![^ ]* PRIVMSG #\S+ :(?P<texto>.*)$")


def interpretar_irc(linha):
    """Le uma linha IRC da Twitch e devolve (nick, texto), ou None se nao for mensagem de chat."""
    m = RE_PRIVMSG.match(linha)
    if not m:
        return None
    tags = {}
    for par in (m.group("tags") or "").split(";"):
        if "=" in par:
            k, v = par.split("=", 1)
            tags[k] = v.replace("\\s", " ")
    nick = tags.get("display-name") or m.group("usuario")
    texto = m.group("texto")
    if texto.startswith("\x01ACTION ") and texto.endswith("\x01"):
        texto = texto[8:-1]
    return nick, texto


class TwitchFonte(Fonte):
    plat = "twitch"

    def run(self):
        while not self.parar.is_set():
            sock = None
            try:
                sock = socket.create_connection(("irc.chat.twitch.tv", 6667), timeout=10)
                sock.settimeout(5)
                entrada = (f"CAP REQ :twitch.tv/tags\r\nNICK justinfan{random.randint(10000, 99999)}\r\n"
                           f"JOIN #{self.alvo.lower()}\r\n")
                sock.sendall(entrada.encode())
                self.log("ok", f"Conectado no canal {self.alvo}")
                pendente = ""
                while not self.parar.is_set():
                    try:
                        dados = sock.recv(4096)
                    except socket.timeout:
                        continue
                    if not dados:
                        break
                    pendente += dados.decode("utf-8", "ignore")
                    *linhas, pendente = pendente.split("\r\n")
                    for linha in linhas:
                        if linha.startswith("PING"):
                            sock.sendall(b"PONG :tmi.twitch.tv\r\n")
                            continue
                        r = interpretar_irc(linha)
                        if r:
                            self.msg(*r)
            except OSError as e:
                self.log("erro", f"Falha de conexão: {e}")
            finally:
                if sock:
                    sock.close()
            self.parar.wait(5)


class YouTubeFonte(Fonte):
    plat = "youtube"

    def __init__(self, ident):
        super().__init__(ident)
        self.vistos = set()  # ids das mensagens ja mostradas
        self.ordem = deque()

    def _novo(self, item):
        """False se a mensagem ja foi mostrada: ao reconectar, o YouTube repete as ultimas mensagens."""
        ident = getattr(item, "id", None)
        if not ident:
            return True
        if ident in self.vistos:
            return False
        self.vistos.add(ident)
        self.ordem.append(ident)
        if len(self.ordem) > 3000:
            self.vistos.discard(self.ordem.popleft())
        return True

    def run(self):
        if pytchat is None:
            self.log("erro", "Falta a biblioteca. Rode: py -m pip install pytchat")
            return
        while not self.parar.is_set():
            chat = None
            try:
                chat = pytchat.create(video_id=self.alvo, interruptable=False)
                self.log("ok", f"Conectado na live {self.alvo}")
                while chat.is_alive() and not self.parar.is_set():
                    for item in chat.get().sync_items():
                        if self._novo(item):
                            self.msg(item.author.name, item.message)
                    self.parar.wait(1)
            except Exception as e:
                self.log("erro", str(e))
            finally:
                try:
                    if chat:
                        chat.terminate()
                except Exception:
                    pass
            self.parar.wait(10)


# ---------- Kick ----------
# O chat do Kick usa o Pusher. Em outubro de 2026 o Kick aposentou a chave publica antiga (era o
# erro "4001 App key not in this cluster"). Agora o programa pergunta ao proprio Kick qual e a
# chave atual a cada conexao e, se nao conseguir, usa a ultima chave conhecida.
KICK_API_CANAL = "https://kick.com/api/v2/channels/{canal}"
KICK_API_CHAVE = "https://web.kick.com/api/v1/realtime/connection"
KICK_PUSHER_URL = "wss://ws-{cluster}.pusher.com/app/{chave}?protocol=7&client=js&version=8.4.0&flash=false"
KICK_CHAVE_RESERVA = ("34bf7a0ff419a2a775b9", "us2")
KICK_CABECALHOS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json",
    "Origin": "https://kick.com",
    "Referer": "https://kick.com/",
}


def kick_json(url, corpo=None):
    dados = json.dumps(corpo).encode("utf-8") if corpo is not None else None
    cab = dict(KICK_CABECALHOS)
    if dados is not None:
        cab["Content-Type"] = "application/json"
    with urllib.request.urlopen(urllib.request.Request(url, data=dados, headers=cab), timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def achar_credenciais(obj):
    """Procura (chave, cluster) em qualquer parte da resposta do Kick."""
    if isinstance(obj, dict):
        chave = obj.get("app_key") or obj.get("key")
        cluster = obj.get("cluster")
        if (isinstance(chave, str) and isinstance(cluster, str)
                and re.fullmatch(r"[A-Za-z0-9]+", chave) and re.fullmatch(r"[A-Za-z0-9]+", cluster)):
            return chave, cluster
        obj = list(obj.values())
    if isinstance(obj, list):
        for item in obj:
            achou = achar_credenciais(item)
            if achou:
                return achou
    return None


def kick_credenciais():
    corpo = {"client": {"id": str(uuid.uuid4()), "type": "web"},
             "capabilities": {"accepted_providers": [{"provider": "pusher"}]}}
    try:
        achou = achar_credenciais(kick_json(KICK_API_CHAVE, corpo))
        if achou:
            return achou
    except Exception:
        pass
    return KICK_CHAVE_RESERVA


class KickFonte(Fonte):
    plat = "kick"

    def run(self):
        if websocket is None:
            self.log("erro", "Falta a biblioteca. Rode: py -m pip install websocket-client")
            return
        sala = None
        while not self.parar.is_set():
            try:
                if sala is None:
                    sala = kick_json(KICK_API_CANAL.format(canal=self.alvo))["chatroom"]["id"]
                chave, cluster = kick_credenciais()
                self._conectar(sala, chave, cluster)
            except urllib.error.HTTPError as e:
                sala = None
                self.log("erro", f"O Kick não respondeu ao buscar o canal '{self.alvo}' (HTTP {e.code}). "
                                             "Confira o nome do canal.")
            except (KeyError, TypeError, ValueError):
                sala = None
                self.log("erro", f"Não consegui achar o chat do canal '{self.alvo}'. Confira o nome do canal.")
            except Exception as e:
                self.log("erro", f"Falha de conexão: {e}")
            self.parar.wait(5)

    def _conectar(self, sala, chave, cluster):
        def ao_mensagem(ws, bruto):
            try:
                m = json.loads(bruto)
            except ValueError:
                return
            evento = str(m.get("event", ""))
            if evento == "pusher:connection_established":
                ws.send(json.dumps({"event": "pusher:subscribe",
                                    "data": {"auth": "", "channel": f"chatrooms.{sala}.v2"}}))
            elif evento == "pusher:ping":
                ws.send(json.dumps({"event": "pusher:pong", "data": {}}))
            elif evento == "pusher:error":
                dados = m.get("data")
                self.log("erro", "O Kick recusou a conexão: "
                             + (dados if isinstance(dados, str) else json.dumps(dados, ensure_ascii=False)))
                ws.close()
            elif evento == "pusher_internal:subscription_succeeded":
                self.log("ok", f"Conectado no canal {self.alvo}")
            elif evento.endswith("ChatMessageEvent"):
                try:
                    d = m["data"]
                    d = json.loads(d) if isinstance(d, str) else d
                    texto = re.sub(r"\[emote:\d+:([^\]]+)\]", r"\1", d["content"])
                    self.msg(d["sender"]["username"], texto)
                except (KeyError, TypeError, ValueError):
                    pass

        def ao_erro(ws, erro):
            self.log("erro", f"Falha de conexão: {erro}")

        ws = websocket.WebSocketApp(KICK_PUSHER_URL.format(cluster=cluster, chave=chave),
                                    on_message=ao_mensagem, on_error=ao_erro)
        terminou = threading.Event()

        def vigiar():  # fecha a conexao quando o usuario clica em Desconectar
            while not terminou.is_set():
                if self.parar.wait(0.5):
                    ws.close()
                    return

        threading.Thread(target=vigiar, daemon=True).start()
        try:
            ws.run_forever(ping_interval=30, ping_timeout=10)
        finally:
            terminou.set()


FONTES = {"twitch": TwitchFonte, "youtube": YouTubeFonte, "kick": KickFonte}


# ============================================================ controle do OBS (WebSocket)
_ERROS_REDE = (OSError, websocket.WebSocketException) if websocket else (OSError,)


class ErroOBS(Exception):
    """Erro com mensagem em portugues, que pode ser mostrada na tela."""


def _resposta_autenticacao(senha, salt, desafio):
    """Formula de autenticacao do obs-websocket 5: SHA-256 em duas etapas, codificado em base64."""
    secreto = base64.b64encode(hashlib.sha256((senha + salt).encode("utf-8")).digest()).decode("ascii")
    return base64.b64encode(hashlib.sha256((secreto + desafio).encode("utf-8")).digest()).decode("ascii")


class _Conexao:
    """Conexao curta com o OBS: abre, identifica, faz os pedidos e fecha."""

    def __init__(self, cfg):
        if websocket is None:
            raise ErroOBS("Falta a biblioteca websocket-client. Rode: py -m pip install websocket-client")
        self.url = f"ws://{cfg.get('host', '127.0.0.1')}:{int(cfg.get('porta', 4455))}"
        self.senha = str(cfg.get("senha", ""))
        self.ws = None

    def __enter__(self):
        try:
            self.ws = websocket.create_connection(self.url, timeout=4, subprotocols=["obswebsocket.json"])
            ola = self._ler(0)  # Hello (op 0)
            ident = {"rpcVersion": 1, "eventSubscriptions": 0}
            if "authentication" in ola:
                if not self.senha:
                    raise ErroOBS("O OBS pede senha. Coloque a senha do WebSocket na aba 'OBS e celular'.")
                auth = ola["authentication"]
                ident["authentication"] = _resposta_autenticacao(self.senha, auth["salt"], auth["challenge"])
            self.ws.send(json.dumps({"op": 1, "d": ident}))  # Identify (op 1)
            self._ler(2)  # Identified (op 2)
            return self
        except ErroOBS:
            self.__exit__(None, None, None)
            raise
        except _ERROS_REDE + (ValueError, KeyError) as e:
            self.__exit__(None, None, None)
            raise ErroOBS("Não consegui falar com o OBS. Confira se ele está aberto, se o WebSocket está ligado, "
                          "a porta e a senha.") from e

    def __exit__(self, *_):
        if self.ws is not None:
            try:
                self.ws.close()
            except Exception:
                pass
            self.ws = None
        return False

    def _ler(self, op):
        """Le mensagens ate chegar a do tipo esperado (ignora os eventos do OBS)."""
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("op") == op:
                return msg.get("d", {})

    def pedir(self, tipo, dados=None):
        """Envia um pedido (Request, op 6) e devolve os dados da resposta (RequestResponse, op 7)."""
        rid = uuid.uuid4().hex
        req = {"requestType": tipo, "requestId": rid}
        if dados:
            req["requestData"] = dados
        self.ws.send(json.dumps({"op": 6, "d": req}, ensure_ascii=False))
        while True:
            msg = json.loads(self.ws.recv())
            d = msg.get("d", {})
            if msg.get("op") == 7 and d.get("requestId") == rid:
                st = d.get("requestStatus", {})
                if not st.get("result"):
                    motivo = st.get("comment") or f"código {st.get('code')}"
                    raise ErroOBS(f"O OBS recusou o comando ({motivo}).")
                return d.get("responseData") or {}


def _executar(cfg, funcao):
    """Abre a conexao, roda a funcao e fecha. Erros de rede viram ErroOBS."""
    try:
        with _Conexao(cfg) as obs:
            return funcao(obs)
    except ErroOBS:
        raise
    except _ERROS_REDE + (ValueError, KeyError) as e:
        raise ErroOBS("A conexão com o OBS caiu. Tente de novo.") from e


def obter_estado(cfg):
    """Cenas, cena atual e fontes da cena atual. Nunca levanta erro: se o OBS nao responder, conectado=False."""
    def ler(obs):
        lista = obs.pedir("GetSceneList")
        atual = lista.get("currentProgramSceneName", "")
        cenas = [c["sceneName"] for c in lista.get("scenes", [])]
        itens = obs.pedir("GetSceneItemList", {"sceneName": atual}).get("sceneItems", []) if atual else []
        fontes = [{"id": i["sceneItemId"], "nome": i["sourceName"], "visivel": bool(i["sceneItemEnabled"])}
                  for i in itens]
        return {"conectado": True, "cenas": cenas, "atual": atual, "fontes": fontes}

    try:
        return _executar(cfg, ler)
    except ErroOBS as e:
        return {"conectado": False, "erro": str(e), "cenas": [], "atual": "", "fontes": []}


def trocar_cena(cfg, cena):
    """Coloca a cena no programa (o que vai para a transmissão)."""
    _executar(cfg, lambda obs: obs.pedir("SetCurrentProgramScene", {"sceneName": cena}))


def trocar_fonte(cfg, cena, item_id, visivel):
    """Mostra ou oculta uma fonte dentro da cena. O item_id vem de obter_estado()."""
    _executar(cfg, lambda obs: obs.pedir("SetSceneItemEnabled", {
        "sceneName": cena, "sceneItemId": int(item_id), "sceneItemEnabled": bool(visivel)}))


def testar(cfg):
    """Confere se o OBS responde. Devolve a versão do OBS."""
    return _executar(cfg, lambda obs: obs.pedir("GetVersion"))


# ============================================================ pagina do celular
PAGINA_CELULAR = r"""<!DOCTYPE html>
<html lang="pt-BR"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#111111">
<title>MultiplayCH</title>
<style>
:root{--fundo:#111;--texto:#eee;--cartao:#1c1c1c;--borda:#2c2c2c;--cinza:#9a9a9a;--botao:#262626;--botao-borda:#3a3a3a;--ativo:#6d3fc4;--ativo-borda:#8e63e0;--ligada:#1f5e33;--ligada-borda:#2f8a4c;--aviso:#ffb84d}
body.claro{--fundo:#f2f2f2;--texto:#111;--cartao:#fff;--borda:#d0d0d0;--cinza:#555;--botao:#e6e6e6;--botao-borda:#bbb;--ativo:#6d3fc4;--ativo-borda:#5a2fb0;--ligada:#2e8b57;--ligada-borda:#237046;--aviso:#a85b00}
*{box-sizing:border-box}
html,body{margin:0;height:100%;background:var(--fundo);color:var(--texto);font-family:"Segoe UI",Roboto,Arial,sans-serif}
body{display:flex;flex-direction:column;overflow:hidden}
header{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:10px 12px;padding-top:calc(10px + env(safe-area-inset-top,0px));background:var(--cartao);border-bottom:1px solid var(--borda)}
header b{font-size:16px}
#cabeca-direita{display:flex;align-items:center;gap:8px}
#status{font-size:13px;color:var(--cinza);text-align:right}
button{font:inherit;font-size:15px;border:1px solid var(--botao-borda);background:var(--botao);color:var(--texto);border-radius:10px;padding:10px 14px;cursor:pointer;touch-action:manipulation}
button.pequeno{font-size:13px;padding:7px 10px;border-radius:8px}
#chat{flex:1;min-height:0;overflow-y:auto;padding:8px 12px;font-size:16px;-webkit-overflow-scrolling:touch}
.msg{margin:4px 0;white-space:pre-wrap;overflow-wrap:anywhere}
body.claro .corpo{color:var(--texto)!important}
#painel{flex:none;max-height:50%;overflow-y:auto;background:var(--cartao);border-top:1px solid var(--borda);padding:10px 12px;padding-bottom:calc(10px + env(safe-area-inset-bottom,0px))}
h3{margin:6px 0 8px;font-size:12px;letter-spacing:.06em;color:var(--cinza);text-transform:uppercase}
.botoes{display:flex;flex-wrap:wrap;gap:8px}
button.ativo{background:var(--ativo);border-color:var(--ativo-borda);color:#fff}
button.ligada{background:var(--ligada);border-color:var(--ligada-borda);color:#fff}
button.desligada{color:var(--cinza)}
#aviso{font-size:14px;color:var(--aviso);margin-top:8px;min-height:1em}
.vazio{font-size:14px;color:var(--cinza)}
#login{flex:1;display:none;flex-direction:column;justify-content:center;align-items:center;padding:24px;gap:14px}
#login h2{margin:0;font-size:18px;text-align:center}
#login .linha{display:flex;gap:8px;width:100%;max-width:360px}
#login input{flex:1;min-width:0;font:inherit;font-size:16px;padding:12px;border-radius:10px;border:1px solid var(--botao-borda);background:var(--cartao);color:var(--texto)}
#login .botao-cheio{width:100%;max-width:360px}
#erro-login{color:var(--aviso);min-height:1.2em;font-size:14px;text-align:center}
body.bloqueado #chat, body.bloqueado #painel{display:none}
body.bloqueado #login{display:flex}
</style></head>
<body class="bloqueado">
<header>
  <b>MultiplayCH</b>
  <div id="cabeca-direita"><span id="status">conectando...</span><button id="btn-tema" class="pequeno" type="button">Modo claro</button></div>
</header>
<div id="login">
  <h2>Digite a senha para entrar</h2>
  <div class="linha"><input id="senha" type="password" autocomplete="off" placeholder="Senha"><button id="btn-ver" class="pequeno" type="button">Ver</button></div>
  <button id="btn-entrar" class="botao-cheio" type="button">Entrar</button>
  <div id="erro-login"></div>
</div>
<div id="chat"></div>
<div id="painel">
  <h3>Cena</h3>
  <div id="cenas" class="botoes"></div>
  <h3>Fontes desta cena (toque para mostrar ou ocultar)</h3>
  <div id="fontes" class="botoes"></div>
  <div id="aviso"></div>
</div>
<script>
(function () {
  var TOKEN = new URLSearchParams(location.search).get('t') || '';
  var body = document.body;
  var chat = document.getElementById('chat');
  var statusEl = document.getElementById('status');
  var cenasEl = document.getElementById('cenas');
  var fontesEl = document.getElementById('fontes');
  var avisoEl = document.getElementById('aviso');
  var senhaEl = document.getElementById('senha');
  var erroLogin = document.getElementById('erro-login');
  var btnTema = document.getElementById('btn-tema');
  var btnVer = document.getElementById('btn-ver');
  var desde = 0, versao = -1, estilo = null;
  var ocupadoChat = false, ocupadoPainel = false, ultimoEstado = '', rodando = false;

  function temaSalvo() {
    try { return localStorage.getItem('multiplaych-tema') || 'escuro'; } catch (e) { return 'escuro'; }
  }
  function aplicarTema(t) {
    body.classList.toggle('claro', t === 'claro');
    btnTema.textContent = t === 'claro' ? 'Modo escuro' : 'Modo claro';
    try { localStorage.setItem('multiplaych-tema', t); } catch (e) {}
  }
  btnTema.onclick = function () {
    aplicarTema(body.classList.contains('claro') ? 'escuro' : 'claro');
  };
  aplicarTema(temaSalvo());

  btnVer.onclick = function () {
    var escondida = senhaEl.type === 'password';
    senhaEl.type = escondida ? 'text' : 'password';
    btnVer.textContent = escondida ? 'Ocultar' : 'Ver';
  };

  function aviso(t) { avisoEl.textContent = t || ''; }

  function vazio(t) {
    var p = document.createElement('div');
    p.className = 'vazio';
    p.textContent = t;
    return p;
  }

  function botao(texto, classe) {
    var b = document.createElement('button');
    b.textContent = texto;
    if (classe) b.className = classe;
    return b;
  }

  function montar(m) {
    var cor = estilo.plataformas[m.plat] || { nome: '#FFFFFF', texto: '#FFFFFF' };
    var linha = document.createElement('div');
    linha.className = 'msg';
    var nome = document.createElement('span');
    nome.style.color = cor.nome;
    nome.textContent = m.nome + ': ';
    var texto = document.createElement('span');
    texto.className = 'corpo';
    texto.style.color = cor.texto;
    texto.textContent = m.texto;
    linha.appendChild(nome);
    linha.appendChild(texto);
    return linha;
  }

  function api(caminho, corpo, comCodigo) {
    var cab = { 'Content-Type': 'application/json' };
    if (comCodigo !== false) cab['X-Token'] = TOKEN;
    var opcoes = { method: corpo ? 'POST' : 'GET', cache: 'no-store', headers: cab };
    if (corpo) opcoes.body = JSON.stringify(corpo);
    return fetch(caminho, opcoes).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) {
          var e = new Error(j.erro || ('Erro ' + r.status));
          e.status = r.status;
          throw e;
        }
        return j;
      });
    });
  }

  function voltarLogin(msg) {
    rodando = false;
    TOKEN = '';
    senhaEl.value = '';
    body.classList.add('bloqueado');
    erroLogin.textContent = msg || 'Entre com a senha de novo.';
  }

  function atualizarChat() {
    if (!rodando || ocupadoChat) return;
    ocupadoChat = true;
    fetch('/api/celular/chat?desde=' + desde + '&v=' + versao, { cache: 'no-store', headers: { 'X-Token': TOKEN } })
      .then(function (r) {
        if (r.status === 401) { voltarLogin('Digite a senha para entrar.'); return null; }
        return r.ok ? r.json() : null;
      })
      .then(function (j) {
        if (!j || !j.estilo) return;
        estilo = j.estilo;
        if (j.completo) { chat.textContent = ''; versao = j.v; }
        var perto = chat.scrollHeight - chat.scrollTop - chat.clientHeight < 80;
        j.msgs.forEach(function (m) { chat.appendChild(montar(m)); });
        while (chat.childElementCount > j.max) chat.removeChild(chat.firstElementChild);
        desde = j.ultimo;
        if (perto || j.completo) chat.scrollTop = chat.scrollHeight;
      })
      .catch(function () {})
      .then(function () { ocupadoChat = false; });
  }

  function desenharPainel(e) {
    statusEl.textContent = e.conectado ? 'OBS conectado' : 'OBS desligado';
    aviso(e.conectado ? '' : e.erro);
    var texto = JSON.stringify(e);
    if (texto === ultimoEstado) return;
    ultimoEstado = texto;
    cenasEl.textContent = '';
    fontesEl.textContent = '';
    if (!e.conectado) return;
    if (!e.cenas.length) cenasEl.appendChild(vazio('Nenhuma cena encontrada.'));
    e.cenas.forEach(function (nome) {
      var b = botao(nome, nome === e.atual ? 'ativo' : '');
      b.onclick = function () { trocarCena(nome); };
      cenasEl.appendChild(b);
    });
    if (!e.fontes.length) fontesEl.appendChild(vazio('Esta cena não tem fontes.'));
    e.fontes.forEach(function (f) {
      var b = botao((f.visivel ? '● ' : '○ ') + f.nome, f.visivel ? 'ligada' : 'desligada');
      b.onclick = function () { alternarFonte(e.atual, f); };
      fontesEl.appendChild(b);
    });
  }

  function atualizarPainel() {
    if (!rodando || ocupadoPainel) return;
    ocupadoPainel = true;
    api('/api/obs/estado')
      .then(desenharPainel)
      .catch(function (err) {
        if (err.status === 401) { voltarLogin('Digite a senha para entrar.'); return; }
        statusEl.textContent = 'sem resposta';
        aviso(err.message);
      })
      .then(function () { ocupadoPainel = false; });
  }

  function trocarCena(nome) {
    api('/api/obs/cena', { cena: nome })
      .then(function () { ultimoEstado = ''; atualizarPainel(); })
      .catch(function (err) { aviso(err.message); });
  }

  function alternarFonte(cena, f) {
    api('/api/obs/fonte', { cena: cena, id: f.id, visivel: !f.visivel })
      .then(function () { ultimoEstado = ''; atualizarPainel(); })
      .catch(function (err) { aviso(err.message); });
  }

  function entrar() {
    erroLogin.textContent = '';
    api('/api/celular/entrar', { senha: senhaEl.value }, false)
      .then(function (j) {
        TOKEN = j.token;
        body.classList.remove('bloqueado');
        rodando = true;
        desde = 0; versao = -1; ultimoEstado = '';
        chat.textContent = '';
        atualizarChat();
        atualizarPainel();
      })
      .catch(function (err) { erroLogin.textContent = err.message; });
  }
  document.getElementById('btn-entrar').onclick = entrar;
  senhaEl.addEventListener('keydown', function (e) { if (e.key === 'Enter') entrar(); });

  if (TOKEN) {
    body.classList.remove('bloqueado');
    rodando = true;
  }
  setInterval(atualizarChat, 500);
  setInterval(atualizarPainel, 4000);
  atualizarChat();
  atualizarPainel();
})();
</script>
</body></html>"""


# ============================================================ servidor local (Fonte Navegador do OBS)
PAGINA = r"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>MultiplayCH</title>
<style>
html,body{margin:0;height:100%;overflow:hidden;background:transparent;font-family:"Segoe UI",Arial,sans-serif}
#lista{box-sizing:border-box;height:100%;padding:6px 8px;display:flex;flex-direction:column;overflow:hidden}
#lista.baixo{justify-content:flex-end}
#lista.cima{justify-content:flex-start}
.msg{flex:none;margin:2px 0;white-space:pre-wrap;overflow-wrap:anywhere}
</style></head>
<body><div id="lista" class="baixo"></div>
<script>
var lista = document.getElementById('lista');
var desde = 0, versao = -1, estilo = null, nos = [], ocupado = false;
function aplicarEstilo() {
  var e = estilo;
  document.documentElement.style.background = e.fundo;
  document.body.style.background = e.fundo;
  document.body.style.fontSize = e.fonte + 'px';
  document.body.style.fontWeight = e.negrito ? '700' : '400';
  lista.className = e.direcao;
  lista.style.textShadow = e.contorno
    ? '-1px -1px 0 #000,1px -1px 0 #000,-1px 1px 0 #000,1px 1px 0 #000,0 0 4px #000' : 'none';
}
function montar(m) {
  var cor = estilo.plataformas[m.plat];
  var linha = document.createElement('div');
  linha.className = 'msg';
  var nome = document.createElement('span');
  nome.style.color = cor.nome;
  nome.textContent = m.nome + ': ';
  var texto = document.createElement('span');
  texto.style.color = cor.texto;
  texto.textContent = m.texto;
  linha.appendChild(nome);
  linha.appendChild(texto);
  return linha;
}
function atualizar() {
  if (ocupado) return;
  ocupado = true;
  fetch('/api/chat?desde=' + desde + '&v=' + versao, { cache: 'no-store' })
    .then(function (r) { return r.json(); })
    .then(function (j) {
      if (!j.estilo) return;
      estilo = j.estilo;
      if (j.completo) { lista.textContent = ''; nos = []; versao = j.v; aplicarEstilo(); }
      j.msgs.forEach(function (m) {
        var no = montar(m);
        if (estilo.direcao === 'baixo') lista.appendChild(no);
        else lista.insertBefore(no, lista.firstChild);
        nos.push(no);
      });
      desde = j.ultimo;
      while (nos.length > j.max) nos.shift().remove();
    })
    .catch(function () {})
    .then(function () { ocupado = false; });
}
setInterval(atualizar, 400);
atualizar();
</script></body></html>"""


class EstadoWeb:
    """Mensagens e estilo que a pagina do OBS consulta (acessado por varias threads)."""

    def __init__(self):
        self.trava = threading.Lock()
        self.versao = int(time.time())
        self.msgs = deque()
        self.ultimo = 0
        self.snap = {"quebra": 0, "max": 100, "arroba": {}, "estilo": None}

    def adicionar(self, m):
        with self.trava:
            self.msgs.append((m.id, m.plat, m.nick, m.texto))
            self.ultimo = m.id
            while len(self.msgs) > self.snap["max"]:
                self.msgs.popleft()

    def configurar(self, snap):
        with self.trava:
            self.snap = snap
            self.versao += 1
            while len(self.msgs) > snap["max"]:
                self.msgs.popleft()

    def limpar(self):
        with self.trava:
            self.msgs.clear()
            self.versao += 1

    def consultar(self, desde, versao):
        with self.trava:
            s = self.snap
            completo = versao != self.versao
            msgs = [{"id": i, "plat": p,
                     "nome": nome_exibido(n, s["arroba"].get(p, True)),
                     "texto": quebrar(t, s["quebra"])}
                    for (i, p, n, t) in self.msgs if completo or i > desde]
            return {"v": self.versao, "completo": completo, "estilo": s["estilo"],
                    "max": s["max"], "ultimo": self.ultimo, "msgs": msgs}


class Handler(BaseHTTPRequestHandler):
    web = None  # EstadoWeb (mensagens do chat)
    token = None  # codigo do painel (cabecalho X-Token)
    obs = None  # configuracao do WebSocket do OBS
    cfg = None  # configuracao do programa (senha do celular)
    sessoes = set()  # sessoes abertas com a senha (so na memoria)

    def log_message(self, *args):
        pass

    def responder(self, codigo, tipo, corpo):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def responder_json(self, codigo, dados):
        self.responder(codigo, "application/json; charset=utf-8",
                       json.dumps(dados, ensure_ascii=False).encode("utf-8"))

    def senha_celular_ativa(self):
        return bool(self.cfg) and precisa_senha(self.cfg)

    def autorizado(self):
        """Com senha, vale so a sessao aberta com a senha. Sem senha, vale o codigo do endereco."""
        enviado = self.headers.get("X-Token", "")
        if not enviado:
            return False
        if self.senha_celular_ativa():
            return enviado in self.sessoes
        return bool(self.token) and hmac.compare_digest(enviado.encode("utf-8"), self.token.encode("utf-8"))

    def ler_json(self):
        tamanho = min(int(self.headers.get("Content-Length") or 0), 4096)
        dados = json.loads(self.rfile.read(tamanho) or b"{}")
        if not isinstance(dados, dict):
            raise ValueError("pedido invalido")
        return dados

    def entrar_celular(self):
        """Senha certa abre uma sessao. A sessao so fica na pagina aberta: some ao reiniciar ou ao gerar novo codigo."""
        if not self.senha_celular_ativa():
            return self.responder_json(400, {"erro": "Esta conexão não tem senha. Abra o link com o código."})
        dados = self.ler_json()
        tentativa = str(dados.get("senha", "")).encode("utf-8")
        certa = str(self.cfg["senha_celular"]).encode("utf-8")
        if not hmac.compare_digest(tentativa, certa):
            time.sleep(1)  # atrasa cada tentativa errada (dificulta chutar a senha)
            return self.responder_json(401, {"erro": "Senha incorreta."})
        sessao = secrets.token_urlsafe(16)
        self.sessoes.add(sessao)
        self.responder_json(200, {"token": sessao})

    def do_GET(self):
        try:
            rota = urlparse(self.path)
            if rota.path in ("/", "/index.html"):
                self.responder(200, "text/html; charset=utf-8", PAGINA.encode("utf-8"))
            elif rota.path == "/celular":
                self.responder(200, "text/html; charset=utf-8", PAGINA_CELULAR.encode("utf-8"))
            elif rota.path == "/api/chat":
                q = parse_qs(rota.query)
                self.responder_json(200, self.web.consultar(int(q.get("desde", ["0"])[0]),
                                                            int(q.get("v", ["-1"])[0])))
            elif rota.path == "/api/celular/chat":
                if self.senha_celular_ativa() and not self.autorizado():
                    return self.responder_json(401, {"erro": "Entre com a senha."})
                q = parse_qs(rota.query)
                self.responder_json(200, self.web.consultar(int(q.get("desde", ["0"])[0]),
                                                            int(q.get("v", ["-1"])[0])))
            elif rota.path == "/api/obs/estado":
                if not self.autorizado():
                    return self.responder_json(401, {"erro": "Código de acesso incorreto."})
                self.responder_json(200, obter_estado(self.obs))
            elif rota.path == "/api/ping":
                self.responder(200, "text/plain", b"ok")
            else:
                self.responder(404, "text/plain", b"404")
        except Exception:
            pass

    def do_POST(self):
        try:
            rota = urlparse(self.path)
            if rota.path == "/api/celular/entrar":
                return self.entrar_celular()
            if not self.autorizado():
                return self.responder_json(401, {"erro": "Código de acesso incorreto."})
            dados = self.ler_json()
            if rota.path == "/api/obs/cena":
                trocar_cena(self.obs, str(dados.get("cena", "")))
            elif rota.path == "/api/obs/fonte":
                trocar_fonte(self.obs, str(dados.get("cena", "")), int(dados.get("id")),
                             bool(dados.get("visivel")))
            else:
                return self.responder(404, "text/plain", b"404")
            self.responder_json(200, {"ok": True})
        except ErroOBS as e:
            publicar_log("obs", "erro", str(e))
            self.responder_json(502, {"erro": str(e)})
        except (ValueError, TypeError, KeyError):
            self.responder_json(400, {"erro": "Pedido inválido."})
        except Exception:
            pass


class JanelaChat:
    def __init__(self, raiz):
        self.top = tk.Toplevel(raiz)
        self.top.title("MultiplayCH - CHAT (capturar no OBS)")
        self.top.geometry("420x700+720+20")
        self.top.protocol("WM_DELETE_WINDOW", self.top.withdraw)  # fechar so esconde
        self.fonte = tkfont.Font(root=raiz, family="Segoe UI", size=16, weight="bold")
        self.area = tk.Frame(self.top)
        self.area.pack(fill="both", expand=True)
        self.txt = tk.Text(self.area, wrap="word", bd=0, highlightthickness=0, padx=6, pady=4,
                           cursor="arrow", state="disabled", font=self.fonte, width=1, height=1,
                           spacing3=3, takefocus=0)
        self.txt.place(relx=0, rely=0, relwidth=1.0, relheight=1.0)
        # o "\n" final que todo Text tem fica minusculo, para nao sobrar espaco embaixo
        self.txt.tag_configure("fim", font=("Segoe UI", 1), spacing1=0, spacing3=0)
        self.txt.tag_add("fim", "end-1c", "end")
        self.cfg = None
        self._agendado = False
        self.area.bind("<Configure>", lambda e: self.agendar_ajuste())

    def estilizar(self, cfg):
        self.cfg = cfg
        self.fonte.configure(size=cfg["fonte"], weight="bold" if cfg["negrito"] else "normal")
        fundo = cfg["fundo"]
        self.top.configure(bg=fundo)
        self.area.configure(bg=fundo)
        self.txt.configure(bg=fundo, fg="#FFFFFF")
        for p in PLATAFORMAS:
            self.txt.tag_configure(f"nome_{p}", foreground=cfg["plataformas"][p]["nome"])
            self.txt.tag_configure(f"texto_{p}", foreground=cfg["plataformas"][p]["texto"])
        self.top.attributes("-topmost", cfg["topo"])
        self.agendar_ajuste()

    def inserir(self, m, cfg):
        nome = nome_exibido(m.nick, cfg["plataformas"][m.plat]["arroba"]) + ": "
        corpo = quebrar(m.texto, cfg["quebra"]) + "\n"
        marca = f"m{m.id}"
        onde = "end" if cfg["direcao"] == "baixo" else "1.0"
        self.txt.configure(state="normal")
        self.txt.insert(onde, nome, (f"nome_{m.plat}", marca), corpo, (f"texto_{m.plat}", marca))
        self.txt.configure(state="disabled")
        self.agendar_ajuste()

    def remover(self, id_msg):
        marca = f"m{id_msg}"
        faixa = self.txt.tag_ranges(marca)
        if faixa:
            self.txt.configure(state="normal")
            self.txt.delete(faixa[0], faixa[-1])
            self.txt.configure(state="disabled")
        self.txt.tag_delete(marca)

    def redesenhar(self, historico, cfg):
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        for nome in self.txt.tag_names():
            if re.fullmatch(r"m\d+", nome):
                self.txt.tag_delete(nome)
        self.txt.configure(state="disabled")
        for m in historico:
            self.inserir(m, cfg)
        self.agendar_ajuste()

    def agendar_ajuste(self):
        if not self._agendado:
            self._agendado = True
            self.top.after_idle(self._ajustar)

    def _ajustar(self):
        self._agendado = False
        if not self.cfg:
            return
        if self.cfg["direcao"] == "baixo":
            # a caixa de texto fica colada embaixo e cresce ate ocupar a janela
            self.txt.update_idletasks()
            res = self.txt.count("1.0", "end", "ypixels")
            conteudo = res[0] if isinstance(res, (tuple, list)) and res else (res if isinstance(res, int) else 0)
            altura = max(1, min(conteudo + 2, max(self.area.winfo_height(), 1)))
            self.txt.place_configure(relx=0, rely=1.0, anchor="sw", relwidth=1.0, relheight=0, height=altura)
            self.txt.yview_moveto(1.0)
        else:
            self.txt.place_configure(relx=0, rely=0, anchor="nw", relwidth=1.0, relheight=1.0, height=0)
            self.txt.yview_moveto(0)


# ============================================================ seletor de cor (amostra + campo hexadecimal)
class BotaoOlho(tk.Canvas):
    """Olhinho: aberto = mostrando, riscado = escondido. Pode pedir confirmacao antes de mostrar."""

    def __init__(self, pai, comando, confirmar=None, fundo="#f0f0f0", cor="#333333"):
        super().__init__(pai, width=34, height=20, highlightthickness=0, bd=0, bg=fundo, cursor="hand2")
        self.comando = comando  # comando(True/False) quando o estado muda
        self.confirmar = confirmar  # funcao que devolve True se pode mostrar
        self.cor = cor
        self.mostrando = False
        self.bind("<Button-1>", self._clicar)
        self._desenhar()

    def atualizar_cores(self, fundo, cor):
        self.cor = cor
        self.configure(bg=fundo)
        self._desenhar()

    def _desenhar(self):
        self.delete("all")
        self.create_oval(2, 4, 32, 16, outline=self.cor, width=2)
        self.create_oval(13, 7, 21, 13, fill=self.cor, outline=self.cor)
        if not self.mostrando:
            self.create_line(4, 18, 30, 2, fill=self.cor, width=2)

    def _clicar(self, _evento=None):
        novo = not self.mostrando
        if novo and self.confirmar is not None and not self.confirmar():
            return
        self.mostrando = novo
        self._desenhar()
        self.comando(novo)




class CampoCor(ttk.Frame):
    def __init__(self, pai, valor, ao_mudar):
        super().__init__(pai)
        self.valor = valor
        self.ao_mudar = ao_mudar
        self.var = tk.StringVar(value=valor)
        self.amostra = tk.Label(self, width=4, relief="solid", bd=1, cursor="hand2", bg=valor)
        self.amostra.pack(side="left", padx=(0, 5))
        self.entrada = ttk.Entry(self, textvariable=self.var, width=9)
        self.entrada.pack(side="left")
        self.amostra.bind("<Button-1>", lambda e: self.escolher())
        self.entrada.bind("<FocusOut>", lambda e: self.var.set(self.valor))
        self.var.trace_add("write", self._digitou)

    def _digitou(self, *_):
        nova = normalizar_cor(self.var.get())
        self.entrada.configure(foreground="black" if nova else "#C00000")
        if nova and nova != self.valor:
            self.valor = nova
            self.amostra.configure(bg=nova)
            self.ao_mudar(nova)

    def escolher(self):
        _, escolhida = colorchooser.askcolor(color=self.valor, parent=self.winfo_toplevel(),
                                             title="Escolher cor")
        if escolhida:
            self.var.set(escolhida.upper())


# ============================================================ aplicativo (painel de controle)
class App:
    def __init__(self):
        self.cfg = carregar_config()
        self.raiz = tk.Tk()
        self.raiz.title("MultiplayCH - Controle")
        self.raiz.geometry("700x780+20+20")
        self.raiz.minsize(560, 540)
        self.historico = deque()
        self.proximo_id = 0
        self.fontes = {}
        self.ultimo_log = {}
        self.web = EstadoWeb()
        self.servidor = None
        self.porta_servidor = None
        self.ip_rede = "127.0.0.1"
        self.link_real = ""
        self.link_visivel = False
        self.olhos = []
        self._chave_desenho = None
        self.iniciando = True

        self.chat = JanelaChat(self.raiz)
        self.montar_painel()
        self.aplicar_tema()
        self.definir_icone()
        self.aplicar_resolucao()
        self.aplicar_resolucao_painel()
        self.iniciando = False
        self.iniciar_servidor()
        self.aplicar(redesenhar=True)

        self.raiz.report_callback_exception = self.erro_interface
        self.raiz.protocol("WM_DELETE_WINDOW", self.fechar)
        self.raiz.after(100, self.processar_fila)
        self.raiz.after(1000, self.verificar_tudo)  # bibliotecas e atualizacao, em segundo plano
        if self.cfg["auto"]:
            self.raiz.after(700, self.conectar_todos)
        self.raiz.mainloop()

    # ---------- montagem da tela ----------
    def montar_painel(self):
        c = self.cfg
        r = self.raiz

        barra = ttk.Frame(r)
        barra.pack(fill="x", padx=10, pady=(10, 4))
        self.btn_tema = ttk.Button(barra, command=self.alternar_tema)
        self.btn_tema.pack(side="left")
        ttk.Button(barra, text="Limpar chat", command=self.limpar_chat).pack(side="left", padx=(6, 0))
        ttk.Button(barra, text="Mostrar janela do chat", command=self.mostrar_chat).pack(side="left", padx=(6, 0))

        abas = ttk.Notebook(r)
        abas.pack(fill="x", padx=10, pady=4)
        aba_chats = ttk.Frame(abas, padding=10)
        aba_cores = ttk.Frame(abas, padding=10)
        aba_exib = ttk.Frame(abas, padding=10)
        aba_obs = ttk.Frame(abas, padding=10)
        aba_ajuda = ttk.Frame(abas, padding=12)
        abas.add(aba_chats, text="  Chats  ")
        abas.add(aba_cores, text="  Cores e nomes  ")
        abas.add(aba_exib, text="  Exibição  ")
        abas.add(aba_obs, text="  OBS e celular  ")
        abas.add(aba_ajuda, text="  Ajuda  ")

        # --- aba Chats ---
        aba_chats.columnconfigure(1, weight=1)
        self.v_links, self.botoes, self.status = {}, {}, {}
        for i, p in enumerate(("kick", "youtube", "twitch")):
            ttk.Label(aba_chats, text=ROTULOS[p], width=9).grid(row=i, column=0, sticky="w", pady=3)
            var = tk.StringVar(value=c["links"][p])
            var.trace_add("write", lambda *a: self.salvar())
            self.v_links[p] = var
            ttk.Entry(aba_chats, textvariable=var).grid(row=i, column=1, sticky="ew", padx=6)
            self.botoes[p] = ttk.Button(aba_chats, text="Conectar", width=12, command=lambda p=p: self.alternar(p))
            self.botoes[p].grid(row=i, column=2)
            self.status[p] = ttk.Label(aba_chats, text="● Desconectado", foreground="gray", width=20)
            self.status[p].grid(row=i, column=3, padx=(8, 0))
        linha = ttk.Frame(aba_chats)
        linha.grid(row=3, column=0, columnspan=4, sticky="w", pady=(6, 0))
        ttk.Button(linha, text="Conectar todos", command=self.conectar_todos).pack(side="left")
        ttk.Button(linha, text="Desconectar todos", command=self.desconectar_todos).pack(side="left", padx=6)
        ttk.Label(aba_chats, foreground="gray", wraplength=640, justify="left",
                  text="Cole o link do chat ou o nome do canal em cada plataforma. A Fonte Navegador e o acesso "
                       "do celular ficam na aba OBS e celular.").grid(
            row=4, column=0, columnspan=4, sticky="w", pady=(10, 0))

        # --- aba Cores e nomes ---
        for col, titulo in enumerate(("", "Cor do nome", "Cor do texto da mensagem", "Mostrar @ no nome",
                                      "Mostrar emojis")):
            ttk.Label(aba_cores, text=titulo, font=("Segoe UI", 9, "bold")).grid(row=0, column=col, sticky="w", padx=6)
        self.v_arroba, self.v_emoji = {}, {}
        for i, p in enumerate(PLATAFORMAS, start=1):
            ttk.Label(aba_cores, text=ROTULOS[p]).grid(row=i, column=0, sticky="w", padx=6, pady=5)
            CampoCor(aba_cores, c["plataformas"][p]["nome"],
                     lambda v, p=p: self.definir_cor(p, "nome", v)).grid(row=i, column=1, sticky="w", padx=6)
            CampoCor(aba_cores, c["plataformas"][p]["texto"],
                     lambda v, p=p: self.definir_cor(p, "texto", v)).grid(row=i, column=2, sticky="w", padx=6)
            var = tk.BooleanVar(value=c["plataformas"][p]["arroba"])
            self.v_arroba[p] = var
            ttk.Checkbutton(aba_cores, variable=var, text="ativado").grid(row=i, column=3, sticky="w", padx=6)
            var_e = tk.BooleanVar(value=c["plataformas"][p].get("emoji", True))
            self.v_emoji[p] = var_e
            ttk.Checkbutton(aba_cores, variable=var_e, text="ativado").grid(row=i, column=4, sticky="w", padx=6)
        ttk.Separator(aba_cores).grid(row=4, column=0, columnspan=5, sticky="ew", pady=8)
        ttk.Label(aba_cores, text="Fundo do Chroma Key").grid(row=5, column=0, sticky="w", padx=6)
        CampoCor(aba_cores, c["fundo"], self.definir_fundo).grid(row=5, column=1, sticky="w", padx=6)
        ttk.Label(aba_cores, foreground="gray", wraplength=620, justify="left",
                  text="Clique no quadrado para abrir o seletor de cores, ou digite o código (ex.: #0000FF). "
                       "No OBS, use a mesma cor no filtro Chroma Key (Tipo de chave: Cor personalizada).").grid(
            row=6, column=0, columnspan=5, sticky="w", padx=6, pady=(4, 0))
        self.aviso = ttk.Label(aba_cores, foreground="#B45F00", wraplength=620, justify="left")
        self.aviso.grid(row=7, column=0, columnspan=5, sticky="w", padx=6, pady=(6, 0))

        # --- aba Exibição ---
        aba_exib.columnconfigure(1, weight=1)
        self.v_fonte = tk.IntVar(value=c["fonte"])
        self.v_neg = tk.BooleanVar(value=c["negrito"])
        self.v_max = tk.IntVar(value=c["max_msgs"])
        self.v_quebra = tk.IntVar(value=c["quebra"])
        self.v_topo = tk.BooleanVar(value=c["topo"])
        self.v_auto = tk.BooleanVar(value=c["auto"])
        self.v_transp = tk.BooleanVar(value=c["transparente"])
        self.v_cont = tk.BooleanVar(value=c["contorno"])
        ttk.Label(aba_exib, text="Tamanho da fonte").grid(row=0, column=0, sticky="w", pady=3)
        ttk.Spinbox(aba_exib, from_=6, to=120, width=7, textvariable=self.v_fonte).grid(row=0, column=1, padx=8,
                                                                                         sticky="w")
        ttk.Checkbutton(aba_exib, text="Negrito", variable=self.v_neg).grid(row=0, column=2, sticky="w")
        ttk.Label(aba_exib, text="Máximo de mensagens").grid(row=1, column=0, sticky="w", pady=3)
        ttk.Spinbox(aba_exib, from_=10, to=5000, increment=10, width=7, textvariable=self.v_max).grid(
            row=1, column=1, padx=8, sticky="w")
        ttk.Label(aba_exib, text="(as mais antigas são apagadas - economiza memória)", foreground="gray").grid(
            row=1, column=2, sticky="w")
        ttk.Label(aba_exib, text="Largura máxima (letras)").grid(row=2, column=0, sticky="w", pady=3)
        ttk.Spinbox(aba_exib, from_=0, to=500, width=7, textvariable=self.v_quebra).grid(row=2, column=1, padx=8,
                                                                                          sticky="w")
        ttk.Label(aba_exib, text="(quebra a mensagem após X letras, espaços contam - 0 = largura da janela)",
                  foreground="gray").grid(row=2, column=2, sticky="w")
        ttk.Checkbutton(aba_exib, text="Janela do chat sempre no topo", variable=self.v_topo).grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Checkbutton(aba_exib, text="Conectar automaticamente ao abrir o programa", variable=self.v_auto).grid(
            row=4, column=0, columnspan=3, sticky="w")
        ttk.Checkbutton(aba_exib, text="Fonte Navegador: fundo transparente (sem chroma key)",
                        variable=self.v_transp).grid(row=5, column=0, columnspan=3, sticky="w")
        ttk.Checkbutton(aba_exib, text="Fonte Navegador: contorno preto no texto", variable=self.v_cont).grid(
            row=6, column=0, columnspan=3, sticky="w")
        ttk.Label(aba_exib, text="Resolução da janela do chat").grid(row=7, column=0, sticky="w", pady=(8, 3))
        resolucoes_chat = ("420x700", "800x600", "1024x768", "1920x1080")
        self.v_resolucao = tk.StringVar(value=c["resolucao"])
        ttk.Combobox(aba_exib, textvariable=self.v_resolucao, values=resolucoes_chat, state="readonly",
                     width=12).grid(row=7, column=1, sticky="w", padx=8, pady=(8, 3))
        self.v_resolucao.trace_add("write", self.ao_mudar_resolucao)
        ttk.Label(aba_exib, text="Resolução do painel de controle").grid(row=8, column=0, sticky="w", pady=3)
        resolucoes_painel = ("700x780", "800x600", "1024x768", "1280x720")
        self.v_resolucao_painel = tk.StringVar(value=c["resolucao_painel"])
        ttk.Combobox(aba_exib, textvariable=self.v_resolucao_painel, values=resolucoes_painel, state="readonly",
                     width=12).grid(row=8, column=1, sticky="w", padx=8, pady=3)
        self.v_resolucao_painel.trace_add("write", self.ao_mudar_resolucao_painel)
        self.btn_dir = ttk.Button(aba_exib, command=self.alternar_direcao)
        self.btn_dir.grid(row=9, column=0, columnspan=3, sticky="w", pady=(10, 0))

        # --- aba OBS e celular ---
        aba_obs.columnconfigure(1, weight=1)
        ttk.Label(aba_obs, text="Fonte Navegador (OBS)", width=20).grid(row=0, column=0, sticky="w", pady=3)
        self.v_url = tk.StringVar(value="iniciando...")
        ttk.Entry(aba_obs, textvariable=self.v_url, state="readonly").grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(aba_obs, text="Copiar", command=self.copiar_url).grid(row=0, column=2)
        ttk.Label(aba_obs, foreground="gray", wraplength=640, justify="left",
                  text="No OBS: Fontes > + > Navegador > cole o endereço > Largura 420 / Altura 700. "
                       "Assim você pode minimizar este programa e o chat continua aparecendo.").grid(
            row=1, column=0, columnspan=3, sticky="w", pady=(2, 0))
        ttk.Separator(aba_obs).grid(row=2, column=0, columnspan=4, sticky="ew", pady=10)
        ttk.Label(aba_obs, text="Celular (mesma Wi-Fi)", width=20).grid(row=3, column=0, sticky="w")
        self.v_celular = tk.StringVar(value="iniciando...")
        ttk.Entry(aba_obs, textvariable=self.v_celular, state="readonly").grid(row=3, column=1, sticky="ew", padx=6)
        ttk.Button(aba_obs, text="Copiar", command=self.copiar_celular).grid(row=3, column=2)
        self._olho(aba_obs, self.ao_mostrar_link, confirmar=self.confirmar_link).grid(
            row=3, column=3, sticky="w", padx=(8, 0))
        botoes_celular = ttk.Frame(aba_obs)
        botoes_celular.grid(row=4, column=1, sticky="w", padx=6, pady=(6, 0))
        ttk.Button(botoes_celular, text="Mostrar QR code", command=self.mostrar_qr).pack(side="left")
        ttk.Button(botoes_celular, text="Gerar novo código", command=self.gerar_novo_codigo).pack(
            side="left", padx=(6, 0))
        ttk.Label(aba_obs, foreground="gray", wraplength=640, justify="left",
                  text="O endereço leva um código escondido: clique no olhinho para mostrar (pede confirmação). "
                       "Gerar novo código cria outro código, e o endereço antigo deixa de funcionar.").grid(
            row=5, column=0, columnspan=4, sticky="w", pady=(4, 0))
        ttk.Separator(aba_obs).grid(row=6, column=0, columnspan=4, sticky="ew", pady=10)
        ttk.Label(aba_obs, text="Porta do WebSocket").grid(row=7, column=0, sticky="w", pady=3)
        self.v_porta_obs = tk.IntVar(value=c["obs"]["porta"])
        ttk.Spinbox(aba_obs, from_=1, to=65535, width=8, textvariable=self.v_porta_obs).grid(
            row=7, column=1, sticky="w", padx=6)
        ttk.Label(aba_obs, text="Senha do WebSocket").grid(row=8, column=0, sticky="w", pady=3)
        self.v_senha_obs = tk.StringVar(value=c["obs"]["senha"])
        self.ent_senha_obs = ttk.Entry(aba_obs, textvariable=self.v_senha_obs, show="*")
        self.ent_senha_obs.grid(row=8, column=1, sticky="ew", padx=6)
        self._olho(aba_obs, lambda v: self.ent_senha_obs.configure(show="" if v else "*")).grid(
            row=8, column=2, sticky="w")
        ttk.Button(aba_obs, text="Testar conexão com o OBS", command=self.testar_obs).grid(
            row=9, column=1, sticky="w", padx=6, pady=(8, 0))
        ttk.Label(aba_obs, foreground="gray", wraplength=640, justify="left",
                  text="No OBS: Ferramentas > Configurações do servidor WebSocket > marque 'Ativar servidor WebSocket'. "
                       "Se marcar 'Ativar autenticação', copie a senha para cá. O OBS precisa estar aberto no PC.").grid(
            row=10, column=0, columnspan=4, sticky="w", pady=(10, 0))
        ttk.Label(aba_obs, text="Senha para o celular").grid(row=11, column=0, sticky="w", pady=(14, 3))
        self.v_senha_cel = tk.StringVar(value=c["senha_celular"])
        self.ent_senha_cel = ttk.Entry(aba_obs, textvariable=self.v_senha_cel, show="*")
        self.ent_senha_cel.grid(row=11, column=1, sticky="ew", padx=6, pady=(14, 3))
        self._olho(aba_obs, lambda v: self.ent_senha_cel.configure(show="" if v else "*")).grid(
            row=11, column=2, sticky="w", pady=(14, 3))
        ttk.Label(aba_obs, foreground="gray", wraplength=640, justify="left",
                  text="0 = sem senha (esse é o padrão). Com uma senha, a página do celular pede a senha toda vez "
                       "que for aberta. Com senha, o código do endereço sozinho não libera a página nem o controle.").grid(
            row=12, column=0, columnspan=4, sticky="w", pady=(2, 0))

        # --- aba Ajuda ---
        ttk.Label(aba_ajuda, text="O chat não conecta, ou aparece um erro estranho no log?",
                  font=("Segoe UI", 11, "bold")).pack(anchor="w")
        ttk.Label(aba_ajuda, justify="left", wraplength=640,
                  text="1. Confira se o link do Chat está certo, na aba Chats.\n"
                       "2. Para ver a mensagem de erro, clique no olhinho do log (ele pede ajuda).\n"
                       "3. O YouTube só conecta quando a live está no ar: use o link só depois que a live estiver no ar.\n"
                       "4. Se o erro continuar, copie a mensagem do log e envie para a nossa comunidade do discord: https://discord.gg/MRm57U4GMR.").pack(
            anchor="w", pady=(6, 14))
        ttk.Label(aba_ajuda, text="Atualizações novas: entre no Discord do canal.",
                  font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Button(aba_ajuda, text="Abrir o manual (README.md)", command=self.abrir_readme).pack(anchor="w", pady=(14, 0))

        for var in (self.v_porta_obs, self.v_senha_obs):
            var.trace_add("write", self.ao_mudar_obs)
        self.v_senha_cel.trace_add("write", self.ao_mudar_senha_celular)

        for var in (self.v_fonte, self.v_neg, self.v_max, self.v_quebra, self.v_topo,
                    self.v_auto, self.v_transp, self.v_cont, *self.v_arroba.values(), *self.v_emoji.values()):
            var.trace_add("write", self.ao_mudar_opcao)

        # --- log: escondido; o olhinho pede confirmacao antes de mostrar ---
        caixa = ttk.LabelFrame(r, text=" Log / erros ", padding=6)
        caixa.pack(fill="x", padx=10, pady=(4, 10))
        cabeca_log = ttk.Frame(caixa)
        cabeca_log.pack(fill="x")
        self._olho(cabeca_log, self.ao_mostrar_log, confirmar=self.confirmar_log).pack(side="left")
        ttk.Label(cabeca_log, text="Mostrar o log (pede confirmação)").pack(side="left", padx=8)
        ttk.Button(cabeca_log, text="Limpar log", command=self.limpar_log).pack(side="right")
        self.corpo_log = ttk.Frame(caixa)  # nao e colocado na tela ate o olhinho ser clicado
        rolagem = ttk.Scrollbar(self.corpo_log)
        rolagem.pack(side="right", fill="y")
        self.log = tk.Text(self.corpo_log, height=10, wrap="word", state="disabled", font=("Consolas", 9),
                           yscrollcommand=rolagem.set)
        self.log.pack(side="left", fill="both", expand=True)
        rolagem.configure(command=self.log.yview)
        self.log.tag_configure("erro", foreground="#C00000")
        self.log.tag_configure("ok", foreground="#007000")

    def definir_icone(self):
        # procura o .ico primeiro ao lado do programa instalado, depois na pasta do arquivo
        candidatos = [os.path.join(getattr(sys, "_MEIPASS", PASTA), "MultiplayCH.ico"),
                      os.path.join(PASTA, "MultiplayCH.ico")]
        for ico in candidatos:
            if os.path.exists(ico):
                try:
                    self.raiz.iconbitmap(ico)
                    self.chat.top.iconbitmap(ico)
                except Exception as e:
                    self.registrar_log("servidor", "erro", f"Não consegui aplicar o ícone da janela: {e}")
                return
        self.registrar_log("servidor", "erro",
                           "Falta o arquivo MultiplayCH.ico na pasta do programa: o ícone não aparece.")

    # ---------- alteracoes de configuracao ----------
    def ao_mudar_opcao(self, *_):
        if self.iniciando:
            return
        c = self.cfg
        c["fonte"] = inteiro(self.v_fonte, c["fonte"], 6, 120)
        c["max_msgs"] = inteiro(self.v_max, c["max_msgs"], 10, 5000)
        c["quebra"] = inteiro(self.v_quebra, c["quebra"], 0, 500)
        c["negrito"] = bool(self.v_neg.get())
        c["topo"] = bool(self.v_topo.get())
        c["auto"] = bool(self.v_auto.get())
        c["transparente"] = bool(self.v_transp.get())
        c["contorno"] = bool(self.v_cont.get())
        for p in PLATAFORMAS:
            c["plataformas"][p]["arroba"] = bool(self.v_arroba[p].get())
            c["plataformas"][p]["emoji"] = bool(self.v_emoji[p].get())
        self.aplicar()
        self.salvar()

    def definir_cor(self, plat, qual, valor):
        self.cfg["plataformas"][plat][qual] = valor
        self.aplicar()
        self.salvar()

    def definir_fundo(self, valor):
        self.cfg["fundo"] = valor
        self.aplicar()
        self.salvar()

    def alternar_direcao(self):
        self.cfg["direcao"] = "cima" if self.cfg["direcao"] == "baixo" else "baixo"
        self.aplicar()
        self.salvar()

    def snapshot(self):
        c = self.cfg
        return {
            "quebra": c["quebra"],
            "max": c["max_msgs"],
            "arroba": {p: c["plataformas"][p]["arroba"] for p in PLATAFORMAS},
            "estilo": {
                "fonte": round(c["fonte"] * 4 / 3),  # pontos -> pixels
                "negrito": c["negrito"],
                "direcao": c["direcao"],
                "fundo": "transparent" if c["transparente"] else c["fundo"],
                "contorno": c["contorno"],
                "plataformas": {p: {"nome": c["plataformas"][p]["nome"], "texto": c["plataformas"][p]["texto"]}
                                for p in PLATAFORMAS},
            },
        }

    def aplicar(self, redesenhar=False):
        """Aplica a configuracao na janela do chat e na pagina do OBS, na hora."""
        c = self.cfg
        self.chat.estilizar(c)
        chave = (c["quebra"], c["direcao"], tuple(c["plataformas"][p]["arroba"] for p in PLATAFORMAS))
        if redesenhar or chave != self._chave_desenho:
            self._chave_desenho = chave
            self.aparar()
            self.chat.redesenhar(self.historico, c)
        self.web.configurar(self.snapshot())
        self.btn_dir.configure(text=TEXTO_DIRECAO[c["direcao"]])
        self.atualizar_aviso()

    def atualizar_aviso(self):
        c = self.cfg
        parecidas = []
        for p in PLATAFORMAS:
            for qual, rotulo in (("nome", "nome"), ("texto", "texto")):
                if cores_parecidas(c["plataformas"][p][qual], c["fundo"]):
                    parecidas.append(f"{rotulo} - {ROTULOS[p]}")
        self.aviso.configure(
            text=("Atenção: estas cores são parecidas com o fundo e vão sumir no chroma key: "
                  + ", ".join(parecidas) + ".") if parecidas else "")

    def salvar(self):
        if self.iniciando:
            return
        try:
            for p in PLATAFORMAS:
                self.cfg["links"][p] = self.v_links[p].get()
            with open(ARQUIVO_CONFIG, "w", encoding="utf-8") as f:
                json.dump(self.cfg, f, indent=2, ensure_ascii=False)
        except OSError:
            pass

    # ---------- chat ----------
    def aparar(self):
        while len(self.historico) > self.cfg["max_msgs"]:
            self.chat.remover(self.historico.popleft().id)

    def nova_msg(self, plat, nick, texto):
        if not self.cfg["plataformas"][plat].get("emoji", True):
            texto = sem_emoji(texto)
            if not texto:
                return
        self.proximo_id += 1
        m = Msg(self.proximo_id, plat, nick, texto)
        self.historico.append(m)
        self.chat.inserir(m, self.cfg)
        self.web.adicionar(m)
        self.aparar()

    def limpar_chat(self):
        self.historico.clear()
        self.web.limpar()
        self.chat.redesenhar(self.historico, self.cfg)

    def mostrar_chat(self):
        self.chat.top.deiconify()
        self.chat.top.lift()

    # ---------- log ----------
    def registrar_log(self, plat, nivel, texto):
        if self.ultimo_log.get(plat) == (nivel, texto):  # nao repete o mesmo aviso
            return
        self.ultimo_log[plat] = (nivel, texto)
        self.log.configure(state="normal")
        self.log.insert("end", f"{time.strftime('%H:%M:%S')} [{ROTULOS.get(plat, 'Servidor')}] {texto}\n", nivel)
        if int(self.log.index("end-1c").split(".")[0]) > 300:
            self.log.delete("1.0", "50.0")
        self.log.see("end")
        self.log.configure(state="disabled")
        if plat in self.fontes:
            if nivel == "ok":
                self.status[plat].configure(text="● Conectado", foreground="#008000")
            else:
                self.status[plat].configure(text="● Erro (veja o log)", foreground="#C00000")

    def limpar_log(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.ultimo_log.clear()

    # ---------- conexoes ----------
    def alternar(self, plat):
        if plat in self.fontes:
            self.desconectar(plat)
        else:
            self.conectar(plat)

    def conectar(self, plat):
        ident = extrair_id(plat, self.v_links[plat].get())
        if not ident:
            self.registrar_log(plat, "erro", "Link ou nome inválido. Cole o link do chat ou o nome do canal.")
            return
        fonte = FONTES[plat](ident)
        self.fontes[plat] = fonte
        fonte.start()
        self.botoes[plat].configure(text="Desconectar")
        self.status[plat].configure(text="● Conectando...", foreground="#C77700")
        self.salvar()

    def desconectar(self, plat):
        fonte = self.fontes.pop(plat, None)
        if fonte:
            fonte.encerrar()
        self.botoes[plat].configure(text="Conectar")
        self.status[plat].configure(text="● Desconectado", foreground="gray")

    def conectar_todos(self):
        for p in PLATAFORMAS:
            if p not in self.fontes and self.v_links[p].get().strip():
                self.conectar(p)

    def desconectar_todos(self):
        for p in list(self.fontes):
            self.desconectar(p)

    # ---------- servidor ----------
    # ---------- aparencia ----------
    def _olho(self, pai, comando, confirmar=None):
        t = TEMAS[self.cfg["tema"]]
        olho = BotaoOlho(pai, comando, confirmar=confirmar, fundo=t["fundo_olho"], cor=t["texto"])
        self.olhos.append(olho)
        return olho

    def aplicar_tema(self):
        t = TEMAS[self.cfg["tema"]]
        try:
            estilo = ttk.Style(self.raiz)
            estilo.theme_use("clam")
            estilo.configure(".", background=t["fundo"], foreground=t["texto"], fieldbackground=t["campo"],
                             troughcolor=t["fundo"], bordercolor=t["destaque"], lightcolor=t["destaque"],
                             darkcolor=t["destaque"], insertcolor=t["texto"], selectbackground=t["destaque"],
                             selectforeground=t["texto"], arrowcolor=t["texto"])
            # abas: sem o bege padrao, selecionada na cor da janela
            estilo.configure("TNotebook", background=t["fundo"], bordercolor=t["fundo"],
                             lightcolor=t["fundo"], darkcolor=t["fundo"])
            estilo.configure("TNotebook.Tab", background=t["campo"], foreground=t["cinza"],
                             bordercolor=t["fundo"], lightcolor=t["campo"], darkcolor=t["campo"], padding=(12, 4))
            estilo.map("TNotebook.Tab",
                       background=[("selected", t["fundo"]), ("active", t["destaque"])],
                       foreground=[("selected", t["texto"])],
                       bordercolor=[("selected", t["fundo"])])
            estilo.map("TButton", background=[("active", t["destaque"])])
            estilo.map("TCombobox", fieldbackground=[("readonly", t["campo"])],
                       foreground=[("readonly", t["texto"])])
            self.raiz.configure(bg=t["fundo"])
            self.log.configure(bg=t["log"], fg=t["texto"])
            for olho in self.olhos:
                olho.atualizar_cores(t["fundo_olho"], t["texto"])
        except tk.TclError:
            pass  # se o tema nao funcionar nesta versao do Windows, o programa segue no visual normal
        self.btn_tema.configure(text="Modo claro" if self.cfg["tema"] == "escuro" else "Modo escuro")

    def alternar_tema(self):
        self.cfg["tema"] = "claro" if self.cfg["tema"] == "escuro" else "escuro"
        self.aplicar_tema()
        self.salvar()

    # ---------- log escondido ----------
    def ao_mostrar_log(self, mostrar):
        if mostrar:
            self.corpo_log.pack(fill="both", expand=True, pady=(6, 0))
        else:
            self.corpo_log.pack_forget()

    def confirmar_log(self):
        return messagebox.askyesno(
            "Mostrar o log",
            "O log pode mostrar informações da sua rede. Se você estiver transmitindo ao vivo, o público pode ver. "
            "Mostrar mesmo assim?",
            parent=self.raiz)

    # ---------- servidor e link do celular ----------
    def iniciar_servidor(self):
        Handler.web = self.web
        Handler.token = self.cfg["token"]
        Handler.obs = self.cfg["obs"]  # mesmo dicionario: senha e porta novas valem sem reiniciar
        Handler.cfg = self.cfg  # a senha do celular tambem vale na hora
        self.ip_rede = ip_da_rede()
        for porta in range(8765, 8776):
            try:
                # 0.0.0.0 = aceita conexoes do proprio PC (OBS, 127.0.0.1) e da rede Wi-Fi (celular)
                self.servidor = ThreadingHTTPServer(("0.0.0.0", porta), Handler)
            except OSError:
                continue
            self.porta_servidor = porta
            self.v_url.set(f"http://127.0.0.1:{porta}")  # o OBS continua usando 127.0.0.1
            self.atualizar_link_celular()
            threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
            self.registrar_log("servidor", "ok", f"Servidor do chat pronto (OBS): http://127.0.0.1:{porta}")
            if self.ip_rede == "127.0.0.1":
                self.registrar_log("servidor", "erro",
                                   "Não achei a rede do PC: o celular não vai conectar. Confira o Wi-Fi ou o cabo.")
            else:
                self.registrar_log("servidor", "ok",
                                   "Celular pronto na rede. O código fica escondido: use o QR code ou o botão Copiar.")
            return
        self.v_url.set("indisponível")
        self.atualizar_link_celular()
        self.registrar_log("servidor", "erro", "Não consegui abrir o servidor local (portas 8765-8775 ocupadas).")

    def montar_link(self):
        # o codigo vai sempre no endereco; com senha, ele sozinho nao libera a pagina (pede a senha)
        base = f"http://{self.ip_rede}:{self.porta_servidor}/celular"
        return f"{base}?t={self.cfg['token']}"

    def atualizar_link_celular(self):
        if self.porta_servidor is None:
            self.link_real = ""
            self.v_celular.set("indisponível")
            return
        self.link_real = self.montar_link()
        self.v_celular.set(self.link_real if self.link_visivel else mascarar_link(self.link_real))

    def ao_mostrar_link(self, mostrar):
        self.link_visivel = mostrar
        self.atualizar_link_celular()

    def confirmar_link(self):
        return messagebox.askyesno(
            "Mostrar o link",
            "O link tem o código de acesso. Se você estiver transmitindo ao vivo, o público pode ver. "
            "Mostrar mesmo assim?",
            parent=self.raiz)

    def copiar_celular(self):
        if self.link_real:
            self.raiz.clipboard_clear()
            self.raiz.clipboard_append(self.link_real)

    def gerar_novo_codigo(self):
        self.cfg["token"] = secrets.token_urlsafe(6)
        Handler.token = self.cfg["token"]  # o link antigo deixa de funcionar
        Handler.sessoes.clear()  # quem estava conectado precisa entrar de novo
        self.atualizar_link_celular()
        self.salvar()

    def ao_mudar_senha_celular(self, *_):
        if self.iniciando:
            return
        self.cfg["senha_celular"] = self.v_senha_cel.get() or "0"
        Handler.sessoes.clear()  # trocou a senha: quem estava conectado precisa entrar de novo
        self.salvar()

    def mostrar_qr(self):
        if not self.link_real:
            self.registrar_log("servidor", "erro", "Ainda não há link do celular (o servidor não abriu).")
            return
        if not messagebox.askyesno(
                "QR code",
                "O QR code leva ao acesso do celular. Não deixe esta janela aparecer na transmissão. Abrir?",
                parent=self.raiz):
            return
        try:
            import qrcode
        except ImportError:
            self.registrar_log("servidor", "erro",
                               "Falta a biblioteca qrcode. Clique em 'Verificar bibliotecas e atualização' na aba Exibição.")
            return
        qr = qrcode.QRCode(border=2)
        qr.add_data(self.link_real)
        qr.make(fit=True)
        try:
            matriz = qr.get_matrix()
        except AttributeError:
            matriz = qr.modules
        tam = 6
        janela = tk.Toplevel(self.raiz)
        janela.title("QR code do celular")
        janela.resizable(False, False)
        tela = tk.Canvas(janela, width=len(matriz) * tam, height=len(matriz) * tam, bg="white", highlightthickness=0)
        tela.pack(padx=14, pady=(14, 6))
        for y, linha in enumerate(matriz):
            for x, preto in enumerate(linha):
                if preto:
                    tela.create_rectangle(x * tam, y * tam, x * tam + tam, y * tam + tam,
                                          fill="black", outline="black")
        tk.Label(janela, text="Aponte a câmera do celular para o código.").pack(padx=14, pady=(0, 14))

    # ---------- bibliotecas e atualizacao ----------
    def verificar_bibliotecas(self):
        def tarefa():
            faltando = dependencias_faltando()
            if not faltando:
                publicar_log("servidor", "ok", "Bibliotecas em dia.")
                return
            if getattr(sys, "frozen", False):
                publicar_log("servidor", "erro",
                             "Faltam bibliotecas no .exe: " + ", ".join(faltando) +
                             ". Instale com py -m pip install e gere o .exe de novo.")
                return
            publicar_log("servidor", "ok", "Instalando: " + ", ".join(faltando) + " (pode demorar)...")
            try:
                instalar_dependencias(faltando)
                publicar_log("servidor", "ok", "Bibliotecas instaladas. Feche e abra o programa de novo.")
            except Exception as e:
                publicar_log("servidor", "erro", f"Não consegui instalar: {e}")

        threading.Thread(target=tarefa, daemon=True).start()

    def verificar_atualizacao(self):
        # sem campo na tela: so funciona se o programa for gerado com o endereco de atualizacao
        url = URL_ATUALIZACAO_PADRAO.strip()
        if not url:
            return

        def tarefa():
            try:
                publicar_log("servidor", "ok", buscar_atualizacao(url, PASTA))
            except Exception as e:
                publicar_log("servidor", "erro", f"Não consegui verificar a atualização: {e}")

        threading.Thread(target=tarefa, daemon=True).start()

    def aplicar_resolucao(self):
        try:
            self.chat.top.geometry(f"{self.cfg['resolucao']}+720+20")
        except tk.TclError:
            pass

    def aplicar_resolucao_painel(self):
        try:
            self.raiz.geometry(f"{self.cfg['resolucao_painel']}+20+20")
        except tk.TclError:
            pass

    def ao_mudar_resolucao_painel(self, *_):
        if self.iniciando:
            return
        self.cfg["resolucao_painel"] = self.v_resolucao_painel.get() or "700x780"
        self.aplicar_resolucao_painel()
        self.salvar()

    def ao_mudar_resolucao(self, *_):
        if self.iniciando:
            return
        self.cfg["resolucao"] = self.v_resolucao.get() or "420x700"
        self.aplicar_resolucao()
        self.salvar()

    def abrir_readme(self):
        caminho = os.path.join(PASTA, "README.md")
        if not os.path.exists(caminho):
            self.registrar_log("servidor", "erro", "README.md não encontrado na pasta do programa.")
            return
        try:
            os.startfile(caminho)
        except Exception as e:
            self.registrar_log("servidor", "erro", f"Não consegui abrir o README: {e}")

    def verificar_tudo(self):
        self.verificar_bibliotecas()
        self.verificar_atualizacao()

    # ---------- OBS ----------
    def ao_mudar_obs(self, *_):
        if self.iniciando:
            return
        self.cfg["obs"]["porta"] = inteiro(self.v_porta_obs, 4455, 1, 65535)
        self.cfg["obs"]["senha"] = self.v_senha_obs.get()
        self.salvar()

    def testar_obs(self):
        cfg = dict(self.cfg["obs"])

        def tarefa():
            try:
                v = testar(cfg)
                publicar_log("obs", "ok", f"Conectado ao OBS {v.get('obsVersion', '')} "
                                          f"(WebSocket {v.get('obsWebSocketVersion', '')})")
            except ErroOBS as e:
                publicar_log("obs", "erro", str(e))

        threading.Thread(target=tarefa, daemon=True).start()

    def copiar_url(self):
        self.raiz.clipboard_clear()
        self.raiz.clipboard_append(self.v_url.get())

    # ---------- laco principal ----------
    def processar_fila(self):
        try:
            for _ in range(500):
                tipo, *dados = FILA.get_nowait()
                if tipo == "msg":
                    self.nova_msg(*dados)
                else:
                    self.registrar_log(*dados)
        except queue.Empty:
            pass
        self.raiz.after(100, self.processar_fila)

    def erro_interface(self, tipo, valor, tb):
        """Qualquer erro inesperado de um botao aparece no log (antes ele sumia sem avisar)."""
        detalhe = "".join(traceback.format_exception(tipo, valor, tb))[-700:]
        self.registrar_log("servidor", "erro", "Erro interno: " + detalhe)

    def fechar(self):
        self.salvar()
        for fonte in self.fontes.values():
            fonte.encerrar()
        try:
            if self.servidor:
                self.servidor.shutdown()
        except Exception:
            pass
        self.raiz.destroy()


def definir_id_barra():
    # faz o Windows tratar o programa como MultiplayCH (e nao como Python) na barra de tarefas
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MultiplayCH.Programa")
    except Exception:
        pass


def main():
    definir_id_barra()
    App()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # o programa roda sem janela de console (pythonw): o erro fica salvo para ser lido
        with open(os.path.join(PASTA, "erro_inicio.txt"), "w", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        raise
