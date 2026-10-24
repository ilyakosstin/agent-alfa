import pytest

from news_parser.__main__ import COMMANDS, main


def test_every_command_parses_help(capsys):
    for name in COMMANDS:
        with pytest.raises(SystemExit) as e:
            main([name, "--help"])
        assert e.value.code == 0, name
