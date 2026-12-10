"""Every agent's `skills:` entry must name a skill that ships in an installed tier.

Claude Code matches a preload name against all loaded skills, exact first, so a
fully qualified `plugin:skill` works across plugins. Run: python -m unittest discover -s tests -q
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

PLUGINS = Path(__file__).resolve().parent.parent / "plugins"


def skills_list(agent: Path) -> list[str]:
    block = agent.read_text(encoding="utf-8").split("---")[1]
    match = re.search(r"^skills:\s*\n((?:\s+- .+\n?)+)", block, re.M)
    return [line.split("-", 1)[1].strip() for line in match.group(1).splitlines()] if match else []


class AgentSkillRefs(unittest.TestCase):
    def test_every_skill_ref_resolves_to_a_shipped_skill(self):
        agents = sorted(PLUGINS.glob("*/agents/*.md"))
        self.assertTrue(agents)
        for agent in agents:
            own = agent.parent.parent.name
            for ref in skills_list(agent):
                plugin, _, skill = ref.partition(":")
                with self.subTest(agent=agent.name, ref=ref):
                    self.assertTrue(skill, "use the qualified plugin:skill form")
                    self.assertTrue((PLUGINS / plugin / "skills" / skill / "SKILL.md").is_file())
                    if own == "simpli-crew-core":
                        self.assertEqual(plugin, own, "Core must not depend on a higher tier")


if __name__ == "__main__":
    unittest.main()
