import re

_DOC_RE = re.compile(r"^[a-z0-9][a-z0-9\-]{0,60}$")


def handle(args, db):
    doc_id = args.get("doc_id")
    if doc_id is not None:
        if not isinstance(doc_id, str) or not _DOC_RE.match(doc_id):
            raise ToolError("doc_id must be a document id", "invalid_input")
        rows = db.query(
            "SELECT passage_id, doc_id, title, page, paragraph FROM passages WHERE doc_id = ? ORDER BY passage_id",
            [doc_id],
        )
    else:
        rows = db.query(
            "SELECT passage_id, doc_id, title, page, paragraph FROM passages ORDER BY passage_id"
        )
    return {"passages": rows, "count": len(rows)}
