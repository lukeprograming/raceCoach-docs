# Resumo do Estado Atual do Projeto RaceCoach

Este documento servirá como um ponto de alinhamento para as IAs colaboradoras, resumindo o estado atual do projeto RaceCoach.

**Nota:** Este arquivo está sendo criado para centralizar as informações antes da divisão de tarefas.

## Principais Componentes e Funcionalidades Atuais:

*   **Plugin Interno de Telemetria (`ac_hybrid_bridge.py`):** Responsável por coletar dados avançados dentro do jogo (AC/Proton) via APIs nativas e enviá-los via UDP.
*   **Receptor Nativo (`telemetry_receiver.py`):** Script Python no Linux que escuta os dados UDP, decodifica e os disponibiliza para o HUD.
*   **HUD (`RacingHUD` em `overlay.py`):** Interface gráfica transparente e sempre por cima do jogo, desenvolvida com PySide6. Inclui modos compacto e full, com exibição de pneus, pedais, velocidade, marcha, delta de tempo e posição na corrida.
*   **Launcher (`launcher.py`):** Gerencia o ciclo de vida do HUD e do jogo, com interface mínima de ícones e painel de configurações.
*   **Logger de Sessão (`race_logger.py`):** Grava telemetria detalhada em arquivos SQLite organizados por pista e carro.
*   **Analisador Web (`analyzer.py`):** Backend FastAPI e frontend HTML/Plotly.js para visualizar e analisar os dados das sessões SQLite.

## Desafios Técnicos Superados:

*   **Isolamento do Proton:** Contornando a memória compartilhada inacessível do Proton via ponte híbrida (plugin interno + UDP loopback).
*   **Transparência e Wayland:** Garantindo que o HUD funcione corretamente em ambientes Wayland.
*   **Organização de Dados:** Estrutura de diretórios para logs e persistência de configurações.

## Próximos Passos Planejados:

*   Integração de IA para coaching (Qwen via Ollama).
*   Refinamento do analisador web.
*   Implementação de recursos de volante e análise de pneus mais aprofundados.

---

**Este é um resumo inicial. Detalhes adicionais sobre cada componente podem ser encontrados nos arquivos de documentação originais.**
