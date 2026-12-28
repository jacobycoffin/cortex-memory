"""Hermes registration for an operator-configured, private Blood store."""
import json
from pathlib import Path


def register(ctx):
    from .hermes_bridge import BloodProvider, OutputHooks

    # Load only this plugin's sibling configuration. Never infer a store
    # from the current working directory, session input or another profile.
    config = json.loads(Path(__file__).with_name("blood.json").read_text(encoding="utf-8"))
    if (not isinstance(config, dict) or set(config) - {"model_dir", "ort_lib"} != {"binary", "db", "auto_capture"}
            or type(config["auto_capture"]) is not bool
            or not all(isinstance(config[key], str) and Path(config[key]).is_absolute()
                       for key in ("binary", "db"))):
        raise ValueError("Expected absolute binary and db paths and a boolean auto_capture")
    hooks = OutputHooks()
    provider = BloodProvider(config["binary"], config["db"], channel="private",
                             hooks=hooks, model_dir=config.get("model_dir"), ort_lib=config.get("ort_lib"),
                             background_preload=True, auto_capture=config["auto_capture"])
    if not provider.is_available():
        raise RuntimeError("Cortex Blood executable or database unavailable")
    ctx.register_memory_provider(provider)
    ctx.register_hook("transform_llm_output", hooks.transform_llm_output)
