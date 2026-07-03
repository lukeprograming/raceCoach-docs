# Análise de Viabilidade Técnica e Mecanismos de Contorno (Bypass)
## Telemetria do Assetto Corsa no Linux (Proton/Wine)

Este documento descreve detalhadamente a engenharia por trás do mapeamento de memória compartilhada do Windows no Linux e como contornar o isolamento do Proton de forma limpa e performática.

---

## 1. O que é o Mapeamento no Windows (`CreateFileMapping`)

No ecossistema Windows, o simulador **Assetto Corsa** (`acs.exe`) compartilha dados de física, gráficos e estatísticas estáticas com plugins e HUDs utilizando a API nativa do Windows:

```cpp
// Código conceitual executado internamente pelo physics engine do AC (acs.exe)
HANDLE hMapFile = CreateFileMapping(
    INVALID_HANDLE_VALUE,    // Cria o bloco diretamente na RAM (sem arquivo físico no HD)
    NULL,                    // Segurança padrão
    PAGE_READWRITE,          // Permissões de leitura e escrita
    0,                       // Tamanho máximo (High-order 32-bit DWORD)
    sizeof(SPagePhysics),    // Tamanho do buffer estruturado
    "acpmf_physics"          // Nome único do identificador do bloco
);
```

As três estruturas nomeadas geradas pelo jogo são:
*   `acpmf_physics`: Dados de 60Hz com velocidade, marcha, rotação (RPM), pedal de acelerador/freio, temperatura térmica independente de cada pneu, etc.
*   `acpmf_graphics`: Dados de 15-30Hz com consumo de combustível, tempo de volta, posições e bandeiras.
*   `acpmf_static`: Dados estáticos da pista (comprimento total, recordes, nome do piloto, carro).

---

## 2. A Tradução do Proton/Wine (`memfd_create`)

No Linux, o Wine precisa simular o comportamento de chamadas de kernel do Windows. Existem duas abordagens que o Wine/Proton utiliza para o `CreateFileMapping`:

### Caso Antigo: `/dev/shm`
Historicamente, o Wine mapeava esses blocos diretamente para o diretório `/dev/shm/` (Shared Memory do Linux em RAM), salvando arquivos com nomes prefixados (ex: `/dev/shm/wine-RamMap-acpmf_physics`).
*   **Vantagem**: Qualquer aplicativo ou script Python rodando nativamente no Linux podia ler esses arquivos usando a chamada nativa do sistema `mmap()` e obter os dados instantaneamente.

### Caso Moderno (Proton GE / Proton Experimental): `memfd_create()`
O Proton moderno foi otimizado para evitar gravação de caminhos expostos no sistema e usa a chamada de sistema do kernel de baixo nível do Linux chamada **`memfd_create()`**.
*   **O Problema**: Esta função aloca arquivos anônimos mantidos inteiramente dentro da memória RAM protegida do namespace daquele prefixo local.
*   **A consequência**: Estes blocos ficam **completamente invisíveis** fora da "sandbox" do Proton. Um script Python nativo no Linux, mesmo buscando de todas as formas em `/dev/shm` ou no sistema de arquivos local do usuário, nunca achará referências físicas para as estruturas `acpmf_*`.

---

## 3. O Ponto de Vista de Engenharia de Segurança
### Sua intuição está correta: Como criar uma ponte?

Você sugeriu a ideia: *"então eu teria que fazer um método post dentro e um get fora para pegar os dados que preciso"*.

Sua intuição está **100% correta no aspecto lógico**! Para que os dados nativos do Linux acessem essa sandbox isolada, um processo deve atuar como uma **Ponte (Bridge)**. No entanto, por questões de performance (já que dados como velocidade e RPM precisam atualizar a **60 vezes por segundo**), o modelo tradicional de requisições HTTP REST (POST/GET) pode criar um atraso de processamento e latência na interface do seu HUD.

Aqui estão as melhores abordagens de transporte de dados projetadas para simulação de alta frequência:

### Opção A: Sockets UDP Locais (Recomendado)
O próprio Assetto Corsa já possui uma porta padrão de despacho binário via UDP.
1.  **Dentro do Proton**: O jogo atualiza a Shared Memory na RAM do Wine.
2.  **O Handshake**: Seu script em segundo plano fora do Proton manda uma requisição leve de handshake de 3 inteiros determinando que está pronto.
3.  **Transmissão de Física**: O Proton converte a chamada local de rede e despacha os dados ao soquete UDP de loopback local (`127.0.0.1:9996`).
*   **Por que é bom?** Amostras chegam instantaneamente a microssegundos de latência sem requisições HTTP redundantes.

### Opção B: Servidores WebSocket Locais via Scripts Internos (JSON em Tempo Real)
Se você deseja facilidade máxima na hora de ler os dados de forma estruturada no seu painel web:
1.  Inicie um microsserviço Python ou Node **dentro** do prefixo Proton (utilizando o interpretador python interno do Assetto via `ac/acsys` ou rodando em conjunto com o launcher via `protontricks`).
2.  Como ele roda *dentro* do Wine, ele possui acesso irrestrito aos ponteiros anônimos da Shared Memory.
3.  Ele sobe um servidor local de **WebSockets** em uma porta (ex: `ws://127.0.5.1:3100`).
4.  Seu HUD nativo em HTML/React apenas conecta no link e consome um fluxo limpo de JSON em tempo real.

---

## 4. Comparação de Performance e Latência dos Protocolos

| Protocolo | Frequência Viável | Latência Média | Facilidade de Código | Recomendação |
| :--- | :---: | :---: | :---: | :--- |
| **HTTP POST / GET (REST)** | 5Hz - 10Hz | ~15ms | Alta | **Baixa**: Causa desgaste de CPU por abrir/fechar headers HTTP a cada milissegundo. |
| **Simples UDP Sockets** | 60Hz - 200Hz | < 1ms | Média | **Altíssima**: O padrão da indústria de Sim Racing e telemetria profissional. |
| **WebSockets (TCP persistente)**| 60Hz - 100Hz | ~2ms | Muito Alta | **Alta**: Perfeito para aplicações web e HUDs estilizados em React/Electron. |
| **Unix Domain Sockets (UDS)** | 100Hz+ | < 0.2ms | Difícil | **Média**: Rápido mas requer compilação nativa local ajustada ao Proton. |

---

## 5. Como manter o HUD funcionando MESMO após atualizações do Wine/Proton?

O maior receio de desenvolvedores de HUDs/overlays no Linux é que uma nova versão do Proton GE ou Experimental mude as regras internas de isolamento do Wine e quebre a telemetria do jogo.

Para mitigar isso e criar um ecossistema **Totalmente Resiliente e Imune a Updates**, aplique as três leis de design descritas abaixo:

### Lei I: Use a Camada de Aplicação do Próprio Jogo (Python Nativo do AC)
Evite ao máximo scripts externos nativos que dependam de hacks de depuração profunda em nível de kernel (como ler offsets em `/proc/PID/mem` através do `ptrace` ou caçar soquetes do `wineserver`). 
*   **O que fazer**: Crie um script ou plugin Python que roda **dentro** do próprio executável `acs.exe` (na pasta original `apps/python/` do Assetto). 
*   **Por que é imune?** Como esse script Python roda dentro do espaço de memória virtual do próprio processo do simulador Windows (`acs.exe`), ele sempre terá acesso irrestrito aos ponteiros de memória e Shared Memory. O Proton pode atualizar ou reescrever camadas inteiras, mas ele é obrigado a executar o jogo de forma compatível, o que mantém o seu plugin Python seguro e ativo de forma indelével.

### Lei II: Faça a Ponte de Dados via Sockets Loopback (`127.0.0.1`)
A tradução de Sockets de Rede (BSD Sockets do Windows sendo traduzidos nativamente para POSIX Sockets no Linux) é uma das partes mais antigas, testadas e estáveis do Wine. 
*   **O que fazer**: Mande o seu script Python interno do AC transmitir pacotes pequenos em formato binário compacto (via `struct.pack`) utilizando conexões UDP de loopback IP `127.0.0.1` ou canal WebSocket local.
*   **Por que é imune?** A pilha de rede interna do Wine é sagrada. O Proton não pode bloquear a interface de loopback porque as interfaces multiplayer e de sincronismo da própria Steam dependem dela de forma contínua.

### Lei III: Gerencie Dependências no Lado do Usuário Nativo do Linux
Não tente carregar DLLs customizadas (como proxy wrappers `dinput8.dll`) de dentro do prefixo do Wine, pois o Proton reconstrói e limpa o prefixo do jogo durante grandes atualizações na biblioteca da Steam, excluindo arquivos não-originais instalados por engano naquela sandbox.
*   **O que fazer**: Mantenha toda a sua lógica de visualização (gráficos em React, janelas do HUD com PyQt/Wayland, renderização de tabelas e MoTeC local) **instalados de forma independente no Linux nativo**, operando à escuta da porta UDP local configurada.

---

## 6. Arquitetura Definitiva à Prova de Futuro (Fluxo Imutável)

```
+---------------------------------------------------------------------------------+
|                            MUNDO WINE / PROTON (DENTRO)                         |
|                                                                                 |
|   +-----------------------+              +----------------------------------+   |
|   |   Assetto Corsa       |              |  Script Python do Jogo (MOD)     |   |
|   |   [acs.exe]           |              |  Localizado em: apps/python/...  |   |
|   |                       |              |                                  |   |
|   |  - Atualiza física    |              |  - Lê as estruturas acsys na RAM |   |
|   |    na RAM interna     |===========>  |  - Empacota os bytes em Little   |   |
|   |                       |  (Direct)    |    Endian: struct.pack("<iffi")  |   |
|   +-----------------------+              +----------------+-----------------+   |
|                                                           |                     |
|                                                           v                     |
|                                                  [ Winsock UDP Socket ]         |
+-----------------------------------------------------------+---------------------+
                                                            |
                                                            | (Loopback 127.0.0.1)
                                                            | [Imutável / Sem Lag]
                                                            v
+---------------------------------------------------------------------------------+
|                             SISTEMA LINUX NATIVO (FORA)                         |
|                                                                                 |
|                      +---------------------------------------+                  |
|                      |   Receptor UDP Nativo do HUD (Linux)  |                  |
|                      |   Ex: Script Python Nativo ou HUD     |                  |
|                      |                                       |                  |
|                      |   - Recebe bytes                      |                  |
|                      |   - Renderiza Overlay (Wayland / PyQt) |                  |
|                      +---------------------------------------+                  |
+---------------------------------------------------------------------------------+
```

---

## 7. Como colocar e implantar seu script "dentro" do Proton? (Instalação e Diretórios)

Esta é a melhor parte da arquitetura: **você não precisa mexer diretamente nos arquivos internos e complexos de configuração do Wine Prefix (compatdata)**! 

Como o Proton mapeia perfeitamente a pasta de instalação para rodar os arquivos binários do jogo, qualquer script Python colocado na pasta de aplicativos oficiais do Assetto Corsa será executado nativamente pelo interpretador de Python do simulador sob o próprio processo do Proton.

Siga este passo a passo prático para implantar seu script:

### Passo 1: Localizar a pasta do jogo na Steam (Linux)
Por padrão, no Steam para Linux, o diretório de instalação do Assetto Corsa estará localizado no seu diretório de usuário (Home):

```bash
# Caminho padrão da pasta de instalação do Assetto Corsa no Linux
~/.steam/root/steamapps/common/assettocorsa/
# Ou, se você usa uma biblioteca secundária em outro disco:
# /caminho/para/SteamLibrary/steamapps/common/assettocorsa/
```

### Passo 2: Criar a pasta do seu Plugin de Telemetria
O Assetto Corsa possui uma estrutura dedicada para carregar códigos em Python na pasta `apps/python/`. Crie uma subpasta lá com o **exato mesmo nome** do seu arquivo de script:

```bash
# Crie o diretório do seu app ponte de dados
mkdir -p ~/.steam/root/steamapps/common/assettocorsa/apps/python/hud_bridge/
```

### Passo 3: Criar os arquivos de inicialização do Plugin
Dentro desta pasta `hud_bridge/`, você deve criar o arquivo de inicialização:

#### `hud_bridge.py` (O Código Principal da Ponte)
Este script roda acoplado ao jogo sob o Proton. O jogo lê essa pasta automaticamente. Ele coleta os dados usando a API nativa de desenvolvimento do AC (`ac` e `acsys`) e os transmite de maneira ultrarrápida via soquete UDP localhost:

```python
import ac
import acsys
import socket
import struct

# Configura o soquete UDP para enviar dados locais na RAM externa
UDP_IP = "127.0.0.1"
UDP_PORT = 9996 # Porta de escuta escolhida para o HUD externo
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

def acUpdate(deltaT):
    # Coletando dados em tempo real da simulação
    rpm = ac.getCarState(0, acsys.CS.RPM)
    speed = ac.getCarState(0, acsys.CS.SpeedKMH)
    gear = ac.getCarState(0, acsys.CS.Gear)
    gas = ac.getCarState(0, acsys.CS.Gas)
    brake = ac.getCarState(0, acsys.CS.Brake)
    
    # Empacota em estrutura binária compacta (Formato: int, float, int, float, float)
    data = struct.pack("<iffiff", rpm, speed, gear, gas, brake, deltaT)
    
    # Envia de dentro da sandbox do Proton diretamente para a interface loopback do Linux
    try:
        sock.sendto(data, (UDP_IP, UDP_PORT))
    except Exception:
        pass # Silencia exceções caso o HUD externo (receptor) não esteja aberto ainda
```

#### Alternativa: Linha de Comando de Inicialização (Launch Options)
Se você optar por rodar um binário Windows ou script externo independente acoplado ao game dentro da sandbox do Proton, basta configurá-lo nas propriedades da Steam:

1. Clique com o botão direito no **Assetto Corsa** na Steam, selecione **Propriedades (Properties)**.
2. No campo **Opções de Inicialização (Launch Options)** na guia Geral, adicione o comando abaixo:
   ```bash
   # Executa o seu script de ponte em segundo plano no mesmo contexto do Proton
   python3 /caminho/do/seu/script_ponte.py & %command%
   ```

---

## 8. O Grande Truque: Por que o Plugin Python Interno Resolve o Isolamento de Dados?

Você matou a charada perfeitamente! Esse é **o "pulo do gato" (hack inteligente)** da engenharia desse projeto.

### O Problema do UDP Padrão do Jogo
Se você dependesse **apenas** da telemetria UDP nativa padrão do Assetto Corsa (aquela que você ativa nas configurações de rede e requer handshake), você estaria severamente limitado:
1.  Ela envia um conjunto muito básico e fixo de bytes (basicamente velocidade, rotação, marcha e posição dos pedais).
2.  Ela **não envia** dados cruciais como:
    *   Posições tridimensionais detalhadas de cada oponente ou bots na pista.
    *   Aderência exata da pista, emborrachamento e temperatura detalhada dos pneus.
    *   Informações de timings de corrida altamente complexas (ex: tempos de volta e setores exatos de cada piloto em tempo real).

### O Bloqueio da Memória Compartilhada (Shared Memory) externa
Esses dados complexos e completos existem na **Shared Memory** do Assetto Corsa (`acpmf_physics`, `acpmf_graphics`, `acpmf_static`). No entanto, como vimos, o **Proton isola essa memória através de chamadas anônimas do kernel (`memfd_create()`)**, impedindo que qualquer programa escrito em cima do seu Linux nativo (como um HUD em PyQt ou uma interface web em Electron) leia esses ponteiros de RAM externamente.

---

### A Solução Híbrida: O "Túnel" via Plugin Python Interno

Ao criar o seu próprio plugin de telemetria dentro da pasta `apps/python/hud_bridge/` do Assetto Corsa:

1.  **Acesso Total e Absoluto (Lado de Dentro)**: Como o seu script Python roda acoplado diretamente ao processo `acs.exe` dentro do Proton, ele possui acessibilidade ilimitada. Ele pode usar as funções oficiais da API de mods do Assetto (usando os módulos importados `ac` e `acsys`) para acessar **qualquer dado disponível na simulação**, incluindo:
    *   Distâncias de oponentes (`ac.getCarState(carId, acsys.CS.NDivisions)`)
    *   Coordenadas espaciais de qualquer piloto (`ac.getCarState(carId, acsys.CS.WorldXYZ)`)
    *   Nomes de pilotos, tempos de volta passados e setores.

2.  **Transmissão Irrestrita**: O seu script Python empacota todos esses dados avançados em uma sequência compacta de bytes (`struct.pack`) ou em um JSON simplificado e **envia através de um soquete UDP ou conexão WebSocket persistente criada sobre a porta local `127.0.0.1`**.

3.  **Driblando o Isolamento**: Uma conexão de rede local (Loopback TCP/UDP) não liga para sandboxes ou namespaces de arquivos anônimos de memória. Ela flui diretamente pelas buffers de rede do Linux de dentro do Proton para fora sem impedimentos do sistema operacional.

**Resultado:** Você ganha **100% dos dados profundos da Shared Memory** sem precisar quebrar a cabeça interceptando ponteiros de memória de baixo nível sob o Wine ou correndo o risco de banimentos por ferramentas anti-trapaça!

---

## 9. Próximo Passo Prático de Validação

Para confirmar o fluxo de portas de rede abertas pelo simulador e pela Steam sob o Proton, use o utilitário de sistema `ss` no console do seu Arch Linux / CachyOS:

```bash
# Lista todas as portas UDP e TCP ativas executadas pelo Proton ao rodar o jogo
ss -tulpn | grep -i -E "wine|acs.exe"
```
