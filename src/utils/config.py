import os
from typing import Any, Dict
import yaml


def load_config(config_path: str = "configs/config.yaml") -> Dict[str, Any]:
    """Loads configuration dictionary from a YAML file.

    If the file is not found at the direct path, searches relative to the project root.
    """
    if not os.path.exists(config_path):
        current_dir = os.path.abspath(os.path.dirname(__file__))
        project_root = os.path.abspath(os.path.join(current_dir, "..", ".."))
        fallback_path = os.path.join(project_root, config_path)
        if os.path.exists(fallback_path):
            config_path = fallback_path
        else:
            raise FileNotFoundError(
                f"Config file not found at {config_path} or {fallback_path}"
            )

    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    return config
