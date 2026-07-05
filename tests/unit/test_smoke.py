"""Testes de fumo: verificam que a infraestrutura básica está bem montada.

Não testam comportamento de negócio — apenas que o pacote se importa,
que a versão está acessível, e que a CLI responde. Servem como canário
para detetar problemas de configuração antes dos testes de domínio.
"""

from __future__ import annotations

from click.testing import CliRunner

import horarios
from horarios.adapters.inbound.cli.main import cli


class TestPackageMetadata:
    def test_version_is_exposed(self) -> None:
        assert horarios.__version__ == "0.1.0"


class TestCli:
    def test_hello_command_succeeds(self) -> None:
        runner = CliRunner()
        result = runner.invoke(cli, ["hello"])
        assert result.exit_code == 0
        assert "Iteração 0" in result.output

    def test_version_option(self) -> None:
        runner = CliRunner()
        result = runner.invoke(cli, ["--version"])
        assert result.exit_code == 0
        assert "0.1.0" in result.output
