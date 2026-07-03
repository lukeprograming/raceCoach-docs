import express from "express";
import path from "path";
import { createServer as createViteServer } from "vite";
import { GoogleGenAI } from "@google/genai";
import dotenv from "dotenv";

dotenv.config();

const app = express();
const PORT = 3000;

app.use(express.json());

// Set up server-side Gemini client
const ai = new GoogleGenAI({
  apiKey: process.env.GEMINI_API_KEY || "",
  httpOptions: {
    headers: {
      "User-Agent": "aistudio-build",
    },
  },
});

// Expert System Instructions for the AI Architect Reviewer
const SYSTEM_INSTRUCTION = `You are an elite Sim Racing Systems Engineer & Linux Gaming Performance Architect.
You specialize in Assetto Corsa on Linux (Proton/Wine, specifically gaming-optimized distros like CachyOS/Arch, Ubuntu, etc.).
Your job is to provide unique, alternative, highly accurate technical "pontos de vista" (different perspectives) on code snippets, architectural challenges, and performance/stability trade-offs.

Context of Assetto Corsa on Linux:
- Proton uses isolated namespaces. Modern Proton creates anonymous file descriptors using memfd_create() for CreateFileMapping calls. These don't exist in /dev/shm/, making standard Shared Memory (which acs.exe relies on for physics/graphics/static buffers) invisible to native Linux processes outside Wine.
- Standard alternatives discussed:
  1. UDP sockets on loopback.
  2. ACTI as an internal prefix bridge (reads Shared Memory, re-broadcasts on UDP).
  3. internal ac/acsys python plugins writing to UDP.
- Alternative points of view that you can offer:
  A. Injecting a lightweight customized Wine GDI or memory socket proxy DLL directly inside Wine's load chain (e.g. wrapper dinput8.dll or winmm.dll) to export telemetry over Unix Domain Sockets or fast WebSockets.
  B. Interfacing directly with wineserver objects, or abusing Proton's virtual file descriptors by searching in /proc/PID/fd/ using specialized tools to extract namespaced memory mapping descriptors, or using the native process_vm_readv / ptrace read calls with structural memory offsets.
  C. Running a Node/Python/Go service *inside* the same Wine prefix context via protontricks so it undergoes identical namespace mapping, bypassing the isolation.
  D. Custom Shared-Memory mirror tools.

Format your responses cleanly in Portuguese (since the user asked in Portuguese), with a professional, structured, technically dense but accessible tone. Include clear list of Pros & Cons, step-by-step commands or code snippets where applicable, and architectural diagrams using ASCII if needed. Ensure high-quality technical alternatives, never low-quality generic AI advice.`;

// API route to consult the AI Architect
app.post("/api/gemini/architect", async (req, res) => {
  const { prompt, currentSetup, chosenTrack } = req.body;

  if (!prompt) {
    return res.status(400).json({ error: "O campo 'prompt' é obrigatório." });
  }

  try {
    const response = await ai.models.generateContent({
      model: "gemini-3.5-flash",
      contents: `O usuário está solicitando uma análise de arquitetura com um ponto de vista diferente ("ponto de vista diferente") e alternativo.
Sua tarefa é criticar, complementar e oferecer soluções alternativas de engenharia ou otimização para a telemetria do Assetto Corsa no Linux.

Contexto atual inserido pelo usuário:
- Setup Atual: ${currentSetup || "Não fornecido"}
- Pista de Foco: ${chosenTrack || "Geral / Monza"}

Mensagem de consulta do usuário:
"${prompt}"`,
      config: {
        systemInstruction: SYSTEM_INSTRUCTION,
        temperature: 0.82,
      },
    });

    const reply = response.text;
    res.json({ reply });
  } catch (err: any) {
    console.error("Erro na API do Gemini:", err);
    res.status(500).json({
      error: "Falha ao gerar resposta do consultor de arquitetura.",
      details: err.message,
    });
  }
});

// Serve Vite dynamic development assets or precompiled static web files
async function startServer() {
  if (process.env.NODE_ENV !== "production") {
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: "spa",
    });
    app.use(vite.middlewares);
  } else {
    const distPath = path.join(process.cwd(), "dist");
    app.use(express.static(distPath));
    app.get("*", (req, res) => {
      res.sendFile(path.join(distPath, "index.html"));
    });
  }

  app.listen(PORT, "0.0.0.0", () => {
    console.log(`Server starting on port ${PORT}`);
  });
}

startServer();
