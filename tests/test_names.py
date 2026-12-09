from predict.names import Aliases, normalize


def test_normalize_strips_accents_punctuation_and_club_tokens():
    assert normalize("Club Atlético de Madrid") == "atletico madrid"
    assert normalize("FC Bayern München") == "bayern munchen"
    assert normalize("1. FC Köln") == "koln"
    assert normalize("AC Milan") == "milan"


def test_user_alias(tmp_path):
    path = tmp_path / "a.toml"
    path.write_text('[user]\n"Man Utd" = ["Manchester United FC"]\nreal = ["Real Madrid CF", "Real Betis Balompié"]\n')
    aliases = Aliases.load(path)
    assert aliases.user_alias("man utd") == ("Manchester United FC",)
    assert len(aliases.user_alias("REAL")) == 2
    assert aliases.user_alias("arsenal") == ()


def test_map_source_name_override_then_fuzzy(tmp_path):
    path = tmp_path / "a.toml"
    path.write_text('[football_data_couk]\n"Man United" = "Manchester United FC"\n')
    aliases = Aliases.load(path)
    canonical = ["Manchester United FC", "Manchester City FC", "Arsenal FC"]
    assert aliases.map_source_name("football_data_couk", "Man United", canonical) == "Manchester United FC"
    assert aliases.map_source_name("football_data_couk", "Arsenal", canonical) == "Arsenal FC"
    assert aliases.map_source_name("football_data_couk", "Nowhere Rovers", canonical) is None


def test_find_in_source(tmp_path):
    path = tmp_path / "a.toml"
    path.write_text('[football_data_couk]\n"Man United" = "Manchester United FC"\n')
    aliases = Aliases.load(path)
    names = ["Man United", "Man City", "Arsenal"]
    assert aliases.find_in_source("football_data_couk", "Manchester United FC", names) == "Man United"
    assert aliases.find_in_source("football_data_couk", "Arsenal FC", names) == "Arsenal"
    assert aliases.find_in_source("football_data_couk", "Chelsea FC", names) is None


def test_checked_in_file_loads():
    Aliases.load()
