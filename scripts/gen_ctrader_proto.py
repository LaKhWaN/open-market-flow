"""Regenerate the cTrader Open API protobuf modules (run from backend/: uv run python ../scripts/gen_ctrader_proto.py)."""

import re
import subprocess
import sys
from pathlib import Path

PROTO_DIR = Path(__file__).resolve().parent.parent / "backend/src/omf/adapters/ctrader/proto"


def main() -> None:
    protos = sorted(PROTO_DIR.glob("*.proto"))
    subprocess.run(
        [
            sys.executable,
            "-m",
            "grpc_tools.protoc",
            f"-I{PROTO_DIR}",
            f"--python_out={PROTO_DIR}",
            f"--pyi_out={PROTO_DIR}",
            *map(str, protos),
        ],
        check=True,
    )
    # protoc emits top-level imports; make them package-relative.
    for py in [*PROTO_DIR.glob("*_pb2.py"), *PROTO_DIR.glob("*_pb2.pyi")]:
        text = py.read_text()
        py.write_text(re.sub(r"^import (OpenApi\w+_pb2) as", r"from . import \1 as", text, flags=re.M))


if __name__ == "__main__":
    main()
