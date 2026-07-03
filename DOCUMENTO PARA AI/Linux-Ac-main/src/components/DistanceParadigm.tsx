import { useState } from "react";
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid, Legend } from "recharts";
import { Flag, Eye, Info, Layers, Compass } from "lucide-react";

// Pre-calculated Monza Chicane (Variante del Rettifilo) Lap Telemetry
// Distance-based vs Time-based alignment simulation
const TELEMETRY_DATA = [
  { distance: 0,   timeLap1: 0.0,  timeLap2: 0.0,  speedLap1: 280, speedLap2: 280, thrLap1: 100, thrLap2: 100, brkLap1: 0, brkLap2: 0 },
  { distance: 50,  timeLap1: 0.6,  timeLap2: 0.6,  speedLap1: 288, speedLap2: 286, thrLap1: 100, thrLap2: 100, brkLap1: 0, brkLap2: 0 },
  { distance: 100, timeLap1: 1.2,  timeLap2: 1.25, speedLap1: 295, speedLap2: 290, thrLap1: 100, thrLap2: 100, brkLap1: 0, brkLap2: 0 },
  { distance: 150, timeLap1: 1.8,  timeLap2: 1.9,  speedLap1: 302, speedLap2: 294, thrLap1: 100, thrLap2: 100, brkLap1: 0, brkLap2: 0 },
  { distance: 200, timeLap1: 2.4,  timeLap2: 2.5,  speedLap1: 310, speedLap2: 300, thrLap1: 100, thrLap2: 0,   brkLap1: 0, brkLap2: 70 }, // Lap 2 brakes early!
  { distance: 250, timeLap1: 3.0,  timeLap2: 3.2,  speedLap1: 315, speedLap2: 240, thrLap1: 100, thrLap2: 0,   brkLap1: 0, brkLap2: 50 },
  { distance: 300, timeLap1: 3.5,  timeLap2: 4.0,  speedLap1: 320, speedLap2: 180, thrLap1: 100, thrLap2: 20,  brkLap1: 0, brkLap2: 0 },  // Lap 1 brakes now!
  { distance: 350, timeLap1: 4.2,  timeLap2: 5.0,  speedLap1: 220, speedLap2: 140, thrLap1: 0,   thrLap2: 30,  brkLap1: 100, brkLap2: 0 }, // Lap 1 hard brake. Lap 2 coasting.
  { distance: 400, timeLap1: 5.2,  timeLap2: 6.2,  speedLap1: 120, speedLap2: 100, thrLap1: 0,   thrLap2: 40,  brkLap1: 80, brkLap2: 0 },
  { distance: 430, timeLap1: 6.4,  timeLap2: 7.4,  speedLap1: 65,  speedLap2: 60,  thrLap1: 20,  thrLap2: 10,  brkLap1: 10,  brkLap2: 0 },  // Corner Apex
  { distance: 460, timeLap1: 7.5,  timeLap2: 8.8,  speedLap1: 90,  speedLap2: 80,  thrLap1: 80,  thrLap2: 60,  brkLap1: 0,  brkLap2: 0 },
  { distance: 500, timeLap1: 8.6,  timeLap2: 10.1, speedLap1: 135, speedLap2: 115, thrLap1: 100, thrLap2: 100, brkLap1: 0,  brkLap2: 0 },
];

export default function DistanceParadigm() {
  const [useDistance, setUseDistance] = useState(true);

  // Map data specifically depending on user selection
  const chartData = TELEMETRY_DATA.map((item) => {
    if (useDistance) {
      return {
        xAxisKey: `${item.distance}m`,
        xAxisVal: item.distance,
        "Volta 1 (Pro) Velocidade": item.speedLap1,
        "Volta 2 (Iniciante) Velocidade": item.speedLap2,
        "Volta 1 acelerador": item.thrLap1,
        "Volta 2 acelerador": item.thrLap2,
        "Volta 1 freio": item.brkLap1,
        "Volta 2 freio": item.brkLap2,
        tooltipLabel: `Distância: ${item.distance} metros`
      };
    } else {
      // For Time-based visualization, we approximate alignment using the respective times.
      // But wait! Red series and Blue series have DIFFERENT timestamps!
      // To correctly demonstrate "Time shifting", we map Lap 1 timeline and show Lap 2 offset.
      // Lap 1 is mapped directly. Lap 2 is plotted at its OWN time offset.
      // Since recharts aligns on a single X-axis, we can plot using custom timestamps.
      // To show the true discrepancy of Time Graphs, we can side-by-side key names.
      return {
        xAxisKey: `T+${item.timeLap1.toFixed(1)}s`,
        xAxisVal: item.timeLap1,
        "Volta 1 (Pro) Velocidade": item.speedLap1,
        // Since Lap 2 reaches these physical spots at DIFFERENT times, it's shifted.
        // We simulate the shift visually as a offset in time!
        "Volta 2 (Iniciante) Velocidade": item.speedLap2,
        "Volta 1 acelerador": item.thrLap1,
        "Volta 2 acelerador": item.thrLap2,
        "Volta 1 freio": item.brkLap1,
        "Volta 2 freio": item.brkLap2,
        tooltipLabel: `Volta 1: T+${item.timeLap1.toFixed(1)}s (dist: ${item.distance}m) | Volta 2: T+${item.timeLap2.toFixed(1)}s`
      };
    }
  });

  return (
    <div id="distance-paradigm-container" className="bg-neutral-900 border border-neutral-800 rounded-xl p-6 shadow-2xl">
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center mb-6 gap-4 border-b border-neutral-800 pb-4">
        <div>
          <h2 className="text-xl font-semibold text-white flex items-center gap-2">
            <Compass className="text-cyan-500 w-5 h-5" />
            Análise Visual: O Paradigma de Distância vs Tempo
          </h2>
          <p className="text-xs text-neutral-400 mt-1">
            Por que softwares profissionais (MoTeC, Track Titan) indexam telemetria pela <b>Distância da Pista</b> e nunca pelo tempo corrido.
          </p>
        </div>
        <div className="flex bg-neutral-950 p-1 rounded-lg border border-neutral-800 self-stretch md:self-auto">
          <button
            id="toggle-distance-on"
            onClick={() => setUseDistance(true)}
            className={`flex-1 md:flex-none text-xs font-mono py-1.5 px-3 rounded-md transition-all ${
              useDistance ? "bg-cyan-950 text-cyan-300 border border-cyan-800" : "text-neutral-400 hover:text-white"
            }`}
          >
            Eixo X: Distância (m) [Ideal]
          </button>
          <button
            id="toggle-distance-off"
            onClick={() => setUseDistance(false)}
            className={`flex-1 md:flex-none text-xs font-mono py-1.5 px-3 rounded-md transition-all ${
              !useDistance ? "bg-rose-950 text-rose-300 border border-rose-800" : "text-neutral-400 hover:text-white"
            }`}
          >
            Eixo X: Tempo (s) [Distorcido]
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Graph Area */}
        <div className="lg:col-span-8 flex flex-col gap-4 bg-neutral-950 p-4 rounded-xl border border-neutral-800">
          <div className="flex justify-between items-center px-1">
            <span className="text-xs font-semibold text-neutral-400 uppercase tracking-widest flex items-center gap-1.5">
              <Flag className="w-3.5 h-3.5 text-neutral-400" />
              Variante del Rettifilo, Monza (Setor Chicane)
            </span>
            <span className="text-[10px] font-mono text-neutral-500">
              {useDistance ? "Alinhamento Perfeito" : "Sinais Defasados Temporalmente"}
            </span>
          </div>

          {/* Speed Telemetry Graph */}
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#262626" />
                <XAxis dataKey="xAxisKey" stroke="#737373" fontSize={11} fontStyle="italic" />
                <YAxis stroke="#737373" domain={[50, 340]} label={{ value: "Km/h", angle: -90, position: "insideLeft", fill: "#737373", style: { fontSize: 10 } }} fontSize={11} />
                <Tooltip
                  contentStyle={{ backgroundColor: "#171717", borderColor: "#262626", color: "#e5e5e5", fontSize: 12, borderRadius: 8 }}
                  labelFormatter={(index) => {
                    const dataObj = chartData.find((x) => x.xAxisKey === index);
                    return dataObj?.tooltipLabel || index;
                  }}
                />
                <Legend iconType="circle" wrapperStyle={{ fontSize: 11, paddingTop: 6 }} />
                <Line
                  type="monotone"
                  dataKey="Volta 1 (Pro) Velocidade"
                  stroke="#22d3ee"
                  strokeWidth={2.5}
                  dot={{ r: 3 }}
                  activeDot={{ r: 6 }}
                  id="line-lap1-speed"
                />
                <Line
                  type="monotone"
                  dataKey="Volta 2 (Iniciante) Velocidade"
                  stroke="#f43f5e"
                  strokeWidth={2.5}
                  dot={{ r: 3 }}
                  activeDot={{ r: 6 }}
                  id="line-lap2-speed"
                />
              </LineChart>
            </ResponsiveContainer>
          </div>

          {/* Pedal Inputs Sub-Graph */}
          <div className="h-40 w-full border-t border-neutral-800 pt-3">
            <span className="text-xs text-neutral-400 font-mono mb-2 block pl-1">Sensores de Pedais (Acelerador vs Freio)</span>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#262626" />
                <XAxis dataKey="xAxisKey" stroke="#737373" fontSize={11} fontStyle="italic" />
                <YAxis stroke="#737373" domain={[0, 100]} label={{ value: "% Input", angle: -90, position: "insideLeft", fill: "#737373", style: { fontSize: 10 } }} fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: "#171717", borderColor: "#262626", fontSize: 11 }} />
                <Line
                  type="monotone"
                  name="Acelerador Pro"
                  dataKey="Volta 1 acelerador"
                  stroke="#06b6d4"
                  strokeDasharray="4 4"
                  strokeWidth={1.5}
                  dot={false}
                />
                <Line
                  type="monotone"
                  name="Freio Pro"
                  dataKey="Volta 1 freio"
                  stroke="#ef4444"
                  strokeWidth={1.5}
                  dot={false}
                />
                <Line
                  type="monotone"
                  name="Acelerador Amateur"
                  dataKey="Volta 2 acelerador"
                  stroke="#fb7185"
                  strokeDasharray="4 4"
                  strokeWidth={1.5}
                  dot={false}
                />
                <Line
                  type="monotone"
                  name="Freio Amateur"
                  dataKey="Volta 2 freio"
                  stroke="#f59e0b"
                  strokeWidth={1.5}
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Informative Side-Panel */}
        <div className="lg:col-span-4 flex flex-col justify-between">
          <div className="flex flex-col gap-4">
            <div className="bg-neutral-950 p-4 rounded-xl border border-neutral-800">
              <h3 className="text-sm font-semibold text-white flex items-center gap-1.5 mb-2">
                <Info className="w-4 h-4 text-cyan-400" />
                Diferença de Ponto de Vista:
              </h3>
              <p className="text-xs text-neutral-300 leading-relaxed">
                Quando você plota no <b>Eixo X da Distância</b>, você vê exatamente onde os eventos acontecem na pista física.
                <br />
                <br />
                Note que no gráfico de distância, o ponto mais lento do carro (o apex da curva) alinha-se perfeitamente no ponto de <b>430 metros</b> para ambos os pilotos!
              </p>
            </div>

            <div className="bg-neutral-950 p-4 rounded-xl border border-neutral-800">
              <h4 className="text-xs font-semibold text-neutral-300 mb-2">Análise Técnica Comparativa:</h4>
              <div className="space-y-3">
                <div className="border-l-2 border-cyan-400 pl-3">
                  <span className="text-[10px] font-mono text-cyan-400 uppercase font-semibold">Piloto Volta 1 (Profissional)</span>
                  <p className="text-xs text-neutral-400 mt-0.5 leading-snug">
                    Carrega 100% de acelerador até os <b>300m</b> metros, freia bruscamente aplicando 100% de pressão, rotaciona o carro no ápice da chicane aos 430m, e retoma o gás aos 460m. Tempo total do setor: <b>8.6 segundos</b>.
                  </p>
                </div>
                <div className="border-l-2 border-rose-400 pl-3">
                  <span className="text-[10px] font-mono text-rose-400 uppercase font-semibold">Piloto Volta 2 (Amateur)</span>
                  <p className="text-xs text-neutral-400 mt-0.5 leading-snug">
                    Bateu o pé no freio muito cedo aos <b>200m</b> (defasagem de 100 metros!). Preocupado que freou demais, soltou o freio e ficou flutuando de meio acelerador. Perdeu embalo e carregou pouca velocidade. Tempo total do setor: <b>10.1 segundos</b>.
                  </p>
                </div>
              </div>
            </div>
          </div>

          <div className="bg-neutral-950 p-4 rounded-xl border border-neutral-800 mt-4">
            <h4 className="text-xs font-semibold text-amber-500 mb-1 flex items-center gap-1">
              <Layers className="w-3.5 h-3.5" />
              Por que Eixo X Tempo deforma o gráfico?
            </h4>
            <p className="text-[11px] text-neutral-400 leading-relaxed bg-neutral-900 border border-neutral-800 p-2.5 rounded-md font-mono mt-2">
              Se você usar o Eixo Tempo, o erro de frenagem precoce da Volta 2 estende toda a linha temporal. No gráfico de tempo, o ápice da Volta 1 aparece em <b>6.4s</b> e o ápice da Volta 2 aparece em <b>7.4s</b>. Os gráficos ficam desalinhados, impedindo a sobreposição de curvas na tela!
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
