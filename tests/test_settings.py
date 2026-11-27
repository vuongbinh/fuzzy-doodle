import pytest

from src.settings import NotConfigured, SetupFailed, load_settings, run_setup


def setup(tmp_path, answers, secret="sk-test", env=None, fail=None):
    replies, lines = iter(answers), []

    def test(settings):
        if fail:
            raise RuntimeError(f"401 bad key {fail}")

    result = run_setup(
        env or {},
        tmp_path / ".env",
        lambda prompt: next(replies),
        lambda prompt: secret,
        lines.append,
        test,
    )
    return result, "\n".join(lines)


def env_text(tmp_path):
    return (tmp_path / ".env").read_text(encoding="utf-8")


def test_unconfigured_is_explained(tmp_path):
    with pytest.raises(NotConfigured, match="NEWSGRAPH_PROVIDER"):
        load_settings({}, tmp_path / ".env")


def test_missing_key_is_named(tmp_path):
    env = {"NEWSGRAPH_PROVIDER": "openai", "NEWSGRAPH_MODEL": "m"}
    with pytest.raises(NotConfigured, match="OPENAI_API_KEY"):
        load_settings(env, tmp_path / ".env")


def test_setup_saves_and_keeps_other_lines(tmp_path):
    (tmp_path / ".env").write_text("OTHER=1\n", encoding="utf-8")
    result, output = setup(tmp_path, ["1", ""])
    assert (result.provider, result.model) == ("anthropic", "claude-haiku-5-5")
    assert load_settings({}, tmp_path / ".env") == result
    assert "OTHER=1" in env_text(tmp_path)
    assert "sk-test" not in output


def test_environment_overrides_file_and_warns(tmp_path):
    env = {"NEWSGRAPH_MODEL": "from-env"}
    _, output = setup(tmp_path, ["openai", "from-file"], env=env)
    assert load_settings(env, tmp_path / ".env").model == "from-env"
    assert "NEWSGRAPH_MODEL" in output and "from-env" not in output


def test_existing_key_is_used_but_not_copied(tmp_path):
    env = {"ANTHROPIC_API_KEY": "sk-shell"}
    result, _ = setup(tmp_path, ["1", ""], secret="", env=env)
    assert result.api_key == "sk-shell"
    assert "sk-shell" not in env_text(tmp_path)


def test_switching_provider_clears_base_url(tmp_path):
    setup(tmp_path, ["4", "", "qwen"])
    assert load_settings({}, tmp_path / ".env").base_url == "http://localhost:11434"
    setup(tmp_path, ["2", "m"])
    assert load_settings({}, tmp_path / ".env").base_url == ""


def test_compatible_service_does_not_take_openai_key(tmp_path):
    env = {"OPENAI_API_KEY": "sk-private"}
    result, _ = setup(tmp_path, ["5", "http://x/v1", "m"], secret="", env=env)
    assert result.api_key == ""


def test_saved_key_is_not_sent_to_a_new_address(tmp_path):
    setup(tmp_path, ["5", "http://old/v1", "m"], secret="sk-old")
    same, _ = setup(tmp_path, ["5", "http://old/v1", "m"], secret="")
    assert same.api_key == "sk-old"
    new, _ = setup(tmp_path, ["5", "http://new/v1", "m"], secret="")
    assert new.api_key == ""
    assert load_settings({}, tmp_path / ".env").api_key == ""
    assert "sk-old" not in env_text(tmp_path)


def test_failed_connection_saves_nothing_and_hides_key(tmp_path):
    with pytest.raises(SetupFailed) as error:
        setup(tmp_path, ["1", ""], fail="sk-test")
    assert "sk-test" not in str(error.value) and "401" in str(error.value)
    assert not (tmp_path / ".env").exists()


@pytest.mark.parametrize(
    "answers,secret",
    [(["9", "x", "0"], "k"), (["1", ""], ""), (["2", ""], "k"), (["5", "nourl"], "")],
)
def test_bad_input_is_refused(tmp_path, answers, secret):
    with pytest.raises(SetupFailed):
        setup(tmp_path, answers, secret=secret)
