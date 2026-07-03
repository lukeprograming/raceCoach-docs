import { useState } from "react";
import { AlertTriangle, CheckCircle2, ShieldAlert, Cpu, Award, Zap, HelpCircle, HardDrive, FileSpreadsheet, PlayCircle } from "lucide-react";

interface EvaluationMetric {
  name: string;
  score: number;
  maxScore: number;
  color: string;
  description: string;
}

export default function FeasibilityStudy() {
  const [selectedRoute, setSelectedRoute] = useState<"udp" | "shm_bridge">("udp");

  const metrics: EvaluationMetric[] = selectedRoute === "udp" 
    ? [
        { name: "Viabilidade Técnica (Física Básica)", score: 9.5, maxScore: 10, color: "from-emerald-500 to-green-400", description: "O protocolo UDP do AC é altamente documentado, robusto e nativo. Atravessa o Proton instantaneamente sem privilégios extras." },
        { name: "Viabilidade Técnica (Dados Completos)", score: 6.0, maxScore: 10, color: "from-amber-500 to-orange-400", description: "Dados como oponentes e bots não vêm via UDP no AC padrão, exigindo soluções internas no python do jogo." },
        { name: "Segurança e Estabilidade", score: 9.8, maxScore: 10, color: "from-emerald-500 to-green-500", description: "Risco quase nulo de travamento do simulador. Não altera memória física nem quebra com atualizações do Proton." },
        { name: "Facilidade de Instalação", score: 8.5, maxScore: 10, color: "from-cyan-500 to-emerald-400", description: "Instalação simples via script ou colando plugins locais na pasta do AC usando caminhos normais do usuário." },
        { name: "Esforço de Desenvolvimento", score: 9.0, maxScore: 10, color: "from-teal-500 to-emerald-500", description: "Extremamente favorável. Scripts curtos em Python com desempacotamento de structs resolvem em poucos dias." }
      ]
    : [
        { name: "Viabilidade Técnica (Física Básica)", score: 5.0, maxScore: 10, color: "from-rose-500 to-orange-400", description: "Altamente complexo. Exige ler ponteiros na RAM por fora do sandbox do Wine ou interceptar mapeamentos anônimos do memfd_create." },
        { name: "Viabilidade Técnica (Dados Completos)", score: 9.2, maxScore: 10, color: "from-emerald-500 to-teal-400", description: "Se implementado com sucesso via DLL proxy ou protontricks-bridge, garante 100% dos dados da Shared Memory (oponentes, track length)." },
        { name: "Segurança e Estabilidade", score: 4.5, maxScore: 10, color: "from-rose-600 to-red-500", description: "Grande risco de quebra com qualquer atualização do Proton ou patch do jogo devido a mudança de offsets na memória." },
        { name: "Facilidade de Instalação", score: 3.5, maxScore: 10, color: "from-red-500 to-amber-500", description: "Complexo. Requer rodar ferramentas com permissão de administrador ou alterar o sysctl ptrace_scope do CachyOS." },
        { name: "Esforço de Desenvolvimento", score: 3.0, maxScore: 10, color: "from-rose-500 to-amber-500", description: "Elevadíssimo. Requer desenvolvimento em C++ nativo / Windows API, hooks de DLLs, e depuração de assemblers." }
      ];

  const averageScore = Number((metrics.reduce((acc, m) => acc + m.score, 0) / metrics.length).toFixed(1));

  return (
    <div id="feasibility-study-root" className="bg-neutral-900 border border-neutral-800 rounded-xl p-6 shadow-2xl">
      {/* Title */}
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center mb-6 gap-4 border-b border-neutral-800 pb-4">
        <div>
          <h2 className="text-xl font-semibold text-white flex items-center gap-2">
            <Award className="text-emerald-500 w-5 h-5 animate-pulse" />
            Relatório de Viabilidade Geral do Projeto
          </h2>
          <p className="text-xs text-neutral-400 mt-1">
            Análise aprofundada de engenharia e riscos para implantação de HUD/Telemetria de corrida sob Proton no Linux.
          </p>
        </div>
        
        {/* Toggle Route Button Group */}
        <div className="flex bg-neutral-950 p-1 rounded-lg border border-neutral-850 w-full md:w-auto">
          <button
            id="btn-feasibility-udp"
            onClick={() => setSelectedRoute("udp")}
            className={`flex-1 md:flex-none text-xs font-mono py-1.5 px-4 rounded-md transition-all ${
              selectedRoute === "udp" ? "bg-emerald-950 text-emerald-300 border border-emerald-800" : "text-neutral-400 hover:text-white"
            }`}
          >
            Rota UDP Sockets (HUD)
          </button>
          <button
            id="btn-feasibility-shm"
            onClick={() => setSelectedRoute("shm_bridge")}
            className={`flex-1 md:flex-none text-xs font-mono py-1.5 px-4 rounded-md transition-all ${
              selectedRoute === "shm_bridge" ? "bg-rose-950 text-rose-300 border border-rose-800" : "text-neutral-400 hover:text-white"
            }`}
          >
            Rota Shared Memory Bypass (MoTeC)
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Summary Metric Circle Card */}
        <div className="lg:col-span-4 flex flex-col justify-between bg-neutral-950 p-5 rounded-xl border border-neutral-850">
          <div className="text-center py-4">
            <span className="text-xs text-neutral-400 uppercase tracking-widest font-mono">Índice de Viabilidade</span>
            
            <div className="relative flex items-center justify-center my-6">
              <div className="w-36 h-36 rounded-full border-4 border-neutral-800 flex flex-col items-center justify-center bg-neutral-900/80 shadow-lg">
                <span className={`text-4xl font-extrabold font-mono ${
                  averageScore >= 8.5 ? "text-emerald-400" : averageScore >= 6.0 ? "text-amber-400" : "text-rose-400"
                }`}>
                  {averageScore}
                </span>
                <span className="text-[10px] text-neutral-500 font-mono mt-1">Pontos de 10 max</span>
              </div>
            </div>

            <div className="px-3">
              <span className={`text-xs font-bold uppercase px-3 py-1 rounded-full ${
                averageScore >= 8.5 ? "bg-emerald-950 text-emerald-300 border border-emerald-900" :
                averageScore >= 6.0 ? "bg-amber-950 text-amber-300 border border-amber-900" :
                "bg-rose-950 text-rose-300 border border-rose-900"
              }`}>
                {averageScore >= 8.5 ? "Altamente Viável (SINAL VERDE)" :
                 averageScore >= 6.0 ? "Viabilidade Condicional" :
                 "Inviável / Altamente Arriscado"}
              </span>
              <p className="text-[11px] text-neutral-400 mt-4 leading-relaxed">
                {selectedRoute === "udp" 
                  ? "Esta rota representa o porto seguro do projeto. Construir um HUD local via loopback UDP consome pouca CPU e entrega alto retorno visual num prazo muito curto."
                  : "Esta rota possui excelente entrega de dados, mas o Proton modernizou o isolamento do Wine. O esforço intelectual e técnico necessário faz desta rota um alto risco para produção."}
              </p>
            </div>
          </div>

          <div className="border-t border-neutral-900 pt-4 mt-2">
            <span className="text-[10px] text-neutral-500 font-mono block uppercase">Sistema Operacional Alvo</span>
            <span className="text-xs font-semibold text-white">Arch Linux / CachyOS (KDE Plasma)</span>
          </div>
        </div>

        {/* Detailed Metrics List */}
        <div className="lg:col-span-8 flex flex-col gap-4 bg-neutral-950/40 p-5 rounded-xl border border-neutral-850">
          <span className="text-xs font-bold text-neutral-400 uppercase tracking-wider">Detalhamento dos Fatores Resolutivos</span>

          <div className="space-y-4">
            {metrics.map((m, index) => (
              <div key={index} className="bg-neutral-950 p-3.5 rounded-lg border border-neutral-850">
                <div className="flex justify-between items-center mb-2">
                  <span className="text-xs font-semibold text-white">{m.name}</span>
                  <span className="text-xs font-bold text-emerald-400 font-mono">{m.score} / {m.maxScore}</span>
                </div>
                {/* Score bar */}
                <div className="w-full h-2 bg-neutral-900 rounded-full mb-2 overflow-hidden border border-neutral-800">
                  <div 
                    className={`h-full bg-gradient-to-r rounded-full ${m.color}`} 
                    style={{ width: `${(m.score / m.maxScore) * 100}%` }}
                  />
                </div>
                <p className="text-[11px] text-neutral-400 leading-relaxed font-sans">{m.description}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* SWOT Quadrant Matrix */}
      <div className="mt-8">
        <h3 className="text-sm font-semibold text-white uppercase tracking-wider mb-4 flex items-center gap-1.5 font-mono">
          <FileSpreadsheet className="text-emerald-500 w-4.5 h-4.5" />
          Análise de Matriz S.W.O.T. do Cenário Sim Racing Linux
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="bg-neutral-950 p-4 rounded-xl border border-emerald-950/50 hover:border-emerald-500/40 transition-all">
            <span className="text-xs font-bold text-emerald-400 uppercase tracking-widest font-mono">Forças (Strengths)</span>
            <ul className="text-[11px] text-neutral-400 space-y-2 list-disc pl-3.5 mt-2.5 leading-snug">
              <li>Latência ultrabaixa no Linux kernel (&lt;10 microssegundos localmente no loopback).</li>
              <li>A comunidade Linux é entusiasta e aceita configurações via terminal.</li>
              <li>Estrutura de sockets UDP nativa já testada amplamente.</li>
            </ul>
          </div>

          <div className="bg-neutral-950 p-4 rounded-xl border border-rose-950/50 hover:border-rose-500/40 transition-all">
            <span className="text-xs font-bold text-rose-400 uppercase tracking-widest font-mono">Fraquezas (Weaknesses)</span>
            <ul className="text-[11px] text-neutral-400 space-y-2 list-disc pl-3.5 mt-2.5 leading-snug">
              <li>O Proton moderno força o empacotamento <code className="text-rose-400">memfd_create()</code> invisível para processos fora do prefixo Wine.</li>
              <li>Pequeno overhead de decodificação UDP se feito sem concorrência eficiente em Python.</li>
            </ul>
          </div>

          <div className="bg-neutral-950 p-4 rounded-xl border border-cyan-950/50 hover:border-cyan-500/40 transition-all">
            <span className="text-xs font-bold text-cyan-400 uppercase tracking-widest font-mono">Oportunidades (Opportunities)</span>
            <ul className="text-[11px] text-neutral-400 space-y-2 list-disc pl-3.5 mt-2.5 leading-snug">
              <li>Criar uma camada de microsserviço interna em Rust de baixíssimo consumo energético.</li>
              <li>Apoiar o ecossistema CachyOS com uma biblioteca nativa para ler telemetria em tempo real.</li>
            </ul>
          </div>

          <div className="bg-neutral-950 p-4 rounded-xl border border-amber-950/50 hover:border-amber-500/40 transition-all">
            <span className="text-xs font-bold text-amber-400 uppercase tracking-widest font-mono">Ameaças (Threats)</span>
            <ul className="text-[11px] text-neutral-400 space-y-2 list-disc pl-3.5 mt-2.5 leading-snug">
              <li>Mudanças em futuras atualizações no Proton GE que isolem ainda mais a pilha de rede.</li>
              <li>Surgimento de anti-cheats que bloqueiem interceptação de DLLs Proxy na inicialização do AC.</li>
            </ul>
          </div>
        </div>
      </div>

      {/* Recommended Path Verdict Alert */}
      <div className="mt-6 bg-emerald-950/15 border border-emerald-500/30 p-4 rounded-xl flex gap-3.5">
        <CheckCircle2 className="text-emerald-500 w-6 h-6 shrink-0 mt-0.5" />
        <div>
          <h4 className="text-sm font-semibold text-emerald-400 uppercase tracking-wider font-mono">Veredito Final de Engenharia do Arquiteto</h4>
          <p className="text-xs leading-relaxed text-neutral-300 mt-1">
            <b>Recomendação de arquitetura viável de altíssima probabilidade de sucesso:</b> Desenvolva o HUD com foco completo na <b>Rota UDP Sockets</b>. Ela é resiliente a atualizações, modular e extremamente fácil de testar. Se precisar de dados complexos que no Windows usam Shared Memory, desenvolva um plugin Python do próprio Assetto Corsa (<code className="text-emerald-400 font-mono">ac/acsys</code>) para ler os dados nativamente de dentro do sandbox e injetá-los no mesmo canal de rede UDP. Essa estratégia dribla o Proton perfeitamente de forma robusta e limpa, eliminando qualquer necessidade de injeção de DLLs ou vulnerabilidades do kernel.
          </p>
        </div>
      </div>
    </div>
  );
}
