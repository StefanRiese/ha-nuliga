"""Load the client as the package ``nuliga_client``.

The client must not be imported through ``custom_components.nuliga``, because that
package imports Home Assistant. Putting ``custom_components/nuliga`` on sys.path
is not an option either: its ``calendar.py`` would shadow the standard library.
"""

import importlib.util
import sys
from pathlib import Path

CLIENT = Path(__file__).parent.parent / "custom_components" / "nuliga" / "client"

if "nuliga_client" not in sys.modules:
    spec = importlib.util.spec_from_file_location(
        "nuliga_client", CLIENT / "__init__.py", submodule_search_locations=[str(CLIENT)]
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["nuliga_client"] = module
    spec.loader.exec_module(module)
