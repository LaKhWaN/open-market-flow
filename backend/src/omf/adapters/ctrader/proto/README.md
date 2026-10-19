# cTrader Open API protos

- The four `*.proto` files are downloaded unchanged from
  https://github.com/spotware/openapi-proto-messages at commit
  `3fd8bddfbe0cfc2ecfda079623dc4e498af11e66` (MIT licence, Copyright (c) 2021 Spotware; see `NOTICE`), e.g.
  `https://raw.githubusercontent.com/spotware/openapi-proto-messages/3fd8bddfbe0c/OpenApiMessages.proto`.
- `*_pb2.py` / `*_pb2.pyi` are generated from them (do not edit). Regenerate with:

      cd backend
      uv run python ../scripts/gen_ctrader_proto.py

  The script runs `grpc_tools.protoc` and rewrites the generated imports to package-relative form.

Re-download and regenerate when Spotware publishes new messages, then run `tests/unit/ctrader`.
