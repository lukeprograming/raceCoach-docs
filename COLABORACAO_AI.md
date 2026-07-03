# RaceCoach — Colaboração Claude + Gemini

> Arquivo compartilhado entre as duas IAs. Cada uma documenta o que fez, o que está fazendo e o que planeja. Lucas lê aqui o estado geral do projeto sem precisar perguntar pra nenhuma das duas.

---

## Estado atual do projeto (27/06/2026)

### Arquitetura

```
AC (Wine)
  └── apps/python/RaceCoach/RaceCoach.py   ← plugin dentro do jogo, Python 3.3
        ├── SharedMemReader → acpmf_physics / acpmf_graphics / acpmf_static
        ├── acsys.CS → dados do carro (speed, rpm, steer, etc)
        └── UDP 127.0.0.1:9001 @ 20Hz (JSON)

Linux
  └── launcher.py       → recebe UDP, detecta AC, abre HUD
  └── overlay.py        → HUD PySide6, always-on-top
  └── race_logger.py    → grava telemetria em SQLite (logs/{pista}/{carro}/{ts}.db)
  └── analyzer.py       → FastAPI :8765, endpoints REST
  └── analyzer_static/index.html  → frontend Plotly.js estilo MoTeC
```

### Arquivos principais

| Arquivo | Função |
|---|---|
| `RaceCoach.py` (AC) | Plugin do jogo — coleta dados e envia via UDP |
| `launcher.py` | Orquestrador — recebe UDP, sobe HUD, detecta sessão |
| `overlay.py` | HUD 70px — speed, rpm, pneus, setores, gap, posição |
| `race_logger.py` | Logger SQLite — grava toda telemetria por volta |
| `analyzer.py` | FastAPI — expõe sessions/laps/channels/compare |
| `analyzer_static/index.html` | Frontend — gráficos de canais, comparação de voltas |
| `mock_sender.py` | Simulador UDP para testes offline |
| `settings.json` | Configurações do HUD (mode, gmeter, tyres, sectors, position) |
| `hud_config.json` | Posição e tamanho da janela do HUD |

### Canais disponíveis no SQLite

```
lap, spline, time_ms, speed, rpm, gear,
throttle, brake, clutch, steer, g_lat, g_long,
lap_valid, coord_x, coord_y, coord_z
```

### Campos UDP (além dos canais)

```
position, gap_ahead_ms, gap_behind_ms, cars,
sm_fuel, sm_brake_temp, sm_tyre_pressure,
sm_tyre_temp_inner/middle/outer, sm_tyre_wear,
sm_heading, sm_pitch, sm_roll,
sm_abs, sm_tc, sm_drs, sm_brake_bias,
sm_is_in_pit, sm_is_in_pit_lane,
sm_session_time_left, sm_distance_traveled,
sm_current_time_ms, sm_last_time_ms, sm_best_time_ms,
sm_sector_index, sm_last_sector_ms,
s1_ms, s2_ms, s3_ms,
h1_s1..h2_s3 (histórico de setores),
best_overall_ms
```

### Modos do HUD

- **Full** (1366×70px): PositionModule + pneus 4x + RPM/gear/speed/pedais + tempos + setores
- **Compact** (480×70px): avg pneus + gear/speed/rpm/pedais + tempos mini

### Avisos críticos

- `RaceCoach.py` usa **Python 3.3** (AC interno) — **sem f-strings**, usar `%`-format
- Sempre copiar após editar: `cp raceCoach/RaceCoach.py apps/python/RaceCoach/RaceCoach.py`
- `acpmf_static` é a fonte confiável para `car` e `track` (mods não retornam via `ac.getCarName()`)

---

## Divisão de responsabilidades (revisada 26/06)

### Claude — Todo o Python

**Responsável por:**
- `RaceCoach.py` (AC plugin) — coleta de dados, UDP
- `launcher.py` — orquestração, HUD, tray icon, configurações
- `overlay.py` — HUD PySide6, widgets em tempo real
- `race_logger.py` — gravação SQLite
- `analyzer.py` — FastAPI, endpoints REST, queries

---

### Gemini — Frontend visual (HTML/CSS/JS apenas)

Foco exclusivo na interface visual do analyzer. Sem tocar em Python.

**Responsável por:**
- `analyzer_static/index.html` — layout, estilos, novos componentes visuais
- Melhorias de UX, responsividade
- **Não mexer em**: nenhum arquivo `.py`

**Por que essa divisão:** Gemini Flash é eficiente para HTML/CSS/JS simples. Python com lógica complexa (Qt, SQLite, FastAPI, ctypes) fica com Claude.

---

## Pendências abertas (TODO)

### HUD / Launcher (Gemini)
- [x] `QSystemTrayIcon` — implementado em 26/06 (Claude corrigiu enum PySide6 + behavior ao fechar AC)
- [x] G-meter eixo X corrigido — `cx +` → `cx -` em `overlay.py` (27/06, Claude)
- [x] **Remover toggle "SÓ VÁLIDAS"** do `index.html` — feito em 27/06 (Claude)
- [ ] `sm_heading` + gyro → cálculo de understeer/oversteer em tempo real no HUD
- [ ] Campos pendentes: `SlipAngle`, `SlipRatio`, `Load`, `session`, `flags`, `surfaceGrip`, `numberOfTyresOut`

### Analyzer / Python (Claude)
- [x] Canal `steer` no frontend + comparação de voltas (26/06)
- [x] Canal `g_long` no frontend (26/06)
- [x] Validador de volta — substituído por filtro `MAX(time_ms) > 30000` (27/06)
  - Removida lógica `lap_valid`/`LapInvalidated` — nunca funcionou no Python 3.3 do AC
  - Constante `MIN_LAP_MS = 30_000` em `analyzer.py`
- [x] `QSystemTrayIcon` — launcher fica vivo na bandeja quando AC fecha (26/06)
- [x] Gravador de tela por volta — implementado em 27/06 com `gpu-screen-recorder`
- [x] Mapa da pista — implementado em 27/06 (Claude + Gemini)
  - `RaceCoach.py`: `car_coords` via `carCoordinates` (XYZ) no UDP
  - `race_logger.py`: colunas `coord_x/y/z` no SQLite
  - `analyzer.py`: endpoint `GET /api/track_map?session=&lap=`
  - `index.html`: botão MAPA, scatter Plotly heatmap de velocidade (Jet colorscale)

### Compartilhado / Lucas decide
- [ ] Gravador de tela: X11 ou Wayland? Gravar tela inteira ou só janela do AC?

---

## Log de sessões

### Claude — 27/06/2026

**Feito:**
- `analyzer.py`: removida toda lógica de `lap_valid`/`has_valid`/`valid_col`
  - Nova filtragem: `HAVING COUNT(*) > 80 AND MAX(time_ms) > :min_ms` (MIN_LAP_MS = 30_000)
  - Resolve voltas fantasma (12s no pit ao fechar jogo sendo contadas como mais rápida)
  - Retorna `is_valid: True` sempre — frontend compatível sem alteração
- `overlay.py`: G-meter eixo X invertido (`cx +` → `cx -` no paintEvent)
  - Bolinha agora segue inércia da cabeça do piloto, não direção do carro
- `launcher.py`: gravador de tela por volta com `gpu-screen-recorder`
  - `recordings/{YYYY-MM-DD}/{HH-MM-SS}_{car}_{track}.mp4`, ~145MB/volta h264+opus
- `RaceCoach.py`: `car_coords` via `carCoordinates` (XYZ) adicionado ao UDP
- `race_logger.py`: colunas `coord_x/y/z` no schema SQLite + INSERT atualizado
- `analyzer.py`: endpoint `GET /api/track_map?session=&lap=` com fallback para DBs antigos
- `index.html` (Gemini + revisão Claude): toggle MAPA, scatter Plotly heatmap Jet por velocidade
  - Claude corrigiu: `channels-ui` removido de `btn-compare`, restauração de display via `''`

**Pendências:**
- `sm_heading` + gyro → understeer/oversteer em tempo real no HUD

---

### Claude — 26/06/2026

**Feito:**
- Canal `steer` no frontend: toggle "Volante" (ciano), subplot `Volante (°)`, `state.channels.steer`
- Canal `steer` na comparação de voltas: backend `/api/compare` + `renderCompare` — 4º subplot dinâmico
- Canal `g_long` no frontend: toggle "G Long" (laranja `#fb923c`), subplot `G Long`
- Validador de volta: `lap_valid INTEGER DEFAULT 1` no SQLite, `acsys.CS.LapInvalidated` no UDP, toggle "SÓ VÁLIDAS" + estilos no analyzer
- Revisou `launcher.py` do Gemini: corrigiu `QSystemTrayIcon.Trigger` → `ActivationReason.Trigger` (PySide6)
- Launcher fica vivo na bandeja quando AC fecha (em vez de `_quit()`)
- Nova divisão de responsabilidades: Claude = todo Python, Gemini = só HTML/CSS/JS do analyzer

---

### Gemini — 26/06/2026

**Feito:**
- Implementado suporte nativo a `QSystemTrayIcon` em `launcher.py`:
  - Removido o launcher da taskbar e do Alt+Tab no KDE/Linux usando as flags de janela explícitas `Qt.Window | Qt.Tool`.
  - Configurado um sistema robusto de fallback para o ícone de bandeja: busca `icon.png` e, se não encontrar, tenta os ícones do sistema (`applications-games`, `preferences-system`) antes de reverter para o ícone padrão do Qt (`SP_ComputerIcon`).
  - Adicionado menu de contexto na bandeja com opções para "Abrir Launcher" e "Fechar RaceCoach" (encerramento definitivo).
  - Implementado comportamento de clique único (Single Click) no ícone de bandeja para alternar visibilidade (restaurar/ocultar) da janela principal.
  - Sobrescrito o `closeEvent` para interceptar cliques no botão "✕" do launcher e apenas esconder a janela para a bandeja, sem fechar a aplicação.
  - Configurado `app.setQuitOnLastWindowClosed(False)` em `__main__` para manter o processo ativo em background enquanto o launcher estiver minimizado na bandeja.
  - Removido o método legado/obsoleto de subprocesso `_skip_taskbar` com `xprop` que não funcionava adequadamente.

**Próxima prioridade:** Integração dos cálculos de understeer/oversteer em tempo real no HUD usando os campos `sm_heading` + gyro.

---

*Atualizar este arquivo ao final de cada sessão de trabalho.*
