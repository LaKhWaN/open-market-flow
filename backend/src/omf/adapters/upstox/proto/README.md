# Upstox market-data feed proto

- `MarketDataFeed.proto` is downloaded unchanged from
  https://assets.upstox.com/feed/market-data-feed/v3/MarketDataFeed.proto
- `MarketDataFeed_pb2.py` / `.pyi` are generated from it (do not edit):

      cd backend
      uv run python -m grpc_tools.protoc -I src/omf/adapters/upstox/proto \
        --python_out=src/omf/adapters/upstox/proto --pyi_out=src/omf/adapters/upstox/proto \
        src/omf/adapters/upstox/proto/MarketDataFeed.proto

Re-download and regenerate when Upstox publishes a new feed version, then run the feed tests.
