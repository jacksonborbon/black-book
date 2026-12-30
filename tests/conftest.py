import pytest

from blackbook.notes import Contact


@pytest.fixture
def write_note(tmp_path):
    """Write a note into a temporary vault."""

    def write(name, front="closeness: 0", links=(), team=()):
        connections = "\n".join(f"- {link}" for link in links)
        teammates = "\n".join(f"- {mate}" for mate in team)
        text = f"---\n{front}\n---\n\n## Connections\n\n{connections}\n\n## Team\n\n{teammates}\n"
        (tmp_path / f"{name}.md").write_text(text, encoding="utf-8")
        return tmp_path

    return write


@pytest.fixture
def people():
    """Build contacts from "name: (closeness, {who they know: strength}, {other details})"."""

    def build(**entries):
        contacts = {}
        for name, (closeness, connections, *details) in entries.items():
            extra = details[0] if details else {}
            contacts[name] = Contact(
                name=name, closeness=closeness, connections=connections, **extra
            )
        return contacts

    return build
