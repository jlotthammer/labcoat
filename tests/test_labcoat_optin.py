"""Labcoat opt-in configuration: the plugin remains dormant until invoked."""
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_no_global_plugin_hooks():
    for path in ('.claude-plugin/plugin.json', '.codex-plugin/plugin.json'):
        manifest = json.loads((ROOT / path).read_text())
        assert 'hooks' not in manifest


def test_skill_is_explicit_only_and_registers_scoped_hooks():
    skill_text = (ROOT / 'skills/labcoat/SKILL.md').read_text()
    frontmatter = yaml.safe_load(skill_text.split('---', 2)[1])
    assert frontmatter['disable-model-invocation'] is True
    codex = yaml.safe_load((ROOT / 'skills/labcoat/agents/openai.yaml').read_text())
    assert codex['policy']['allow_implicit_invocation'] is False
    assert set(frontmatter['hooks']) == {'UserPromptSubmit', 'Stop'}
    assert frontmatter['hooks']['Stop'][0]['hooks'][0]['args'][-1] == 'gate'
    assert frontmatter['hooks']['UserPromptSubmit'][0]['hooks'][0]['args'][-1] == 'inject'
    assert 'explicitly invoking a parent workflow' in skill_text


def test_guidance_no_longer_mandates_labcoat_for_unrequested_work():
    for path in ('skills/labcoat/integrations/AGENTS.md', 'skills/labcoat/integrations/CLAUDE.md'):
        text = (ROOT / path).read_text()
        assert 'opt-in' in text
        assert 'not an automatic rule' in text


def test_bootstrap_checks_skill_scoped_hooks_not_global_plugin_hooks():
    script = (ROOT / 'scripts/install.sh').read_text()
    assert 'opt-in skill hooks declared' in script
    assert 'hooks/labcoat-hooks.json' not in script
    assert 'Invoke /labcoat in a session to activate its annotation hooks there.' in script
