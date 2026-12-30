"""Extrai os endereços das funções de symbols.json de cada Chrome estável.

Para cada versão x64 servida nos últimos dias, acha o PDB no servidor de símbolos do
Chromium e grava `<out>/<namespace>/pdb_<id>.txt`, o texto que o Windhawk lê pela opção
`onlineCacheUrl`. Termina com 1 quando algum endereço saiu vazio ou uma versão falhou; os
arquivos das outras versões são gravados mesmo assim.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from vendor.wh_symbol_cache import build_cache

if TYPE_CHECKING:
    from collections.abc import Sequence

logger = logging.getLogger("extract")

ROOT = Path(__file__).resolve().parent

CHANNEL = "stable"
# Canal e arquitetura no formato que o servidor de atualização do Chrome espera
UPDATE_TAG = "x64-stable-multi-chrome"
build_cache.USER_AGENT = "windhawk-chrome-compact-symbols"

BUILD_ERRORS = (
    build_cache.BuildError,
    build_cache.PdbError,
    build_cache.sevenzip.SevenZipError,
    ET.ParseError,
    OSError,
    ValueError,
)


@dataclass(frozen=True)
class SymbolList:
    """Nomes decorados e a pasta em que os endereços são publicados."""

    namespace: str
    names: list[str]


def load_symbols() -> SymbolList:
    """Lê a lista de funções de symbols.json."""
    data = json.loads((ROOT / "symbols.json").read_text(encoding="utf-8"))
    return SymbolList(data["namespace"], data["names"])


def find_problem(result: Any, pdb: build_cache.Pdb, size_of_image: int) -> str | None:
    """Diz por que o endereço de um símbolo não pode ser usado, ou None se pode."""
    if not result.rvas:
        return "não existe nesta versão"
    if len(result.rvas) > 1:
        return f"tem mais de um endereço: {result.rvas}"
    rva = result.rvas[0]
    section = pdb.section_at(rva)
    if rva >= size_of_image or section is None or not section.executable:
        return f"{rva:#x} está fora do código"
    # Função fundida com outra idêntica: interceptar uma mudaria as duas
    if result.aliases[rva]:
        return f"{rva:#x} é compartilhado com {result.aliases[rva]}"
    return None


def resolve_addresses(
    names: Sequence[str], results: dict[str, Any], pdb: build_cache.Pdb, size_of_image: int
) -> tuple[dict[str, int | None], list[str]]:
    """Separa os endereços válidos dos problemas; None sai como campo vazio."""
    addresses: dict[str, int | None] = {}
    problems: list[str] = []
    for name in names:
        problem = find_problem(results[name], pdb, size_of_image)
        addresses[name] = None if problem else results[name].rvas[0]
        if problem:
            problems.append(f"{name}: {problem}")
    return addresses, problems


def fetch_dll(version: str, path: Path, work: Path) -> None:
    """Baixa o chrome.dll da versão, do instalador ou do servidor de símbolos."""
    try:
        build_cache.dll_from_installer(version, UPDATE_TAG, path, work, logger.info)
    except build_cache.NotOffered as e:
        logger.info("%s: %s; procurando no servidor de símbolos", version, e)
        build_cache.dll_from_symbol_server(version, path, logger.info)


def process_version(
    version: str, symbols: SymbolList, out: Path, index: dict[str, Any], work: Path
) -> bool:
    """Grava os endereços de uma versão e devolve False se algum saiu vazio."""
    known = index["builds"].get(version)
    if known and (out / symbols.namespace / f"pdb_{known['pdbId']}.txt").exists():
        logger.info("%s: já publicada", version)
        return True

    dll_path = work / "chrome.dll"
    fetch_dll(version, dll_path, work)
    with dll_path.open("rb") as file:
        pe = build_cache.read_pe_info(file)
    # O disco da máquina do GitHub é curto: cada arquivo sai antes do próximo
    dll_path.unlink()

    pdb_path = work / "chrome.dll.pdb"
    logger.info("%s: baixando o PDB %s", version, pe.pdb_id)
    build_cache.download_pdb(pe.pdb_id, pdb_path)
    try:
        with pdb_path.open("rb") as file:
            pdb = build_cache.Pdb(file)
            if pdb.pdb_id != pe.pdb_id:
                msg = f"o PDB é {pdb.pdb_id}, esperado {pe.pdb_id}"
                raise build_cache.BuildError(msg)
            results = build_cache.find_publics(pdb, symbols.names)
            addresses, problems = resolve_addresses(symbols.names, results, pdb, pe.size_of_image)
    finally:
        pdb_path.unlink(missing_ok=True)

    for problem in problems:
        logger.error("%s: %s", version, problem)
    commit = os.environ.get("GITHUB_SHA", "")[:7] or "local"
    text = build_cache.cache_content(f"chrome-{version}", f"gen-{commit}", addresses)
    build_cache.write_atomic(out / symbols.namespace / f"pdb_{pe.pdb_id}.txt", text)
    today = datetime.now(UTC).date().isoformat()
    build_cache.record_build(index, version, CHANNEL, pe.pdb_id, symbols.namespace, today)
    logger.info("%s: %d de %d endereços", version, len(addresses) - len(problems), len(addresses))
    return not problems


def main(argv: Sequence[str] | None = None) -> int:
    """Processa as versões estáveis e devolve o código de saída."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n", maxsplit=1)[0])
    parser.add_argument("--out", type=Path, required=True, help="pasta do branch symbol-cache")
    parser.add_argument("--version", help="só esta versão do Chrome")
    args = parser.parse_args(argv)
    if args.version and not build_cache.VERSION_PATTERN.fullmatch(args.version):
        parser.error(f"versão inválida: {args.version}")

    symbols = load_symbols()
    index_path = args.out / "index.json"
    index = build_cache.load_index(index_path)
    succeeded = True
    versions = [args.version] if args.version else build_cache.serving_versions(CHANNEL)
    for version in versions:
        with tempfile.TemporaryDirectory(dir=os.environ.get("RUNNER_TEMP")) as work:
            try:
                succeeded &= process_version(version, symbols, args.out, index, Path(work))
            except build_cache.NotOffered as e:
                # Lançamento parcial: a próxima rodada tenta de novo
                logger.warning("%s: ainda não disponível: %s", version, e)
                succeeded &= not args.version
            except BUILD_ERRORS:
                logger.exception("%s: falhou", version)
                succeeded = False
        build_cache.save_index(index_path, index)
    return 0 if succeeded else 1


if __name__ == "__main__":
    logging.basicConfig(format="%(levelname)s %(message)s", level=logging.INFO)
    sys.exit(main())
