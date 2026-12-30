# windhawk-chrome-compact-symbols

Endereços de algumas funções do Chrome estável para Windows x64, para um mod pessoal do [Windhawk](https://windhawk.net). O PDB público do Chrome tem mais de 5 GB; aqui um fluxo do GitHub Actions o baixa a cada versão nova e publica só um texto de 1 a 2 KB.

- `symbols.json`: as funções procuradas.
- `extract.py`: acha o PDB de cada versão e grava os endereços. Endereço ausente, fora do código ou dividido com outra função sai vazio, e o fluxo termina em falha.
- Branch `symbol-cache`: `s1/pdb_<id>.txt`, no formato que o Windhawk lê pela opção `onlineCacheUrl`, e `index.json`.

Ao mudar `symbols.json`, troque também o `namespace` (`s2`, `s3`...): o Windhawk do PC guarda o que já leu.

## Crédito

`vendor/wh_symbol_cache` vem, sem alteração, de [shiinamachi/wh-chrome-acrylic-titlebar](https://github.com/shiinamachi/wh-chrome-acrylic-titlebar) no commit `148db727543b6f8e24010bf9ef70a5c30c7b92ed`, sob a licença MIT em `vendor/wh_symbol_cache/LICENSE`.
