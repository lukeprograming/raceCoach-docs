"""
RaceCoach Voice Output — v0.2

TTS isolado via Piper → aplay pipeline.
Funciona independente do resto do sistema — só recebe strings e fala.

Modelos suportados:
  pt-BR : pt_BR-faber-medium.onnx   (22050 Hz)
  en-US : en_US-amy-medium.onnx     (22050 Hz)

Fallback: espeak-ng com idioma correspondente.

Configuração em settings.json:
  "voice_enabled"     : true / false
  "voice_lang"        : "pt-BR" ou "en-US"
  "voice_model"       : caminho absoluto para o .onnx  (sobrescreve detecção)
  "voice_sample_rate" : 22050
"""

import os
import queue
import shutil
import subprocess
import threading

from log_setup import get_logger

log = get_logger("Voice")

# Localização padrão dos modelos Piper — ordem de busca
DEFAULT_MODEL_DIRS = [
    os.path.expanduser("~/.local/share/racecoach/voices"),
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "voices"),
    # Paths do pacote AUR piper-voices-*
    "/usr/share/piper-voices",
    "/usr/share/piper/voices",
]

# Mapa idioma → arquivo do modelo e voz espeak
# AUR piper-voices organiza em subpastas: pt/pt_BR/faber/medium/
_LANG_CFG = {
    "pt-BR": {
        "model":      "pt_BR-faber-medium.onnx",
        "aur_subdir": "pt/pt_BR/faber/medium",
        "rate":       22050,
        "espeak":     "pt-br",
    },
    "en-US": {
        "model":      "en_US-amy-medium.onnx",
        "aur_subdir": "en/en_US/amy/medium",
        "rate":       22050,
        "espeak":     "en-us",
    },
}

# Comandos piper suportados (AUR instala como 'piper-tts', binário manual como 'piper')
_PIPER_CMDS = ["piper", "piper-tts"]
DEFAULT_LANG        = "pt-BR"
DEFAULT_SAMPLE_RATE = 22050

_QUEUE_MAXSIZE = 4   # máx mensagens na fila; novas descartam as mais antigas se cheia


class VoiceOutput:
    """
    TTS via Piper. Thread-safe. Não bloqueia quem chama speak().

    Uso:
        vo = VoiceOutput(settings)
        vo.speak("Pneus traseiros esquentando.")
        vo.speak("Muito bem, setor mais rápido!", priority=True)
        vo.stop()
    """

    def __init__(self, settings: dict | None = None):
        cfg               = settings or {}
        self._enabled     = cfg.get("voice_enabled", True)
        self._lang        = cfg.get("voice_lang", DEFAULT_LANG)
        self._model_path  = cfg.get("voice_model", "")
        self._sample_rate = cfg.get("voice_sample_rate", DEFAULT_SAMPLE_RATE)

        # Ajusta sample rate pelo idioma se não foi explicitado
        lang_cfg = _LANG_CFG.get(self._lang, _LANG_CFG[DEFAULT_LANG])
        if not cfg.get("voice_sample_rate"):
            self._sample_rate = lang_cfg["rate"]
        self._espeak_lang = lang_cfg["espeak"]

        self._piper_cmd = "piper"   # sobrescrito por _detect_backend se necessário
        self._queue     : queue.Queue = queue.Queue(maxsize=_QUEUE_MAXSIZE)
        self._stop_evt  = threading.Event()
        self._thread    = threading.Thread(
            target=self._worker, daemon=True, name="voice-output"
        )

        # Detecta backend disponível
        self._backend = self._detect_backend()
        if self._backend == "none":
            log.warning("Nenhum backend disponível (Piper/espeak-ng). Voz desativada.")
            self._enabled = False

        if self._enabled:
            self._thread.start()
            extra = f" | modelo: {self._model_path}" if self._backend == "piper" else ""
            log.info("Pronto — backend: %s | idioma: %s%s", self._backend, self._lang, extra)

    # ── Interface pública ────────────────────────────────────────────

    def speak(self, text: str, priority: bool = False):
        """
        Enfileira texto para falar. Não bloqueia.
        priority=True: limpa fila antes de enfileirar (interrompe pending).
        """
        if not self._enabled or not text:
            return
        text = text.strip()
        if priority:
            # Esvazia fila (sem bloquear)
            while not self._queue.empty():
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    break
        try:
            self._queue.put_nowait(text)
        except queue.Full:
            # Descarta a mensagem mais antiga e insere a nova
            try:
                self._queue.get_nowait()
                self._queue.put_nowait(text)
            except queue.Empty:
                pass

    def stop(self):
        """Sinaliza encerramento e aguarda o worker terminar."""
        self._stop_evt.set()
        if self._thread.is_alive():
            self._thread.join(timeout=3)

    @property
    def ready(self) -> bool:
        return self._enabled and self._thread.is_alive()

    def status(self) -> dict:
        return {
            "enabled":   self._enabled,
            "backend":   self._backend,
            "model":     self._model_path,
            "queue_len": self._queue.qsize(),
        }

    # ── Worker ───────────────────────────────────────────────────────

    def _worker(self):
        while not self._stop_evt.is_set():
            try:
                text = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                if self._backend == "piper":
                    self._speak_piper(text)
                elif self._backend == "espeak":
                    self._speak_espeak(text)
            except Exception as e:
                log.error("Erro ao falar: %s", e)
            finally:
                try:
                    self._queue.task_done()
                except Exception:
                    pass

    # ── Backends ─────────────────────────────────────────────────────

    def _speak_piper(self, text: str):
        """Piper → aplay via pipe (baixa latência)."""
        cmd_piper = [
            self._piper_cmd,
            "--model",       self._model_path,
            "--output-raw",
        ]
        cmd_play = [
            "aplay",
            "-r", str(self._sample_rate),
            "-f", "S16_LE",
            "-t", "raw",
            "-",
        ]
        proc_piper = subprocess.Popen(
            cmd_piper,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        proc_play = subprocess.Popen(
            cmd_play,
            stdin=proc_piper.stdout,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        proc_piper.stdout.close()
        proc_piper.stdin.write(text.encode("utf-8"))
        proc_piper.stdin.close()
        proc_piper.wait()
        proc_play.wait()

    def _speak_espeak(self, text: str):
        """espeak-ng — fallback, sem instalação extra na maioria dos Linux."""
        subprocess.run(
            ["espeak-ng", "-v", self._espeak_lang, "-s", "155", "--", text],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    # ── Detecção de backend ──────────────────────────────────────────

    def _detect_backend(self) -> str:
        """
        Ordem de preferência:
        1. Piper (comando 'piper' ou 'piper-tts') com modelo encontrado
        2. espeak-ng
        3. none
        """
        piper_cmd = next((c for c in _PIPER_CMDS if shutil.which(c)), None)
        if piper_cmd:
            self._piper_cmd = piper_cmd
            model = self._resolve_model()
            if model:
                self._model_path = model
                log.info("Piper encontrado: %s | modelo: %s", piper_cmd, model)
                return "piper"
            else:
                log.warning(
                    "Piper (%s) encontrado mas modelo não localizado. "
                    "Instale via: yay -S piper-voices-pt-br piper-voices-en-us "
                    "ou coloque o .onnx em: %s", piper_cmd, DEFAULT_MODEL_DIRS[0]
                )

        if shutil.which("espeak-ng"):
            return "espeak"

        return "none"

    def _resolve_model(self) -> str | None:
        """Retorna caminho válido para o .onnx baseado no idioma, ou None."""
        # 1. Caminho explícito no settings
        if self._model_path and os.path.isfile(self._model_path):
            return self._model_path

        lang_cfg   = _LANG_CFG.get(self._lang, _LANG_CFG[DEFAULT_LANG])
        model_name = lang_cfg["model"]
        aur_sub    = lang_cfg.get("aur_subdir", "")

        candidates = []
        for d in DEFAULT_MODEL_DIRS:
            # Busca flat (como o usuário coloca manualmente)
            candidates.append(os.path.join(d, model_name))
            # Busca na estrutura de subpastas do AUR (pt/pt_BR/faber/medium/)
            if aur_sub:
                candidates.append(os.path.join(d, aur_sub, model_name))

        for path in candidates:
            if os.path.isfile(path):
                return path

        log.warning(
            "Modelo '%s' não encontrado. "
            "Instale via: yay -S piper-voices-pt-br piper-voices-en-us  "
            "ou baixe manualmente em huggingface.co/rhasspy/piper-voices "
            "e coloque em: %s/", model_name, DEFAULT_MODEL_DIRS[0]
        )
        return None
