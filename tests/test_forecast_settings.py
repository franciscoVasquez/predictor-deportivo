from predictor.forecast import ModelSettings

CFG = {"model": {"type": "dixon-coles", "ridge": 3.0, "max_goals": 10, "train_window_days": 1460,
                 "time_decay_xi": 0.002, "shots_weight": 0.3, "sharpen": 1.25,
                 "leagues": {"D1": {"sharpen": 1.0, "ridge": 6.0}}}}


def test_league_overrides_replace_only_their_keys() -> None:
    d1 = ModelSettings.from_config(CFG, "D1")
    assert (d1.sharpen, d1.ridge, d1.xi, d1.shots_weight) == (1.0, 6.0, 0.002, 0.3)


def test_league_without_overrides_uses_global() -> None:
    assert ModelSettings.from_config(CFG, "SP1") == ModelSettings.from_config(CFG)
    assert ModelSettings.from_config(CFG).sharpen == 1.25
