import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "for", "from",
    "how", "i", "if", "in", "into", "is", "it", "my", "of", "on", "or", "our", "the",
    "this", "to", "use", "using", "we", "what", "when", "with", "you", "your",
}


def now():
    return datetime.now(timezone.utc).isoformat()


def tokenize(text):
    words = re.findall(r"[a-z0-9]+", str(text).lower())
    return {word for word in words if len(word) > 1 and word not in STOP_WORDS}


def parse_frontmatter(text):
    """Parse a tiny subset of YAML frontmatter without adding a dependency."""
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    try:
        end = next(index for index in range(1, len(lines)) if lines[index].strip() == "---")
    except StopIteration:
        return {}, text

    metadata = {}
    for line in lines[1:end]:
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip().lower()
        value = value.strip().strip('"\'')
        if key:
            metadata[key] = value
    return metadata, "\n".join(lines[end + 1:])


@dataclass
class Skill:
    name: str
    path: Path
    description: str
    triggers: str
    content: str

    @property
    def searchable_text(self):
        # Keep matching focused on identity/summary plus an initial instruction sample.
        return "\n".join([self.name, self.description, self.triggers, self.content[:1600]])


class SkillManager:
    """Discover, match, activate, and log folder-based SKILL.md instructions."""

    DEFAULT_SKILL_DIRS = ("skills", "skill", ".agents/skills")

    def __init__(self, repo_root, threshold=0.18, log_path="logs/skill_log.jsonl"):
        self.root = Path(repo_root).resolve()
        self.threshold = float(threshold)
        self.log_path = self.root / log_path
        self.skills = self.discover()

    def discover(self):
        found = {}
        for relative_dir in self.DEFAULT_SKILL_DIRS:
            base = self.root / relative_dir
            if not base.is_dir():
                continue
            for path in sorted(base.rglob("SKILL.md")):
                if not path.is_file():
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
                metadata, body = parse_frontmatter(text)
                name = metadata.get("name") or path.parent.name
                description = metadata.get("description") or self._first_description(body)
                triggers = metadata.get("triggers", "")
                skill = Skill(
                    name=name.strip(),
                    path=path,
                    description=description.strip(),
                    triggers=triggers.strip(),
                    content=text,
                )
                # First definition wins so duplicate names do not activate unpredictably.
                found.setdefault(skill.name.lower(), skill)
        return list(found.values())

    @staticmethod
    def _first_description(body):
        for line in body.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or stripped.startswith("```"):
                continue
            return stripped[:300]
        return "No description provided."

    def get(self, name):
        wanted = str(name).strip().lower()
        for skill in self.skills:
            if skill.name.lower() == wanted or skill.path.parent.name.lower() == wanted:
                return skill
        return None

    def catalog_text(self):
        if not self.skills:
            return "Agent skills:\n- none discovered"
        lines = ["Agent skills:"]
        for skill in self.skills:
            rel = skill.path.relative_to(self.root)
            lines.append(f"- {skill.name}: {skill.description} [{rel}]")
        return "\n".join(lines)

    def similarity(self, prompt, skill):
        prompt_tokens = tokenize(prompt)
        skill_tokens = tokenize(skill.searchable_text)
        if not prompt_tokens or not skill_tokens:
            return 0.0

        intersection = prompt_tokens & skill_tokens
        coverage = len(intersection) / len(prompt_tokens)
        union = prompt_tokens | skill_tokens
        jaccard = len(intersection) / len(union) if union else 0.0
        score = (0.75 * coverage) + (0.25 * jaccard)

        prompt_lower = str(prompt).lower()
        name_lower = skill.name.lower().replace("_", " ").replace("-", " ")
        if skill.name.lower() in prompt_lower or (name_lower and name_lower in prompt_lower):
            score = max(score, 0.95)

        trigger_phrases = [item.strip().lower() for item in re.split(r"[,;|]", skill.triggers) if item.strip()]
        if any(trigger in prompt_lower for trigger in trigger_phrases):
            score = max(score, 0.85)

        return round(min(score, 1.0), 4)

    def rank(self, prompt):
        ranked = [(skill, self.similarity(prompt, skill)) for skill in self.skills]
        return sorted(ranked, key=lambda item: (-item[1], item[0].name.lower()))

    def match(self, prompt):
        ranked = self.rank(prompt)
        selected = ranked[0][0] if ranked and ranked[0][1] >= self.threshold else None
        self.log_match(prompt, ranked, selected, trigger="automatic")
        return selected

    def log_match(self, prompt, ranked, selected, trigger="automatic"):
        self._append_log(
            {
                "timestamp": now(),
                "event": "skill_match",
                "trigger": trigger,
                "prompt": str(prompt),
                "threshold": self.threshold,
                "similarity_check": [
                    {
                        "skill": skill.name,
                        "score": score,
                        "path": str(skill.path.relative_to(self.root)),
                    }
                    for skill, score in ranked
                ],
                "executed_skill": selected.name if selected else None,
            }
        )

    def log_execution(self, prompt, skill, trigger, score=None):
        self._append_log(
            {
                "timestamp": now(),
                "event": "skill_execution",
                "trigger": trigger,
                "prompt": str(prompt),
                "similarity_check": None if score is None else {"skill": skill.name, "score": score},
                "executed_skill": skill.name,
                "path": str(skill.path.relative_to(self.root)),
            }
        )

    def _append_log(self, item):
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")
