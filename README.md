# windhawk-chrome-compact-symbols

Endereços de algumas funções do Chrome estável para Windows x64, para um mod pessoal do [Windhawk](https://windhawk.net). O PDB público do Chrome tem mais de 5 GB; aqui um fluxo do GitHub Actions o baixa a cada versão nova e publica só um texto de 1 a 2 KB.

- `symbols.json`: as funções procuradas.
- `extract.py`: acha o PDB de cada versão e grava os endereços. Endereço ausente, fora do código ou dividido com outra função sai vazio, e o fluxo termina em falha.
- Branch `symbol-cache`: `s6/pdb_<id>.txt`, no formato que o Windhawk lê pela opção `onlineCacheUrl`, e `index.json`.

Ao mudar `symbols.json`, troque também o `namespace` (`s7`, `s8`...) e a URL no mod, porque versão já publicada não é refeita. O Windhawk guarda no PC os endereços que já leu: corrigir um arquivo publicado não basta, é preciso apagar o valor `pdb_<id>` do `SymbolCache` do mod.

## Agendamento

O cron pede duas execuções por hora, mas o GitHub não garante o horário e descarta parte delas ([documentação](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)). Em 2026-12-30, 69 fluxos públicos com cron de 15 em 15 minutos ou de hora em hora tinham recebido, em 5 dias, cerca de 4 execuções por dia cada um, com intervalo mediano de 6 a 7 horas. Há [relatos iguais](https://github.com/orgs/community/discussions/215049) desde o fim de novembro. Mudar o minuto do cron não resolve.

Uma versão nova do Chrome pode, então, levar horas para aparecer aqui. Para não esperar, dispare à mão: `gh workflow run symbol-cache.yml -R pagueru/windhawk-chrome-compact-symbols`.

Em repositório público, o GitHub desliga o agendamento após 60 dias sem atividade. Se isso acontecer, reative o fluxo na aba Actions.

## Crédito

`vendor/wh_symbol_cache` vem, sem alteração, de [shiinamachi/wh-chrome-acrylic-titlebar](https://github.com/shiinamachi/wh-chrome-acrylic-titlebar) no commit `148db727543b6f8e24010bf9ef70a5c30c7b92ed`, sob a licença MIT em `vendor/wh_symbol_cache/LICENSE`.
