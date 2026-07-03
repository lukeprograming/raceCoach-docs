import { useState } from "react";
import { Cpu, Terminal, HelpCircle, AlertTriangle, ArrowRight, CheckCircle2 } from "lucide-react";

interface StructField {
  name: string;
  type: string;
  bytes: number;
  hexValue: string;
  decodedValue: string;
  description: string;
}

export default function UDPUnpacker() {
  const [useLittleEndian, setUseLittleEndian] = useState(true);
  const [selectedPreset, setSelectedPreset] = useState("physics-mini");

  // Simulated raw hex packet segments for interactive review
  const physicsData: StructField[] = [
    { name: "identifier", type: "int (32-bit)", bytes: 4, hexValue: "41 43 00 00", decodedValue: "17217", description: "Código de sincronismo do handshake (AC)" },
    { name: "speedKmh", type: "float (32-bit)", bytes: 4, hexValue: "00 00 90 43", decodedValue: "288.0 Km/h", description: "Velocidade em km/h" },
    { name: "rpm", type: "float (32-bit)", bytes: 4, hexValue: "00 A0 EE 45", decodedValue: "7650 RPM", description: "Rotações por minuto do motor" },
    { name: "gear", type: "int (32-bit)", bytes: 4, hexValue: "04 00 00 00", decodedValue: "4 (Marcha 4)", description: "Marcha atual engrenada (0=R, 1=N, 2=D1...)" }
  ];

  const packetSize = physicsData.reduce((acc, field) => acc + field.bytes, 0);
  const rawHexDump = physicsData.map(f => f.hexValue).join(" ");

  return (
    <div id="udp-unpacker-container" className="bg-neutral-900 border border-neutral-800 rounded-xl p-6 shadow-2xl">
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center mb-6 gap-4 border-b border-neutral-800 pb-4">
        <div>
          <h2 className="text-xl font-semibold text-white flex items-center gap-2">
            <Cpu className="text-amber-500 w-5 h-5" />
            Depurador de Bytes e Alinhamento de Structs UDP
          </h2>
          <p className="text-xs text-neutral-400 mt-1">
            Simulador visual de desempacotamento binário. Entenda o alinhamento da memória física do simulador em C++
          </p>
        </div>
        <div className="flex gap-2">
          <button
            id="btn-toggle-endian"
            onClick={() => setUseLittleEndian(!useLittleEndian)}
            className={`text-xs font-mono py-1.5 px-3 rounded-lg border transition-all ${
              useLittleEndian ? "bg-amber-950/40 text-amber-300 border-amber-900" : "bg-neutral-950 text-neutral-400 border-neutral-800"
            }`}
          >
            Formato: <b>{useLittleEndian ? "Little-Endian (<)" : "Big-Endian (>)"}</b>
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left pane: Hex dump broken into chunks */}
        <div className="lg:col-span-7 flex flex-col gap-4">
          <div className="bg-neutral-950 p-4 rounded-xl border border-neutral-800 font-mono">
            <span className="text-[10px] text-neutral-500 uppercase font-semibold block mb-2">Simulated UDP Buffer Hex Dump ({packetSize} Bytes)</span>
            <div className="flex flex-wrap gap-2 text-md text-amber-500 font-bold bg-neutral-900 p-3 rounded-lg border border-neutral-800/60 break-all select-all">
              {physicsData.map((f, i) => (
                <span key={i} className="hover:bg-neutral-800 px-1 rounded transition-colors cursor-help" title={f.name}>
                  [{f.hexValue}]
                </span>
              ))}
            </div>
            <div className="flex justify-between items-center text-[10px] text-neutral-500 mt-2 font-mono">
              <span>Offset: 0x00</span>
              <span>Offset: 0x08</span>
              <span>Offset: 0x10</span>
            </div>
          </div>

          <div className="flex flex-col gap-2">
            <span className="text-xs font-semibold text-neutral-500 uppercase tracking-wider pl-1">Estrutura Física do Bloco Desempacotado</span>
            <div className="space-y-2">
              {physicsData.map((field, index) => (
                <div key={index} className="bg-neutral-950 p-3.5 rounded-xl border border-neutral-800 hover:border-neutral-700 transition-all flex flex-col md:flex-row justify-between items-start md:items-center gap-3">
                  <div className="flex items-center gap-3">
                    <span className="text-xs font-mono bg-neutral-900 px-2 py-1 rounded border border-neutral-800 text-neutral-400">
                      Bytes {index * 4}-{(index + 1) * 4}
                    </span>
                    <div>
                      <h4 className="text-sm font-semibold text-white font-mono">{field.name}</h4>
                      <p className="text-[11px] text-neutral-400 leading-none mt-1">{field.description}</p>
                    </div>
                  </div>

                  <div className="flex items-center gap-4 w-full md:w-auto justify-between md:justify-end border-t md:border-t-0 border-neutral-900 pt-2 md:pt-0">
                    <div className="text-right">
                      <span className="text-[10px] text-neutral-500 uppercase font-mono block">C++ Native Type</span>
                      <span className="text-xs font-mono text-amber-400">{field.type}</span>
                    </div>
                    <ArrowRight className="text-neutral-600 hidden md:block w-4 h-4" />
                    <div className="text-right bg-neutral-900 px-3 py-1 rounded border border-neutral-800">
                      <span className="text-[10px] text-neutral-400 font-mono block uppercase">Valor Decodificado</span>
                      <span className="text-xs font-bold font-mono text-emerald-400">{field.decodedValue}</span>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Right pane: Educational alerts, tip, Python struct script line */}
        <div className="lg:col-span-5 flex flex-col justify-between">
          <div className="bg-neutral-950 p-4 rounded-xl border border-neutral-800 flex flex-col gap-3">
            <h3 className="text-md font-semibold text-white flex items-center gap-1.5 border-b border-neutral-900 pb-2">
              <Terminal className="text-emerald-500 w-4 h-4" />
              Sintaxe de Unpack Recomendada
            </h3>
            <p className="text-xs text-neutral-300 leading-relaxed">
              Em Python, se você utilizar a sintaxe <code className="text-amber-500 font-mono bg-neutral-900 px-1 py-0.5 rounded">struct.unpack('iffi', data)</code>, o Python assume as regras de empacotamento nativas do seu sistema operacional.
              <br />
              Isso pode adicionar <b>bytes de preenchimento (padding) ocultos</b> para alinhar variáveis em registradores de 64 bits, corrompendo a leitura da memória do Assetto Corsa (que está empacotada rigidamente de forma compacta).
            </p>

            <div className="bg-neutral-900 p-3 rounded-lg border border-neutral-800 font-mono text-xs">
              <span className="text-[10px] text-emerald-400 uppercase font-bold block mb-1">Como Escrever em Python [Correto]:</span>
              <pre className="text-neutral-300 whitespace-pre overflow-x-auto text-[11px] leading-tight">
{`import struct

# O prefixo "<" garante Little-Endian rígido
# e remove qualquer padding de compilador
fmt = "<i f f i"
id, speed, rpm, gear = struct.unpack(fmt, data[0:16])`}
              </pre>
            </div>
          </div>

          <div className="bg-amber-950/20 border border-amber-900/60 p-4 rounded-xl mt-4 flex gap-3">
            <AlertTriangle className="text-amber-500 w-5 h-5 shrink-0 mt-0.5" />
            <div>
              <h4 className="text-xs font-semibold text-amber-400 uppercase tracking-wider">Pitfall Comum: Alinhamento de Bytes C++ no Wine</h4>
              <p className="text-[11px] leading-relaxed text-neutral-300 mt-1">
                Ao ler dados vindos do Proton, se a sua struct em Python declarar campos em ordem errada ou desalinhadas, os valores de ponto flutuante (floats) parecerão valores astronômicos (ex: <code className="text-rose-400">1.4012e-43</code>) ou gerarão NaN (Not a Number). Sempre use especificadores explícitos de tamanho e alinhamento do byte-packing!
              </p>
            </div>
          </div>

          <div className="bg-neutral-950 p-4 rounded-xl border border-neutral-800 mt-4">
            <h4 className="text-xs font-semibold text-white flex items-center gap-1.5 mb-2">
              <CheckCircle2 className="text-emerald-500 w-4 h-4 shadow-sm" />
              Checklist de Consistência
            </h4>
            <ul className="text-xs text-neutral-400 space-y-1.5 list-disc pl-4 leading-relaxed">
              <li>Verificar se o tamanho do buffer de rede recebido no socket UDP é maior ou igual a <code className="text-amber-500 font-mono">16 bytes</code> antes de decodificar.</li>
              <li>A variável <code className="text-neutral-300 font-mono">speedKmh</code> vem codificada direto em floats de precisão simples da simulação de física.</li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}
