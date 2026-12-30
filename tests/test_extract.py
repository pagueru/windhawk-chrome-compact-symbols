"""Testes do extrator, sem rede e sem PDB real."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import extract

NAMES = ["?A@@YAXXZ", "?B@@YAXXZ", "?C@@YAXXZ"]
CODE = SimpleNamespace(executable=True)
DATA = SimpleNamespace(executable=False)
DATA_START = 0x5000
SYMBOL_COUNT = 22


def found(*rvas: int, alias: str | None = None) -> SimpleNamespace:
    """Monta o resultado da busca de um símbolo."""
    return SimpleNamespace(rvas=list(rvas), aliases={r: [alias] if alias else [] for r in rvas})


class FakePdb:
    """PDB de mentira: código abaixo de 0x5000, dados acima."""

    def __init__(self, _file: object = None) -> None:
        """Aceita o arquivo só para ter a assinatura do original."""
        self.pdb_id = "ABC1"
        """Identificador que o arquivo de endereços leva no nome."""

    def section_at(self, rva: int) -> SimpleNamespace:
        """Devolve a seção de um endereço."""
        return CODE if rva < DATA_START else DATA


class ResolveTest(unittest.TestCase):
    """Regras que decidem se um endereço é publicado."""

    def resolve(self, **results: SimpleNamespace) -> tuple[dict[str, int | None], list[str]]:
        """Resolve A, B e C, com A e B válidos por padrão."""
        table = {"A": found(0x1000), "B": found(0x2000), "C": found(0x3000), **results}
        by_name = dict(zip(NAMES, table.values(), strict=True))
        return extract.resolve_addresses(NAMES, by_name, FakePdb(), 0x9000)

    def test_all_found(self) -> None:
        """Endereços válidos saem na ordem da lista, sem problema."""
        addresses, problems = self.resolve()
        assert list(addresses.items()) == list(zip(NAMES, [0x1000, 0x2000, 0x3000], strict=True))
        assert problems == []

    def test_missing_symbol_is_empty(self) -> None:
        """Símbolo ausente sai vazio e os outros continuam."""
        addresses, problems = self.resolve(C=found())
        assert addresses == {NAMES[0]: 0x1000, NAMES[1]: 0x2000, NAMES[2]: None}
        assert len(problems) == 1

    def test_shared_address_is_empty(self) -> None:
        """Endereço dividido com outra função sai vazio."""
        addresses, problems = self.resolve(B=found(0x2000, alias="?Other@@YAXXZ"))
        assert addresses[NAMES[1]] is None
        assert len(problems) == 1

    def test_non_executable_is_empty(self) -> None:
        """Endereço fora do código sai vazio."""
        assert self.resolve(A=found(0x6000))[0][NAMES[0]] is None

    def test_outside_image_is_empty(self) -> None:
        """Endereço além do fim da DLL sai vazio."""
        assert self.resolve(A=found(0x9999))[0][NAMES[0]] is None

    def test_several_addresses_is_empty(self) -> None:
        """Nome com mais de um endereço sai vazio."""
        assert self.resolve(A=found(0x1000, 0x1100))[0][NAMES[0]] is None


class SymbolListTest(unittest.TestCase):
    """Lista publicada."""

    def test_names_come_from_symbols_json(self) -> None:
        """São vinte e dois nomes, sem repetição, começando pelas barras."""
        config = extract.load_symbols()
        assert config.namespace == "s6"
        assert len(config.names) == SYMBOL_COUNT
        assert len(set(config.names)) == SYMBOL_COUNT
        assert config.names[0] == "?GetLayoutConstant@@YAHW4LayoutConstant@@@Z"


class RunTest(unittest.TestCase):
    """Execução completa com a rede trocada."""

    def run_extract(self, out: Path, results: dict[str, SimpleNamespace]) -> int:
        """Roda o extrator para uma versão servida."""
        symbols = extract.SymbolList("s1", NAMES)

        def write_dll(_version: str, path: Path, _work: Path) -> None:
            path.write_bytes(b"dll")

        with (
            # No GitHub, o commit da execução entra no texto
            mock.patch.dict(os.environ, {"GITHUB_SHA": ""}),
            mock.patch.object(extract, "load_symbols", return_value=symbols),
            mock.patch.object(extract.build_cache, "serving_versions", return_value=["1.0.0.1"]),
            mock.patch.object(extract, "fetch_dll", side_effect=write_dll) as self.fetch,
            mock.patch.object(
                extract.build_cache,
                "read_pe_info",
                return_value=SimpleNamespace(pdb_id="ABC1", size_of_image=0x9000),
            ),
            mock.patch.object(
                extract.build_cache, "download_pdb", side_effect=lambda _i, p: p.write_bytes(b"pdb")
            ),
            mock.patch.object(extract.build_cache, "Pdb", FakePdb),
            mock.patch.object(extract.build_cache, "find_publics", return_value=results),
        ):
            return extract.main(["--out", str(out)])

    def test_writes_windhawk_format(self) -> None:
        """Grava o texto que o Windhawk lê e não refaz a versão na segunda vez."""
        results = dict(zip(NAMES, [found(0x1000), found(0x2000), found(0x3000)], strict=True))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            assert self.run_extract(out, results) == 0
            text = (out / "s1" / "pdb_ABC1.txt").read_text(encoding="ascii")
            assert text.startswith("1#chrome-1.0.0.1#gen-local#?A@@YAXXZ#4096#?B@@YAXXZ#8192#")
            assert self.run_extract(out, results) == 0
            self.fetch.assert_not_called()

    def test_problem_still_writes_and_fails(self) -> None:
        """Com um símbolo ausente, publica o resto e termina com 1."""
        results = dict(zip(NAMES, [found(0x1000), found(), found(0x3000)], strict=True))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            assert self.run_extract(out, results) == 1
            text = (out / "s1" / "pdb_ABC1.txt").read_text(encoding="ascii")
            assert text.endswith("#?B@@YAXXZ##?C@@YAXXZ#12288")


if __name__ == "__main__":
    unittest.main()
