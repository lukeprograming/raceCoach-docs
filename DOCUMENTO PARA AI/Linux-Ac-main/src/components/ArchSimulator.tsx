import { useState } from "react";
import { motion } from "motion/react";
import { ArchSolution } from "../types";
import { Cpu, HelpCircle, Shield, Zap, Code, RefreshCw, Layers } from "lucide-react";

const ARCHITECTURES: ArchSolution[] = [
  {
    id: "udp-loopback",
    name: "Abordagem A: Handshake Sockets UDP (Padrão)",
    description: "Configura um script Python interno no AC (via ac/acsys) que lê a telemetria e a emite via sockets UDP (Módulo Loopback 127.0.0.1) na porta 9996 para a aplicação Wayland externa.",
    pros: [
      "Totalmente independente de sandboxing do Proton/Wine.",
      "Latência baixíssima na escala de microssegundos no loopback nativo.",
      "Extremamente leve e seguro, não entra em conflito com o kernel."
    ],
    cons: [
      "Dados complexos de oponentes, bots e ângulo de esterço não estão disponíveis por padrão no protocolo UDP nativo do AC.",
      "Necessidade de manter um script interno ativo na pasta do jogo."
    ],
    stability: "Alta",
    performance: "Excelente",
    difficulty: "Fácil",
    proTip: "É a escolha mais limpa para dados básicos de HUD (Velocidade, Marcha, RPM, Temperaturas básicas dos pneus).",
    wineLevel: "Híbrido",
    schematic: `+----------------------+           +------------------------+
|  Proton Prefix (AC)  |           |      Nativo Linux      |
|  [acs.exe (Physics)] |           |                        |
|          |           |           |                        |
|  (Script Interno AC) |           |   (HUD Externo Python) |
|   Lê dados do jogo   |           |                        |
|          |           |           |           ^            |
|          v           |           |           |            |
|   [Socket UDP] ------> (Loopback 127.0.0.1) -+            |
+----------------------+           +------------------------+`
  },
  {
    id: "prefix-server",
    name: "Abordagem B: WebSocket Server Interno no Prefixo",
    description: "Um ponto de vista inovador: Em vez de transmitir UDP binário rígido, iniciamos uma microsserviço Node ou Python (via ac/acsys) que sobe um servidor WebSocket/HTTP nativo de dentro do ecossistema do Proton.",
    pros: [
      "Transmite JSON estruturado legível nativamente de dentro do sandbox.",
      "Qualquer interface Web ou HUD do Linux se conecta diretamente via ws://127.0.0.1:port.",
      "Permite sincronização bidirecional de telas de configuração sem gerenciar pacotes binários complexos."
    ],
    cons: [
      "Adiciona um pequeno consumo extra de CPU por transladar dados em JSON.",
      "Wine precisa dar permissão para a porta TCP aberta no loopback do container."
    ],
    stability: "Alta",
    performance: "Moderada",
    difficulty: "Médio",
    proTip: "Excelente para desenvolvedores Web! Esqueça buffers struct.unpack em Python e consuma JSON direto no framework de UI.",
    wineLevel: "Dentro do Wine",
    schematic: `+-----------------------+           +----------------------+
|  Proton Prefix (AC)   |           |     Nativo Linux     |
| [acs.exe]             |           |                      |
|    |                  |           |   (Web HUD / React)  |
|    v                  |           |                      |
| [ac/acsys Python Plugin]          |                      |
| [WS Server / Port 3100] <===========> [WS Client]        |
|                       |  (Bypass) |                      |
+-----------------------+           +----------------------+`
  },
  {
    id: "custom-dll",
    name: "Abordagem C: Injeção de DLL Proxy customizada (C++/Rust)",
    description: "Uma solução avançada de engenharia: compilamos uma DLL stub para Windows (como dwrite.dll ou dinput8.dll) e a soltamos na pasta do Assetto. O acs.exe a carrega, acessa a Shared Memory mapeada em C++ direto do endereço do jogo e a espelha para o Linux usando soquetes de alto desempenho ou pipes.",
    pros: [
      "Acesso instantâneo a 100% dos dados, incluindo oponentes, física estruturada e dados estáticos de pista.",
      "Sem dependência de scripts internos Python ac/acsys antigos.",
      "Invisível para sistemas anti-trapaça quando configurado localmente."
    ],
    cons: [
      "Requer conhecimentos sólidos de C++ ou Rust e compilação cruzada com MinGW.",
      "Complexidade alta: se a estrutura interna de dados mudar, a DLL pode causar falhas (CTD) no jogo."
    ],
    stability: "Alta",
    performance: "Ultra Rápida",
    difficulty: "Difícil",
    proTip: "Utilize Rust com a biblioteca 'windows' para criar DLLs pequenas, seguras e com facilidade de criar conexões de rede locais.",
    wineLevel: "Dentro do Wine",
    schematic: `+-----------------------+           +----------------------+
|   Proton Prefix (AC)  |           |     Nativo Linux     |
|                       |           |                      |
|  [acs.exe]            |           |                      |
|     | (Loads)         |           |                      |
|     v                 |           |                      |
|  [custom_dwrite.dll]  |           |                      |
|  (Acessa mmap RAM)    |           |                      |
|     | (Streams bytes) |           |                      |
|     v                 |           |                      |
|  [Fast Local Network] ------------> [Native Linux HUD]   |
+-----------------------+           +----------------------+`
  },
  {
    id: "mem-peeker",
    name: "Abordagem D: Leitor de Memória Direto via Syscall ptrace/process_vm_readv",
    description: "A perspectiva mais radical do Linux Hacker: Como o Proton gera processos nativos no kernel do Linux, podemos rodar um serviço nativo CachyOS com permissões de administrador (ou CAP_SYS_PTRACE) que descobre os ponteiros de acs.exe e lê sua memória virtual diretamente do arquivo /proc/[PID]/mem.",
    pros: [
      "Zero modificações no jogo! Nenhuma DLL e nenhum script Python são injetados nas pastas.",
      "Capaz de capturar posições tridimensionais absolutas de todos os oponentes lendo o array de estruturas diretamente da RAM sincronizada."
    ],
    cons: [
      "Qualquer atualização de versão do Assetto Corsa muda o endereço base de memória (offsets), quebrando o leitor de forma abrupta.",
      "Requer executar com privilégios de root ou ajustar variáveis do kernel com sysctl (kernel.yama.ptrace_scope = 0)."
    ],
    stability: "Baixa",
    performance: "Ultra Rápida",
    difficulty: "Extremo",
    proTip: "Útil para análise pós-sessão avançada e reverse engineering de mods fechados, mas pouco prático para atualizações frequentes.",
    wineLevel: "Nativo Linux",
    schematic: `+-------------------------------+       +-------------------------+
|     Wine Prefix Isolation     |       |    Linux Kernel space   |
|                               |       |                         |
|  [Processo acs.exe (Virtual)]  |       |  [ptrace/vm_readv]      |
|  Memória mapeada em Proton    |       |  Lê RAM via Kernel      |
|         ^                     |       |         |               |
|         +---------------------+-------+---------v               |
|                      (Direto do arquivo /proc/PID/mem)          |
+-----------------------------------------------------------------+`
  }
];

export default function ArchSimulator() {
  const [selectedId, setSelectedId] = useState("udp-loopback");
  const selected = ARCHITECTURES.find((a) => a.id === selectedId) || ARCHITECTURES[0];

  return (
    <div id="arch-simulator-container" className="bg-neutral-900 border border-neutral-800 rounded-xl p-6 shadow-2xl">
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center mb-6 gap-4 border-b border-neutral-800 pb-4">
        <div>
          <h2 className="text-xl font-semibold text-white flex items-center gap-2">
            <Layers className="text-emerald-500 w-5 h-5 animate-pulse" />
            Simulador de Arquiteturas Multicamadas
          </h2>
          <p className="text-xs text-neutral-400 mt-1">
            Veja como lidar com o isolamento do Wine/Proton e os caminhos dos dados entre o jogo e o seu overlay
          </p>
        </div>
        <div className="flex items-center gap-2 bg-neutral-950 p-1 rounded-lg border border-neutral-800">
          <HelpCircle className="text-amber-500 w-4 h-4 ml-1" />
          <span className="text-xs text-neutral-300 font-mono pr-2">CachyOS/Proton Sandbox Bypass</span>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Side: Buttons and General status selector */}
        <div className="lg:col-span-5 flex flex-col gap-3">
          <span className="text-xs font-semibold text-neutral-500 uppercase tracking-wider pl-1">
            Escolher Ponto de Vista Arquitetural
          </span>
          <div className="flex flex-col gap-2">
            {ARCHITECTURES.map((arch) => {
              const isActive = arch.id === selectedId;
              return (
                <button
                  key={arch.id}
                  id={`btn-${arch.id}`}
                  onClick={() => setSelectedId(arch.id)}
                  className={`w-full text-left p-4 rounded-xl border transition-all duration-300 ${
                    isActive
                      ? "bg-neutral-800/80 border-emerald-500 shadow-md translate-x-1"
                      : "bg-neutral-950 hover:bg-neutral-800/40 border-neutral-800"
                  }`}
                >
                  <div className="flex justify-between items-center mb-1">
                    <span className={`text-sm font-medium ${isActive ? "text-emerald-400" : "text-neutral-300"}`}>
                      {arch.name.split(":")[0]}
                    </span>
                    <span className={`text-[10px] px-2 py-0.5 rounded-full font-mono ${
                      arch.wineLevel === "Híbrido" ? "bg-amber-950 text-amber-300 border border-amber-900" :
                      arch.wineLevel === "Dentro do Wine" ? "bg-purple-950 text-purple-300 border border-purple-900" :
                      "bg-blue-950 text-blue-300 border border-blue-900"
                    }`}>
                      {arch.wineLevel}
                    </span>
                  </div>
                  <p className="text-xs text-neutral-400 line-clamp-1">{arch.name.split(":")[1] || arch.name}</p>
                </button>
              );
            })}
          </div>

          {/* Quick Sandbox Fact Card */}
          <div className="bg-neutral-950/80 p-4 rounded-xl border border-neutral-800/80 mt-2">
            <h4 className="text-xs font-semibold text-neutral-300 flex items-center gap-1.5 mb-2">
              <Shield className="text-rose-500 w-3.5 h-3.5" />
              O Mistério do /dev/shm no Proton
            </h4>
            <p className="text-xs leading-relaxed text-neutral-400">
              No Wine purista, o bloco <code className="text-amber-500 font-mono text-[11px] bg-neutral-900 px-1 py-0.5 rounded">acpmf_physics</code> mapeia para <code className="text-[11px] font-mono text-neutral-300">/dev/shm/*</code> de forma limpa. Mas o Proton moderno usa <code className="text-rose-400 font-mono text-[11px]">memfd_create()</code> criando arquivos anônimos isolados. É por isso que aplicativos nativos de HUD externos em Linux não conseguem lê-los por mmap!
            </p>
          </div>
        </div>

        {/* Right Side: Architectural schematics & details */}
        <div className="lg:col-span-7 flex flex-col justify-between bg-neutral-950 p-5 rounded-xl border border-neutral-800">
          <div>
            <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-2 mb-3 border-b border-neutral-900 pb-3">
              <h3 className="text-md font-semibold text-white">{selected.name}</h3>
              <div className="flex gap-2">
                <span className="text-[10px] bg-neutral-900 border border-neutral-800 text-neutral-300 px-2.5 py-1 rounded-md font-mono">
                  Dificuldade: <b className="text-red-400">{selected.difficulty}</b>
                </span>
                <span className="text-[10px] bg-neutral-900 border border-neutral-800 text-neutral-300 px-2.5 py-1 rounded-md font-mono">
                  Performance: <b className="text-emerald-400">{selected.performance}</b>
                </span>
              </div>
            </div>

            <p className="text-xs text-neutral-300 mb-4 leading-relaxed">{selected.description}</p>

            {/* ASCII Schematic Board */}
            <div className="relative bg-neutral-900 border border-neutral-800/80 rounded-lg p-3 mb-4 font-mono text-[11px] text-emerald-400 overflow-x-auto whitespace-pre leading-none shadow-inner">
              <span className="absolute top-2 right-2 text-[9px] text-neutral-500 uppercase">Esquema Lógico</span>
              {selected.schematic}
            </div>

            {/* Pros and Cons lists */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 my-2">
              <div className="bg-neutral-900/40 p-3 rounded-lg border border-neutral-800/40">
                <span className="text-[10px] font-bold text-emerald-400 uppercase tracking-wider mb-2 block">
                  Vantagens / Prós
                </span>
                <ul className="text-xs text-neutral-400 space-y-1.5 list-disc pl-4 leading-relaxed">
                  {selected.pros.map((pro, index) => (
                    <li key={index}>{pro}</li>
                  ))}
                </ul>
              </div>

              <div className="bg-neutral-900/40 p-3 rounded-lg border border-neutral-800/40">
                <span className="text-[10px] font-bold text-rose-400 uppercase tracking-wider mb-2 block">
                  Desvantagens / Contras
                </span>
                <ul className="text-xs text-neutral-400 space-y-1.5 list-disc pl-4 leading-relaxed">
                  {selected.cons.map((con, index) => (
                    <li key={index}>{con}</li>
                  ))}
                </ul>
              </div>
            </div>
          </div>

          {/* Expert Pro Tip footer block */}
          <div className="mt-4 bg-emerald-950/20 border-l-[3px] border-emerald-500 p-3.5 rounded-r-lg">
            <span className="text-xs font-bold text-emerald-400 uppercase tracking-widest flex items-center gap-1">
              <Zap className="w-3.5 h-3.5 fill-emerald-400 text-emerald-400" />
              Conselho do Especialista:
            </span>
            <p className="text-xs text-neutral-300 mt-1 leading-relaxed">
              {selected.proTip}
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
