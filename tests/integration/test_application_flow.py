"""Integration: complete stock flow and the command line interface."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from warehouse_manager import main as cli
from warehouse_manager.adapters import DemoSupplierGateway, MemoryNotifier
from warehouse_manager.bootstrap import build_container
from warehouse_manager.data_processing import main as lab02_main
from warehouse_manager.streaming import main as lab03_main

pytestmark = pytest.mark.integration


def test_stock_flow_receipt_write_off_reorder_report() -> None:
    gateway, notifier = DemoSupplierGateway(), MemoryNotifier()
    container = build_container(gateway=gateway, notifier=notifier)
    inventory = container.inventory

    inventory.receive("P-002", 10)
    inventory.write_off("P-001", 10)
    orders = container.reorder.reorder_low_stock()
    report = container.reports.build_report()

    assert orders == {"P-001": "PO-0001", "P-004": "PO-0002"}
    assert gateway.orders == [
        ("TechSupply LLC", "P-001", 18),
        ("TechSupply LLC", "P-004", 16),
    ]
    assert report["low_stock"] == ["P-001", "P-004"]
    assert len(inventory.operations) == 2
    assert notifier.messages[0] == "Ordered 18 x P-001: PO-0001"


def test_cli_demo_runs(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main([]) == cli.EXIT_OK
    output = capsys.readouterr().out
    assert "Cannot write off 100 item(s) of P-004" in output
    assert "Total warehouse value: 427110.00 UAH" in output


def test_cli_menu(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    answers = iter(
        [
            "1",
            "4",
            "P-002",
            "x",
            "5",
            "5",
            "P-002",
            "99",
            "6",
            "7",
            "price",
            "8",
            "3",
            "P-010",
            "Desk",
            "100",
            "2",
            "2",
            "P-010",
            "9",
            "0",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert cli.main(["menu"]) == cli.EXIT_OK
    output = capsys.readouterr().out
    assert "P-002 quantity is now 8" in output
    assert "Please enter an integer." in output
    assert "Error: Cannot write off 99" in output
    assert "Product added." in output
    assert "Unknown command." in output
    assert "Goodbye." in output


def test_cli_import(
    config_file: Callable[..., Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["import", "--config", str(config_file())]) == cli.EXIT_OK
    assert json.loads(capsys.readouterr().out)["valid"] == 4
    assert cli.main(["import", "--config", str(config_file()), "--strict"]) == cli.EXIT_INVALID_DATA
    assert cli.main(["import", "--config", str(tmp_path / "nope.yaml")]) == cli.EXIT_CONFIG_ERROR
    (tmp_path / "stock.csv").unlink()
    assert cli.main(["import", "--config", str(config_file())]) == cli.EXIT_INPUT_ERROR


def test_lab_demos_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lab02_main.main()
    project_root = Path(__file__).resolve().parents[2]
    monkeypatch.chdir(tmp_path)
    lab03_main.main(
        [str(project_root / "data" / "input.csv"), str(project_root / "data" / "movements.csv")]
    )
    output = capsys.readouterr().out
    assert "Operation history (deque)" in output
    assert "valid records=12, invalid records=4" in output
    assert (tmp_path / "output" / "low_stock.csv").exists()
