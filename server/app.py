"""FastAPI app for DebugEnvironment."""

from openenv.core.env_server.http_server import create_app

from dbg_env.models import DebugEnvironmentAction, DebugEnvironmentObservation
from dbg_env.server.debug_environment import DebugEnvironment
from dbg_env.ui.gradio_ui import build_debug_environment_ui


app = create_app(
    DebugEnvironment,
    DebugEnvironmentAction,
    DebugEnvironmentObservation,
    env_name="debug_environment",
    max_concurrent_envs=1,
    gradio_builder=build_debug_environment_ui,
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
