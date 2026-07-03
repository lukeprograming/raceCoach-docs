import { useState } from "react";
import ArchSimulator from "./components/ArchSimulator";
import DistanceParadigm from "./components/DistanceParadigm";
import UDPUnpacker from "./components/UDPUnpacker";
import ScriptGenerator from "./components/ScriptGenerator";
import AIAdvisor from "./components/AIAdvisor";
import FeasibilityStudy from "./components/FeasibilityStudy";
import { Gauge, Layers, Settings, Compass, Cpu, Sparkles, BookOpen, Clock, Activity, Award } from "lucide-react";

export default function App() {
  const [activeTab, setActiveTab] = useState("feasibility");

  return (
    <div className="min-h-screen bg-neutral-950 text-neutral-100 font-sans selection:bg-amber-500 selection:text-neutral-950">
      {/* Top Header */}
      <header className="border-b border-neutral-900 bg-neutral-900/60 backdrop-blur-md sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-6 py-4 flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-lg bg-emerald-600/10 border border-emerald-500/30 flex items-center justify-center text-emerald-400">
              <Gauge className="w-6 h-6 animate-pulse" />
            </div>
            <div>
              <h1 className="text-lg font-bold tracking-tight text-white font-mono flex items-center gap-2">
                AC Linux Telemetry Architect
                <span className="text-[10px] uppercase font-bold px-1.5 py-0.5 rounded bg-neutral-800 text-neutral-400 border border-neutral-700">
                  v2.0
                </span>
              </h1>
              <p className="text-xs text-neutral-400 mt-0.5">
                Ponto de Vista Alternativo: Playground Interativo de Arquiteturas para Assetto Corsa no Linux
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3 text-xs bg-neutral-950 px-3 py-1.5 rounded-lg border border-neutral-850 text-neutral-400">
            <BookOpen className="w-4 h-4 text-emerald-500" />
            <span>Engenharia de Simulação no Proton CachyOS / Arch</span>
          </div>
        </div>
      </header>

      {/* Main Container */}
      <main className="max-w-7xl mx-auto px-6 py-8">
        
        {/* Project Intro / Context Banner */}
        <section className="bg-neutral-900 border border-neutral-850 rounded-xl p-5 mb-8 flex flex-col md:flex-row items-start md:items-center justify-between gap-6 relative overflow-hidden">
          <div className="absolute top-0 right-0 w-80 h-80 bg-emerald-500/5 rounded-full blur-3xl -z-10" />
          <div className="max-w-2xl">
            <h2 className="text-lg font-semibold text-white flex items-center gap-2">
              <Activity className="text-emerald-500 w-5 h-5" />
              Por que esta perspectiva diferente de engenharia?
            </h2>
            <p className="text-xs text-neutral-300 leading-relaxed mt-2">
              As documentações passadas (geradas por Claude/Gemini) focaram em soluções convencionais como sockets UDP Loopback e no uso do ACTI, além do mapeamento profissional MoTeC.
              <br />
              <br />
              Aqui, oferecemos um <b>ponto de vista inovador</b>: exploramos canais alternativos como <b>servidores WebSocket internos no prefixo</b> (para telemetria pura em JSON), <b>injeções de DLLs Proxy C++</b> de alto desempenho, além de fornecer ferramentas visuais interativas para provar matematicamente o desalinhamento temporal de telemetrias no Eixo X-Tempo.
            </p>
          </div>
          <div className="flex flex-wrap gap-2 md:max-w-xs justify-start md:justify-end">
            <span className="text-[10px] font-mono bg-neutral-950 border border-neutral-850 text-neutral-400 px-2 py-1 rounded">
              Interoperabilidade Wine/Proton
            </span>
            <span className="text-[10px] font-mono bg-neutral-950 border border-neutral-850 text-neutral-400 px-2 py-1 rounded">
              UDP Handshake i-f-f-i
            </span>
            <span className="text-[10px] font-mono bg-neutral-950 border border-neutral-850 text-neutral-400 px-2 py-1 rounded">
              Amostragem em Distância (m)
            </span>
            <span className="text-[10px] font-mono bg-neutral-950 border border-neutral-850 text-neutral-400 px-2 py-1 rounded">
              Análise Pós-Sessão MoTeC
            </span>
          </div>
        </section>

        {/* Workspace Navigation Tabs */}
        <div className="flex border-b border-neutral-850 mb-8 overflow-x-auto gap-1">
          <button
            id="tab-btn-feasibility"
            onClick={() => setActiveTab("feasibility")}
            className={`flex items-center gap-2 px-5 py-3 text-xs font-mono transition-all border-b-2 shrink-0 ${
              activeTab === "feasibility"
                ? "border-emerald-500 text-emerald-400 font-semibold bg-neutral-900/50"
                : "border-transparent text-neutral-400 hover:text-white"
            }`}
          >
            <Award className="w-4 h-4" />
            ★ Análise de Viabilidade
          </button>

          <button
            id="tab-btn-simulator"
            onClick={() => setActiveTab("simulator")}
            className={`flex items-center gap-2 px-5 py-3 text-xs font-mono transition-all border-b-2 shrink-0 ${
              activeTab === "simulator"
                ? "border-emerald-500 text-emerald-400 font-semibold bg-neutral-900/50"
                : "border-transparent text-neutral-400 hover:text-white"
            }`}
          >
            <Layers className="w-4 h-4" />1. Simulação Multicamada
          </button>
          
          <button
            id="tab-btn-distance"
            onClick={() => setActiveTab("distance")}
            className={`flex items-center gap-2 px-5 py-3 text-xs font-mono transition-all border-b-2 shrink-0 ${
              activeTab === "distance"
                ? "border-cyan-500 text-cyan-400 font-semibold bg-neutral-900/50"
                : "border-transparent text-neutral-400 hover:text-white"
            }`}
          >
            <Compass className="w-4 h-4" />
            2. Paradigma do Eixo X
          </button>

          <button
            id="tab-btn-unpacker"
            onClick={() => setActiveTab("unpacker")}
            className={`flex items-center gap-2 px-5 py-3 text-xs font-mono transition-all border-b-2 shrink-0 ${
              activeTab === "unpacker"
                ? "border-amber-500 text-amber-400 font-semibold bg-neutral-900/50"
                : "border-transparent text-neutral-400 hover:text-white"
            }`}
          >
            <Cpu className="w-4 h-4" />
            3. Unpacker de Bytes
          </button>

          <button
            id="tab-btn-scripts"
            onClick={() => setActiveTab("scripts")}
            className={`flex items-center gap-2 px-5 py-3 text-xs font-mono transition-all border-b-2 shrink-0 ${
              activeTab === "scripts"
                ? "border-emerald-500 text-emerald-400 font-semibold bg-neutral-900/50"
                : "border-transparent text-neutral-400 hover:text-white"
            }`}
          >
            <Settings className="w-4 h-4" />
            4. Gerador de Scripts
          </button>

          <button
            id="tab-btn-ai"
            onClick={() => setActiveTab("ai")}
            className={`flex items-center gap-2 px-5 py-3 text-xs font-mono transition-all border-b-2 shrink-0 ${
              activeTab === "ai"
                ? "border-amber-500 text-amber-400 font-semibold bg-neutral-900/50"
                : "border-transparent text-neutral-400 hover:text-white"
            }`}
          >
            <Sparkles className="w-4 h-4" />
            5. Consultor IA de Projetos
          </button>
        </div>

        {/* Tab View Display */}
        <section className="transition-all duration-300">
          {activeTab === "feasibility" && <FeasibilityStudy />}
          {activeTab === "simulator" && <ArchSimulator />}
          {activeTab === "distance" && <DistanceParadigm />}
          {activeTab === "unpacker" && <UDPUnpacker />}
          {activeTab === "scripts" && <ScriptGenerator />}
          {activeTab === "ai" && <AIAdvisor />}
        </section>

        {/* Professional Project Comparison Summary Card */}
        <footer className="mt-12 bg-neutral-900 border border-neutral-850 p-6 rounded-xl flex flex-col md:flex-row justify-between items-start md:items-center gap-6">
          <div>
            <h3 className="text-sm font-semibold text-white font-mono uppercase tracking-wider flex items-center gap-1.5">
              <Clock className="w-4 h-4 text-emerald-400" />
              Desenvolvimento Sustentável no CachyOS
            </h3>
            <p className="text-xs text-neutral-400 mt-1 leading-relaxed">
              Mantenha o ecossistema modular: valide primeiro o receptor das structs UDP e os pacotes básicos de física. Uma vez estável, construa grafos focados em distância em metros para suas voltas no MoTeC local.
            </p>
          </div>
          <div className="text-[11px] text-neutral-500 font-mono flex items-center gap-2 bg-neutral-950 px-4 py-2.5 rounded-lg border border-neutral-850 self-stretch md:self-auto justify-center">
            <span>Metodologia do Projeto:</span>
            <span className="text-emerald-400 font-bold">100% Descentralizada</span>
          </div>
        </footer>
      </main>
    </div>
  );
}
