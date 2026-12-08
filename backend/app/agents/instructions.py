"""The agent's instructions: the prompt files in `backend/prompts/`, the optional knowledge files
in KNOWLEDGE_DIR, and the current state of the project."""

from pathlib import Path

from app.agents.workspace import Workspace

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"
INTAKE_PROMPT = "intake.md"

LANGUAGES = {"hr": "Croatian (hr)", "en": "English (en)"}


def load_prompt(name: str = INTAKE_PROMPT) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8").strip()


def load_knowledge(knowledge_dir: str | Path) -> list[tuple[str, str]]:
    """Every *.md file in the folder, in file-name order, as (name, text). A missing folder is empty."""
    folder = Path(knowledge_dir)
    if not folder.is_dir():
        return []
    files = sorted(p for p in folder.glob("*.md") if p.is_file())
    return [(p.name, p.read_text(encoding="utf-8").strip()) for p in files]


def base_instructions(knowledge_dir: str | Path) -> str:
    """The instructions and knowledge, the same for every request."""
    parts = [load_prompt()]
    knowledge = load_knowledge(knowledge_dir)
    if knowledge:
        parts.append("# Knowledge\n\nBackground knowledge to use where it applies.")
        parts.extend(f'<knowledge file="{name}">\n{text}\n</knowledge>' for name, text in knowledge)
    return "\n\n".join(parts)


def project_state(workspace: Workspace, today: str) -> str:
    """The project as it is now, including changes made earlier in the same answer."""
    lines = [
        "# This project",
        "",
        f"- Language: {LANGUAGES.get(workspace.locale, workspace.locale)}. Write everything for the client in it.",
        f"- Title: {workspace.title}",
        f"- City: {workspace.city or 'not given'}",
        f"- Today: {today}",
        "",
        "## Key facts",
    ]
    if workspace.facts:
        lines += [f"- {f['key']}: {f['label']} = {f['value']} ({f['source']})" for f in workspace.facts]
    else:
        lines.append("None yet.")
    lines += ["", "## Open questions"]
    lines += [f"- {q}" for q in workspace.open_questions] if workspace.open_questions else ["None."]
    lines += ["", "## Work packages", ""]
    current = workspace.current_packages()
    if not current:
        lines.append("None yet.")
    for package in current:
        lines.append(f'<package number="{package.number}">')
        lines.append(f"Package {package.number}: {package.title}")
        lines.append("---")
        lines.append(package.content.rstrip("\n"))
        lines.append("</package>")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def system_prompt(base: str, workspace: Workspace, today: str) -> str:
    return f"{base}\n\n{project_state(workspace, today)}"
