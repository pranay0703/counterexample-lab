"""A deliberately faulty one-page static site generator for the experiment."""

from pathlib import Path

title = Path("title.txt").read_text().strip()
cache = Path(".last-title")
if not cache.exists() or cache.read_text() != title:
    price = Path("price.txt").read_text().strip()
    Path("item.html").write_text(f"<h1>{title}</h1><p>{price}</p>")
    cache.write_text(title)
