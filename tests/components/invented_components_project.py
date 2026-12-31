"""Project module of an invented bike shop, laid beside composants.py under the name components_project.py by the test cases."""
import os
from pathlib import Path

INVENTORY = "docs/components.yaml"
GUIDE = "docs/updating.md"

NODE_VERSION_FILE = "shop/.node-version"
NODE_COMPONENT = "node-shop"
NODE_LABEL = "Node of the shop"
NPM_ROOT = "shop"
NPM_WORKSPACES = ("contract", "server", "front")

SKILLS_FOLDER = ".claude/skills"
EXTERNAL_MODULE = ".claude/skills/bmad-bmb-setup/assets/module.yaml"
MODULE_SCRIPTS = ("_bmad/scripts", "_bmad/method/scripts")

TEST_LAUNCHER = "tests/run_all.sh"
CI_IMAGE_FILE = "ci/Dockerfile"
INSTALL_SCRIPT = "tools/install.sh"
INSTALL_PREREQUISITES = "tools/install_prerequisites.py"

LIBRARY_MODEL = ("tools/library.py", "EMBED_MODEL")
SORTING_MODEL = ("tools/sorting.py", "DEFAULT_CONFIG")

PRIVATE_TOOLS = {"build_shop", "publish_shop"}

VARIABLES_PREFIX = "SHOP_COMPONENTS_"
TODAY_VARIABLE = "SHOP_TODAY"

USER_AGENT = "bike-shop-components"


def data_folder(env):
    return Path(env.get("BIKE_DATA") or Path(env.get("HOME") or Path.home()) / ".bike-data").expanduser()
