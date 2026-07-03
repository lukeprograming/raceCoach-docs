import { useState } from "react";
import Markdown from "react-markdown";
import { MessageSquare, Sparkles, Send, ShieldAlert, Cpu, ArrowRightLeft, HelpCircle } from "lucide-react";

const PRESET_QUERIES = [
  {
    id: "opponents-mmap",
    title: "Oponentes e Shared Memory",
    prompt: "Como obter a posição dos oponentes, ângulo do volante e bots se o Proton esconde a Shared Memory (memfd_create)? Qual é a melhor alternativa ao UDP?",
    shortDesc: "Explica como driblar o empacotamento anônimo do Wine para capturar dados completos."
  },
  {
    id: "wine-dll-injection",
    title: "Injeção de DLL vs UDP",
    prompt: "É viável desenvolver uma DLL customizada C++ para rodar dentro do prefixo Wine e fazer o espelhamento? Como o Proton renderiza e carrega essa DLL?",
    shortDesc: "Análise avançada de hook de DLL no Windows virtualizado."
  },
  {
    id: "latency-optimization",
    title: "Otimizar Sockets & Latência",
    prompt: "Quais configurações de rede do kernel Linux (ex: sysctl, CachyOS presets) posso ajustar para diminuir a latência do pacotes UDP locais de 127.0.0.1 em 60Hz?",
    shortDesc: "Tuning fino do SO para telemetria de altíssima frequência de atualização."
  }
];

export default function AIAdvisor() {
  const [prompt, setPrompt] = useState("");
  const [currentSetup, setCurrentSetup] = useState("CachyOS (Arch) + KDE Plasma 6 + Proton GE");
  const [track, setTrack] = useState("Monza (Variante del Rettifilo)");
  const [loading, setLoading] = useState(false);
  const [response, setResponse] = useState<string>("");
  const [error, setError] = useState<string | null>(null);

  const handleConsult = async (queryText: string) => {
    if (!queryText.trim()) return;
    setLoading(true);
    setError(null);
    setResponse("");

    try {
      const res = await fetch("/api/gemini/architect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt: queryText,
          currentSetup,
          chosenTrack: track
        })
      });

      const data = await res.json();
      if (res.ok) {
        setResponse(data.reply);
      } else {
        setError(data.error || "Erro desconhecido ao chamar consultor IA.");
      }
    } catch (err: any) {
      console.error(err);
      setError("Falha ou indisponibilidade de rede ao consultar o servidor da IA.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div id="ai-advisor-container" className="bg-neutral-900 border border-neutral-800 rounded-xl p-6 shadow-2xl">
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center mb-6 gap-4 border-b border-neutral-800 pb-4">
        <div>
          <h2 className="text-xl font-semibold text-white flex items-center gap-2">
            <Sparkles className="text-amber-500 w-5 h-5 animate-pulse" />
            Consultor de Arquitetura e Engenharia de Ssim
          </h2>
          <p className="text-xs text-neutral-400 mt-1">
            Ganhe um ponto de vista totalmente diferente! Analise trade-offs de desempenho do Wine, Proton sandboxing e telemetria de corrida em Linux.
          </p>
        </div>
        <div className="flex bg-neutral-950 p-1.5 rounded-lg border border-neutral-800 gap-1 text-xs">
          <HelpCircle className="w-3.5 h-3.5 ml-1 select-none text-neutral-400 align-middle inline-block self-center" />
          <span className="text-neutral-300 font-mono pr-1 select-none">Powered by Gemini 3.5-Flash</span>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Form: Constraints configurator + Preset Questions */}
        <div className="lg:col-span-5 flex flex-col gap-4">
          <div className="bg-neutral-950 p-4 rounded-xl border border-neutral-800">
            <span className="text-xs font-bold text-neutral-400 uppercase tracking-wider block mb-3">Seus Parâmetros de Entrada</span>
            <div className="space-y-3">
              <div className="flex flex-col gap-1">
                <label className="text-[11px] font-mono text-neutral-400">Distribuição / Ambiente:</label>
                <input
                  id="advisor-setup-input"
                  type="text"
                  value={currentSetup}
                  onChange={(e) => setCurrentSetup(e.target.value)}
                  className="bg-neutral-900 border border-neutral-800 rounded-lg py-1.5 px-3 text-xs text-white focus:outline-none focus:border-amber-500"
                  placeholder="Ex: CachyOS + KDE + Proton GE"
                />
              </div>

              <div className="flex flex-col gap-1">
                <label className="text-[11px] font-mono text-neutral-400">Foco de Circuito:</label>
                <input
                  id="advisor-track-input"
                  type="text"
                  value={track}
                  onChange={(e) => setTrack(e.target.value)}
                  className="bg-neutral-900 border border-neutral-800 rounded-lg py-1.5 px-3 text-xs text-white focus:outline-none focus:border-amber-500"
                  placeholder="Ex: Monza ou Spa-Francorchamps"
                />
              </div>
            </div>
          </div>

          <div className="flex flex-col gap-2">
            <span className="text-xs font-bold text-neutral-400 uppercase tracking-widest pl-1 block mb-1">
              Perguntas Frequentes (Análise de Desafios)
            </span>
            <div className="space-y-2">
              {PRESET_QUERIES.map((q) => (
                <button
                  key={q.id}
                  id={`btn-preset-${q.id}`}
                  onClick={() => {
                    setPrompt(q.prompt);
                    handleConsult(q.prompt);
                  }}
                  disabled={loading}
                  className="w-full text-left p-3 rounded-lg border border-neutral-800 bg-neutral-950 hover:bg-neutral-800/40 hover:border-amber-500/50 transition-all group disabled:opacity-50"
                >
                  <div className="flex items-center gap-1.5">
                    <Cpu className="w-3.5 h-3.5 text-amber-500 group-hover:text-amber-400" />
                    <span className="text-xs font-semibold text-neutral-200 group-hover:text-white">{q.title}</span>
                  </div>
                  <p className="text-[10px] text-neutral-500 mt-1 line-clamp-1 group-hover:text-neutral-400">{q.shortDesc}</p>
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Right Form: Conversation View & Output */}
        <div className="lg:col-span-7 flex flex-col justify-between bg-neutral-950 rounded-xl border border-neutral-800 overflow-hidden min-h-[380px]">
          {/* Header */}
          <div className="bg-neutral-900 px-4 py-3 border-b border-neutral-850 flex justify-between items-center">
            <span className="text-xs font-mono text-neutral-400 flex items-center gap-1.5">
              <MessageSquare className="w-3.5 h-3.5 text-neutral-500" />
              Painel de Resposta Técnica
            </span>
            {loading && (
              <span className="text-xs font-mono text-amber-400 flex items-center gap-1 animate-pulse">
                Como um simulando de física... decodificando...
              </span>
            )}
          </div>

          {/* Body Section for answers */}
          <div className="p-5 overflow-y-auto max-h-[340px] flex-grow flex flex-col justify-start">
            {error && (
              <div className="bg-rose-950/20 border border-rose-900 text-rose-300 p-4 rounded-lg flex items-start gap-2.5 my-2">
                <ShieldAlert className="w-4 h-4 mt-0.5 shrink-0" />
                <div className="text-xs leading-relaxed">
                  <h5 className="font-semibold text-rose-400">Falha na consulta do modelo</h5>
                  <p>{error}</p>
                </div>
              </div>
            )}

            {!response && !loading && !error ? (
              <div className="my-auto flex flex-col items-center text-center p-8">
                <div className="w-12 h-12 rounded-full bg-neutral-900 border border-neutral-800 flex items-center justify-center text-neutral-400 mb-3 animate-bounce">
                  <ArrowRightLeft className="w-5 h-5 text-amber-500" />
                </div>
                <h4 className="text-sm font-semibold text-neutral-300">Nenhuma Consulta Ativa</h4>
                <p className="text-xs text-neutral-500 mt-1.5 max-w-sm leading-relaxed">
                  Escreva uma pergunta técnica abaixo ou escolha um dos tópicos padrão ao lado para gerar novas perspectivas e códigos de bypass.
                </p>
              </div>
            ) : null}

            {loading && !response ? (
              <div className="my-auto flex flex-col items-center p-8">
                <div className="w-8 h-8 rounded-full border-4 border-amber-500/20 border-t-amber-500 animate-spin mb-4" />
                <span className="text-xs text-neutral-400 font-mono">Consolidando dados do kernel e telemetria...</span>
              </div>
            ) : null}

            {response ? (
              <div className="markdown-body text-xs text-neutral-300 leading-relaxed font-sans prose prose-invert max-w-none prose-sm">
                <Markdown>{response}</Markdown>
              </div>
            ) : null}
          </div>

          {/* Form input footer */}
          <div className="p-4 border-t border-neutral-850 bg-neutral-900/60 flex gap-2">
            <input
              id="ai-prompt-input"
              type="text"
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") handleConsult(prompt);
              }}
              placeholder="Ex: Como posso analisar o loop do pneu (temperatura térmica) na física?..."
              className="flex-1 bg-neutral-950 border border-neutral-800 rounded-lg py-2 px-4 text-xs text-white focus:outline-none focus:border-amber-500"
              disabled={loading}
            />
            <button
              id="btn-ai-send"
              onClick={() => handleConsult(prompt)}
              disabled={loading || !prompt.trim()}
              className="bg-amber-600 hover:bg-amber-500 text-neutral-950 text-xs py-2 px-4 rounded-lg font-bold transition-all disabled:opacity-50 select-none flex items-center gap-1.5 active:scale-95"
            >
              <Send className="w-3.5 h-3.5 text-neutral-950" />
              <span>Consultar</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
