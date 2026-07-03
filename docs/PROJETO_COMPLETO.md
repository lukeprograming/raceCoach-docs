# RaceCoach — Documentação Completa do Projeto

> Atualizado em: 30/06/2026  
> Estado: produção ativa, escopo em expansão

---

## Visão Geral

RaceCoach é um sistema de telemetria e coaching para o Assetto Corsa rodando no Linux (via Wine/Proton). Captura dados do jogo em tempo real, exibe um HUD overlay, grava sessões em SQLite, oferece um analyzer gráfico pós-sessão, um coach de IA local que analisa voltas e sugere melhorias de pilotagem e setup, e um sistema de voz que dá feedback em tempo real durante a corrida.

**Princípio de design central:** cada feature é isolada e funciona de forma independente. Quando uma feature precisa de outra, a comunicação passa por uma "ponte" explícita (UDP socket, queue, REST API, Qt Signal) — nunca acoplamento direto. O sistema não deve travar ou crashar se uma parte não estiver disponível.

---

## Arquitetura Geral

```
┌─────────────────────────────────────────────────────────────────┐
│  ASSETTO CORSA (Wine)                                           │
│  apps/python/RaceCoach/RaceCoach.py                            │
│  ├── acsys.CS API → dados do carro (speed, gear, rpm, G...)    │
│  ├── SharedMemReader → mmap acpmf_physics / _graphics / _static│
│  └── UDP → 127.0.0.1:9001 @ 20Hz (JSON)                       │
└──────────────────────────────────┬──────────────────────────────┘
                                   │ UDP 9001
┌──────────────────────────────────▼──────────────────────────────┐
│  launcher.py  (processo principal, PySide6)                     │
│  ├── UDPReceiver thread → recebe pacotes JSON                   │
│  ├── RaceLogger → grava SQLite .db por sessão (64 colunas)     │
│  ├── HUD (overlay.py) → exibe dados ao vivo                     │
│  ├── LapRecorder → grava vídeo por volta (gpu-screen-recorder)  │
│  ├── AICoach → container Docker Ollama, fila de análise pós-volta│
│  ├── VoiceOutput → TTS via Piper (Amy EN-US / Faber PT-BR)     │
│  └── RealtimeMonitor → alertas baseados em regras (20Hz)       │
└──────┬──────────────────────────────────────────────────────────┘
       │ lê .db
┌──────▼─────────────────────────┐    ┌────────────────────────────┐
│  analyzer.py (FastAPI :8765)   │◄──►│  analyzer_static/index.html│
│  ├── /api/sessions             │    │  (Plotly.js frontend)       │
│  ├── /api/laps                 │    │  · Telemetria por volta     │
│  ├── /api/channels             │    │  · Mapa espacial (XYZ)      │
│  ├── /api/compare              │    │  · Comparação de voltas     │
│  ├── /api/track_map            │    │  · Painel AI Coach          │
│  ├── /api/physics              │    └────────────────────────────┘
│  ├── /api/ai/status            │
│  ├── /api/ai/insights          │    ┌────────────────────────────┐
│  ├── /api/ai/analyze  ─────────┼───►│  ai_coach.py               │
│  └── /report  (imprimível)─────┼───►│  Docker: racecoach_ollama  │
└────────────────────────────────┘    │  Porta:  11435              │
                                      │  Modelo: qwen2.5:3b        │
                                      │  GPU:    Intel Arc (IPEX)  │
                                      └────────────────────────────┘

┌──────────────────────────┐    ┌──────────────────────────────────┐
│  voice_output.py         │    │  realtime_monitor.py             │
│  Piper TTS (piper-tts)   │◄───│  Thresholds GT3 configuráveis   │
│  · PT-BR: Faber medium   │    │  Cooldowns por categoria         │
│  · EN-US: Amy medium     │    │  Bilíngue (PT-BR / EN-US)       │
│  Fallback: espeak-ng     │    │  Bridge: callbacks on_message    │
└──────────────────────────┘    └──────────────────────────────────┘

┌──────────────────────────┐
│  log_setup.py            │
│  Logging central         │
│  ~/.local/share/racecoach│
│  /racecoach.log          │
│  Rotativo 2MB × 3        │
└──────────────────────────┘
```

---

## Arquivos do Projeto

### Localização dos arquivos

| Arquivo | Onde fica | Nota |
|---|---|---|
| `RaceCoach.py` | `.../assettocorsa/apps/python/RaceCoach/` | **SENDER** — plugin AC, localização fixa no Steam |
| `launcher.py` | `/home/home/Documentos/SSD1TB/raceCoach/` | Entry point do sistema |
| `overlay.py` | mesma pasta | HUD PySide6 |
| `race_logger.py` | mesma pasta | Gravação SQLite 64 colunas |
| `analyzer.py` | mesma pasta | API REST FastAPI |
| `ai_coach.py` | mesma pasta | Coach IA local (Docker + Ollama) |
| `voice_output.py` | mesma pasta | TTS via Piper/espeak-ng |
| `realtime_monitor.py` | mesma pasta | Alertas em tempo real (regras) |
| `log_setup.py` | mesma pasta | Logging central do sistema |
| `mock_sender.py` | mesma pasta | Sender fake para teste sem AC |
| `analyzer_static/index.html` | mesma pasta | Frontend do Analyzer |
| `analyzer_static/lap_report.html` | mesma pasta | Relatório imprimível por volta |
| `settings.json` | mesma pasta | Configurações persistidas |
| `docs/PROJETO_COMPLETO.md` | `docs/` | Este documento |

---

## Arquivo por Arquivo

---

### `RaceCoach.py` — O Sender (Plugin do AC)

**Localização:** `/home/home/Documentos/SSD1TB/SteamLibrary/steamapps/common/assettocorsa/apps/python/RaceCoach/`

**ATENÇÃO:** Este arquivo está no diretório do Steam, não na pasta do projeto. Sempre editar no caminho correto acima.

**O que faz:** Roda dentro do Assetto Corsa como app Python. É o único ponto de contato com o jogo. Lê dados do carro pela API `ac`/`acsys` e pela shared memory Windows (mmap), empacota tudo em JSON e envia via UDP a cada 50ms (20Hz).

**Fontes de dados:**

1. **`acsys.CS` API** — chamada via `ac.getCarState()`:
   - `SpeedKMH`, `Gear`, `RPM`, `Gas`, `Brake`, `Clutch`, `Steer`
   - `NormalizedSplinePosition` (posição 0-1 na pista)
   - `TurboBoost`, `AccG` (G-force 3 eixos), `Velocity`
   - `CurrentTyresCoreTemp`, `TyreSlip`, `SuspensionTravel`
   - `LastLap`, `BestLap`, `LapCount`

2. **Shared Memory — `acpmf_physics`** (struct `SPageFilePhysics`):
   - Transferência de peso: `wheelLoad[4]`, `suspensionTravel[4]`, `rideHeight[2]`, `cgHeight`
   - Dinâmica: `localAngularVel[3]` (yaw rate!), `localVelocity[3]`, `wheelSlip[4]`, `wheelAngularSpeed[4]`
   - Pneus: `tyreTempI/M/O[4]`, `tyreWear[4]`, `tyreDirtyLevel[4]`, `wheelsPressure[4]`, `camberRAD[4]`
   - Freios: `brakeTemp[4]`, `brakeBias`
   - Motor/Aero: `turboBoost`, `airDensity`, `fuel`
   - Ambiente: `airTemp`, `roadTemp`
   - Eletrônica: `abs`, `tc`, `drs`, `pitLimiterOn`
   - Dano: `carDamage[5]`

3. **Shared Memory — `acpmf_graphics`** (struct `SPageFileGraphic`):
   - `tyreCompound` (ex: "DHF", "DH")
   - `windSpeed`, `windDirection`
   - `surfaceGrip` (aderência evolui com borracha na pista)
   - `isInPit`, `isInPitLane`
   - Tempos: `iCurrentTime`, `iLastTime`, `iBestTime`
   - `currentSectorIndex`, `lastSectorTime`
   - `carCoordinates[3]` (XYZ do carro para o mapa)

4. **Shared Memory — `acpmf_static`** (struct `SPageFileStatic`):
   - `carModel`, `track`, `trackConfiguration`

**Campos enviados no pacote UDP (completo):**
```
speed, gear, rpm, throttle, brake, clutch, steer, spline, turbo, accel_g,
velocity, tyre_temp_core, tyre_slip, suspension, last_lap_ms, best_lap_ms,
lap_count, position, rt_position, cars, car, track, track_config,

sm_fuel, sm_brake_temp, sm_tyre_pressure, sm_tyre_temp_inner/middle/outer,
sm_tyre_wear, sm_heading, sm_pitch, sm_roll, sm_air_temp, sm_road_temp,
sm_brake_bias, sm_abs, sm_tc, sm_drs, sm_car_damage, sm_tyre_compound,
sm_is_in_pit, sm_is_in_pit_lane, sm_session_time_left, sm_distance_traveled,
sm_current_time_ms, sm_last_time_ms, sm_best_time_ms, sm_sector_index,
sm_last_sector_ms, car_coords,

sm_wheel_load[4], sm_suspension_travel[4], sm_ride_height[2], sm_cg_height,
sm_angular_vel[3] (yaw_rate = [1]), sm_local_velocity[3],
sm_wheel_slip[4], sm_wheel_angular_speed[4], sm_camber[4],
sm_tyre_dirty[4], sm_tyres_out,
sm_wind_speed, sm_wind_dir, sm_surface_grip,
sm_air_density, sm_turbo_boost,

s1_ms, s2_ms, s3_ms (setores da volta atual)
h1_s1/s2/s3, h2_s1/s2/s3 (histórico)
best_overall_ms, gap_ahead_s, gap_behind_s
```

**Ponte:** UDP socket `127.0.0.1:9001`. O sender não sabe quem vai receber.

---

### `launcher.py` — O Orquestrador

**O que faz:** Processo principal. Janela Qt minimalista (40px largura, always-on-top, system tray). Instancia e conecta todos os módulos do sistema.

**Componentes internos:**

- **`UDPReceiver`** (thread separada): loop recebendo pacotes UDP. Emite Qt Signal `data_received(dict)` para o thread da UI.

- **`HUD`** (`overlay.py`): criado lazy na primeira vez que dados chegam.

- **`RaceLogger`** (`race_logger.py`): criado quando sessão inicia, fechado quando encerra.

- **`LapRecorder`**: grava vídeo por volta via `gpu-screen-recorder`.

- **`AICoach`** (`ai_coach.py`): container Docker sobe em thread background. Ao detectar mudança de volta, enfileira análise da volta anterior.

- **`VoiceOutput`** (`voice_output.py`): TTS isolado. Recebe strings via `speak()` e fala via Piper.

- **`RealtimeMonitor`** (`realtime_monitor.py`): recebe cada pacote a 20Hz, detecta condições e chama `voice.speak()` quando necessário. Só roda se `ai_realtime_enabled = true`.

- **`SettingsPanel`**: painel flutuante com checkboxes. Ao mudar idioma ou ativar/desativar voz, recria `VoiceOutput` e `RealtimeMonitor` automaticamente.

**`_on_settings_changed`:** faz **merge** das novas configurações com as existentes (não substitui) para preservar chaves como `voice_thresholds` que o painel não gerencia.

**Configuração (`settings.json`):**
```json
{
  "gmeter":              true,
  "tyres":               true,
  "sectors":             true,
  "slip":                true,
  "trace":               true,
  "position":            true,
  "mode":                "full",
  "voice_enabled":       true,
  "voice_lang":          "pt-BR",
  "ai_realtime_enabled": true
}
```

**Shutdown:** `_quit()` para o container Docker em thread não-daemon com `join(timeout=8)` antes de chamar `QApplication.quit()`. Isso garante que o Docker para mesmo com a UI fechando.

---

### `overlay.py` — O HUD

**O que faz:** Janela Qt transparente, frameless, always-on-top. Exibida sobre o jogo. Suporta arrastar em modo edit.

**Módulos do HUD:**

#### Modo Full (1366×96px)
| Módulo | Conteúdo |
|---|---|
| `LeftModule` | 4 pneus (FL FR RL RR): temperatura core + pressão PSI. Cor: azul→verde→laranja→vermelho |
| `CenterModule` | Marcha, velocidade, RPM (barra gradiente), acelerador/freio, G-meter 2D |
| `RightModule` | Tempos, grade de setores, posição, gap |
| `SlipIndicator` | Barra U/O: understeer (azul) / oversteer (vermelho) via yaw rate |
| `PedalTrace` | Histórico 5s de acelerador e freio |

#### Modo Compact (480×96px)
Versão reduzida: média de temperatura, marcha+vel+rpm, pedais, tempos.

---

### `race_logger.py` — O Gravador SQLite

**O que faz:** Cria `.db` SQLite por sessão. Grava em batch (commit a cada 20 pacotes).

**Organização:**
```
logs/
  _pending/           ← antes de saber carro/pista
  {pista}/{carro}/
    20260630_224050.db
  sessao_*.db         ← legado
```

**Tabelas:**

#### `session`
```sql
started_at TEXT, car TEXT, track TEXT
```

#### `telemetry` — 64 colunas

| Grupo | Colunas | Descrição |
|---|---|---|
| Base (16) | lap, spline, time_ms, speed, rpm, gear, throttle, brake, clutch, steer, g_lat, g_long, lap_valid, coord_x/y/z | Telemetria clássica + coordenadas XYZ |
| Carga roda (4) | wl_fl/fr/rl/rr | Carga em cada roda (N) |
| Suspensão (6) | susp_fl/fr/rl/rr, ride_f, ride_r | Compressão de mola, altura frente/trás |
| CG + Dinâmica (5) | cg_h, yaw_rate, slip_fl/fr/rl/rr | Altura CG, yaw rate, slip ratio |
| Pressão pneu (4) | press_fl/fr/rl/rr | PSI por roda |
| Desgaste pneu (4) | wear_fl/fr/rl/rr | 0.0 novo → 1.0 destruído |
| Temp inner (4) | ti_fl/fr/rl/rr | °C temperatura interna |
| Temp outer (4) | to_fl/fr/rl/rr | °C temperatura externa |
| Sujeira pneu (4) | dirty_fl/fr/rl/rr | Nível de grão/sujeira |
| Freios (5) | bkt_fl/fr/rl/rr, brake_bias | °C temperatura por disco, viés |
| Motor/Aero (2) | turbo, fuel | Pressão turbo, combustível (L) |
| Ambiente (5) | wind_spd, wind_dir, surf_grip, air_temp, road_temp | Condições de pista/clima |

#### `ai_insights`
```sql
lap INTEGER, created_at TEXT, model TEXT, insight TEXT
```

---

### `analyzer.py` — A API REST

**Stack:** FastAPI + Uvicorn porta 8765. Serve frontend estático em `/static`.

**Endpoints:**

| Método | Rota | Descrição |
|---|---|---|
| GET | `/` | Frontend principal (`index.html`) |
| GET | `/report` | Relatório imprimível (`lap_report.html`) |
| GET | `/api/tracks` | Lista pistas disponíveis |
| GET | `/api/cars?track=` | Lista carros da pista |
| GET | `/api/sessions?track=&car=` | Lista sessões |
| GET | `/api/laps?session=` | Voltas com tempos e delta |
| GET | `/api/channels?session=&lap=` | Canais de telemetria base |
| GET | `/api/track_map?session=&lap=` | Coordenadas XYZ para mapa |
| GET | `/api/compare?session=&ref=&comp=` | Comparação interpolada de voltas |
| GET | `/api/physics?session=&lap=` | Canais de física expandidos |
| GET | `/api/ai/status` | Status do container Docker |
| GET | `/api/ai/insights?session=&lap=` | Insights salvos no DB |
| POST | `/api/ai/analyze?session=&lap=` | Dispara análise síncrona (~10-30s) |

**Formato de sessão ID:**
- Novo: `spa_Player/ks_audi_r8_lms_2016/20260630_224050`
- Legado: `sessao_20260625_211447`

---

### `ai_coach.py` — O Coach de IA

**O que faz:** Gerencia container Docker isolado do Ollama e analisa telemetria por volta.

**Container Docker:**
```
nome:   racecoach_ollama
porta:  11435  (isolado — não conflita com outros Ollamas)
volume: racecoach_ollama_data  (modelos persistem entre sessões)
```

**Lógica de GPU (ordem de tentativa):**
1. Verifica se `/dev/dri/renderD128` existe
2. Se sim: sobe `intelanalytics/ipex-llm-inference-cpp-xpu:latest` com:
   - `OLLAMA_INTEL_GPU=true`, `SYCL_DEVICE_FILTER=level_zero:gpu`
   - `ZES_ENABLE_SYSMAN=1`, `ZE_AFFINITY_MASK=0`, `OLLAMA_NUM_GPU=999`
   - `--device /dev/dri/renderD128`, `--group-add render`, `--group-add video`
   - Comando: `cd /root && init-ollama && ./ollama serve`
3. Se falhar ou não tiver DRI: sobe `ollama/ollama` em CPU (funciona em qualquer máquina)

**Por que IPEX-LLM:** imagem da Intel com suporte nativo a Arc via Level Zero/SYCL. Testado e funcionando na Intel Arc B580 (12GB). Referência de configuração: projeto BOOT_DE_SINAIS no mesmo sistema.

**Modelo:** `qwen2.5:3b`
- ~1.9 GB VRAM em Q4_K_M
- Bom raciocínio para o tamanho, suporta LoRA fine-tuning
- Download automático na primeira execução

**Fluxo de análise:**
```
1. queue_lap(db_path, lap)       ← chamado pelo launcher ao fim de cada volta
2. worker thread lê da queue
3. _compute_stats(db_path, lap)  ← agrega SQLite → stats dict
4. _build_prompt(stats)          ← monta texto contextualizado
5. _call_ollama(prompt)          ← POST /api/generate, timeout 90s
6. Salva em ai_insights
```

**Estatísticas por volta para o prompt:**
- Velocidade avg/máx/mín, G-force máx lat/lon
- Throttle/freio médio
- Temp pneu inner/outer por roda (média)
- Pressão pneus (média), temp freios (máximo)
- Brake bias, yaw rate máximo, slip ratio máx dianteiro e traseiro
- Transferência de peso lateral e longitudinal máxima (N)
- Surface grip, vento, temp ar/pista, combustível médio

**System prompt:** coach GT3 em português, máx 180 palavras, estrutura Pilotagem + Setup, cita valores específicos.

**Shutdown seguro:** `docker stop --time 5` garante que o container para em no máximo 5s.

---

### `voice_output.py` — O Sistema de Voz

**O que faz:** TTS isolado via pipeline `piper-tts → aplay`. Recebe strings via `speak()` e processa em thread separada. Thread-safe.

**Idiomas suportados:**
| Idioma | Modelo | Comando | Qualidade |
|---|---|---|---|
| PT-BR | `pt_BR-faber-medium.onnx` | `piper-tts --model ... --output-raw \| aplay` | Alta — voz natural |
| EN-US | `en_US-amy-medium.onnx`   | idem | Alta — voz natural |

**Paths de busca para os modelos (ordem):**
1. Caminho explícito em `settings.json` (`voice_model`)
2. `~/.local/share/racecoach/voices/{model_name}`
3. `./voices/{model_name}`
4. `/usr/share/piper-voices/{model_name}` (flat)
5. `/usr/share/piper-voices/{lang_subdir}/{model_name}` (estrutura AUR)

**Fallback:** `espeak-ng` se Piper não estiver disponível ou modelo não encontrado.

**Comandos aceitos:** `piper` ou `piper-tts` (detectado automaticamente via `shutil.which`).

**Fila:** `Queue(maxsize=4)`. Se cheia, descarta a mensagem mais antiga.

**`priority=True`:** limpa a fila antes de enfileirar (interrompe pending — usado para alertas críticos).

**Instalação (Arch/CachyOS):**
```bash
yay -S piper-tts piper-voices-pt-br piper-voices-en-us
```

---

### `realtime_monitor.py` — O Monitor em Tempo Real

**O que faz:** Recebe cada pacote UDP (~20Hz) e verifica thresholds. Chama callbacks quando algo precisa ser comunicado. Completamente isolado — não sabe nada sobre voz, AI ou UI.

**Verificações:**

| Categoria | Condição | Tipo |
|---|---|---|
| Tyre hot crítico | temp avg inner+outer ≥ 108°C | Prioridade |
| Tyre hot aviso | ≥ 98°C | Normal |
| Tyre cooling | temp voltou abaixo de 93°C | Positivo |
| Tyre frio | temp < 55°C | Normal |
| Tyre aquecido | saiu do frio | Positivo |
| Pressão baixa | PSI < 24.5 | Normal |
| Pressão alta | PSI > 32.0 | Normal |
| Freio crítico | temp ≥ 800°C | Prioridade |
| Freio aviso | ≥ 620°C | Normal |
| Oversteer | yaw rate ≥ 0.75 rad/s por 5 frames (~250ms) | Prioridade |
| Slip traseiro | slip ratio ≥ 0.18 | Normal |
| Nova melhor volta | last_lap == best_lap e melhor que anterior | Positivo |
| Setor mais rápido | setor melhor que histórico | Positivo |

**Cooldowns por categoria** (evitam spam):
- Pneu temperatura: 50s
- Pneu pressão: 90s
- Freio: 40s
- Oversteer: 20s
- Slip: 20s
- Melhoras: 15s

**Bilíngue:** mensagens pré-escritas em PT-BR e EN-US no dict `_MSG`. Selecionado por índice (`self._li`) baseado em `settings["voice_lang"]`. Sem tradução em tempo real.

**Thresholds configuráveis** via `settings.json["voice_thresholds"]` — sobrescreve os defaults GT3.

**Quando recriado:** toda vez que `voice_lang` ou `voice_enabled` muda nas settings (instanciado novamente pelo launcher com as novas configurações).

---

### `log_setup.py` — O Sistema de Logging

**O que faz:** Configuração central de logging para todos os módulos do projeto.

**Log file:** `~/.local/share/racecoach/racecoach.log`
- Rotativo: 2MB por arquivo, 3 backups (~6MB total)
- Encoding: UTF-8
- Formato: `2026-06-30 22:40:50 [racecoach.AICoach] INFO    mensagem`

**Níveis:**
- **DEBUG** — ruído baixo (troca de volta, status de pull do modelo)
- **INFO** — eventos normais (sessão iniciada, AI pronto, voz carregada)
- **WARNING** — degradações (sem GPU, modelo não encontrado, piper sem modelo)
- **ERROR** — falhas reais (container não sobe, erro de análise, TTS falhou)

**Console:** mostra apenas INFO+. Arquivo grava tudo (DEBUG+).

**Uso em qualquer módulo:**
```python
from log_setup import get_logger
log = get_logger("NomeDoModulo")
log.info("Container iniciado.")
log.error("Falha: %s", erro)
```

**Monitorar ao vivo:**
```bash
tail -f ~/.local/share/racecoach/racecoach.log
# Só erros e warnings:
tail -f ~/.local/share/racecoach/racecoach.log | grep -E "ERROR|WARNING"
```

---

### `analyzer_static/lap_report.html` — Relatório Imprimível

**O que faz:** Página standalone acessível em `http://localhost:8765/report?session=...&lap=N`. Mostra todos os dados de uma volta em formato tabular, otimizado para impressão em PDF.

**Como acessar:** No Analyzer, após selecionar sessão e volta, copiar a URL e trocar `/` por `/report`. Ou acessar diretamente:
```
http://localhost:8765/report?session=spa_Player/ks_audi_r8_lms_2016/20260630_224050&lap=1
```

**Conteúdo:**
- Cabeçalho: carro, pista, data, volta, tempo
- Velocidade, G-forces (min/max/avg)
- Entradas do piloto: throttle, brake, clutch, steer, brake bias
- Temperatura dos pneus: inner/outer avg e max por roda
- Pressão e desgaste por roda
- Temperatura dos freios: avg e max por roda
- Slip ratio por roda
- Carga nas rodas e transferência de peso (lateral e longitudinal)
- Suspensão e ride height (min/max/avg)
- Motor: turbo, combustível
- Ambiente: temp ar/pista, aderência, vento
- Insight completo do AI Coach (se disponível)

**Imprimir como PDF:** `Ctrl+P` → Salvar como PDF → A4, retrato.

**Uso recomendado:** enviar o PDF para Gemini/Claude para análise aprofundada ou para montar o dataset de LoRA.

---

### `mock_sender.py` — Sender Simulado

Simula o sender do AC com física sintética. Envia no mesmo formato UDP na porta 9001. Para testar sem o jogo aberto.

**Limitação:** não emite os campos novos de física (`sm_wheel_load`, `sm_wind_speed`, etc.) — precisa de atualização.

---

### `data_logger.py` / `main.py` — Legado (não usar)

Versões antigas mantidas por referência histórica. Não integradas ao sistema atual.

---

## Sistema de Voz — Fluxo Completo

```
RealtimeMonitor.check(pacote UDP)
    │
    ├── threshold atingido?
    │       └── sim → _say("tyre_hot_crit", roda="FL", temp=112)
    │               → _MSG["tyre_hot_crit"][self._li].format(...)
    │               → "Warning, front left tyre at critical temperature, 112 degrees."
    │
    └── VoiceOutput.speak(texto, priority=True/False)
            │
            ├── priority → limpa fila primeiro
            └── Queue.put_nowait(texto)
                    │
                    └── worker thread
                            │
                            ├── piper-tts --model amy.onnx --output-raw
                            │   | aplay -r 22050 -f S16_LE -t raw -
                            │
                            └── fallback: espeak-ng -v en-us
```

---

## LoRA — Plano Futuro

**Modelo base:** `qwen2.5:3b` (suporta LoRA via `unsloth`/`peft`).

**Dataset:** cada sessão grava insights na tabela `ai_insights`. Com o tempo, os pares `(stats_da_volta → análise)` formam o dataset de treinamento. O relatório imprimível (`/report`) facilita exportar dados para montar o dataset.

**Processo de treino:**
1. Exportar `ai_insights` de todas as sessões + stats correspondentes do SQLite
2. Montar pares `{"input": prompt_com_stats, "output": insight_corrigido}`
3. Fine-tune com `unsloth` (Qwen2.5-3B no formato HuggingFace)
4. Converter para GGUF
5. Substituir no volume `racecoach_ollama_data`

**Meta:** modelo com análises equivalentes a um engenheiro GT3 experiente, personalizado para o estilo do piloto.

---

## Pendências Conhecidas

- [ ] `mock_sender.py` não emite os campos novos de física — precisar atualizar para testes offline
- [ ] Painel de física no frontend (`/api/physics` existe mas sem visualização em `index.html`)
- [ ] Delta time em tempo real no HUD vs melhor volta
- [ ] LoRA training pipeline
- [ ] `SPageFileStatic` não expõe `maxFuel`, `maxRpm`, `playerName`, `trackSplineLength`

---

## Como Rodar

### Modo Normal (com jogo)
```bash
./racecoach.sh   # ou: python launcher.py
# Launcher abre o AC automaticamente via Steam
```

### Modo Teste (sem jogo)
```bash
python mock_sender.py   # terminal 1 — simula o jogo
python launcher.py      # terminal 2
```

### Analyzer isolado
```bash
python analyzer.py
# http://localhost:8765
```

### Relatório de volta imprimível
```
http://localhost:8765/report?session=PISTA/CARRO/TIMESTAMP&lap=N
Ctrl+P → Salvar como PDF
```

### Monitorar logs
```bash
tail -f ~/.local/share/racecoach/racecoach.log
```

---

## Dependências

**Python (venv em `raceCoach/`):**
- `PySide6` — UI do launcher e HUD
- `fastapi` + `uvicorn` — servidor do analyzer
- `numpy` — interpolação na comparação de voltas
- `psutil` — detecção do processo AC
- `requests` — chamadas à API do Ollama

**Sistema (Arch/CachyOS):**
```bash
yay -S piper-tts piper-voices-pt-br piper-voices-en-us
```
- `piper-tts` — TTS neural offline (instala como `piper-tts`)
- `piper-voices-pt-br` — modelo Faber medium (PT-BR)
- `piper-voices-en-us` — modelo Amy medium (EN-US)
- `espeak-ng` — fallback TTS (`sudo pacman -S espeak-ng`)

**Docker:**
- `intelanalytics/ipex-llm-inference-cpp-xpu:latest` — Ollama com suporte Intel Arc (baixado automaticamente)
- `ollama/ollama` — fallback CPU (baixado automaticamente)
- Volume: `racecoach_ollama_data` (criado automaticamente)

**Outros:**
- `gpu-screen-recorder` — gravação de vídeo por volta
- Wine/Proton — para rodar o AC no Linux
- Docker daemon rodando

---

## Configuração Testada

- **OS:** CachyOS (Arch Linux)
- **GPU:** Intel Arc B580 12GB
- **Jogo:** Assetto Corsa via Steam/Proton
- **Carro testado:** `ks_audi_r8_lms_2016` (Audi R8 LMS 2016, GT3)
- **Pista testada:** Spa-Francorchamps (`spa_Player`)
- **Modelo AI:** `qwen2.5:3b` na Arc B580 via IPEX-LLM
- **Voz:** Amy (EN-US) via `piper-tts`
