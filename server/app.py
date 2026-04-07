"""FastAPI app for DebugEnviornment."""

try:
    from openenv.core.env_server.http_server import create_app
except Exception as e:  # pragma: no cover
    raise ImportError(
        "openenv is required for the web interface. Install dependencies with '\n    uv sync\n'"
    ) from e

try:
    from ..models import DebugEnviornmentAction, DebugEnviornmentObservation
    from ..ui.gradio_ui import build_debug_enviornment_ui
    from .debug_enviornment import DebugEnviornment
except (ImportError, ModuleNotFoundError):
    from models import DebugEnviornmentAction, DebugEnviornmentObservation
    from server.debug_enviornment import DebugEnviornment
    from ui.gradio_ui import build_debug_enviornment_ui


app = create_app(
    DebugEnviornment,
    DebugEnviornmentAction,
    DebugEnviornmentObservation,
    env_name="debug_enviornment",
    max_concurrent_envs=1,
    gradio_builder=build_debug_enviornment_ui,
)


def main(host: str = "0.0.0.0", port: int = 8000):
    """Run the local FastAPI server."""
    import uvicorn

    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.host == "0.0.0.0" and args.port == 8000:
        main()
    else:
        main(host=args.host, port=args.port)
