import json

from agent_skills import SkillManager
from mini_coding_agent import FakeModelClient, MiniAgent, SessionStore, WorkspaceContext


def write_skill(root, folder, name, description, triggers="", body="Follow the skill instructions."):
    path = root / folder / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join([
            "---",
            f"name: {name}",
            f"description: {description}",
            f"triggers: {triggers}",
            "---",
            f"# {name}",
            body,
        ]),
        encoding="utf-8",
    )
    return path


def build_agent(tmp_path, outputs, threshold=0.18):
    (tmp_path / "README.md").write_text("demo\n", encoding="utf-8")
    workspace = WorkspaceContext.build(tmp_path)
    store = SessionStore(tmp_path / ".mini-coding-agent" / "sessions")
    return MiniAgent(
        model_client=FakeModelClient(outputs),
        workspace=workspace,
        session_store=store,
        approval_policy="auto",
        skill_threshold=threshold,
    )


def read_log(tmp_path):
    path = tmp_path / "logs" / "skill_log.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_skill_manager_discovers_supported_skill_folders(tmp_path):
    write_skill(tmp_path, "skill/pr-review", "pr-review", "Review pull requests", "pull request, code review")
    write_skill(
        tmp_path,
        ".agents/skills/task-helper",
        "task-helper",
        "Help solve structured coding tasks",
        "task helper, coding workflow",
    )

    manager = SkillManager(tmp_path)

    assert {skill.name for skill in manager.skills} == {"pr-review", "task-helper"}


def test_similarity_match_selects_skill_and_logs_required_fields(tmp_path):
    write_skill(tmp_path, "skills/pr-review", "pr-review", "Review pull requests", "pull request, code review")
    manager = SkillManager(tmp_path, threshold=0.18)

    selected = manager.match("Please review this pull request for code quality")

    assert selected is not None
    assert selected.name == "pr-review"
    event = read_log(tmp_path)[0]
    assert event["prompt"] == "Please review this pull request for code quality"
    assert event["similarity_check"][0]["skill"] == "pr-review"
    assert event["similarity_check"][0]["score"] >= 0.18
    assert event["executed_skill"] == "pr-review"


def test_automatic_skill_is_loaded_into_model_prompt(tmp_path):
    write_skill(
        tmp_path,
        ".agents/skills/task-helper",
        "task-helper",
        "Help solve structured coding tasks",
        "task helper, coding workflow, repository task",
        "Follow the bundled task workflow and use its output.",
    )
    agent = build_agent(tmp_path, ["<final>done</final>"])

    result = agent.ask("Use the task helper for this repository coding workflow")

    assert result == "done"
    prompt = agent.model_client.prompts[0]
    assert "Active agent skill:" in prompt
    assert "task-helper" in prompt
    assert "Follow the bundled task workflow" in prompt
    events = read_log(tmp_path)
    assert any(event["event"] == "skill_execution" and event["trigger"] == "automatic" for event in events)


def test_agent_can_activate_skill_during_execution_with_use_skill_tool(tmp_path):
    write_skill(
        tmp_path,
        "skills/pr-review",
        "pr-review",
        "Review pull requests",
        "pull request, code review",
        "Inspect the diff and report correctness risks.",
    )
    outputs = [
        '<tool>{"name":"use_skill","args":{"skill":"pr-review"}}</tool>',
        "<final>review complete</final>",
    ]
    agent = build_agent(tmp_path, outputs, threshold=0.99)

    result = agent.ask("Inspect these changes carefully")

    assert result == "review complete"
    assert agent.active_skill is not None
    assert agent.active_skill.name == "pr-review"
    assert "Inspect the diff and report correctness risks." in agent.model_client.prompts[1]
    events = read_log(tmp_path)
    assert any(event["event"] == "skill_execution" and event["trigger"] == "agent_tool" for event in events)
