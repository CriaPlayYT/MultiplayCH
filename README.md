# MultiplayCH

© 2026 José Cláudio. Uso livre, conforme o arquivo LICENSE.txt.

Programa para Windows que:

- junta o chat da **Twitch**, do **YouTube** e do **Kick** numa janela só;
- mostra esse chat no **OBS**, com fundo verde (chroma key) ou fundo transparente;
- deixa você ver o chat e **controlar o OBS pelo celular**, pelo Wi-Fi: trocar a cena e mostrar ou ocultar as fontes de cada cena.

Versão 1.0

## Download

Baixe sempre pela página oficial de releases do projeto:

**Full Changelog**: https://github.com/CriaPlayYT/MultiplayCH/commits/v1.0

Baixe o arquivo `MultiplayCH_Instalador.exe` da versão mais recente.

---

## Sumário

1. [Instalação](#1-instalação)
2. [Conectar os chats](#2-conectar-os-chats)
3. [A janela de controle, aba por aba](#3-a-janela-de-controle-aba-por-aba)
4. [Usar o chat no OBS](#4-usar-o-chat-no-obs)
5. [Ligar o OBS ao programa (WebSocket)](#5-ligar-o-obs-ao-programa-websocket)
6. [Usar pelo celular](#6-usar-pelo-celular)
7. [Senha e código de acesso](#7-senha-e-código-de-acesso)
8. [Segurança](#8-segurança)
9. [Atualizações](#9-atualizações)
10. [Onde ficam os arquivos](#10-onde-ficam-os-arquivos)
11. [Problemas comuns](#11-problemas-comuns)
12. [Perguntas frequentes](#12-perguntas-frequentes)
13. [Para quem vai gerar o instalador](#13-para-quem-vai-gerar-o-instalador)

---

## 1. Instalação

### Para usar

1. Dê dois cliques em `MultiplayCH_Instalador.exe`.
2. O instalador verifica o Python (`python --version`). Se ele não existir, ou for mais antigo que o 3.13, o instalador oferece instalar a versão mais nova pelo winget.
3. O programa é instalado em `C:\MultiplayCH`, junto com as bibliotecas que ele precisa.
4. Abra pelo atalho **MultiplayCH** (menu Iniciar, ou área de trabalho, se você marcou a opção). O programa abre sem janela preta de console.

Na primeira abertura, o Windows pode pedir permissão de rede (Firewall). Marque **redes privadas** e permita. Sem isso, o celular não consegue conectar.

### Abrir só uma vez

Não deixe dois MultiplayCH abertos ao mesmo tempo. Cada um tenta usar as mesmas portas e conectar os mesmos chats, o que duplica as mensagens e causa conflito. Antes de abrir de novo, feche o que já está aberto.

---

## 2. Conectar os chats

Na aba **Chats** há uma linha para cada plataforma (Kick, YouTube e Twitch):

- **Twitch:** cole o link do chat (`twitch.tv/...`) ou só o nome do canal.
- **Kick:** cole o link (`kick.com/...`) ou só o nome do canal.
- **YouTube:** cole o link da live (`youtube.com/watch?v=...`, `youtu.be/...` ou `youtube.com/live/...`) ou o código de 11 caracteres do vídeo.

Clique em **Conectar** para conectar só aquela plataforma, ou em **Conectar todos**. Para parar, clique em **Desconectar** (ou **Desconectar todos**). Ao desconectar, as mensagens param na hora.

O status de cada plataforma mostra:

- **● Desconectado** (cinza);
- **● Conectando...** (laranja);
- **● Conectado** (verde);
- **● Erro (veja o log)** (vermelho). Mostre o log com o olhinho para ver o motivo.

---

## 3. A janela de controle, aba por aba

### Barra do topo

- **Modo escuro / Modo claro:** troca o visual da janela de controle. A escolha fica salva.
- **Limpar chat:** apaga as mensagens da janela do chat, do chat do OBS e do chat do celular.
- **Mostrar janela do chat:** traz de volta a janela do chat caso ela esteja fechada ou escondida.

### Aba Chats

- **Linhas de cada plataforma:** veja a seção 2.
- A **Fonte Navegador** e o **acesso do celular** ficam na aba **OBS e celular**.

### Aba Cores e nomes

Para cada plataforma:

- **Cor do nome:** clique no quadrado para abrir o seletor de cores, ou digite o código (ex.: `#9D00FF`).
- **Cor do texto da mensagem:** igual, para o texto que a pessoa escreveu.
- **Mostrar @ no nome:** liga ou desliga o @ antes do nome.
- **Mostrar emojis:** desligado, o programa tira os emojis da mensagem antes de mostrar.

Logo abaixo, **Fundo do Chroma Key**: é a cor que o OBS vai retirar da imagem (veja a seção 4).

### Aba Exibição

- **Tamanho da fonte:** de 6 a 120.
- **Negrito:** deixa o texto em negrito.
- **Máximo de mensagens:** de 10 a 5000. Quando passa do limite, as mais antigas são apagadas, para economizar memória.
- **Largura máxima (letras):** quebra a linha depois de X letras. Use 0 para usar a largura da janela.
- **Janela do chat sempre no topo:** mantém a janela do chat por cima das outras.
- **Conectar automaticamente ao abrir o programa:** conecta os chats que você já deixou preenchidos.
- **Fonte Navegador: fundo transparente (sem chroma key):** no OBS, o fundo fica transparente e você não precisa do filtro.
- **Fonte Navegador: contorno preto no texto:** deixa a letra com contorno preto, para ler melhor sobre imagens claras.
- **Direção das mensagens:** clique para alternar entre:
  - *De baixo para cima:* as novas mensagens aparecem embaixo;
  - *De cima para baixo:* as novas mensagens aparecem em cima.
- **Resolução da janela do chat:** escolha o tamanho da janela do chat (420x700, 800x600, 1024x768 ou 1920x1080).
- **Resolução do painel de controle:** escolha o tamanho desta janela (700x780, 800x600, 1024x768 ou 1280x720). Se algum botão ficar cortado em 800x600, aumente a janela com o mouse.

### Aba OBS e celular

- **Fonte Navegador (OBS):** o endereço que você cola no OBS (botão **Copiar** ao lado). Normalmente é `http://127.0.0.1:8765`.
- **Celular (mesma Wi-Fi):** o endereço que você abre no celular.
  - O código de acesso fica **escondido**. Clique no olhinho para mostrar. Ele pede confirmação, porque, se você estiver transmitindo, o público pode ver.
  - **Copiar:** copia o endereço completo.
  - **Mostrar QR code:** abre um QR code numa janela separada. Também pede confirmação.
  - **Gerar novo código:** cria um código novo. O endereço antigo deixa de funcionar, e quem estava conectado precisa entrar de novo.
- **Porta do WebSocket:** o padrão é 4455. Só mude se você tiver mudado no OBS.
- **Senha do WebSocket:** a senha que o OBS gerou (veja a seção 5). Tem olhinho para mostrar ou esconder.
- **Testar conexão com o OBS:** tenta conectar e mostra no log se deu certo.
- **Senha para o celular:** veja a seção 7. Tem olhinho para mostrar ou esconder.

### Aba Ajuda

- Dicas para quando o chat não conecta ou aparece um erro estranho no log.
- **Abrir o manual (README.md):** abre este manual.
- Atualizações novas são divulgadas no Discord do canal.

### Log / erros

O log fica **escondido**, porque ele pode mostrar informações da sua rede. Para ver, clique no olhinho e confirme. **Limpar log** apaga o texto.

---

## 4. Usar o chat no OBS

1. No OBS, adicione uma fonte **Navegador**.
2. Cole o endereço da linha **Fonte Navegador (OBS)** da aba Chats.
3. Largura **420** e altura **700**.
4. Escolha uma das duas formas de deixar o fundo limpo:
   - **Com fundo verde (chroma key):** na aba Cores e nomes, escolha a cor do **Fundo do Chroma Key**. No OBS, na fonte do navegador, adicione o filtro **Chroma Key**, com o tipo de chave **Cor personalizada** e a mesma cor.
   - **Com fundo transparente:** na aba Exibição, marque **Fonte Navegador: fundo transparente**. Não precisa de filtro.

Se a porta 8765 estiver ocupada, o programa usa 8766, e assim por diante. Sempre copie o endereço que aparece na aba Chats, porque é ele que vale.

---

## 5. Ligar o OBS ao programa (WebSocket)

O MultiplayCH controla o OBS pelo servidor WebSocket que o próprio OBS já tem.

1. No OBS, vá em **Ferramentas > Configurações do servidor WebSocket**.
2. Marque **Ativar servidor WebSocket**.
3. Se marcar **Habilitar autenticação**, o OBS gera uma senha. Copie a senha.
4. No MultiplayCH, aba **OBS e celular**:
   - cole a senha no campo **Senha do WebSocket**;
   - confira se a porta é a mesma do OBS (4455);
   - clique em **Testar conexão com o OBS**. O log deve mostrar "Conectado ao OBS".

O OBS precisa estar aberto no PC para o controle funcionar.

---

## 6. Usar pelo celular

1. O celular e o PC precisam estar **na mesma rede Wi-Fi**.
2. No PC, na aba Chats, clique em **Copiar** (ou em **Mostrar QR code** e leia com a câmera do celular).
3. Abra o endereço no navegador do celular (Chrome, Brave, etc.).
4. Para ficar como um aplicativo: menu do navegador > **Adicionar à tela inicial**.

Na página do celular:

- **Entrar:** se você tiver colocado senha (seção 7), a página pede a senha toda vez que for aberta.
- **Chat:** as mensagens aparecem na parte de cima, em tempo real.
- **Cena:** os botões mostram as cenas do OBS. A cena que está no ar fica roxa. Toque numa cena para trocar.
- **Fontes da cena:** toque numa fonte para mostrar (verde) ou ocultar (cinza).
- **Status:** no topo, **OBS conectado** ou **OBS desligado**. Se aparecer **sem resposta**, o PC não está respondendo: confira a rede e se o MultiplayCH está aberto.
- **Modo claro / Modo escuro:** botão no topo. A escolha fica salva neste navegador.

---

## 7. Senha e código de acesso

Existem dois jeitos de proteger o acesso ao celular:

- **Código no endereço (padrão):** o endereço leva um código no final (`?t=...`). Quem tiver o endereço completo controla o OBS. O código aparece escondido na aba Chats.
- **Senha (opcional):** na aba OBS e celular, preencha **Senha para o celular**. Com senha, a página pede a senha toda vez que for aberta, e o código do endereço **sozinho não libera** a página nem o controle. Quem entra é quem sabe a senha. Ao trocar a senha, quem estava conectado precisa entrar de novo.

A senha `0` quer dizer **sem senha**. É o padrão. Para tirar a senha, apague o campo e deixe em branco, ou digite `0`.

Se alguém pegou o endereço, use **Gerar novo código** (aba Chats). O endereço antigo para de funcionar na hora.

---

## 8. Segurança

- **Rede local:** o programa só responde na sua rede Wi-Fi. Ele não fica acessível pela internet.
- **Chat:** quem está na mesma rede e tem o endereço consegue ver o chat, mesmo com senha no celular. A Fonte Navegador do OBS também fica acessível na rede.
- **Controle:** trocar cenas e fontes exige o código do endereço. Com senha ativa, a página também pede a senha.
- **Não mostre na transmissão:** o endereço com o código, o QR code, a senha do OBS e o log. O endereço e o log ficam escondidos e só aparecem com o olhinho, que pede confirmação.
- **Arquivo de configuração:** o `multiplaych_config.json` guarda a senha do OBS e o código em texto simples. Não envie essa pasta para ninguém.
- **Wi-Fi público:** não use o acesso pelo celular em rede pública.

---

## 9. Atualizações

Quando você abre o programa, ele confere se existe uma versão mais nova do `MultiplayCH.py` no endereço de atualização. Se existir, baixa e substitui o arquivo na pasta `C:\MultiplayCH`. A versão antiga fica guardada como `MultiplayCH.py.antigo`. O resultado aparece no log. Depois de atualizar, feche e abra o programa.

Sem internet, ou sem endereço configurado, o programa abre com a versão que já está na pasta.

### Endereço de atualização

O endereço não aparece na tela. Ele é definido pela constante `URL_ATUALIZACAO_PADRAO` dentro do `MultiplayCH.py`, quando o programa é gerado. Quem usa o programa só recebe as versões novas pelo canal (Discord).

O endereço leva a um arquivo de versão neste formato:

```json
{"versao": "1.0", "arquivo": "https://endereco/do/MultiplayCH.py"}
```

- `versao`: o número da versão nova (ex.: `1.0`). Só baixa se for maior que a versão que está instalada.
- `arquivo`: o endereço direto do arquivo `MultiplayCH.py` nessa versão.

---

## 10. Onde ficam os arquivos

### Depois de instalar (`C:\MultiplayCH`)

| Arquivo | O que é |
|---|---|
| `MultiplayCH.py` | O programa. Atualizado automaticamente. |
| `MultiplayCH.ico` | O ícone. |
| `README.md` | Este manual. |
| `requirements.txt` | A lista de bibliotecas que o instalador usou. |
| `multiplaych_config.json` | Suas configurações, a senha do OBS e o código do celular. Criado sozinho. |
| `MultiplayCH.py.antigo` | Cópia da versão anterior, guardada depois de uma atualização. |
| `erro_inicio.txt` | Só existe se o programa não conseguir abrir. Mostra o erro. |

### Pasta de desenvolvimento (para gerar o instalador)

| Arquivo | O que é |
|---|---|
| `MultiplayCH.py` | O programa, com a atualização dentro dele. |
| `MultiplayCH.ico` | O ícone. |
| `MultiplayCH.iss` | O roteiro do instalador (Inno Setup), com a verificação do Python. |
| `README.md` | Este manual. Precisa estar na pasta, porque vai dentro do instalador. |
| `requirements.txt` | A lista de bibliotecas (`pytchat`, `websocket-client`, `qrcode`). |
| `2_gerar_instalador.bat` | Gera o instalador. |

---

## 11. Problemas comuns

**O `2_gerar_instalador.bat` diz "Falta o arquivo README.md nesta pasta".**
Copie o `README.md` para a mesma pasta onde estão o `.bat` e o `MultiplayCH.iss`.

**O `2_gerar_instalador.bat` diz "Faltam bibliotecas".**
Rode primeiro o `1_instalar_bibliotecas.bat`.

**O `2_gerar_instalador.bat` diz "Inno Setup 6 nao encontrado".**
Instale o Inno Setup 6 em jrsoftware.org e rode o `.bat` de novo.

**No celular aparece "OBS desligado".**
O WebSocket do OBS não está ativo, ou a senha está diferente. Confira a seção 5 e use **Testar conexão com o OBS** para ver a mensagem exata.

**No celular aparece "sem resposta".**
O PC não está respondendo. Confira se o MultiplayCH está aberto, se o celular está no mesmo Wi-Fi e se o Firewall está liberado (veja abaixo).

**O celular não abre a página.**
- Confira se o celular está na mesma rede Wi-Fi do PC.
- O Firewall do Windows precisa permitir o programa em redes privadas.
- Se o IP do PC mudou, o endereço antigo deixa de funcionar. Copie o novo na aba Chats. Para evitar isso, reserve o IP do PC no roteador (reserva DHCP).

**O Firewall do Windows pediu permissão e eu cliquei em cancelar.**
Abra o menu Iniciar, procure "Permitir um aplicativo pelo Firewall do Windows", encontre o MultiplayCH (ou o Python) e marque **Redes privadas**.

**O chat não conecta.**
Confira o link ou o nome do canal. Veja a mensagem no log (mostre com o olhinho). Para o YouTube, use o link da transmissão ao vivo.

**O programa não abre, e aparece o arquivo `erro_inicio.txt` na pasta `C:\MultiplayCH`.**
Abra o arquivo: ele mostra o erro. Se for o caso, mande o conteúdo para quem mantém o programa.

**O antivírus marca o `.exe` como suspeito.**
É um alarme falso comum em programas gerados pelo PyInstaller. Libere o arquivo no antivírus.

**Apareceram mensagens duplicadas no chat.**
Provavelmente há dois MultiplayCH abertos. Feche um deles (veja a seção 1).

---

## 12. Perguntas frequentes

**Preciso instalar Python para usar?**
Não. O instalador já traz tudo. Python só é necessário para gerar o instalador (seção 13).

**Preciso de internet?**
Para os chats, sim. Para a atualização, sim. O controle do OBS pelo celular funciona na rede local, mesmo sem internet, desde que o OBS e o MultiplayCH estejam abertos.

**Posso ter dois MultiplayCH abertos ao mesmo tempo?**
Não é recomendado. Os dois conectam os mesmos chats e as mensagens ficam duplicadas. Use só um.

**O que é o chroma key?**
É uma cor de fundo (verde ou outra) que o OBS remove da imagem, deixando só o texto do chat. Veja a seção 4.

**Por que o log fica escondido?**
Porque ele pode mostrar o código de acesso e o endereço da sua rede. Se você estiver transmitindo, o público poderia ver.

**Se eu atualizar o programa, perco minhas configurações?**
Não. A configuração fica no `multiplaych_config.json`, que não é substituído nas atualizações.

**Como desinstalo?**
Use **Desinstalar MultiplayCH** no menu Iniciar, ou pelo Painel de controle do Windows. A configuração (`multiplaych_config.json`) fica guardada na pasta, caso você reinstale depois.

---

## 13. Para quem vai gerar o instalador

Esta seção é para quem mantém o programa, não para quem só usa.

### Arquivos necessários na mesma pasta

`MultiplayCH.py`, `MultiplayCH.ico`, `MultiplayCH.iss`, `README.md`, `requirements.txt` e `2_gerar_instalador.bat`.

### Passos

1. Instale o **Inno Setup 6** (jrsoftware.org).
2. Se quiser que o programa se atualize sozinho para todos, coloque o endereço do arquivo de versão na constante `URL_ATUALIZACAO_PADRAO`, dentro do `MultiplayCH.py`.
3. Dê dois cliques em `2_gerar_instalador.bat`. O instalador sai em `Instalador\MultiplayCH_Instalador.exe`.

O próprio instalador verifica o Python, instala o mais novo se precisar, instala o programa em `C:\MultiplayCH` e as bibliotecas do `requirements.txt`.

### Para publicar uma versão nova

1. Aumente `VERSAO_APP` no `MultiplayCH.py` (ex.: de `1.0` para `1.1`).
2. Publique o `MultiplayCH.py` no endereço do arquivo.
3. Atualize o arquivo de versão com o mesmo número: `{"versao": "1.1", "arquivo": "..."}`.

Os programas instalados vão se atualizar sozinhos na próxima abertura.

### Importante

Se você adicionar uma biblioteca nova ao código, coloque o nome dela no `requirements.txt` e gere o instalador de novo, para que ela seja instalada nos computadores.

---

## Licença

© 2026 José Cláudio. Este programa segue a licença do arquivo `LICENSE.txt`, que fica instalado na pasta `C:\MultiplayCH`.

Você pode usar, editar, melhorar e redistribuir o programa de graça, com crédito ao autor e com o código-fonte junto. Não pode vender o programa, incluir vírus ou dizer que ele é seu. Baixe somente pelo link oficial do autor; desconfie de sites ou arquivos com outro nome.
