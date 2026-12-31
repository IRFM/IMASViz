# Copyright holders : Commissariat à l'Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C
# open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted
# upon downloading the software and/or exercising any of the rights granted
# under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""Entry point: ``python -m scripts.agent_dataset [--out dataset]``.

The environment is settled before any imasviz import, the same way
``tests/conftest.py`` settles it: ``QVizGlobalValues`` reads it at
import time and can stop the process.
"""

import os
import sys

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))

os.environ['VIZ_HOME'] = _REPO_ROOT
os.environ.setdefault('IMAS_VERSION', '4.0.0')
os.environ['UDA_DISABLED'] = '1'
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)


def main(argv=None):
    from scripts.agent_dataset.generate import main as _main
    return _main(argv)


if __name__ == '__main__':
    sys.exit(main())
