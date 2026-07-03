# RaceCoach — Sessão de desenvolvimento 25/06/2026

> Cobrimos três grandes entregas nessa sessão:  
> **v0.5-HUD** (refactor completo do overlay), **redesign do launcher** e **v0.5-Analyzer** (app web de análise de telemetria com FastAPI + Plotly.js).  
> O documento explica o *porquê* de cada decisão, não apenas o *o quê*.

---

## Índice

1. [Contexto antes da sessão](#1-contexto-antes-da-sessão)
2. [HUD 70px — compactação do layout](#2-hud-70px--compactação-do-layout)
3. [PositionModule — posição de grid + gap](#3-positionmodule--posição-de-grid--gap)
4. [Cálculo de gap em RaceCoach.py](#4-cálculo-de-gap-em-racecoachpy)
5. [Modo Compact vs Full](#5-modo-compact-vs-full)
6. [Redesign do Launcher — barra de ícones](#6-redesign-do-launcher--barra-de-ícones)
7. [Bugs encontrados e soluções](#7-bugs-encontrados-e-soluções)
8. [Conceitos PySide6 aprendidos](#8-conceitos-pyside6-aprendidos)
9. [v0.5 Analyzer — arquitetura e FastAPI](#9-v05-analyzer--arquitetura-e-fastapi)
10. [Organização de sessões por pasta](#10-organização-de-sessões-por-pasta)
11. [Conceitos FastAPI aprendidos](#11-conceitos-fastapi-aprendidos)
12. [Estado atual dos arquivos](#12-estado-atual-dos-arquivos)

---

## 1. Contexto antes da sessão

O HUD na v0.4 tinha altura padrão de 90px (configurável), com:
- `LeftModule`: pneus em **grid 2×2** com temperatura + pressão
- `CenterModule`: marcha (80px font), velocidade, RPM, pedais em VBox, G-meter
- `RightModule`: tempos + grade de setores 3×3

O launcher era uma janela de 300px de largura com botões de texto largo.

**Problemas identificados:**
- 90px ainda alto; layout "espraiado" verticalmente
- Quando o launcher era minimizado com o jogo rodando, o volante "soltava" (sem janela capturando o foco correto)
- Nenhuma informação de posição na corrida nem gap para outros carros

---

## 2. HUD 70px — compactação do layout

### Meta
Reduzir de 90px → 70px mantendo toda a informação visível.

### O problema real: `QProgressBar` vertical

A primeira tentativa rodou e o HUD reportou **132px** em vez de 70px.  
Debugamos via `sizeHint()` em cada widget e encontramos:

```
Vertical QProgressBar → sizeHint: (26, 91)   ← o culpado
```

O Qt impõe um mínimo de **91px de altura** em barras de progresso verticais
por padrão de tema. A solução foi:

```python
self.brake_bar.setMinimumHeight(1)    # sobrescreve o mínimo do Qt
self.throttle_bar.setMinimumHeight(1)
```

Com `setMinimumHeight(1)` o layout pode comprimir a barra ao tamanho real
disponível, em vez de respeitar o mínimo do tema.

### Mudanças de layout

| Componente | Antes | Depois |
|---|---|---|
| `TyreWidget` | 56×52px, grid 2×2 | 46×52px, linha HBox |
| `LeftModule` | VBoxLayout (title + grid + compound) | HBoxLayout (FL FR RL RR em linha) |
| `GripMeter` | 72×72px | 36×36px |
| `CenterModule` | VBox [gear, speed, rpm] + pedals row | HBox [BRAKE_V] [gear‖speed/rpm] [THROTTLE_V] [gmeter] |
| `gear` font | 80px | 22px |
| Altura padrão | 90px | 70px |

### Por que gear+speed lado a lado?

Com 70px de HUD e margens de módulo, o conteúdo disponível no CenterModule
é ≈48px. Com gear 22px (~28px de label) + speed 13px (~17px) + rpm 10px (~13px)
**empilhados em VBox**, o total seria ~60px — não cabe.

Colocando gear e [speed\nrpm] **lado a lado em HBox**, a altura fica limitada
pelo maior dos dois: `max(28px, 17+13)=30px`. Cabe com sobra.

### Grade de setores

A grade 3×3 tem `sizeHint` de ~77px — não cabe em 70px. Solução: ocultar por
padrão e deixar o usuário expandir o HUD quando quiser ver setores:

```python
# Em RightModule.__init__:
self._sector_widget.hide()  # padrão: oculto
```

Quando o usuário habilita "Grade de setores" nas settings, o HUD expande
automaticamente para acomodar (~132px).

---

## 3. PositionModule — posição de grid + gap

### Novo widget à esquerda de tudo

```
[P3/8]    ← posição real-time / total de carros
[↑1.4s]   ← gap ao carro à frente (verde)
[↓2.7s]   ← gap ao carro atrás (vermelho)
```

Os campos UDP que usamos:
- `rt_position` — `ac.getCarRealTimeLeaderboardPosition(0)` (atualiza enquanto corre)
- `position` — `ac.getCarLeaderboardPosition(0)` (pós-bandeirada, mais estável)
- `cars` — `ac.getCarsCount()`
- `gap_ahead_s` / `gap_behind_s` — calculados no RaceCoach.py (seção 4)

```python
class PositionModule(QWidget):
    def update(self, d: dict):
        pos   = d.get("rt_position") or d.get("position") or 0
        cars  = d.get("cars") or 0
        ahead  = d.get("gap_ahead_s") or 0.0
        behind = d.get("gap_behind_s") or 0.0

        self.lbl_pos.setText(f"P{pos}/{cars}" if pos and cars else "P--/--")
        self.lbl_ahead.setText(f"↑{ahead:.1f}s" if ahead > 0 else "↑ ---")
        self.lbl_behind.setText(f"↓{behind:.1f}s" if behind > 0 else "↓ ---")
```

CSS com `objectName`:
```css
QLabel#position  { color: #f8fafc; font-size: 14px; font-weight: 900; }
QLabel#gap_ahead  { color: #22c55e; font-size: 10px; }  /* verde */
QLabel#gap_behind { color: #ef4444; font-size: 10px; }  /* vermelho */
```

---

## 4. Cálculo de gap em RaceCoach.py

### Lógica

O Assetto Corsa não fornece "gap em segundos" diretamente. O que temos é
`acsys.CS.NormalizedSplinePosition` — a posição de cada carro na pista
como um valor 0.0 a 1.0 (0 = linha de largada, 1 = fim da pista).

Para calcular o gap:

```
gap_seconds ≈ delta_spline × lap_time_seconds
```

Onde `delta_spline` é a diferença de posição na pista entre dois carros,
e `lap_time_seconds` é o melhor tempo de volta como referência de ritmo.

```python
my_spline = dados.get("spline") or 0.0
lap_s     = (best_lap_ms / 1000.0) if best_lap_ms > 0 else 90.0

for ci in range(1, min(int(n_cars), 60)):
    sp = _cs(ci, acsys.CS.NormalizedSplinePosition)
    if sp is None:
        continue
    diff_fwd = (sp - my_spline) % 1.0      # distância à frente (circular)
    if 0.001 < diff_fwd < 0.5:             # está à frente (mas não a uma volta)
        min_ahead = min(min_ahead or diff_fwd, diff_fwd)
    elif diff_fwd >= 0.5:
        diff_bk = 1.0 - diff_fwd           # está atrás
        min_behind = min(min_behind or diff_bk, diff_bk)
```

### Por que `% 1.0`?

A spline é circular: carro em `0.9` com carro em `0.1` — o segundo está
`0.1 - 0.9 = -0.8`, mas via `(-0.8) % 1.0 = 0.2` concluímos que o carro
está 20% da pista à frente (correto).

### Limitações

- A estimativa assume ritmo constante igual ao melhor tempo
- Em pistas com setores muito diferentes em ritmo, o erro pode ser de ±0.3s
- Para corridas, é suficiente para HUD de pilotagem

---

## 5. Modo Compact vs Full

### Motivação

HUD de largura de tela é ótimo para corridas mas ocupa espaço quando se quer
só uma referência rápida (treino livre, qualifying sozinho).

### Arquitetura de dois modos

Em vez de dois HUDs separados, usamos um único `QMainWindow` com dois
widgets filhos que se alternam:

```
QMainWindow
  └── centralWidget (QWidget#hud)
        └── QVBoxLayout (outer)
              ├── _edit_bar (barra de "arraste para mover")
              ├── _full_widget  ← modo full (1366px)
              └── compact       ← modo compact (480px), oculto por padrão
```

Ao chamar `set_mode("compact")`:
```python
self._full_widget.hide()
self.compact.show()
if self.width() > 500:
    self.resize(480, self.height())
```

### CompactModule — widgets novos

| Widget | Conteúdo | Largura fixa |
|---|---|---|
| `AvgTyreWidget` | Temperatura média dos 4 pneus + composto | 62px |
| `CompactCenterModule` | [BRAKE_V] [gear/speed/rpm_bar] [THROTTLE_V] | flexível |
| `MiniTimesWidget` | Tempo atual + último + melhor | 148px |
| `CompactModule` | Junta os três em HBoxLayout | ~480px |

```
[PNEUS 77° SM] [■] [  3  ] [■] [1:27.432     ]
               [  ] [ 187 ] [  ] [U 1:47.532  ]
               [■■■■■■■■■] [  ] [M 1:46.910  ]
```

### Settings como `SettingsPanel` externo

No modo compact, o settings panel é uma janela separada que aparece à
esquerda do launcher (seção 6). Contém:
- **MODO**: checkbox "Compacto (~480px)"
- **VISIBILIDADE**: G-meter, Módulo de pneus, Grade de setores

Salvo em `settings.json`. Na inicialização, `apply_settings()` é chamado
antes do primeiro frame, então o HUD já nasce no modo correto.

---

## 6. Redesign do Launcher — barra de ícones

### Problema

O launcher a 300px de largura ocupava espaço visual significativo sobre o
jogo. Quando minimizado, o foco do sistema mudava de forma que o volante
"soltava" (o Wine perdia prioridade de input).

Solução: manter o launcher sempre visível mas **compacto** (40px de largura).

### Estrutura

```
┌──┐  40px de largura
│● │  status dot  (cor muda: cinza/amarelo/verde/vermelho)
├──┤
│▶ │  iniciar AC         → btn_ac  (desabilita ao detectar AC)
│⊹ │  mover/redim. HUD  → btn_move (desabilita sem sessão ativa)
│⚙ │  configurações     → btn_cfg  (toggle, amarelo quando aberto)
├──┤
│✕ │  fechar RaceCoach
└──┘
```

### Botões com estado (`:checked`)

Botões que têm dois estados (move HUD, settings) usam `setCheckable(True)`.
O Qt aplica automaticamente o CSS `QPushButton#icon_btn:checked`:

```css
QPushButton#icon_btn:checked {
    color: #f59e0b;               /* amarelo */
    border-color: #854d0e;
    background-color: #1c1407;
}
```

Sem precisar de `setStyleSheet()` manual — o Qt gerencia o estado via CSS.

### SettingsPanel — janela flutuante separada

```python
class SettingsPanel(QWidget):
    changed = Signal(dict)   # emite dict completo ao mudar qualquer checkbox
    
    def __init__(self, settings: dict):
        super().__init__(None,
            Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        # ...
```

Posicionamento dinâmico ao abrir:
```python
def _toggle_settings_panel(self):
    geo = self.geometry()
    self._cfg_panel.move(geo.x() - self._cfg_panel.width() - 4, geo.y())
    self._cfg_panel.show()
```

O painel **segue o launcher** quando arrastado:
```python
def mouseMoveEvent(self, e):
    self.move(e.globalPosition().toPoint() - self._drag_pos)
    if self._cfg_panel.isVisible():
        geo = self.geometry()
        self._cfg_panel.move(geo.x() - self._cfg_panel.width() - 4, geo.y())
```

### Status dot

Em vez de um `QLabel` com texto de status, usamos um único `●` que muda de cor:

| Estado | Cor | Significado |
|---|---|---|
| idle | `#475569` (cinza) | aguardando |
| running | `#f59e0b` (amarelo) | AC detectado |
| live | `#22c55e` (verde) | sessão ativa, HUD recebendo dados |
| error | `#ef4444` (vermelho) | erro |

O tooltip do dot carrega o texto completo (hover para ver).

---

## 7. Bugs encontrados e soluções

### Bug 1 — QProgressBar vertical força altura mínima de 91px

**Sintoma:** HUD não reduzia abaixo de 132px mesmo com `resize(sw, 70)`.  
**Causa:** `QProgressBar.setOrientation(Qt.Vertical).minimumSizeHint()` retorna 91px.  
**Solução:** `self.brake_bar.setMinimumHeight(1)` — sobrescreve o mínimo do tema Qt.

### Bug 2 — hud_config.json salva a geometria anterior

**Sintoma:** Ao reduzir para 70px, o HUD continuava abrindo em 222px.  
**Causa:** `_restore_geometry()` lê e aplica o tamanho salvo em disco.  
**Solução:** Editar `hud_config.json` manualmente para `"h": 70` após a mudança.

### Bug histórico — f-strings no RaceCoach.py

**Sintoma:** SyntaxError no Python 3.3 embarcado no Assetto Corsa (Wine).  
**Causa:** f-strings (`f"h{i}_s1"`) são Python 3.6+.  
**Solução:** Usar `%`-format: `"h%d_s1" % i`. **Nunca usar f-strings no RaceCoach.py.**

---

## 8. Conceitos PySide6 aprendidos

### `sizeHint()` vs tamanho real

Todo widget Qt tem um `sizeHint()` (tamanho preferido) e um
`minimumSizeHint()` (menor aceitável). O layout respeita o mínimo
a não ser que você sobrescreva com `setMinimumHeight(N)`.

Para depurar problemas de tamanho:
```python
for name, w in widgets.items():
    print(f"{name}: sizeHint={w.sizeHint()}, min={w.minimumSizeHint()}")
```

### `setCheckable(True)` + CSS `:checked`

Transforma um `QPushButton` em toggle. O CSS aplica automaticamente:
```css
QPushButton:checked { color: #f59e0b; }   /* quando ligado */
QPushButton         { color: #64748b; }   /* quando desligado */
```

Não precisa de `setStyleSheet()` manual em cada estado.

### `Signal(dict)` em classes próprias

```python
from PySide6.QtCore import Signal, QObject

class MinhaClasse(QWidget):
    meu_sinal = Signal(dict)   # definido no corpo da classe, não no __init__

    def _emitir(self):
        self.meu_sinal.emit({"chave": "valor"})

# Conexão:
obj = MinhaClasse()
obj.meu_sinal.connect(lambda d: print(d))
```

### Hierarquia de visibilidade de widgets

`show()` / `hide()` em um widget pai afeta todos os filhos.  
Para alternar layouts sem destruir widgets:
```python
self._full_widget.hide()   # oculta todo o bloco full mode
self.compact.show()        # mostra o bloco compact mode
```

Os widgets ocultos ainda recebem `update()` sem erro — apenas não renderizam.

### Posicionamento de janelas flutuantes

```python
# Posicionar à esquerda do launcher:
launcher_geo = launcher.geometry()
panel.move(launcher_geo.x() - panel.width() - 4, launcher_geo.y())
```

`geometry()` retorna a geometria **no espaço de tela** (coordenadas globais).
`frameGeometry()` inclui as bordas da janela do sistema operacional.

---

## 9. v0.5 Analyzer — arquitetura e FastAPI

### Motivação

Os `.db` gerados pelo `race_logger.py` continham dados ricos (30k pontos por
sessão, 12 canais), mas só podiam ser acessados via sqlite3 no terminal.
A ideia foi criar um **app web local** no estilo MoTeC i2 Pro para explorar
esses dados visualmente — selecionando voltas, vendo traçados dos canais e
comparando duas voltas overlay.

### Stack escolhida

| Camada | Tecnologia | Por quê |
|---|---|---|
| Backend | FastAPI + uvicorn | Alinha com Módulo IV do currículo; simples; async |
| Dados | SQLite via `sqlite3` nativo | Já estava sendo usado no logger |
| Interpolação | NumPy (`np.interp`) | Rápido e disponível; necessário para o delta de tempo |
| Frontend | HTML + JS puro + Plotly.js via CDN | Sem build step; funciona offline |

### Fluxo de dados

```
logs/*.db (SQLite)
    ↓
analyzer.py (FastAPI :8765)
    ↓  REST JSON
analyzer_static/index.html (Plotly.js)
    ↓
Gráficos interativos no browser
```

### Endpoints da API

| Método + URL | Parâmetros | Retorna |
|---|---|---|
| `GET /api/tracks` | — | lista de pistas (pastas) |
| `GET /api/cars` | `?track=monza_full` | lista de carros na pista |
| `GET /api/sessions` | `?track=X&car=Y` (opcionais) | lista de sessões com metadados |
| `GET /api/laps` | `?session=X/Y/Z` | resumo de todas as voltas + delta ao melhor |
| `GET /api/channels` | `?session=X&lap=N` | 8 canais vs posição na pista |
| `GET /api/compare` | `?session=X&ref=N&comp=M` | delta de tempo + canais dos dois laps |

### Cálculo do delta de tempo entre voltas

O MoTeC chama isso de "time delta" — mostra onde a volta de comparação ganha
ou perde segundos em relação à referência, ponto a ponto na pista.

```python
# Ambas as voltas têm pontos em posições de spline diferentes.
# Para comparar no mesmo ponto da pista, interpolamos para uma grade comum.

grid = np.linspace(max(r_sp.min(), c_sp.min()),
                   min(r_sp.max(), c_sp.max()), 800)

ref_time_at_grid  = np.interp(grid, ref_spline,  ref_time_ms)
comp_time_at_grid = np.interp(grid, comp_spline, comp_time_ms)

delta_s = (comp_time_at_grid - ref_time_at_grid) / 1000.0
# positivo → comp está atrás da referência neste ponto (mais lento)
# negativo → comp está na frente (mais rápido)
```

### Bug de artefato no crossing da linha de chegada

**Sintoma:** O delta aparecia como -32s nos primeiros pontos.

**Causa:** Quando o AC registra o cruzamento da linha de chegada, o último
pacote da volta anterior tem `time_ms = 85029` (tempo total da volta) mas
`spline ≈ 0.0002` (posição inicial). Ao ordenar por spline, esse pacote
aparece primeiro na nova volta com um `time_ms` absurdamente alto.

```python
# Dados da volta 5, ordenados por spline:
# spline=0.00023  time_ms=85029  ← ARTEFATO do pacote final da volta anterior
# spline=0.00061  time_ms=21     ← primeiro pacote real da nova volta
```

**Solução:** Filtrar pacotes com `spline < 0.05 AND time_ms > 30000` na query
do endpoint de comparação:

```sql
SELECT spline, time_ms, ...
FROM telemetry
WHERE lap = ?
  AND NOT (spline < 0.05 AND time_ms > 30000)
ORDER BY time_ms
```

Após o fix: delta range de -2.3s a +5.2s — valores realistas.

### Interface do analisador

```
┌────────────────────────────────────────────────────────────────────┐
│ RACECOACH ANALYZER  │ PISTA [monza_full ▾] CARRO [ferrari ▾] SESSÃO│
├────────────────┬───────────────────────────────────────────────────┤
│ VOLTAS         │ CANAIS [Velocidade][Acelerador][Freio][RPM][G Lat] │
│ OUT  1:36.5    │                                                    │
│ L1   1:36.9 +35│  ┌── speed ─────────────────────────────────────┐ │
│ L2   1:24.8 +23│  └──────────────────────────────────────────────┘ │
│ L3 ◆ 1:21.4    │  ┌── throttle/brake ────────────────────────────┐ │
│ L4   1:22.0 +0 │  └──────────────────────────────────────────────┘ │
│                │  ┌── rpm ───────────────────────────────────────┐ │
│ COMPARAR VOLTAS│  └──────────────────────────────────────────────┘ │
│ REF  [L3 ▾]    │  ┌── g_lat ─────────────────────────────────────┐ │
│ COMP [L4 ▾]    │  └──────────────────────────────────────────────┘ │
│ [Comparar]     │                                                    │
└────────────────┴───────────────────────────────────────────────────┘
```

**Modo comparação:** 3 subplots — delta de tempo (área preenchida âmbar),
velocidade (referência sólida, comparação pontilhada), pedais (mesma lógica).
Referência = laranja, comparação = roxo.

---

## 10. Organização de sessões por pasta

### O problema

Todas as sessões eram salvas em `logs/sessao_YYYYMMDD_HHMMSS.db`. Com o tempo,
a lista ficaria enorme — sem forma de filtrar por carro ou pista.

### A solução: estrutura de pastas

Inspirada em como ferramentas como Pi Toolbox e MoTeC organizam dados:

```
logs/
  _pending/                        ← sessão ativa antes de saber carro/pista
  monza_full/
    ferrari_458_gt2/
      20260625_211447.db
  barcelona/
    ferrari_458_gt2/
      20260626_140000.db
  sessao_*.db                      ← sessões antigas (legado — sem filtro)
```

### Como funciona o `race_logger.py`

O problema central: **na inicialização não sabemos ainda o carro nem a pista**
— o AC só fornece esses dados nos primeiros pacotes UDP. A solução em duas fases:

**Fase 1 — pending:** ao criar o logger, o `.db` vai para `logs/_pending/{ts}.db`.

**Fase 2 — move:** no primeiro `record()` com `car` e `track` preenchidos:

```python
# 1. Atualiza metadados na tabela session
self._conn.execute("UPDATE session SET car=?, track=?", (car, track_full))
self._conn.commit()

# 2. Flush do buffer (garante que nenhum dado fica perdido)
self._flush()

# 3. Fecha a conexão (obrigatório antes de mover o arquivo)
self._conn.close()

# 4. Cria a pasta destino e move o arquivo
new_dir = os.path.join(LOGS_DIR, track_full, car)
os.makedirs(new_dir, exist_ok=True)
shutil.move(self._path, new_path)

# 5. Reabre a conexão no novo caminho
self._conn = sqlite3.connect(new_path)
```

O detalhe crítico é a ordem: **flush antes de fechar, fechar antes de mover**.
Se inverter, o arquivo pode ficar corrompido ou com dados perdidos.

### Track + config

`ac.getTrackConfiguration()` retorna o layout da pista (ex: `"full"`,
`"junior"`, ou `""` quando não tem variante). O nome final da pasta combina:

```python
track_full = ("%s_%s" % (track, config)) if config else track
# "monza" + "full"   → "monza_full"
# "barcelona" + ""   → "barcelona"
```

### Filtros em cascata no frontend

O header do analisador tem três dropdowns que se ativam em sequência:

```
PISTA [monza_full ▾] → CARRO [ferrari_458_gt2 ▾] → SESSÃO [25/Jun 21:14 ▾]
```

1. Ao mudar **PISTA**: chama `GET /api/cars?track=X`, popula o dropdown de carro
2. Ao mudar **CARRO**: chama `GET /api/sessions?track=X&car=Y`, popula sessões
3. Ao selecionar **SESSÃO**: carrega voltas no painel lateral

Sem filtro (opção "— todas —"): exibe todas as sessões incluindo legado.

### Identificador de sessão na API

Sessões organizadas usam o caminho relativo como ID:
- `"monza_full/ferrari_458_gt2/20260625_214431"`

Sessões legado usam o nome antigo:
- `"sessao_20260624_140608"`

O `_db_path()` do backend aceita os dois formatos:

```python
def _db_path(session: str) -> Path:
    parts = session.split("/")
    if len(parts) == 3:
        track, car, ts = parts
        return LOGS_DIR / track / car / f"{ts}.db"
    else:
        return LOGS_DIR / f"{session}.db"   # legado
```

A validação por regex garante que nenhum path traversal seja possível
(ex: `"../../etc/passwd"` seria rejeitado pelo `_safe_name()`).

---

## 11. Conceitos FastAPI aprendidos

### Estrutura básica

```python
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI()

# Serve pasta de arquivos estáticos em /static
app.mount("/static", StaticFiles(directory="analyzer_static"), name="static")

# Rota raiz retorna o HTML
@app.get("/")
def root():
    return FileResponse("analyzer_static/index.html")
```

### Query parameters com `Query()`

```python
# Parâmetro obrigatório
@app.get("/api/channels")
def get_channels(session: str = Query(...), lap: int = Query(...)):
    ...

# Parâmetro opcional com default None
@app.get("/api/sessions")
def list_sessions(track: Optional[str] = Query(None), car: Optional[str] = Query(None)):
    ...
```

`Query(...)` significa obrigatório (o `...` é o "Ellipsis" do Python, convenção do FastAPI).
`Query(None)` significa opcional com valor padrão `None`.

### HTTPException para erros

```python
from fastapi import HTTPException

raise HTTPException(400, "Nome inválido")     # Bad Request
raise HTTPException(404, "Não encontrado")    # Not Found
```

FastAPI converte automaticamente para JSON: `{"detail": "Nome inválido"}`.

### Por que query params em vez de path params para session?

O session ID pode conter `/` (ex: `"monza_full/ferrari_458_gt2/20260625"`).
Com path params (`/api/laps/{session}`), o FastAPI pararia no primeiro `/`.
Com query params (`?session=monza_full/ferrari_458_gt2/...`), o browser
faz URL-encoding automático (`%2F`) e o FastAPI decodifica corretamente.

No frontend:
```javascript
fetch('/api/laps?session=' + encodeURIComponent(sessionId))
//                           ^^^^^^^^^^^^^^^^^
//                           Converte "/" → "%2F" para não quebrar a URL
```

### Segurança: validar caminhos de arquivo

Nunca usar o input do usuário diretamente em `open()` ou `Path()`:

```python
def _safe_name(s: str) -> bool:
    return bool(re.fullmatch(r"[\w\-]+", s))   # só letras, números, _ e -

def _db_path(session: str) -> Path:
    parts = session.split("/")
    track, car, ts = parts
    if not (_safe_name(track) and _safe_name(car) and _safe_ts(ts)):
        raise HTTPException(400, "Nome de sessão inválido")
    # "../../etc/passwd" seria rejeitado pelo fullmatch
```

### Iniciando o servidor

```python
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8765)
```

```bash
# Terminal
python analyzer.py
# → http://localhost:8765
```

---

## 12. Estado atual dos arquivos

```
raceCoach/
├── overlay.py              → HUD (70px, dois modos, todos os módulos)
├── launcher.py             → Launcher (40px, 5 botões ícone, SettingsPanel flutuante)
│     Botões: ▶ ⊹ ⊞ ⚙ ✕   (⊞ abre o analisador)
│
├── RaceCoach.py            → Plugin AC (Python 3.3, sem f-strings!)
│     Campos novos: car, track, track_config  ← ac.getCarName(), ac.getTrackName()
│
├── mock_sender.py          → Simulador UDP 20Hz
├── race_logger.py          → Grava sessão em SQLite
│     Novo fluxo: _pending/ → {pista}/{carro}/{ts}.db  (move ao saber car/track)
│
├── analyzer.py             → FastAPI server :8765
│     Endpoints: /api/tracks, /api/cars, /api/sessions, /api/laps,
│                /api/channels, /api/compare
│
├── analyzer_static/
│     └── index.html        → App HTML/Plotly.js (filtros pista→carro→sessão)
│
├── start_analyzer.sh       → Sobe FastAPI + abre Firefox --new-window
├── ~/.local/share/applications/racecoach-analyzer.desktop
│
├── settings.json           → { mode, gmeter, tyres, sectors, position }
├── hud_config.json         → { x, y, w, h }
│
└── logs/
      ├── _pending/         → sessões ativas sem carro/pista ainda
      ├── {pista}/
      │     └── {carro}/
      │           └── YYYYMMDD_HHMMSS.db  ← sessões novas
      └── sessao_*.db       → sessões legado (ainda funcionam no analisador)
```

### Campos UDP disponíveis (confirmados)

```
Carro:    speed, gear, rpm, throttle, brake, clutch, steer, spline, accel_g
Pneus:    tyre_temp_core[4], sm_tyre_pressure[4], sm_tyre_compound
Tempo:    sm_current_time_ms, sm_last_time_ms, sm_best_time_ms, lap_count
Setores:  sm_sector_index, s1_ms, s2_ms, s3_ms (volta atual)
Histórico:h1_s1..h1_s3 (volta anterior), h2_s1..h2_s3 (2 atrás)
Corrida:  position, rt_position, cars, gap_ahead_s, gap_behind_s
Motor:    sm_fuel, sm_brake_temp[4], sm_abs, sm_tc, sm_drs
Sessão:   sm_session_time_left, sm_is_in_pit, sm_is_in_pit_lane
Geral:    best_overall_ms (melhor entre todos os carros)
Novo:     car, track, track_config  ← adicionados hoje
```

---

### Ideia para próxima sessão — dados de volante

O `steer` já é gravado no SQLite (coluna `steer`), mas não aparece no
analisador ainda. O canal de volante no analisador mostra o ângulo de
esterçamento ao longo da pista — útil para analisar suavidade de entrada
em curva e comparar linha de pilotagem entre voltas.

**O que precisaria:**
- Adicionar o canal `steer` nos subplots do Plotly (já existe nos dados)
- Possivelmente um plot polar ou traçado de mapa da pista colorido por ângulo
- Dados de força no volante (`sm_heading` + giroscópio) para análise de
  understeer/oversteer

*Documentação gerada em 25/06/2026*

```
raceCoach/
├── overlay.py          → HUD (70px, dois modos, todos os módulos)
│     Classes:
│       TyreWidget          — pneu individual (temp + pressão + cor)
│       LeftModule           — 4 pneus em linha horizontal
│       GripMeter            — G-meter circular (canvas custom)
│       CenterModule         — marcha/vel/rpm/pedais/gmeter (modo full)
│       DeltaBar             — barra de delta vs melhor volta
│       RightModule          — tempos + grade setores (full)
│       AvgTyreWidget        — temp média 4 pneus (compact)
│       MiniTimesWidget      — tempos compactos (compact)
│       CompactCenterModule  — marcha/vel/rpm/pedais (compact)
│       CompactModule        — wrapper compact mode
│       PositionModule       — P3/8, ↑gap, ↓gap
│       HUD                  — QMainWindow principal
│
├── launcher.py         → Launcher (40px, ícones, painel flutuante)
│     Classes:
│       UDPReceiver     — thread UDP, emite Signal(dict)
│       SettingsPanel   — painel flutuante à esquerda
│       Launcher        — QWidget 40px, botões ícone
│
├── RaceCoach.py        → Plugin AC (Python 3.3, sem f-strings!)
│     Funcionalidades:
│       SharedMemReader     — lê acpmf_physics + acpmf_graphics via mmap
│       Rastreamento setor  — last_sector_index, sector_times, lap_history
│       Gap calculation     — spline normalizada de todos os carros
│       best_overall_ms     — melhor tempo entre todos os carros
│
├── mock_sender.py      → Simulador UDP 20Hz
│     Simula: posição variável P1-P5, gap oscilante, setores, histórico
│
├── race_logger.py      → Grava sessão em SQLite
│     Tabelas: session (car, track, started_at), telemetry (12 colunas)
│     Buffer de 20 pacotes (~1s) antes de fazer commit
│
├── settings.json       → Preferências do HUD
│     { mode, gmeter, tyres, sectors, position }
│
├── hud_config.json     → Geometria do HUD (salva ao travar)
│     { x, y, w, h }
│
└── logs/
      └── sessao_YYYYMMDD_HHMMSS.db  → SQLite por sessão
```

### Campos UDP disponíveis (confirmados)

```
Carro:    speed, gear, rpm, throttle, brake, clutch, steer, spline, accel_g
Pneus:    tyre_temp_core[4], sm_tyre_pressure[4], sm_tyre_compound
Tempo:    sm_current_time_ms, sm_last_time_ms, sm_best_time_ms, lap_count
Setores:  sm_sector_index, s1_ms, s2_ms, s3_ms (volta atual)
Histórico:h1_s1..h1_s3 (volta anterior), h2_s1..h2_s3 (2 atrás)
Corrida:  position, rt_position, cars, gap_ahead_s, gap_behind_s
Motor:    sm_fuel, sm_brake_temp[4], sm_abs, sm_tc, sm_drs
Sessão:   sm_session_time_left, sm_is_in_pit, sm_is_in_pit_lane
Geral:    best_overall_ms (melhor entre todos os carros)
```

---

*Próxima entrega: **v0.5 Analisador** — app HTML/FastAPI estilo MoTeC i2 para visualizar os .db de sessão*
