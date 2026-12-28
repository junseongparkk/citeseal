import re

_PASSAGE_RE = re.compile(r"^[a-z0-9][a-z0-9\-]{0,60}#p\d{1,3}#c\d{1,3}$")


def handle(args, db):
    passage_id = args.get("passage_id")
    if not isinstance(passage_id, str) or not _PASSAGE_RE.match(passage_id):
        raise ToolError(
            "passage_id must look like document#page#paragraph", "invalid_input"
        )
    row = db.one(
        "SELECT passage_id, doc_id, title, page, paragraph, text FROM passages WHERE passage_id = ?",
        [passage_id],
    )
    if row is None:
        raise ToolError("no such passage: " + passage_id, "not_found")
    return {
        "passage_id": row["passage_id"],
        "doc_id": row["doc_id"],
        "title": row["title"],
        "page": row["page"],
        "paragraph": row["paragraph"],
        "text": row["text"],
        "locator": "%s, p.%s, para.%s" % (row["title"], row["page"], row["paragraph"]),
    }
