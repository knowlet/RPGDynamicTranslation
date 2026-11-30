"""Pytest tests for install_plugin.py.

The TextManager checks load DynamicTranslation.js with Node.js.
Node.js must be on PATH to run this file.
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest


# Add project root for imports
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def _make_rpg_project(tmp_path, with_js=True, with_plugins=True):
    """Create a minimal RPG Maker project structure under tmp_path."""
    www = tmp_path / "www"
    www.mkdir()
    if with_js:
        js = www / "js"
        js.mkdir()
        if with_plugins:
            plugins = js / "plugins"
            plugins.mkdir()
    return tmp_path


def _make_plugins_js(tmp_path, plugins_list=None):
    """Create plugins.js with optional plugin entries."""
    plugins_path = tmp_path / "www" / "js" / "plugins.js"
    plugins_path.parent.mkdir(parents=True, exist_ok=True)
    data = plugins_list if plugins_list is not None else []
    with open(plugins_path, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=2))
    return plugins_path


_TEXT_MANAGER_BASIC_JS = r"""
const fs = require('fs');
const path = require('path');
global.window = global;
global.XMLHttpRequest = class XMLHttpRequest {
    open(method, url) {
        this.method = method;
        this.url = url;
        if (process.env.REWRITE_URL) {
            this.url = process.env.REWRITE_URL;
        }
    }
    overrideMimeType() {}
    send() {
        const wwwDir = path.resolve(process.env.WWW_DIR);
        const requested = path.resolve(wwwDir, this.url);
        const relative = path.relative(wwwDir, requested);
        const inside = relative === '' || (
            !relative.startsWith('..' + path.sep) &&
            relative !== '..' &&
            !path.isAbsolute(relative)
        );
        if (!inside || !fs.existsSync(requested) || !fs.statSync(requested).isFile()) {
            this.status = 404;
            this.responseText = '';
            if (this.onload) this.onload();
            return;
        }
        this.status = 200;
        this.responseText = fs.readFileSync(requested, 'utf8');
        if (this.onload) this.onload();
    }
};
global.PluginManager = {
    parameters: () => ({
        'Default Language': 'zh',
        'Translation Path': 'translations/',
        'Auto Detect Translations': 'false',
        'Translation Mode': 'simple'
    })
};
global.$dataSystem = {
    terms: { basic: ['Level'], params: [], commands: [], messages: {} },
    currencyUnit: 'G'
};
global.TextManager = {
    basic: (id) => global.$dataSystem.terms.basic[id],
    param: () => '',
    command: () => '',
    message: () => '',
    getter: () => ({ get: () => '' }),
    currencyUnit: 'G'
};
global.SceneManager = { _scene: null };
global.ConfigManager = { makeData: () => ({}), applyData() {}, language: 'zh' };
global.Game_Interpreter = class { pluginCommand() {} };
global.Game_Message = class { add() {} };
global.Window_Message = class { startMessage() {} };
global.Window_Options = class {
    makeCommandList() {}
    addCommand() {}
    statusText() {}
    processOk() {}
    redrawCurrentItem() {}
    index() { return 0; }
    commandSymbol() { return 'language'; }
};
global.SoundManager = { playCursor() {} };
global.DataManager = { onLoad() {} };
global.Scene_Base = class { create() {} };
global.Window_Command = class { processOk() {} };
eval(fs.readFileSync(process.env.PLUGIN_PATH, 'utf8'));
fs.writeFileSync(process.env.RESULT_PATH, TextManager.basic(0), 'utf8');
"""


def _text_manager_basic(installed_path, request_url=None):
    """Load the dictionary the plugin requests and read TextManager.basic(0).

    The mock resolves that URL under the project www directory. A missing
    file is a 404. Node.js must be on PATH.
    """
    installed_path = Path(installed_path)
    result_path = installed_path.parent / "text-manager-basic.txt"
    env = os.environ.copy()
    env["WWW_DIR"] = str(installed_path.parent.parent)
    env["PLUGIN_PATH"] = str(PROJECT_ROOT / "DynamicTranslation.js")
    env["RESULT_PATH"] = str(result_path)
    env.pop("REWRITE_URL", None)
    if request_url is not None:
        env["REWRITE_URL"] = request_url
    completed = subprocess.run(
        ["node", "-e", _TEXT_MANAGER_BASIC_JS],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    return result_path.read_text(encoding="utf-8")


def _install_translation_from_file(tmp_path, content, filename):
    """Create project, write file, run install_translation, return result."""
    _make_rpg_project(tmp_path)
    (tmp_path / filename).write_text(content, encoding="utf-8")
    from install_plugin import install_translation

    # For traditional structure, www_dir is tmp_path / "www"
    www_dir = tmp_path / "www"
    return install_translation(str(tmp_path), str(www_dir))


class TestGetPaths:
    """Tests for get_paths()."""

    def test_valid_project_directory(self, tmp_path):
        _make_rpg_project(tmp_path)
        with patch("sys.argv", ["install_plugin.py", str(tmp_path)]):
            from install_plugin import get_paths

            target_dir, www_dir, script_dir = get_paths()
            assert Path(target_dir) == tmp_path.resolve()
            assert Path(www_dir) == (tmp_path / "www").resolve()
            assert Path(script_dir).is_dir()

    def test_uses_cwd_when_no_arg(self, tmp_path):
        _make_rpg_project(tmp_path)
        with patch("sys.argv", ["install_plugin.py"]), patch(
            "os.getcwd", return_value=str(tmp_path)
        ):
            from install_plugin import get_paths

            target_dir, _, _ = get_paths()
            assert Path(target_dir) == tmp_path.resolve()

    def test_invalid_target_directory_exits(self, tmp_path):
        bad_dir = tmp_path / "nonexistent"
        with patch("sys.argv", ["install_plugin.py", str(bad_dir)]):
            from install_plugin import get_paths

            with pytest.raises(SystemExit):
                get_paths()

    def test_missing_www_and_js_exits(self, tmp_path):
        """Directory with neither www/js/ nor js/ structure should exit."""
        tmp_path.mkdir(exist_ok=True)
        with patch("sys.argv", ["install_plugin.py", str(tmp_path)]):
            from install_plugin import get_paths

            with pytest.raises(SystemExit) as exc_info:
                get_paths()
            assert "Expected RPG Maker project" in str(exc_info.value)

    def test_exported_structure_without_www(self, tmp_path):
        """Exported/flat structure (js/ directly) should work."""
        (tmp_path / "js").mkdir(parents=True)
        with patch("sys.argv", ["install_plugin.py", str(tmp_path)]):
            from install_plugin import get_paths

            target_dir, www_dir, script_dir = get_paths()
            assert Path(target_dir) == tmp_path.resolve()
            assert Path(www_dir) == tmp_path.resolve()  # www_dir = target_path for exported structure

    def test_missing_js_dir_returns_paths_with_warning(self, tmp_path, capsys):
        """Traditional structure with www but no js should still work (with warning)."""
        (tmp_path / "www" / "js").mkdir(parents=True)
        with patch("sys.argv", ["install_plugin.py", str(tmp_path)]):
            from install_plugin import get_paths

            target_dir, www_dir, script_dir = get_paths()
            assert Path(target_dir) == tmp_path.resolve()
            assert Path(www_dir) == (tmp_path / "www").resolve()

    def test_unicode_path_invalid_exits_with_message(self, tmp_path):
        """Path with CJK characters, no www/js or js, exits with helpful message."""
        unicode_dir = tmp_path / "被囚禁的玛丽公主和淫乱的魔物城（囚われのマリー姫と淫堕の魔物城）"
        unicode_dir.mkdir()
        with patch("sys.argv", ["install_plugin.py", str(unicode_dir)]):
            from install_plugin import get_paths

            with pytest.raises(SystemExit) as exc_info:
                get_paths()
        msg = str(exc_info.value)
        assert "Invalid target directory:" in msg
        assert "Expected RPG Maker project" in msg
        assert "被囚禁的玛丽公主" in msg

    def test_unicode_path_valid_project(self, tmp_path):
        """Path with CJK characters and valid www structure succeeds."""
        unicode_dir = tmp_path / "被囚禁的玛丽公主（囚われのマリー姫）"
        unicode_dir.mkdir()
        _make_rpg_project(unicode_dir)
        with patch("sys.argv", ["install_plugin.py", str(unicode_dir)]):
            from install_plugin import get_paths

            target_dir, www_dir, script_dir = get_paths()
            assert Path(target_dir) == unicode_dir.resolve()
            assert (Path(www_dir) / "js" / "plugins").exists()


class TestCopyPluginFile:
    """Tests for copy_plugin_file()."""

    def test_copies_plugin_successfully(self, tmp_path):
        _make_rpg_project(tmp_path)
        script_dir = PROJECT_ROOT
        plugin_src = script_dir / "DynamicTranslation.js"
        if not plugin_src.exists():
            pytest.skip("DynamicTranslation.js not found in project")

        from install_plugin import copy_plugin_file

        copy_plugin_file(str(script_dir), str(tmp_path / "www"))
        dest = tmp_path / "www" / "js" / "plugins" / "DynamicTranslation.js"
        assert dest.exists()
        assert dest.read_bytes() == plugin_src.read_bytes()

    def test_creates_plugins_dir_when_missing(self, tmp_path, capsys):
        # www/js exists but www/js/plugins does not - should create it automatically
        (tmp_path / "www" / "js").mkdir(parents=True)
        plugin_src = PROJECT_ROOT / "DynamicTranslation.js"
        if not plugin_src.exists():
            pytest.skip("DynamicTranslation.js not found")

        from install_plugin import copy_plugin_file

        copy_plugin_file(str(PROJECT_ROOT), str(tmp_path / "www"))
        # Should create plugins directory and copy file
        plugins_dir = tmp_path / "www" / "js" / "plugins"
        assert plugins_dir.exists()
        assert (plugins_dir / "DynamicTranslation.js").exists()
        out = capsys.readouterr().out
        assert "Creating plugins directory" in out
        assert "Plugin copied successfully" in out

    def test_exported_structure_with_js_plugins_works(self, tmp_path, capsys):
        """Exported structure: js/plugins exists without www - should work."""
        (tmp_path / "js" / "plugins").mkdir(parents=True)
        plugin_src = PROJECT_ROOT / "DynamicTranslation.js"
        if not plugin_src.exists():
            pytest.skip("DynamicTranslation.js not found")

        from install_plugin import copy_plugin_file

        # For exported structure, target_dir is the project root
        copy_plugin_file(str(PROJECT_ROOT), str(tmp_path))
        dest = tmp_path / "js" / "plugins" / "DynamicTranslation.js"
        assert dest.exists()
        assert dest.read_bytes() == plugin_src.read_bytes()


class TestUpdatePluginsJs:
    """Tests for update_plugins_js()."""

    def test_adds_plugin_to_empty_list(self, tmp_path):
        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(tmp_path, [])
        plugins_path.write_text(
            "var $plugins = " + plugins_path.read_text(encoding="utf-8") + ";\n",
            encoding="utf-8",
        )
        with patch("sys.argv", ["install_plugin.py", str(tmp_path)]):
            from install_plugin import update_plugins_js

            update_plugins_js(str(tmp_path / "www"))
        content = plugins_path.read_text(encoding="utf-8")
        assert content.startswith("var $plugins = ")
        assert "DynamicTranslation" in content
        assert '"name":"DynamicTranslation"' in content.replace(" ", "")

    def test_adds_plugin_to_existing_list(self, tmp_path):
        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(
            tmp_path, [{"name": "SomeOtherPlugin", "status": True}]
        )
        plugins_path.write_text(
            "var $plugins = " + plugins_path.read_text(encoding="utf-8") + ";\n",
            encoding="utf-8",
        )
        from install_plugin import update_plugins_js

        update_plugins_js(str(tmp_path / "www"))
        content = plugins_path.read_text(encoding="utf-8")
        assert content.startswith("var $plugins = ")
        assert "DynamicTranslation" in content
        assert "SomeOtherPlugin" in content

    def test_skips_when_plugin_already_registered(self, tmp_path, capsys):
        _make_rpg_project(tmp_path)
        # Compact assignment emitted by RPG Maker. A bare array is not registration.
        (tmp_path / "www" / "js").mkdir(parents=True, exist_ok=True)
        plugins_path = tmp_path / "www" / "js" / "plugins.js"
        plugins_path.write_text(
            'var $plugins = [{"name":"DynamicTranslation","status":true}];',
            encoding="utf-8",
        )
        original_content = plugins_path.read_text()

        from install_plugin import update_plugins_js

        update_plugins_js(str(tmp_path / "www"))
        new_content = plugins_path.read_text()
        assert new_content == original_content
        out = capsys.readouterr().out.lower()
        assert "skipping" in out

    @pytest.mark.parametrize("indent", [None, 2])
    def test_skips_existing_registration_with_json_whitespace(self, tmp_path, indent):
        _make_rpg_project(tmp_path)
        plugins_path = tmp_path / "www" / "js" / "plugins.js"
        existing = [{
            "name": "DynamicTranslation",
            "status": False,
            "parameters": {"Default Language": "ja"},
        }]
        content = "var $plugins = " + json.dumps(existing, indent=indent) + ";\n"
        plugins_path.write_text(content, encoding="utf-8")

        from install_plugin import update_plugins_js

        update_plugins_js(str(tmp_path / "www"))

        # Existing status, user parameters and formatting must stay untouched.
        assert plugins_path.read_text(encoding="utf-8") == content

    @pytest.mark.parametrize("with_other_plugin", [False, True])
    def test_repeated_registration_is_idempotent(self, tmp_path, with_other_plugin):
        _make_rpg_project(tmp_path)
        existing = (
            [{"name": "OtherPlugin", "status": True}] if with_other_plugin else []
        )
        plugins_path = _make_plugins_js(tmp_path, existing)
        plugins_path.write_text(
            "var $plugins = " + plugins_path.read_text(encoding="utf-8") + ";\n",
            encoding="utf-8",
        )

        from install_plugin import update_plugins_js

        update_plugins_js(str(tmp_path / "www"))
        first_install = plugins_path.read_text(encoding="utf-8")
        update_plugins_js(str(tmp_path / "www"))
        second_install = plugins_path.read_text(encoding="utf-8")

        assert second_install == first_install
        entries = json.loads(
            second_install.removeprefix("var $plugins = ").rstrip(";\n")
        )
        assert sum(entry["name"] == "DynamicTranslation" for entry in entries) == 1
        assert len(entries) == len(existing) + 1

    def test_handles_missing_plugins_js(self, tmp_path, capsys):
        _make_rpg_project(tmp_path)
        plugins_js = tmp_path / "www" / "js" / "plugins.js"
        if plugins_js.exists():
            plugins_js.unlink()

        from install_plugin import update_plugins_js

        update_plugins_js(str(tmp_path / "www"))
        out = capsys.readouterr().out
        assert "Warning" in out

    @pytest.mark.parametrize("suffix", [
        ";\n// documentation [optional]\n",
        ";\n/* preserve [this] comment */\n",
        ';\nconst audit = ["preserved"];\n',
        ' /* preserve comment before semicolon */;\n',
    ])
    def test_inserts_into_plugin_array_not_trailing_brackets(self, tmp_path, suffix):
        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(tmp_path)
        prefix = "// Generated by RPG Maker.\nvar $plugins =\n"
        plugins_path.write_text(prefix + "[]" + suffix, encoding="utf-8")

        from install_plugin import PLUGIN_CONFIG, update_plugins_js

        update_plugins_js(str(tmp_path / "www"))
        content = plugins_path.read_text(encoding="utf-8")
        entries, end = json.JSONDecoder().raw_decode(content, len(prefix))
        assert entries == [PLUGIN_CONFIG]
        assert content[end:] == suffix
        update_plugins_js(str(tmp_path / "www"))
        assert plugins_path.read_text(encoding="utf-8") == content

    @pytest.mark.parametrize("comment", [
        '// removed {"name": "DynamicTranslation"}\n',
        '/* removed {"name": "DynamicTranslation"} */\n',
    ])
    def test_name_in_leading_comment_is_not_registration(self, tmp_path, comment):
        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(tmp_path)
        prefix = comment + "var $plugins = "
        plugins_path.write_text(prefix + "[];\n", encoding="utf-8")

        from install_plugin import update_plugins_js

        update_plugins_js(str(tmp_path / "www"))
        content = plugins_path.read_text(encoding="utf-8")
        assert content.startswith(prefix)
        entries, _ = json.JSONDecoder().raw_decode(content, len(prefix))
        assert [entry["name"] for entry in entries] == ["DynamicTranslation"]

    def test_nested_name_is_not_registration(self, tmp_path):
        _make_rpg_project(tmp_path)
        other = {"name": "OtherPlugin", "parameters": {"name": "DynamicTranslation"}}
        plugins_path = _make_plugins_js(tmp_path, [other])
        prefix = "var $plugins = "
        plugins_path.write_text(
            prefix + plugins_path.read_text(encoding="utf-8") + ";\n",
            encoding="utf-8",
        )

        from install_plugin import update_plugins_js

        update_plugins_js(str(tmp_path / "www"))
        content = plugins_path.read_text(encoding="utf-8")
        entries, _ = json.JSONDecoder().raw_decode(content, len(prefix))
        assert entries[0] == other
        assert [entry["name"] for entry in entries] == ["OtherPlugin", "DynamicTranslation"]

    def test_escaped_existing_name_preserves_registration(self, tmp_path):
        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(tmp_path)
        content = r'var $plugins = [{"name":"Dynamic\u0054ranslation","status":false}];'
        plugins_path.write_text(content, encoding="utf-8")

        from install_plugin import update_plugins_js

        update_plugins_js(str(tmp_path / "www"))
        assert plugins_path.read_text(encoding="utf-8") == content

    @pytest.mark.parametrize("content", [
        'var $plugins = [{"name": "OtherPlugin"}; // ]\n',
        'var $plugins = [null];\n',
        'var $plugins = [{"name": "OtherPlugin"},];\n',
        'var unrelated = [];\n',
        'var $plugins = loadPlugins(); // []\n',
        'var $plugins = [].concat([]);\n',
        'var $plugins = []\n.concat([]);\n',
        'var $plugins = [{"name":"OtherPlugin"}][0];\n',
        '[]; var $plugins = [];\n',
        '[];\nvar $plugins = [{"name": "OtherPlugin"}];\n',
        '[] /* c */ ; $plugins = [];',
    ])
    def test_unsupported_or_malformed_list_is_unchanged(self, tmp_path, capsys, content):
        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(tmp_path)
        plugins_path.write_text(content, encoding="utf-8")

        from install_plugin import update_plugins_js

        assert update_plugins_js(str(tmp_path / "www")) is False
        assert plugins_path.read_text(encoding="utf-8") == content
        assert "Error:" in capsys.readouterr().out

    def test_cli_reports_registration_failure_without_claiming_completion(self, tmp_path):
        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(tmp_path)
        content = 'var $plugins = loadPlugins(); // []\n'
        plugins_path.write_text(content, encoding="utf-8")

        result = subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "install_plugin.py"), str(tmp_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

        assert result.returncode != 0
        assert "Registration failed" in result.stderr
        assert "Installation complete" not in result.stdout
        assert plugins_path.read_text(encoding="utf-8") == content

    def test_cli_rejects_bare_array_without_claiming_completion(self, tmp_path):
        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(tmp_path)
        plugins_path.write_text("[];", encoding="utf-8")

        result = subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "install_plugin.py"), str(tmp_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

        assert result.returncode != 0
        assert "Registration failed" in result.stderr
        assert "Installation complete" not in result.stdout
        assert "a bare array is not read by RPG Maker" in result.stdout
        assert plugins_path.read_text(encoding="utf-8") == "[];"

    @pytest.mark.parametrize(
        "character,escape",
        [("\u2028", r"\u2028"), ("\u2029", r"\u2029")],
        ids=["U+2028", "U+2029"],
    )
    def test_emitted_registration_escapes_js_line_terminator(
        self, tmp_path, monkeypatch, character, escape
    ):
        import install_plugin

        config = json.loads(json.dumps(install_plugin.PLUGIN_CONFIG))
        config["description"] = f"before{character}after"
        config["parameters"] = {
            **config["parameters"],
            "Note": f"key{character}value",
        }
        monkeypatch.setattr(install_plugin, "PLUGIN_CONFIG", config)

        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(tmp_path)
        plugins_path.write_text("var $plugins = [];\n", encoding="utf-8")

        assert install_plugin.update_plugins_js(str(tmp_path / "www")) is None
        content = plugins_path.read_text(encoding="utf-8")
        assert install_plugin.update_plugins_js(str(tmp_path / "www")) is None

        assert plugins_path.read_text(encoding="utf-8") == content
        assert character not in content
        assert escape in content
        entries = json.loads(content.removeprefix("var $plugins = ").rstrip(";\n"))
        assert entries == [config]

    def test_embed_json_escapes_both_line_separators_in_strings(self):
        from install_plugin import _embed_json_in_javascript

        value = {
            "line\u2028": "paragraph\u2029",
            "nested": ["both\u2028\u2029"],
        }
        literal = _embed_json_in_javascript(value)

        assert "\u2028" not in literal
        assert "\u2029" not in literal
        assert r"\u2028" in literal
        assert r"\u2029" in literal
        assert json.loads(literal) == value

    @pytest.mark.parametrize(
        "character",
        ["\u2028", "\u2029"],
        ids=["U+2028", "U+2029"],
    )
    def test_line_comment_ends_at_unicode_line_terminator(self, tmp_path, character):
        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(tmp_path)
        prefix = f"// hidden{character}var $plugins = "
        plugins_path.write_text(prefix + "[]", encoding="utf-8")

        from install_plugin import update_plugins_js

        update_plugins_js(str(tmp_path / "www"))
        content = plugins_path.read_text(encoding="utf-8")
        assert content.startswith(prefix)
        assert character not in content[len(prefix):]
        entries, _ = json.JSONDecoder().raw_decode(content, len(prefix))
        assert [entry["name"] for entry in entries] == ["DynamicTranslation"]

    @pytest.mark.parametrize(
        "character",
        ["\u2028", "\u2029"],
        ids=["U+2028", "U+2029"],
    )
    def test_code_after_unicode_line_terminator_is_not_comment_trivia(
        self, tmp_path, capsys, character
    ):
        # No semicolon: in JavaScript the comment ends at the line separator,
        # so injected() is a real statement and the assignment must be rejected.
        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(tmp_path)
        content = f"var $plugins = [] // end{character}injected();\n"
        plugins_path.write_text(content, encoding="utf-8")

        from install_plugin import update_plugins_js

        assert update_plugins_js(str(tmp_path / "www")) is False
        assert plugins_path.read_text(encoding="utf-8") == content
        assert "Error:" in capsys.readouterr().out

    @pytest.mark.parametrize(
        "character",
        ["\u2028", "\u2029"],
        ids=["U+2028", "U+2029"],
    )
    def test_statement_after_semicolon_and_line_separator_is_preserved(
        self, tmp_path, character
    ):
        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(tmp_path)
        suffix = f"; // end{character}injected();\n"
        plugins_path.write_text("var $plugins = []" + suffix, encoding="utf-8")

        from install_plugin import update_plugins_js

        update_plugins_js(str(tmp_path / "www"))
        content = plugins_path.read_text(encoding="utf-8")
        assert content.endswith(suffix)
        entries, end = json.JSONDecoder().raw_decode(
            content, len("var $plugins = ")
        )
        assert [entry["name"] for entry in entries] == ["DynamicTranslation"]
        assert content[end:] == suffix

    def test_bom_and_crlf_are_preserved(self, tmp_path):
        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(tmp_path)
        prefix = "\ufeff// generated\r\nvar $plugins = "
        suffix = ";\r\n// [optional]\r\n"
        plugins_path.write_bytes((prefix + "[]" + suffix).encode("utf-8"))

        from install_plugin import update_plugins_js

        update_plugins_js(str(tmp_path / "www"))
        content = plugins_path.read_bytes().decode("utf-8")
        assert content.startswith(prefix)
        entries, end = json.JSONDecoder().raw_decode(content, len(prefix))
        assert len(entries) == 1
        assert content[end:] == suffix

    def test_crlf_inside_nonempty_array_is_preserved(self, tmp_path):
        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(tmp_path)
        original = (
            'var $plugins =\r\n[\r\n{"name":"Other","status":true}\r\n];\r\n'
        )
        plugins_path.write_bytes(original.encode("utf-8"))

        from install_plugin import update_plugins_js

        update_plugins_js(str(tmp_path / "www"))
        content = plugins_path.read_bytes().decode("utf-8")
        assert content.startswith(
            'var $plugins =\r\n[\r\n{"name":"Other","status":true},\r\n'
        )
        assert content.endswith("}\r\n];\r\n")
        assert "\n" not in content.replace("\r\n", "")
        start = content.index("[")
        entries, _ = json.JSONDecoder().raw_decode(content, start)
        assert [entry["name"] for entry in entries] == ["Other", "DynamicTranslation"]

    @pytest.mark.parametrize("content", [
        "[];",
        "[];\n",
        "[]",
        "[] ; // trailing comment\n",
        "\ufeff[];\n",
        "// generated\n[];\n",
    ])
    def test_bare_array_is_rejected(self, tmp_path, capsys, content):
        # RPG Maker reads $plugins. A discarded array never registers the plugin.
        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(tmp_path)
        plugins_path.write_text(content, encoding="utf-8")

        from install_plugin import update_plugins_js

        assert update_plugins_js(str(tmp_path / "www")) is False
        assert plugins_path.read_text(encoding="utf-8") == content
        error = capsys.readouterr().out
        assert "Error:" in error
        assert "expected a $plugins = [...] assignment" in error
        assert "a bare array is not read by RPG Maker" in error

    def test_long_whitespace_before_bare_array_is_rejected(self, tmp_path):
        # A repeated whitespace pattern used to partition this run exponentially.
        # The check runs in a child process so a hang is bounded without SIGALRM,
        # which Windows does not provide.
        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(tmp_path)
        content = (" " * 4000) + "[];"
        plugins_path.write_text(content, encoding="utf-8")
        child_code = (
            "import sys\n"
            f"sys.path.insert(0, {str(PROJECT_ROOT)!r})\n"
            "from install_plugin import update_plugins_js\n"
            "sys.exit(0 if update_plugins_js(sys.argv[1]) is False else 1)\n"
        )

        child = subprocess.run(
            [sys.executable, "-c", child_code, str(tmp_path / "www")],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=2,
        )

        assert child.returncode == 0, child.stderr
        assert "a bare array is not read by RPG Maker" in child.stdout
        assert plugins_path.read_text(encoding="utf-8") == content

    @pytest.mark.parametrize("content", [
        (
            "/* closed */\n"
            "setup();\n"
            "var $plugins = [];\n"
            "function local() {\n"
            "  /* later */\n"
            "  var $plugins = [];\n"
            "}\n"
        ),
        (
            "/* intro\n"
            "var $plugins = [];\n"
            "*/\n"
            "function local() {\n"
            "  /* marker */\n"
            "  var $plugins = [];\n"
            "}\n"
        ),
    ])
    def test_block_comment_stops_at_first_closer(self, tmp_path, capsys, content):
        # Extending the comment past the first */ rewrites the function-local
        # $plugins array and reports success. RPG Maker never reads that local.
        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(tmp_path)
        plugins_path.write_text(content, encoding="utf-8")

        from install_plugin import update_plugins_js

        assert update_plugins_js(str(tmp_path / "www")) is False
        assert plugins_path.read_text(encoding="utf-8") == content
        assert "DynamicTranslation" not in plugins_path.read_text(encoding="utf-8")
        assert "Error:" in capsys.readouterr().out

    def test_closed_block_comment_still_updates_global_assignment(self, tmp_path):
        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(tmp_path)
        tail = (
            "function local() {\n"
            "  /* later */\n"
            "  var $plugins = [];\n"
            "}\n"
        )
        plugins_path.write_text(
            "/* closed */\nvar $plugins = [];\n" + tail,
            encoding="utf-8",
        )

        from install_plugin import update_plugins_js

        assert update_plugins_js(str(tmp_path / "www")) is not False
        content = plugins_path.read_text(encoding="utf-8")
        assert content.endswith(tail)
        assert content.count("DynamicTranslation") == 1
        entries, end = json.JSONDecoder().raw_decode(content, content.index("["))
        assert [entry["name"] for entry in entries] == ["DynamicTranslation"]
        assert content[end:] == ";\n" + tail

    def test_cr_only_file_keeps_cr_line_endings(self, tmp_path):
        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(tmp_path)
        original = 'var $plugins =\r[\r{"name":"Other","status":true}\r];\r'
        plugins_path.write_bytes(original.encode("utf-8"))

        from install_plugin import update_plugins_js

        update_plugins_js(str(tmp_path / "www"))
        content = plugins_path.read_bytes()
        assert b"\n" not in content
        assert content.startswith(b'var $plugins =\r[\r{"name":"Other","status":true},\r')

    @pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
    def test_non_json_constants_are_rejected_unchanged(
        self, tmp_path, capsys, constant
    ):
        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(tmp_path)
        original = (
            'var $plugins = [{"name":"Other","parameters":{"limit":'
            + constant
            + "}}];\n"
        )
        plugins_path.write_bytes(original.encode("utf-8"))

        from install_plugin import update_plugins_js

        assert update_plugins_js(str(tmp_path / "www")) is False
        assert plugins_path.read_bytes() == original.encode("utf-8")
        assert "Error:" in capsys.readouterr().out

    @pytest.mark.parametrize("character", ["\u0085", "\u001c", "\u001f"])
    def test_non_javascript_whitespace_between_tokens_is_rejected(
        self, tmp_path, capsys, character
    ):
        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(tmp_path)
        original = "var" + character + "$plugins = [];\n"
        plugins_path.write_bytes(original.encode("utf-8"))

        from install_plugin import update_plugins_js

        assert update_plugins_js(str(tmp_path / "www")) is False
        assert plugins_path.read_bytes() == original.encode("utf-8")
        assert "Error:" in capsys.readouterr().out

    @pytest.mark.parametrize("character", ["\u00a0", "\ufeff", "\u3000", "\u2028"])
    def test_javascript_whitespace_between_tokens_is_accepted(
        self, tmp_path, character
    ):
        _make_rpg_project(tmp_path)
        plugins_path = _make_plugins_js(tmp_path)
        plugins_path.write_bytes(("var" + character + "$plugins = [];\n").encode("utf-8"))

        from install_plugin import update_plugins_js

        update_plugins_js(str(tmp_path / "www"))
        content = plugins_path.read_bytes().decode("utf-8")
        assert '"DynamicTranslation"' in content


class TestInstallTranslation:
    """Tests for install_translation()."""

    def test_installs_valid_translation_json(self, tmp_path):
        result = _install_translation_from_file(
            tmp_path, '{"key1": "value1", "key2": "value2"}', "zh.json"
        )
        assert result is True
        dest = tmp_path / "www" / "translations" / "zh.json"
        assert dest.exists()
        assert json.loads(dest.read_text()) == {"key1": "value1", "key2": "value2"}

    def test_skips_package_json(self, tmp_path):
        result = _install_translation_from_file(tmp_path, '{"name": "test"}', "package.json")
        assert result is False
        assert not (tmp_path / "www" / "translations" / "zh.json").exists()

    def test_skips_invalid_json(self, tmp_path):
        result = _install_translation_from_file(tmp_path, "not valid json", "bad.json")
        assert result is False

    def test_skips_non_dict_json(self, tmp_path):
        result = _install_translation_from_file(tmp_path, "[1, 2, 3]", "array.json")
        assert result is False

    def test_skips_empty_dict(self, tmp_path):
        result = _install_translation_from_file(tmp_path, "{}", "empty.json")
        assert result is False

    def test_skips_dict_without_string_values(self, tmp_path):
        result = _install_translation_from_file(tmp_path, '{"a": 1, "b": [1, 2]}', "no_strings.json")
        assert result is False

    def test_skips_mixed_dictionary_listed_before_valid_file(self, tmp_path, capsys):
        """A mixed dictionary must not stop the search before a valid file."""
        _make_rpg_project(tmp_path)
        mixed = {"Level": "等級", "version": 1}
        valid = {"Level": "等級"}
        (tmp_path / "mixed.json").write_text(
            json.dumps(mixed, ensure_ascii=False), encoding="utf-8"
        )
        valid_path = tmp_path / "valid.json"
        valid_path.write_text(json.dumps(valid, ensure_ascii=False), encoding="utf-8")

        from install_plugin import install_translation

        real_listdir = os.listdir

        def listdir(path):
            names = real_listdir(path)
            if Path(path).resolve() == tmp_path.resolve():
                first = [name for name in ("mixed.json", "valid.json") if name in names]
                return first + [name for name in names if name not in first]
            return names

        with patch("install_plugin.os.listdir", side_effect=listdir):
            installed = install_translation(str(tmp_path), str(tmp_path / "www"))

        assert installed is True
        dest = tmp_path / "www" / "translations" / "zh.json"
        assert dest.read_bytes() == valid_path.read_bytes()
        assert _text_manager_basic(dest) == "等級"
        output = capsys.readouterr().out
        assert "Installed valid.json to translations/zh.json" in output
        assert "Installed mixed.json" not in output

    @pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
    def test_skips_nonstandard_number_listed_before_valid_file(self, tmp_path, capsys, constant):
        """NaN and Infinity decode as values in Python and are rejected by JSON.parse."""
        _make_rpg_project(tmp_path)
        (tmp_path / "nan.json").write_text(
            '{"Level":%s,"Level":"Rank"}' % constant, encoding="utf-8"
        )
        valid = {"Level": "等級"}
        valid_path = tmp_path / "valid.json"
        valid_path.write_text(json.dumps(valid, ensure_ascii=False), encoding="utf-8")

        from install_plugin import install_translation

        real_listdir = os.listdir

        def listdir(path):
            names = real_listdir(path)
            if Path(path).resolve() == tmp_path.resolve():
                first = [name for name in ("nan.json", "valid.json") if name in names]
                return first + [name for name in names if name not in first]
            return names

        with patch("install_plugin.os.listdir", side_effect=listdir):
            installed = install_translation(str(tmp_path), str(tmp_path / "www"))

        assert installed is True
        dest = tmp_path / "www" / "translations" / "zh.json"
        assert dest.read_bytes() == valid_path.read_bytes()
        assert _text_manager_basic(dest) == "等級"
        output = capsys.readouterr().out
        assert "Installed valid.json to translations/zh.json" in output
        assert "Installed nan.json" not in output

    def test_duplicate_string_keys_keep_last_value(self, tmp_path):
        """Both parsers keep the last duplicate key; that file remains installable."""
        content = '{"Level":"Old","Level":"等級"}'
        result = _install_translation_from_file(tmp_path, content, "dup.json")
        assert result is True
        dest = tmp_path / "www" / "translations" / "zh.json"
        assert dest.read_text(encoding="utf-8") == content
        assert _text_manager_basic(dest) == "等級"

    def test_missing_translation_url_is_not_served(self, tmp_path):
        """A rewritten request for a missing file must not read the installed dictionary."""
        _make_rpg_project(tmp_path)
        dest = tmp_path / "www" / "translations" / "zh.json"
        dest.parent.mkdir(parents=True)
        dest.write_text(
            json.dumps({"Level": "等級"}, ensure_ascii=False), encoding="utf-8"
        )
        assert (
            _text_manager_basic(dest, request_url="translations/missing/zh.json")
            == "Level"
        )

    def test_creates_translations_dir_if_missing(self, tmp_path):
        _install_translation_from_file(tmp_path, '{"x": "y"}', "tr.json")
        assert (tmp_path / "www" / "translations").exists()

    def test_exported_structure_translations_in_root(self, tmp_path):
        """Exported structure: translations should be in project root, not www/translations."""
        # Create exported structure (no www, js directly in root)
        (tmp_path / "js" / "plugins").mkdir(parents=True)
        (tmp_path / "zh.json").write_text('{"key": "value"}', encoding="utf-8")
        
        from install_plugin import install_translation
        
        # For exported structure, www_dir == target_dir
        install_translation(str(tmp_path), str(tmp_path))
        
        # Translations should be in project root/translations, not www/translations
        assert (tmp_path / "translations").exists()
        assert (tmp_path / "translations" / "zh.json").exists()
        assert not (tmp_path / "www" / "translations").exists()


class TestPluginConfig:
    """Tests for PLUGIN_CONFIG constant."""

    def test_plugin_config_structure(self):
        from install_plugin import PLUGIN_CONFIG

        assert PLUGIN_CONFIG["name"] == "DynamicTranslation"
        assert PLUGIN_CONFIG["status"] is True
        assert "parameters" in PLUGIN_CONFIG
        assert "Default Language" in PLUGIN_CONFIG["parameters"]
        assert "Translation Path" in PLUGIN_CONFIG["parameters"]


class TestMain:
    """Tests for main()."""

    def test_main_runs_full_flow(self, tmp_path, capsys):
        _make_rpg_project(tmp_path)
        plugin_src = PROJECT_ROOT / "DynamicTranslation.js"
        if not plugin_src.exists():
            pytest.skip("DynamicTranslation.js not found")

        with patch("sys.argv", ["install_plugin.py", str(tmp_path)]):
            from install_plugin import main

            main()

        out = capsys.readouterr().out.lower()
        assert "complete" in out
        dest_plugin = tmp_path / "www" / "js" / "plugins" / "DynamicTranslation.js"
        assert dest_plugin.exists()

    def test_cli_unicode_path_invalid_exits_with_message(self, tmp_path):
        """python3 install_plugin.py 'unicode_path' exits with Invalid target directory."""
        unicode_dir = tmp_path / "被囚禁的玛丽公主和淫乱的魔物城（囚われのマリー姫と淫堕の魔物城）"
        unicode_dir.mkdir()
        script = PROJECT_ROOT / "install_plugin.py"
        result = subprocess.run(
            [sys.executable, str(script), str(unicode_dir)],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        assert result.returncode != 0
        assert "Invalid target directory:" in result.stderr
        assert "被囚禁的玛丽公主" in result.stderr

    def test_cli_unicode_path_valid_succeeds(self, tmp_path):
        """python3 install_plugin.py 'unicode_path' succeeds when www exists."""
        unicode_dir = tmp_path / "被囚禁的玛丽公主和淫乱的魔物城（囚われのマリー姫と淫堕の魔物城）"
        unicode_dir.mkdir()
        _make_rpg_project(unicode_dir)
        plugin_src = PROJECT_ROOT / "DynamicTranslation.js"
        if not plugin_src.exists():
            pytest.skip("DynamicTranslation.js not found")
        
        script = PROJECT_ROOT / "install_plugin.py"
        result = subprocess.run(
            [sys.executable, str(script), str(unicode_dir)],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        # Should succeed (returncode 0) or fail gracefully, but not with "Invalid target directory"
        assert "Invalid target directory:" not in result.stderr
        assert (unicode_dir / "www" / "js" / "plugins" / "DynamicTranslation.js").exists()


def test_python_ci_job_installs_node():
    """The pytest job must provide Node; installer tests load the plugin with it."""
    workflow = (PROJECT_ROOT / ".github" / "workflows" / "test.yml").read_text(encoding="utf-8")
    _, python_job = workflow.split("name: Python (pytest)", 1)
    assert "actions/setup-node@" in python_job


def test_readme_documents_node_for_installer_tests():
    """Local installer tests fail with FileNotFoundError when node is not on PATH."""
    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    assert "pytest tests/test_install_plugin.py" in readme
    assert "Node.js 必須在 PATH 上" in readme
