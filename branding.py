"""Shared desktop and Qt application artwork."""
from pathlib import Path
from PyQt6.QtGui import QIcon

ICON_PATH = Path(__file__).with_name('assets') / 'hanmeimei/hanmeimei-portrait.png'


def application_icon():
    return QIcon(str(ICON_PATH))
