from tests.fixtures.engine import SESSION_DATE, ist, make_1m, make_5m_series, synthetic_day


def test_make_1m_is_key_first_and_consecutive() -> None:
    cs = make_1m("NSE_EQ|X", "09:15", [(1.0, 2.0, 0.5, 1.5), (1.5, 2.5, 1.0, 2.0)], oi=7.0)
    assert [c.ts for c in cs] == [ist("09:15"), ist("09:16")]
    assert {c.instrument_key for c in cs} == {"NSE_EQ|X"}
    assert [c.oi for c in cs] == [7.0, 7.0]


def test_make_5m_series_steps_five_minutes() -> None:
    cs = make_5m_series("NSE_EQ|X", "09:15", [(1.0, 2.0, 0.5, 1.5)] * 3)
    assert [c.ts for c in cs] == [ist("09:15"), ist("09:20"), ist("09:25")]
    assert all(c.interval == "5m" for c in cs)


def test_synthetic_day_shape_and_determinism() -> None:
    a = synthetic_day(n_stocks=9, seed=4)
    b = synthetic_day(n_stocks=9, seed=4)
    assert a == b
    assert a.session_date == SESSION_DATE
    assert len(a.universe) == 9
    for m in a.universe:
        eq = a.candles_1m[m.equity.instrument_key]
        assert len(eq) == 375 and eq[0].ts == ist("09:15") and eq[-1].ts == ist("15:29")
        assert m.future is not None and len(a.futures_1m[m.future.instrument_key]) == 375
        ctx = a.day_context[m.symbol]
        assert ctx.adr is not None and ctx.adr > 0 and ctx.prev_close is not None


def test_synthetic_day_has_up_and_down_movers() -> None:
    day = synthetic_day(n_stocks=12, seed=1)
    moves = []
    for m in day.universe:
        cs = day.candles_1m[m.equity.instrument_key]
        moves.append(cs[-1].close - cs[0].open)
    assert any(x > 0 for x in moves) and any(x < 0 for x in moves)
