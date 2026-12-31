# SPDX-License-Identifier: LGPL-2.1-or-later
# FreeCAD runs this file at start. All code is in the package tryout/.
import tryout.command
import tryout.workbench

tryout.command.install()
tryout.workbench.install()
