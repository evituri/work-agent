"""The agent's instructions: prompt files, knowledge files and the current project."""

from app.agents import instructions
from app.agents.workspace import WorkPackage, Workspace


def test_the_prompt_is_english_and_covers_the_writing_rules():
    prompt = instructions.load_prompt()
    for phrase in ("project's language", "Scope of work", "Not included", "Quantities", "Materials",
                   "Timeline", "Open questions", "(naveo klijent)", "(estimated from photos)"):
        assert phrase in prompt


def test_knowledge_files_are_added_in_file_name_order(tmp_path):
    (tmp_path / "b_tiles.md").write_text("Druga datoteka.", encoding="utf-8")
    (tmp_path / "a_order.md").write_text("Prva datoteka.", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("Nije markdown.", encoding="utf-8")
    text = instructions.base_instructions(tmp_path)
    assert text.index("Prva datoteka.") < text.index("Druga datoteka.")
    assert "Nije markdown." not in text


def test_a_missing_knowledge_folder_is_empty(tmp_path):
    assert instructions.load_knowledge(tmp_path / "nothing") == []
    assert instructions.base_instructions(tmp_path / "nothing") == instructions.load_prompt()


def test_the_project_state_lists_each_package_with_its_number_and_title():
    ws = Workspace(
        locale="hr", title="Stan Trešnjevka", city=None,
        facts=[{"key": "bathroom_length", "label": "Duljina", "value": "250 cm", "source": "stated_by_client",
                "updated_at": "2026-11-23T10:00:00+00:00"}],
        open_questions=["Koliko je visok strop?"],
        packages={2: WorkPackage(number=2, title="Keramičarski radovi", content="- pod 4,5 m² (naveo klijent)\n",
                                 id=None, version=1)},
        next_number=3,
    )
    state = instructions.project_state(ws, "2026-11-23")
    assert "Croatian" in state
    assert "Package 2: Keramičarski radovi" in state
    assert "- pod 4,5 m² (naveo klijent)" in state
    assert "bathroom_length: Duljina = 250 cm (stated_by_client)" in state
    assert "Koliko je visok strop?" in state
