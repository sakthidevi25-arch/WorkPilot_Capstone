import io
import uuid

from docx import Document

from app.services.docx_export import DOCX_MEDIA_TYPE, markdown_to_docx

SAMPLE = """# Orders API

Intro with **bold**, *italic*, `inline code` and a [link](https://example.com).

## Endpoints

| Method | Path | Notes |
| --- | --- | --- |
| GET | /api/orders | List orders |
| POST | /api/orders | Create an order |

- First bullet
- Second bullet with `code`

1. First step
2. Second step

> Retrieved from the architecture document.

```python
def handler():
    return {"ok": True}
```

---

Closing paragraph.
"""


def test_markdown_to_docx_produces_readable_word_file():
    data = markdown_to_docx(SAMPLE, title="Orders API")
    assert data[:2] == b"PK"
    assert len(data) > 1_000

    document = Document(io.BytesIO(data))
    text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    assert "Orders API" in text
    assert "Intro with bold, italic, inline code" in text
    assert "First bullet" in text
    assert "def handler():" in text
    assert "Closing paragraph." in text
    assert document.core_properties.title == "Orders API"

    assert len(document.tables) == 1
    table = document.tables[0]
    assert table.cell(0, 0).text == "Method"
    assert table.cell(1, 1).text == "/api/orders"


def test_docx_export_endpoint_returns_attachment(client):
    response = client.post(
        "/api/exports/docx",
        json={
            "markdown": SAMPLE,
            "title": "Orders API",
            "filename": f"orders-{uuid.uuid4()}.md",
        },
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == DOCX_MEDIA_TYPE
    assert response.headers["content-disposition"].startswith("attachment; filename=")
    assert response.headers["content-disposition"].endswith('.docx"')
    assert response.content[:2] == b"PK"


def test_docx_export_rejects_empty_markdown(client):
    response = client.post("/api/exports/docx", json={"markdown": ""})
    assert response.status_code == 422
