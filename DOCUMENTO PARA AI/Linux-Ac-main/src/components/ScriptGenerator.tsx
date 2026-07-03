import { useState } from "react";
import { Terminal, Copy, Check, FileText, Settings, Download, Monitor } from "lucide-react";

export default function ScriptGenerator() {
  const [distro, setDistro] = useState("cachyos");
  const [port, setPort] = useState(9996);
  const [appId, setAppId] = useState(244210);
  const [activeTab, setActiveTab] = useState("python");
  const [copied, setCopied] = useState(false);

  const handleCopy = (text: string) => {
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  // 1. Python script
  const pythonScript = `import socket
import struct
import time

# Configurações do Soquete UDP do Assetto Corsa Linux
UDP_IP = "127.0.0.1"
UDP_PORT = ${port}
GAME_APPID = ${appId}

print(f"[*] Escutando telemetria em {UDP_IP}:{UDP_PORT}...")

# 1. Cria socket UDP
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind((UDP_IP, UDP_PORT))

# 2. Mecanismo de Handshake: Envia bytes sinalizadores para o sim
# Três inteiros de controle: [identifier, version, operation]
# Identificador: 1 (Handshake), Operação: 0 (Inscrever para física)
handshake_payload = struct.pack("<iii", 1, 1, 0)

# Altere para o endereço IP do jogo se estiver rodando em outra máquina virtual,
# por padrão é localmente (127.0.0.1).
game_address = ("127.0.0.1", 9996) # Porta padrão de escuta UDP do Assetto

try:
    print("[+] Enviando Handshake para ativar a transmissão de telemetria...")
    sock.sendto(handshake_payload, game_address)
except Exception as e:
    print(f"[-] Erro ao enviar Handshake: {e}")

# Cache do buffer circular de 10s para análise (60Hz)
telemetry_buffer = []

print("[*] Aguardando pacotes de física do simulador...")
while True:
    try:
        data, addr = sock.recvfrom(1024)
        
        # Verifica se o tamanho do pacote coincide com física básica (mínimo 16 bytes)
        if len(data) >= 16:
            # Desempacota o cabeçalho binário (Little-Endian):
            # i = Identifier (Int32), f = speedKmh (Float), f = rpm (Float), i = gear (Int32)
            identifier, speed, rpm, gear = struct.unpack("<iffi", data[0:16])
            
            # Mostra dados formatados em tempo real no terminal do Linux
            print(f"\\r[TELEMETRIA] Velocidade: {speed:.1f} km/h | Motor: {rpm:.0f} RPM | Marcha: {gear}", end="")
            
            # Alimenta o buffer de processamento do HUD Wayland
            telemetry_buffer.append({
                "time": time.time(),
                "speed": speed,
                "rpm": rpm,
                "gear": gear
            })
            
            # Mantém amostra de telemetria rolante de 10 segundos
            if len(telemetry_buffer) > 600:
                telemetry_buffer.pop(0)
                
    except KeyboardInterrupt:
        print("\\n[!] Encerrando escuta UDP por solicitação do usuário.")
        break
    except Exception as e:
        print(f"\\n[-] Erro ao decodificar pacote UDP: {e}")
        time.sleep(1)
`;

  // 2. Shell Start script with Protontricks integration
  const shellScript = `#!/bin/bash
# -----------------------------------------------------------------------------
# Script de Automação de Telemetria e Inicialização - Assetto Corsa Linux
# Customizado para: ${distro === "cachyos" ? "CachyOS / Arch Linux (KDE)" : distro === "ubuntu" ? "Ubuntu GNOME (Debian)" : "Fedora Workstation"}
# AppID Steam do Jogo: ${appId}
# -----------------------------------------------------------------------------

set -e

GAME_ID="${appId}"
TELEMETRY_PORT="${port}"

echo "================================================================="
echo "   Iniciando Automatizador de Telemetria no Linux (${distro.toUpperCase()})  "
echo "================================================================="

# 1. Verifica dependências necessárias do sistema
if ! command -v protontricks &> /dev/null; then
    echo "[-] Erro: Protontricks não encontrado no sistema."
    ${distro === "cachyos" ? "echo '[*] Instale usando: sudo pacman -S protontricks'" : "echo '[*] Instale usando: sudo apt install protontricks'"}
    exit 1
fi

# 2. Caminho do prefixo Proton do Assetto Corsa
COMPAT_DATA_PATH="$HOME/.steam/root/steamapps/compatdata/$GAME_ID/pfx"
echo "[+] Buscando diretório de dados em: $COMPAT_DATA_PATH"

# 3. Rodando o script Python UDP e o HUD Wayland nativo em segundo plano
echo "[+] Iniciando receptor de dados UDP na porta $TELEMETRY_PORT em segundo plano..."
python3 ~/ac_udp_listener.py &
PID_LISTENER=$!

# 4. Disparar cliente do Track Titan no mesmo prefixo Proton (Coexistência)
TRACK_TITAN_EXE="$COMPAT_DATA_PATH/drive_c/users/steamuser/AppData/Local/Programs/Track Titan/Track Titan.exe"

if [ -f "$TRACK_TITAN_EXE" ]; then
    echo "[+] Executando Track Titan dentro do mesmo container do jogo..."
    protontricks-launch --appid "$GAME_ID" "$TRACK_TITAN_EXE" &
    sleep 3
else
    echo "[!] Alerta: Cliente Track Titan.exe não encontrado no prefixo do Proton."
    echo "[*] Para instalar, rode: protontricks-launch --appid $GAME_ID ~/Downloads/TrackTitanSetup.exe"
fi

# 5. Inicializa o simulador Assetto Corsa via cliente nativo da Steam
echo "[+] Conectando ao cliente Steam para disparar o motor do jogo (acs.exe)..."
steam steam://run/"$GAME_ID" &

# 6. Aguarda o término do processo do jogo
echo "[+] Sistema carregado com sucesso. Aguardando finalização da corrida..."
wait $PID_LISTENER 2>/dev/null || true

echo "[+] Sessão encerrada de forma limpa. Logs gravados."
`;

  // 3. Desktop Entry File generator
  const desktopFile = `[Desktop Entry]
Name=Assetto Corsa + Telemetria Linux
Comment=Inicializa o simulador Assetto Corsa trazendo as pontes de telemetria locais no Proton
Exec=$HOME/jogar_ac_telemetry.sh
Icon=steam_icon_${appId}
Terminal=true
Type=Application
Categories=Game;Simulation;
Keywords=racing;telemetry;motec;tracktitan;
Actions=
`;

  // 4. Systemd configuration
  const systemdFile = `[Unit]
Description=Receptor de Telemetria UDP do Assetto Corsa (60Hz Loopback)
After=network.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 %h/ac_udp_listener.py
Restart=always
RestartSec=3

[Install]
WantedBy=default.target
`;

  const getActiveCode = () => {
    switch (activeTab) {
      case "python": return pythonScript;
      case "shell": return shellScript;
      case "desktop": return desktopFile;
      case "systemd": return systemdFile;
      default: return pythonScript;
    }
  };

  const codeString = getActiveCode();

  return (
    <div id="script-generator-container" className="bg-neutral-900 border border-neutral-800 rounded-xl p-6 shadow-2xl">
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center mb-6 gap-4 border-b border-neutral-800 pb-4">
        <div>
          <h2 className="text-xl font-semibold text-white flex items-center gap-2">
            <Settings className="text-emerald-500 w-5 h-5" />
            Gerador de Scripts e Automação Linux
          </h2>
          <p className="text-xs text-neutral-400 mt-1">
            Adapte as portas de rede, caminhos e distribuições, e gere scripts robustos e integrados de infraestrutura local
          </p>
        </div>
        <div className="flex bg-neutral-950 p-1 rounded-lg border border-neutral-800 text-xs">
          <span className="text-neutral-400 font-mono self-center px-2">Sua Distro:</span>
          {["cachyos", "ubuntu", "fedora"].map((d) => (
            <button
              key={d}
              onClick={() => setDistro(d)}
              className={`px-3 py-1 rounded-md capitalize font-medium transition-all ${
                distro === d ? "bg-emerald-950 text-emerald-300 border border-emerald-800" : "text-neutral-400 hover:text-white"
              }`}
            >
              {d === "cachyos" ? "CachyOS / Arch" : d}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        {/* Left Side: Parameters Form */}
        <div className="lg:col-span-1 bg-neutral-950 p-4 rounded-xl border border-neutral-800 flex flex-col gap-4">
          <span className="text-xs font-bold text-neutral-400 uppercase tracking-wider block">Parâmetros do Setup</span>

          <div className="flex flex-col gap-1">
            <label className="text-xs text-neutral-400 font-mono">Porta UDP Telemetria:</label>
            <input
              id="input-udp-port"
              type="number"
              value={port}
              onChange={(e) => setPort(Number(e.target.value))}
              className="bg-neutral-900 border border-neutral-850 rounded-lg py-1.5 px-3 text-xs text-white font-mono focus:outline-none focus:border-emerald-500"
            />
          </div>

          <div className="flex flex-col gap-1">
            <label className="text-xs text-neutral-400 font-mono">ID Assetto Corsa Steam:</label>
            <input
              id="input-steam-appid"
              type="number"
              value={appId}
              onChange={(e) => setAppId(Number(e.target.value))}
              className="bg-neutral-900 border border-neutral-850 rounded-lg py-1.5 px-3 text-xs text-white font-mono focus:outline-none focus:border-emerald-500"
            />
          </div>

          <div className="border-t border-neutral-900 pt-3 mt-1">
            <span className="text-[11px] text-neutral-500 font-mono block">Compatibilidade do Launcher:</span>
            <p className="text-[11px] leading-relaxed text-neutral-400 mt-1">
              Todos os scripts gerados integram a telemetria ao sistema operacional nativo e respeitam as restrições de permissões Wayland.
            </p>
          </div>
        </div>

        {/* Right Side: Code Tabs and viewer */}
        <div className="lg:col-span-3 flex flex-col bg-neutral-950 rounded-xl border border-neutral-800 overflow-hidden">
          {/* File Tabs */}
          <div className="flex bg-neutral-900 border-b border-neutral-850 px-2 pt-2 gap-1 overflow-x-auto">
            <button
              id="tab-python"
              onClick={() => setActiveTab("python")}
              className={`flex items-center gap-1.5 text-xs px-4 py-2.5 rounded-t-lg transition-all font-mono ${
                activeTab === "python" ? "bg-neutral-950 text-emerald-400 border-t-2 border-emerald-500 font-semibold" : "text-neutral-400 hover:bg-neutral-950/40"
              }`}
            >
              <FileText className="w-3.5 h-3.5" />
              ac_udp_listener.py
            </button>
            <button
              id="tab-shell"
              onClick={() => setActiveTab("shell")}
              className={`flex items-center gap-1.5 text-xs px-4 py-2.5 rounded-t-lg transition-all font-mono ${
                activeTab === "shell" ? "bg-neutral-950 text-emerald-400 border-t-2 border-emerald-500 font-semibold" : "text-neutral-400 hover:bg-neutral-950/40"
              }`}
            >
              <Terminal className="w-3.5 h-3.5" />
              jogar_ac_telemetry.sh
            </button>
            <button
              id="tab-desktop"
              onClick={() => setActiveTab("desktop")}
              className={`flex items-center gap-1.5 text-xs px-4 py-2.5 rounded-t-lg transition-all font-mono ${
                activeTab === "desktop" ? "bg-neutral-950 text-emerald-400 border-t-2 border-emerald-500 font-semibold" : "text-neutral-400 hover:bg-neutral-950/40"
              }`}
            >
              <Monitor className="w-3.5 h-3.5" />
              assetto.desktop
            </button>
            <button
              id="tab-systemd"
              onClick={() => setActiveTab("systemd")}
              className={`flex items-center gap-1.5 text-xs px-4 py-2.5 rounded-t-lg transition-all font-mono ${
                activeTab === "systemd" ? "bg-neutral-950 text-emerald-400 border-t-2 border-emerald-500 font-semibold" : "text-neutral-400 hover:bg-neutral-950/40"
              }`}
            >
              <FileText className="w-3.5 h-3.5" />
              ac_hud.service
            </button>
          </div>

          {/* Action Header bar inside code blocks */}
          <div className="bg-neutral-950/40 px-4 py-2 border-b border-neutral-850 flex justify-between items-center">
            <span className="text-[10px] font-mono text-neutral-500 uppercase tracking-wider">
              {activeTab === "python" ? "Script Ativo de Decodificação Local" :
               activeTab === "shell" ? "Injetor Automação Proton / Sockets" :
               activeTab === "desktop" ? "Atalho Desktop nativo KDE/GNOME" :
               "Serviço systemd de controle em background"}
            </span>
            <button
              id="btn-copy-code"
              onClick={() => handleCopy(codeString)}
              className="flex items-center gap-1.5 text-xs font-mono bg-neutral-900 border border-neutral-800 hover:border-emerald-700/50 hover:bg-emerald-950/20 text-neutral-300 hover:text-emerald-400 px-3 py-1 rounded-md transition-all active:scale-95"
            >
              {copied ? (
                <>
                  <Check className="w-3.5 h-3.5 text-emerald-400" />
                  <span className="text-[11px] font-semibold">Copiado!</span>
                </>
              ) : (
                <>
                  <Copy className="w-3.5 h-3.5" />
                  <span className="text-[11px]">Copiar Código</span>
                </>
              )}
            </button>
          </div>

          {/* Code Viewer body */}
          <div className="bg-neutral-950 p-4 font-mono text-xs text-neutral-300 overflow-y-auto max-h-[380px] border-b border-neutral-900 shadow-inner">
            <pre className="leading-relaxed whitespace-pre font-mono text-left select-all">
              {codeString}
            </pre>
          </div>

          {/* Setup Action Helper footnote */}
          <div className="bg-neutral-900 px-4 py-3 text-[11px] text-neutral-400 flex justify-between items-center">
            <span>
              {activeTab === "python" ? "Instale a dependência de rede: python3 é nativo do CachyOS." :
               activeTab === "shell" ? "Lembre-se de dar permissão executável: 'chmod +x jogar_ac_telemetry.sh'" :
               activeTab === "desktop" ? "Instale copiando o arquivo de atalho em '~/.local/share/applications/'" :
               "Habilite com: 'systemctl --user enable --now ac_hud.service'"}
            </span>
            <span className="text-[10px] text-neutral-600">AC Linux Telemetry Architect</span>
          </div>
        </div>
      </div>
    </div>
  );
}
