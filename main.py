#!/usr/bin/env python3
"""
Punto de entrada de Converter TUI.
Uso: python main.py
"""
from converter.tui.app import ConverterApp


def main() -> None:
    app = ConverterApp()
    app.run()


if __name__ == "__main__":
    main()
