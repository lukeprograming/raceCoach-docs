# RaceCoach — Sessão pós-treino 25/06/2026 (noite)

> Treino de 1h no Red Bull Ring com o RB16.  
> Após a corrida, descobrimos que o banco de dados ficou preso em `_pending/`  
> em vez de ir para a pasta organizada. Investigamos a causa raiz e corrigimos dois bugs encadeados.

---

## O que aconteceu

Ao abrir a pasta `logs/` depois do treino, não havia pasta `red_bull_ring/` nem `rb16/`.  
O banco de dados do treino estava em:

```
logs/_pending/20260625_215650.db
```

O banco mostrava a data correta no campo `started_at`, mas os campos `car` e `track` estavam vazios.

---

## Diagnóstico

### Bug 1 — versão desatualizada no AC

O arquivo que o Assetto Corsa executa é:

```
/home/home/Documentos/SSD1TB/SteamLibrary/steamapps/common/assettocorsa/
    apps/python/RaceCoach/RaceCoach.py
```

Esse arquivo era uma **versão antiga** do plugin — sem os campos `car`, `track` e `track_config`.  
Então todos os 52.155 pacotes UDP recebidos durante o treino chegaram sem essas informações.

Para confirmar, bastou um `diff`:

```bash
diff apps/python/RaceCoach/RaceCoach.py raceCoach/RaceCoach.py
# output: versão do AC não tinha os campos "car", "track", "track_config"
#          nem o cálculo de gap para corridas
```

### Bug 2 — `acpmf_static` nunca foi lido

Mesmo que o arquivo do AC estivesse atualizado, `ac.getCarName(0)` e `ac.getTrackName()`  
falhariam silenciosamente para mods (retornam `None` ou `""`, capturado pelo `_fn` sem logar).

A fonte correta e confiável para nome de carro e pista no AC é o **shared memory estático**:

```
acpmf_static  →  SPageFileStatic  →  campos carModel e track
```

O `SharedMemReader` já lia `acpmf_physics` e `acpmf_graphics`, mas nunca `acpmf_static`.

### Como o `race_logger.py` usa esses campos

Em `race_logger.py`, a lógica de mover o arquivo de `_pending` para a pasta organizada é:

```python
def record(self, d: dict):
    if not self._session_set:
        car   = d.get("car")   or ""
        track = d.get("track") or ""
        if car or track:
            # move o arquivo de _pending/ → logs/{track}/{car}/{ts}.db
            self._session_set = True
```

Se `car` e `track` chegam vazios em **todos** os pacotes, `self._session_set` nunca vira `True`  
e o arquivo fica em `_pending/` para sempre.

---

## Dados do treino

O banco estava completo, só na pasta errada:

```
sqlite3 logs/_pending/20260625_215650.db

> SELECT * FROM session;
2026-06-25 21:56:50 | (vazio) | (vazio)

> SELECT COUNT(*) FROM telemetry;
52155

> SELECT MIN(lap), MAX(lap) FROM telemetry;
0 | 32

> SELECT MAX(speed), MAX(rpm) FROM telemetry;
307.1 km/h | 19314 RPM
```

32 voltas, 52 mil pontos de telemetria — tudo intacto.

---

## Recuperação do treino

```bash
# 1. Cria a pasta destino com os nomes informados pelo piloto
mkdir -p logs/red_bull_ring/rb16

# 2. Atualiza os metadados no banco
sqlite3 logs/_pending/20260625_215650.db \
    "UPDATE session SET car='rb16', track='red_bull_ring';"

# 3. Move o arquivo para o lugar certo
mv logs/_pending/20260625_215650.db logs/red_bull_ring/rb16/20260625_215650.db
```

Resultado: `logs/red_bull_ring/rb16/20260625_215650.db` — visível no analisador normalmente.

---

## Correção aplicada no `RaceCoach.py`

### 1. Novo struct `SPageFileStatic`

Adicionado logo após `SPageFileGraphic`:

```python
class SPageFileStatic(ctypes.Structure):
    _pack_ = 4
    _fields_ = [
        ('smVersion',          c_wchar * 15),
        ('acVersion',          c_wchar * 15),
        ('numberOfSessions',   c_int32),
        ('numCars',            c_int32),
        ('carModel',           c_wchar * 33),   # ← nome do carro
        ('track',              c_wchar * 33),   # ← nome da pista
        ('trackConfiguration', c_wchar * 33),   # ← layout (ex: "gp", "junior")
    ]
```

Esse struct espelha o início do bloco de memória compartilhada `acpmf_static` do AC.  
A ordem e os tipos têm que bater exatamente — qualquer diferença lê lixo.

### 2. `SharedMemReader` atualizado

O `__init__` agora abre os três blocos de memória:

```python
# antes: só physics e graphics
self._phys_mmap = mmap.mmap(0, ctypes.sizeof(SPageFilePhysics),  "acpmf_physics")
self._gfx_mmap  = mmap.mmap(0, ctypes.sizeof(SPageFileGraphic), "acpmf_graphics")

# novo: também o bloco estático
self._stat_mmap = mmap.mmap(0, ctypes.sizeof(SPageFileStatic),  "acpmf_static")
```

O bloco estático é aberto em um `try` separado — se falhar (ex: AC ainda carregando),  
o restante do reader continua funcionando normalmente.

O `read()` agora inclui:

```python
if self._stat_mmap is not None:
    s = self._stat
    result["car"]          = s.carModel or ""
    result["track"]        = s.track or ""
    result["track_config"] = s.trackConfiguration or ""
```

Esses campos sobrescrevem o que `ac.getCarName()` retornaria — a SM estática é  
mais confiável porque é preenchida pelo engine do jogo, não pela API Python do app.

### 3. Arquivo copiado para o AC

```bash
cp raceCoach/RaceCoach.py \
   apps/python/RaceCoach/RaceCoach.py
```

**Atenção:** sempre que o `RaceCoach.py` for atualizado no repositório de desenvolvimento,  
precisa ser copiado para o diretório do AC também. Os dois arquivos são independentes no disco.

---

## Por que `acpmf_static` é mais confiável que `ac.getCarName()`?

| | `ac.getCarName(0)` | `acpmf_static.carModel` |
|---|---|---|
| Fonte | API Python do app AC | Shared memory do engine |
| Mods | Pode retornar `""` | Sempre preenchido |
| Falha | Silenciosa (capturada por `_fn`) | Loggada em `debug.txt` |
| Timing | Disponível após `acMain` | Disponível assim que o jogo carrega a sessão |

Para carros e pistas originais da Kunos, ambos funcionam.  
Para **mods** (como o RB16), a API Python pode não ter mapeamento — a SM sempre tem.

---

## Estado dos arquivos após a sessão

```
logs/
  _pending/                          ← vazio (treino recuperado)
  red_bull_ring/
    rb16/
      20260625_215650.db             ← treino de hoje, 32 voltas, OK
  sessao_*.db                        ← sessões legado anteriores

apps/python/RaceCoach/RaceCoach.py  ← atualizado (sincronizado com dev)
raceCoach/RaceCoach.py              ← versão dev (fonte da verdade)
```

---

## Próxima corrida: o que vai mudar

Na próxima sessão com AC, o `SharedMemReader` vai ler `acpmf_static` e enviar  
`car` e `track` já no primeiro pacote. O `race_logger.py` vai mover o banco  
automaticamente de `_pending/` para `logs/{pista}/{carro}/{ts}.db`.

Se isso ainda não acontecer na próxima vez (ex: mod novo), o procedimento  
de recuperação manual está documentado na seção "Recuperação do treino" acima.

---

*Documentado em 25/06/2026 — pós-treino Red Bull Ring / RB16*
