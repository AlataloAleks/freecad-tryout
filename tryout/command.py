# SPDX-License-Identifier: LGPL-2.1-or-later
"""Toolbar button and menu entry in every workbench."""
import os

import FreeCADGui as Gui

ICON = os.path.join(os.path.dirname(os.path.dirname(__file__)), "icons", "TryOut.svg")


class TryOut:
    def GetResources(self):
        return {"MenuText": "Try out", "Pixmap": ICON,
                "ToolTip": "Move, hide and look through parts without changing the model"}

    def IsActive(self):
        return True

    def Activated(self, *_):
        from . import panel
        panel.toggle()


class Everywhere:
    """Adds the command to the View menu and the View toolbar of all workbenches."""

    def modifyMenuBar(self):
        return [{"insert": "TryOut_Panel", "menuItem": "Std_ViewCreate"}]

    def modifyToolBars(self):
        return [{"append": "TryOut_Panel", "toolBar": "View"}]


_everywhere = Everywhere()


def install():
    Gui.addCommand("TryOut_Panel", TryOut())
    Gui.addWorkbenchManipulator(_everywhere)
