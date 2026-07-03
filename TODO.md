# RaceCoach — Pendências

## Feito hoje (22/06)
- [x] Grade de setores 3×3: V.atual / V.anterior / V.2atrás × S1/S2/S3
- [x] Histórico de voltas rastreado no RaceCoach.py (lap_history, h1_s1..h2_s3)
- [x] Melhor tempo geral entre todos os carros (best_overall_ms)
- [x] HUD com largura de tela cheia
- [x] G-meter (grip position) no módulo central
- [x] RPM abaixo da marcha, velocidade maior/branca

## Feito (25/06)
- [x] HUD reduzido para **70px de altura** (compactação completa do layout)
- [x] **PositionModule** — P3/8, gap ao carro à frente (↑1.4s, verde) e atrás (↓2.7s, vermelho)
- [x] Pneus em linha horizontal (FL FR RL RR) em vez de grid 2×2
- [x] Marcha e velocidade lado a lado em vez de empilhados
- [x] Gap calculado em RaceCoach.py via spline normalizada de todos os carros
- [x] mock_sender.py atualizado com gap simulado e posição variável
- [x] Setores ocultos por padrão (habilitam expandindo o HUD manualmente)
- [x] **Modo compacto** (480×70px): avg temp pneus + marcha/vel/rpm com pedais nas laterais + tempos
- [x] **Modo full** (1366×70px): layout completo com position, pneus 4x, tempos, G-meter opcional
- [x] Alternância compact/full via checkbox no painel de configurações do launcher
- [x] G-meter vira checkbox no painel (já era, agora rotulado como "G-meter (modo full)")

---

## Para amanhã

### 1. Painel de Configurações no Launcher
- Botão "Configurações ▾" que expande um painel abaixo dos botões principais
- `QCheckBox` para cada feature toggleável:
  - [ ] G-meter (ligado/desligado)
  - [ ] Módulo de pneus (mostrar/ocultar)
  - [ ] Setor anterior / 2 atrás (mostrar/ocultar)
  - [ ] (mais no futuro)
- Salvar preferências em `settings.json` na pasta do projeto
- HUD precisa de `apply_settings(dict)` que mostra/oculta widgets conforme o dict
- Launcher emite sinal para HUD quando checkbox muda

### 2. JSON Rolling Save (buffer de telemetria)
- No `launcher.py`, no método `_on_data(d)`:
  - Manter `deque(maxlen=100)` com os últimos 100 pacotes
  - A cada pacote, adicionar ao deque
  - Salvar em `telemetry_buffer.json` a cada ~2 segundos (usar QTimer)
- Formato: lista de dicts `[{timestamp, speed, gear, rpm, ...}, ...]`
- Útil para análise futura no Hubby/Motec

### 3. Melhorar Delta Time
- Delta atual compara tempo de volta inteiro vs melhor volta
- Melhorar: comparar parcial da volta atual vs pace da melhor volta no mesmo ponto da pista (spline)
  - Requer guardar `{spline_pos: elapsed_ms}` da melhor volta
  - Interpolação para obter referência no ponto atual

### 4. Barra de tarefas (taskbar)
- Launcher ainda aparece na taskbar
- Tentamos `Qt.Tool` (fechava sozinho no KDE sem parent)
- Tentamos `xprop _NET_WM_STATE_SKIP_TASKBAR` — não funcionou
- Próxima tentativa: `QSystemTrayIcon` + esconder janela ao minimizar
  - Ícone na bandeja do sistema, clique restaura o launcher
  - Isso elimina completamente da taskbar E do Alt+Tab

### 5. Altura do HUD
- Atualmente 90px — ok para HD
- Verificar se a grade de setores está visível com essa altura
- Se necessário, aumentar para 110-120px

### 6. acpmf_static — dados estáticos da sessão (DOCUMENTACAO_SESSAO_22_06_2026.txt §8)
- Criar `SPageFileStatic` struct no RaceCoach.py (ainda não existe)
- Campos importantes: `carModel`, `track`, `maxFuel`, `maxRpm`, `trackSPlineLength`, `sectorCount`, `playerName`
- Enviar via UDP na inicialização (só muda entre sessões, não a cada frame)
- Usar `trackSPlineLength` para converter `spline` (0-1) em metros reais

### 7. carCoordinates — trajetória da volta
- Campo `graphics.carCoordinates` (float*3) = XYZ do carro no espaço da pista
- Gravar por volta e visualizar depois como mapa de trajetória
- Base para comparar linha de pilotagem entre voltas

### 8. Campos médio valor ainda pendentes (§8 da doc)
- `LapInvalidated`, `SlipAngle`, `SlipRatio`, `Load` (carga nas rodas)
- `session` (prática=0/quali=1/corrida=2), `flags` (bandeiras de pista)
- `surfaceGrip`, `pitLimiterOn`, `numberOfTyresOut`, `windSpeed`, `camberDeg`

### 9. Teste de corrida com setores
- Verificar se h1_s1/h1_s2/h1_s3 chegam corretamente no UDP
- Verificar se a célula "em progresso" (●) aparece no setor certo
- Verificar rotação das voltas na grade

---

## Arquitetura atual

```
AC (Wine)
  └── apps/python/RaceCoach/RaceCoach.py
        ├── acsys.CS → dados do carro
        ├── SharedMemReader → mmap acpmf_physics / acpmf_graphics
        ├── Rastreia setores + histórico de voltas
        └── UDP 127.0.0.1:9001 @ 20Hz

Linux
  └── launcher.py  (Qt Window)
        ├── UDPReceiver thread → recebe pacotes
        ├── Detecta processo AC (psutil)
        ├── Auto-launch AC via /usr/bin/steam
        └── Cria/mostra HUD quando sessão ativa

  └── overlay.py  (Qt Window transparente, always-on-top)
        ├── LeftModule   → pneus (temp core + pressão)
        ├── CenterModule → marcha / velocidade / RPM / pedais / G-meter
        └── RightModule  → tempos + grade de setores 3×3
```

## Campos UDP disponíveis (confirmados)
speed, gear, rpm, throttle, brake, clutch, steer, spline, turbo, accel_g,
velocity, tyre_temp_core, tyre_slip, suspension, last_lap_ms, best_lap_ms,
lap_count, position, rt_position, cars,
sm_fuel, sm_brake_temp, sm_tyre_pressure, sm_tyre_temp_inner/middle/outer,
sm_tyre_wear, sm_heading, sm_pitch, sm_roll, sm_air_temp, sm_road_temp,
sm_brake_bias, sm_abs, sm_tc, sm_drs, sm_car_damage, sm_tyre_compound,
sm_is_in_pit, sm_is_in_pit_lane, sm_session_time_left, sm_distance_traveled,
sm_current_time_ms, sm_last_time_ms, sm_best_time_ms, sm_sector_index,
sm_last_sector_ms,
s1_ms, s2_ms, s3_ms (volta atual),
h1_s1, h1_s2, h1_s3 (volta anterior),
h2_s1, h2_s2, h2_s3 (2 voltas atrás),
best_overall_ms (melhor entre todos os carros)
