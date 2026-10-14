"""Hand-built 5-min series for order-block tests. Index → time: i0 = 09:15, step 5 min."""

Bar = tuple[float, float, float, float]

BASE: list[Bar] = [
    (100.0, 101.0, 99.5, 100.5),  # i0 09:15
    (100.5, 102.0, 100.0, 101.5),  # i1 09:20
    (101.5, 105.0, 101.0, 104.0),  # i2 09:25  swing high 105 (confirmed 09:40)
    (104.0, 104.5, 102.0, 102.5),  # i3 09:30
    (102.5, 103.0, 100.5, 101.0),  # i4 09:35
    (101.0, 101.5, 99.0, 99.5),  # i5 09:40
    (99.5, 100.0, 98.0, 98.5),  # i6 09:45  last bearish candle, leg low 98 → OB 98–100
    (98.5, 101.0, 98.2, 100.8),  # i7 09:50
    (100.8, 104.8, 100.6, 104.6),  # i8 09:55
    (104.6, 107.0, 104.5, 106.5),  # i9 10:00  BOS: close 106.5 > 105
]

# No FVG in the leg, but BOS close − OB high (6.5) >= mean 5-min range (3.08) → "range"
RANGE: list[Bar] = [*BASE[:8], (100.8, 104.8, 99.9, 104.6), (104.6, 107.0, 100.9, 106.5)]

# No FVG and BOS close − OB high (2.5) < mean range (3.48) → discarded
DISCARD: list[Bar] = [
    *BASE[:6],
    (99.5, 104.0, 98.0, 98.5),
    BASE[7],
    (100.8, 104.8, 99.9, 104.6),
    (104.6, 107.0, 100.9, 106.5),
]

# 10:00 candle wicks to 107 but closes 104.9 < 105: no BOS. 10:05 closes 105.6 → BOS then.
WICK_ONLY: list[Bar] = [*BASE[:9], (104.6, 107.0, 104.5, 104.9)]
WICK_THEN_CLOSE: list[Bar] = [*WICK_ONLY, (104.9, 106.0, 104.8, 105.6)]

# After BASE: 10:10 trades into zone (low 99.8 <= 100) → tested; 10:15 closes 97.5 < 98 → invalid.
# The 10:15 close also breaks the 09:45 swing low (98) → a bearish OB on the 10:05 candle (105.8–107.5).
TEST_THEN_INVALID: list[Bar] = [
    *BASE,
    (106.5, 107.5, 105.8, 107.0),  # i10 10:05
    (107.0, 107.2, 99.8, 100.5),  # i11 10:10
    (100.5, 101.0, 97.0, 97.5),  # i12 10:15
]

# Same candle trades into and closes below the zone.
SAME_CANDLE: list[Bar] = [*BASE, (106.5, 107.5, 105.8, 107.0), (107.0, 107.2, 97.0, 97.5)]
