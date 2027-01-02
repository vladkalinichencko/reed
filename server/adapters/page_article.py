"""Where the article stands on a web page, and what each of its elements is: prose, a block, a formula, a picture,
a figure the page draws itself. The page's own tree is cut down to the article here; `html_markdown` writes it."""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass

import trafilatura
from lxml import etree, html

PROSE = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "blockquote", "table", "pre"}
_BLOCKS = PROSE | {"figure", "div", "section", "img", "video", "iframe", "canvas"}
_SECTIONS = {"article", "main", "header", "footer", "aside", "nav"}
_SCORE_TAGS = {"section", "h2", "h3", "h4", "h5", "h6", "p", "td", "pre"}
_POSITIVE = re.compile(r"article|body|content|entry|main|page|post|text|blog|story", re.IGNORECASE)
NEGATIVE = re.compile(
    r"banner|comment|consent|cookie|disqus|footer|header|menu|nav|onetrust|related|sidebar|sponsor"
    r"|gladly|beacon|intercom|adslot|branded-content|inline-ad|tracker|tracking|recaptcha|captcha"
    r"|newsletter|subscribe|signup|sign-up|popup|modal|snackbar|toast|tooltip|overlay|spacer|placeholder|backdrop"
    r"|(?:^|[-_\s])(?:ad|ads|advert|comp|chat|share|social|pixel|promo|gtm)(?:$|[-_\s0-9])",
    re.IGNORECASE,
)
_TRACKER_IFRAME = re.compile(
    r"googletagmanager\.com|doubleclick\.net|googlesyndication\.com|googleadservices\.com"
    r"|bat\.bing\.com|clarity\.ms|hotjar\.com|facebook\.com/tr|recaptcha|hcaptcha"
    r"|challenges\.cloudflare\.com|^about:blank$|^javascript:",
    re.IGNORECASE,
)
_EMPTY_STUB = re.compile(
    r"legend|readout|tooltip|popover|portal|ghost|keyval|utm_|bench-?tip|(?:^|[-_\s])cost(?:$|[-_\s0-9])"
    r"|spinner|loader|skeleton|backdrop|overlay|toast|modal|dialog|banner|cookie|consent"
    r"|beacon|pixel|adslot|inline-ad|spacer|placeholder|sentry|intercom|recaptcha|captcha"
    r"|share|social|newsletter|subscribe|signup|sign-up",
    re.IGNORECASE,
)
_MOUNT_HINT = re.compile(
    r"(?:^|[-_\s])(?:plot|chart|viz|graph|diagram|canvas|demo|widget|embed|interactive"
    r"|map|sim|simulator|sandbox|playground|explorer|stage|viewer|player|figure|fig|scene|controls?|box\d*)(?:$|[-_\s0-9])",
    re.IGNORECASE,
)
_CHART_CONTAINER = re.compile(
    r"(?:^|[-_\s])(?:chart|charts|plot|viz|visualization|graph|demo|interactive|comparison"
    r"|playground|sandbox|explorer|simulator|diagram|widget)(?:$|[-_\s0-9])",
    re.IGNORECASE,
)
_PROSE_WRAPPER = re.compile(
    r"(?:^|\s)(?:article|post|entry|main|page|content|body|blog|story|essay|paper)(?:$|\s)",
    re.IGNORECASE,
)
_HIDDEN_STYLE = re.compile(r"(?:display\s*:\s*none|visibility\s*:\s*hidden)", re.IGNORECASE)
_PERMALINK_CLASS = re.compile(r"headerlink|anchor|permalink|sr-only|visually-hidden", re.IGNORECASE)
_TEX = './/*[local-name()="annotation"][@encoding="application/x-tex"]'
_MARK = "reedblock"
_MEDIA = {"img", "picture", "video", "audio", "iframe", "canvas", "math", "object", "embed"}
_SILENT = {"script", "style", "template", "noscript", "head", "title", "meta", "link", "button"}
_INLINE = {"a", "abbr", "b", "bdi", "bdo", "br", "cite", "code", "data", "del", "dfn", "em", "font", "i", "ins", "kbd",
           "label", "mark", "q", "s", "samp", "small", "span", "strong", "sub", "sup", "time", "u", "var", "wbr"}


def main_content(document):
    """The article as Trafilatura finds it, and its title, kept in the page's own markup so formulas, videos and
    live figures still reach the renderer. Every element that owns text gets a marker word in a copy of the page;
    Trafilatura reads the copy, and an owner whose marker it dropped is dropped from the page: bylines, buttons,
    comments, related stories. Pictures it dropped go too, and so does a container left with nothing in it. The
    article is the smallest element holding everything kept, together with the figures, pictures and formulas
    beside it; what lies before or after them is page furniture. A page Trafilatura cannot read returns None."""
    document = document.getroottree().getroot() if document.getroottree() is not None else document
    _drop_sign_ups(document)
    formulas = _formula_parts(document)
    pre_index = index_tree(document)
    drawn = {
        node
        for crop_root in pre_index.crop_roots
        for node in crop_root.iter()
    }
    owners: dict = {}
    for node in document.iter():
        if not isinstance(node.tag, str) or node in formulas or node in drawn or node.tag in _SILENT:
            continue
        if not (node.text or "").strip() and not any((child.tail or "").strip() for child in node):
            continue
        owner = _owner(node)
        if owner is not None:
            owners.setdefault(owner, len(owners))
    if not owners:
        return None
    marked = copy.deepcopy(document)
    copies = dict(zip(document.iter(), marked.iter(), strict=True))
    for owner, number in owners.items():
        twin = copies[owner]
        holder = next((child for child in twin if (child.tail or "").strip()), None)
        if (twin.text or "").strip() or holder is None:
            twin.text = f"{_MARK}{number}x {twin.text or ''}"
        else:
            holder.tail = f"{_MARK}{number}x {holder.tail}"
    found = trafilatura.extract(html.tostring(marked, encoding="unicode"), output_format="xml",
                                include_images=True, include_tables=True, include_comments=False)
    if not found:
        return None
    extracted = etree.fromstring(found.encode())
    kept_numbers = {int(number) for number in re.findall(rf"{_MARK}(\d+)x", found)}
    kept = [owner for owner, number in owners.items() if number in kept_numbers]
    if not kept:
        return None
    heading = _title(document, set(kept))
    pictures = {graphic.get("src") for graphic in extracted.iter("graphic")}
    if pictures:
        for image in list(document.iter("img")):
            if pictures & set(image.attrib.values()):
                kept.append(image)
            else:
                _drop_emptied(image)
    for owner, number in owners.items():
        if number not in kept_numbers and owner.getparent() is not None and _furniture(owner):
            _drop_own_text(owner)
            _drop_emptied(owner)
    page = document.getroottree().getroot()
    kept = [node for node in kept if node is page or page in node.iterancestors()]
    if not kept:
        return None
    root = _common_ancestor(kept)
    while root.getparent() is not None and root.getparent().tag not in {"body", "html"} and any(
        sibling is not root and (sibling in formulas or _closes_article(sibling, pre_index)) for sibling in root.getparent()
    ):
        root = root.getparent()
    told = [owner for owner in owners if not _furniture(owner) and not _aside(owner, root)]
    _trim_edges(root, kept + told, formulas, pre_index)
    if heading is not None and (heading is root or root in heading.iterancestors()):
        _open_at(root, heading)
        return root, None
    return root, _heading_text(heading) if heading is not None else None


def _drop_sign_ups(document) -> None:
    """A box that asks for an email or a search word sits inside the article on many sites. It is the largest
    element around the field whose text stays a few lines long; the article around it is far longer."""
    for field in document.xpath('//input[not(@type) or @type="text" or @type="email" or @type="search"]'):
        box = field
        for parent in field.iterancestors():
            if parent.tag in {"body", "html"} or len(" ".join(parent.text_content().split())) > 300:
                break
            box = parent
        if box.getparent() is not None:
            box.drop_tree()


def _title(document, kept: set):
    """The article's own heading. The page names it for sharing in og:title, and a heading with that text is
    it, even an <h3> under a blog's <h1>. Otherwise it is the longest heading found in the page's <title>, which
    holds the site's name as well. A page whose <title> names neither, such as "Article", has its title in the
    first <h1> Trafilatura kept, or else in the first <h1>."""
    shared = " ".join((document.xpath('string(//meta[@property="og:title"]/@content)') or "").split()).casefold()
    headings = [heading for heading in document.xpath("//h1 | //h2 | //h3") if _heading_text(heading)]
    if shared:
        for heading in headings:
            if _heading_text(heading).casefold() == shared:
                return heading
    page = " ".join((document.findtext(".//title") or "").split()).casefold()
    named = [heading for heading in headings if _heading_text(heading).casefold() in page]
    if named:
        return max(named, key=lambda heading: len(_heading_text(heading)))
    first = [heading for heading in headings if heading.tag == "h1"]
    return next((heading for heading in first if heading in kept), first[0] if first else None)


def _open_at(root, heading) -> None:
    """Drops what comes before the article's title inside it, and a later heading that repeats the title. A
    header is a few lines; with more text above it, the heading is not where the article starts."""
    above = set(heading.iterancestors())
    text = _heading_text(heading).casefold()
    order = list(root.iter())
    words = 0
    for node in order[:order.index(heading)]:
        if isinstance(node.tag, str) and node not in above:
            words += len((node.text or "").split())
        words += len((node.tail or "").split()) if node not in above else 0
    header = words < 80
    passed = False
    for node in list(root.iter()):
        if node is heading:
            passed = True
        elif (not passed and header and node not in above and node.getparent() is not None) or (
            passed and node.tag in {"h1", "h2", "h3"} and _heading_text(node).casefold() == text
        ):
            node.drop_tree()
    if header:
        for figure in [node for node in above if node.tag == "figure" and root in node.iterancestors()]:
            figure.drop_tag()


def _heading_text(node) -> str:
    """A heading's words, with a line break inside it read as a space."""
    return " ".join(" ".join(node.itertext()).split())


def _formula_parts(document) -> set:
    """Everything inside a formula: its glyphs are not text of their own, the paragraph around them is."""
    parts = set()
    if not document.xpath(f'boolean({_TEX[1:]} | //*[local-name()="math"] | //script[contains(@type, "math/tex")])'):
        return parts
    for node in document.iter():
        if isinstance(node.tag, str) and node not in parts and math_source(node) is not None:
            parts.update(node.iter())
    return parts


def _owner(node):
    """The element a piece of text belongs to: the nearest one around it that is not inline."""
    for candidate in (node, *node.iterancestors()):
        if not isinstance(candidate.tag, str) or candidate.tag in _SILENT:
            return None
        if not _inline_element(candidate):
            return candidate
    return None


def _inline_element(node) -> bool:
    """A link wrapped around a whole card is a block, not a word in a sentence."""
    return node.tag in _INLINE and not block(node)


def _furniture(owner) -> bool:
    """Trafilatura leaves out headings and long paragraphs of real articles too, so inside the article only a
    short line it dropped goes: a byline, a date, Follow, Share, a reading time. Long text it dropped before or
    after the article goes with the edges."""
    if owner.tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
        return False
    own = [owner.text or ""]
    for child in owner:
        if isinstance(child.tag, str) and _inline_element(child):
            own.append(child.text_content())
        own.append(child.tail or "")
    return len("".join(own).split()) <= 12


def _drop_own_text(owner) -> None:
    """Takes away an owner's text and inline elements; the blocks inside it stand on their own."""
    owner.text = None
    for child in list(owner):
        if isinstance(child.tag, str) and not _inline_element(child):
            child.tail = None
        elif isinstance(child.tag, str) and any(not _inline_element(inner) for inner in child.iterdescendants() if isinstance(inner.tag, str)):
            child.text = child.tail = None
        else:
            owner.remove(child)


def _drop_emptied(node) -> None:
    """Removes an element that lost its content, and each container around it left empty by that. They all had
    something before, so an empty mount a script fills later is never taken for one of them."""
    while node.getparent() is not None and not "".join(node.itertext()).strip() and not _holds_media(node):
        parent = node.getparent()
        node.drop_tree()
        node = parent


def _holds_media(node) -> bool:
    return any(isinstance(inner.tag, str) and inner.tag in _MEDIA for inner in node.iter())


def _common_ancestor(nodes):
    paths = [[node, *node.iterancestors()][::-1] for node in nodes]
    common = paths[0]
    for path in paths[1:]:
        length = 0
        while length < min(len(common), len(path)) and common[length] is path[length]:
            length += 1
        common = common[:length]
    return common[-1]


def _aside(node, root) -> bool:
    """Whether an element sits in a part of the article named for comments, a menu, a footer and the like."""
    for ancestor in (node, *node.iterancestors()):
        if ancestor is root:
            return False
        if NEGATIVE.search(f"{ancestor.get('id') or ''} {ancestor.get('class') or ''}"):
            return True
    return False


def _trim_edges(root, kept, formulas, pre_index: PageIndex | None = None) -> None:
    """Drops what lies before the first kept element and after the last. A formula, a picture, a video or a live
    figure owns no text for Trafilatura to keep, so one of them inside the article can open or end it as well."""
    order = {node: index for index, node in enumerate(root.iter())}
    closing = [node for node in kept if node in order]
    closing += [node for node in order if node in formulas or _closes_article(node, pre_index)]
    first = min(order[node] for node in closing)
    end = max(order[inner] for node in closing for inner in node.iter())
    holders = {root} | {ancestor for node in closing for ancestor in node.iterancestors()}
    for node in list(root.iter()):
        if node in holders or node.getparent() is None:
            continue
        if isinstance(node.tag, str) and _inline_element(node) and _owner(node) in holders:
            continue
        index = order[node]
        if index < first or index > end:
            node.drop_tree()


def _closes_article(node, pre_index: PageIndex | None = None) -> bool:
    """Content without text: media, a figure, an interactive container, or a mount a script draws into."""
    if not isinstance(node.tag, str):
        return False
    if node.tag in _MEDIA or node.tag == "figure":
        return True
    if pre_index is not None and pre_index.role(node) == "crop":
        return True
    if interactive_container(node):
        return True
    if node.tag in {"div", "svg"} and node.get("id") and not "".join(node.itertext()).strip():
        return _is_widget_mount(node)
    return False


def article_root(document):
    """The element with the most prose in and right under it, for a page Trafilatura cannot read."""
    scores: dict = {}
    for node in document.iter():
        if not isinstance(node.tag, str) or node.tag not in _SCORE_TAGS:
            continue
        if node.xpath("ancestor::script or ancestor::style"):
            continue
        text = " ".join(node.text_content().split())
        if len(text) < 25:
            continue
        score = 1 + text.count(",") + min(len(text) // 100, 3)
        parent = node.getparent()
        level = 0
        while parent is not None and isinstance(parent.tag, str) and parent.tag != "html" and level < 4:
            divider = 1 if level == 0 else 2 if level == 1 else level * 3
            scores[parent] = scores.get(parent, 0) + score / divider
            parent = parent.getparent()
            level += 1
    if not scores:
        body = document.find(".//body")
        return body if body is not None else document

    def weighed(node):
        score = scores[node]
        name = f"{node.get('id') or ''} {node.get('class') or ''}"
        if NEGATIVE.search(name):
            score -= 25
        if _POSITIVE.search(name):
            score += 25
        total = len(" ".join(node.text_content().split())) or 1
        linked = sum(len(" ".join(link.text_content().split())) for link in node.xpath(".//a"))
        return score * (1 - min(linked / total, 1))

    winner = max(scores, key=weighed)
    if winner.tag == "body":
        inner = [
            node for node in scores
            if node is not winner and node.tag != "body" and weighed(node) > weighed(winner) * 0.3
        ]
        if inner:
            winner = max(inner, key=weighed)
    parent = winner.getparent()
    if parent is not None and isinstance(parent.tag, str) and parent.tag not in {"html", "body"}:
        others = sum(scores.get(child, 0) for child in parent if child is not winner)
        if others > scores[winner] * 0.5:
            return parent
    return winner


def block(node) -> bool:
    """An element that stands on its own line, or any wrapper around one. A picture inside a span stays in its sentence."""
    if not isinstance(node.tag, str):
        return False
    if node.tag in _BLOCKS or node.tag in _SECTIONS:
        return True
    return any(isinstance(inner.tag, str) and inner.tag in _BLOCKS - {"img"} for inner in node.iterdescendants())


def holds_templates(node) -> bool:
    """A widget whose states wait in <template> elements next to its controls: the page shows one at a time,
    so it is read in the page and not as all of them at once. Boundary tags (such as <body> with Next.js SSR
    streaming <template> markers) and front-matter tags are never template widgets."""
    if not isinstance(node.tag, str) or node.tag in _BOUNDARY_TAGS or node.tag in _FRONT_MATTER_TAGS:
        return False
    children = [child for child in node if isinstance(child.tag, str)]
    return any(map(_inert, children)) and not all(map(_inert, children))


def _inert(node) -> bool:
    return node.tag == "template" or (len(node) > 0 and all(child.tag == "template" for child in node))


def is_hidden(node) -> bool:
    if not isinstance(node.tag, str):
        return False
    if node.get("hidden") is not None or (node.get("aria-hidden") or "").lower() == "true":
        return True
    style = node.get("style") or ""
    if style and _HIDDEN_STYLE.search(style):
        return True
    return node.tag == "iframe" and any(
        size in {"0", "1"} for size in ((node.get("width") or "").strip(), (node.get("height") or "").strip())
    )


def is_tracker_iframe(address: str) -> bool:
    return not address or bool(_TRACKER_IFRAME.search(address))


def is_heading_anchor(node) -> bool:
    if not isinstance(node.tag, str) or node.tag != "a":
        return False
    if (node.get("aria-hidden") or "").lower() == "true":
        return True
    classes = node.get("class") or ""
    text = "".join(node.itertext()).strip()
    return bool(_PERMALINK_CLASS.search(classes) and (not text or text in {"#", "¶", "§", "🔗", "⚓", "\u2060", "\u200b"}))


def _is_icon_size(node) -> bool:
    return any(int(size) <= 64 for size in (node.get("width"), node.get("height")) if size and size.isdigit())


def _is_real_image(node) -> bool:
    return isinstance(node.tag, str) and node.tag == "img" and not _is_icon_size(node)


def _has_active_widget(node) -> bool:
    for candidate in node.iter():
        if not isinstance(candidate.tag, str) or math_source(candidate) is not None or is_hidden(candidate):
            continue
        if candidate.tag in {"canvas", "script", "template"}:
            return True
    return False


def live_figure(node) -> bool:
    """A figure the page draws itself, read as a crop of the live page with its caption. A figure of a picture,
    of an embedded video, of a code block, of a table or of a pull quote reads as what it holds."""
    return (
        node.tag == "figure"
        and not is_hidden(node)
        and not picture(node)
        and not node.xpath(".//iframe | ./blockquote | .//pre | .//table")
    )


def picture(node) -> bool:
    return any(_is_real_image(img) for img in node.iter("img")) and not _has_active_widget(node)


def _has_interactive_controls(node) -> bool:
    if node.xpath('.//*[@role="tablist" or @role="group"] | .//input[@type="radio" or @type="range" or @type="url"] | .//select | .//form'):
        return True
    return len(node.xpath(".//button")) >= 2


def _has_plot_mount(node) -> bool:
    for candidate in node.iter():
        if not isinstance(candidate.tag, str) or candidate is node or is_hidden(candidate):
            continue
        if candidate.tag == "canvas":
            return True
        if candidate.tag in {"div", "svg"} and not "".join(candidate.itertext()).strip():
            name = f"{candidate.get('id') or ''} {candidate.get('class') or ''}"
            if _MOUNT_HINT.search(name) and not _EMPTY_STUB.search(name) and not NEGATIVE.search(name):
                return True
    return False


def _prose_word_count(node) -> int:
    words = 0
    excluded = {"details", "script", "style", "template", "button", "select", "option", "textarea", "svg"}
    stack = [node]
    while stack:
        current = stack.pop()
        if not isinstance(current.tag, str) or current.tag in excluded or is_hidden(current):
            continue
        if current.text:
            words += len(current.text.split())
        for child in current:
            if child.tail:
                words += len(child.tail.split())
            stack.append(child)
    return words


def interactive_container(node) -> bool:
    """A self-contained interactive chart, demo, or comparison block even when it carries a heading,
    caption, or collapsible methodology details beside its plot or controls."""
    if not isinstance(node.tag, str) or node.tag not in {"div", "section"} or is_hidden(node):
        return False
    name = f"{node.get('id') or ''} {node.get('class') or ''}"
    if not _CHART_CONTAINER.search(name) or NEGATIVE.search(name):
        return False
    if _EMPTY_STUB.search(name) and not _has_plot_mount(node):
        return False
    if _PROSE_WRAPPER.search(name) and not _has_plot_mount(node):
        return False
    if picture(node) and not _has_interactive_controls(node) and not _has_plot_mount(node):
        return False
    if not (_has_plot_mount(node) or _has_interactive_controls(node)):
        return False
    return _prose_word_count(node) <= 180


def _is_widget_mount(node) -> bool:
    name = f"{node.get('id') or ''} {node.get('class') or ''}"
    if NEGATIVE.search(name) or _EMPTY_STUB.search(name):
        return False
    if _MOUNT_HINT.search(name):
        return True
    for ancestor in node.iterancestors():
        if not isinstance(ancestor.tag, str) or ancestor.tag in {"body", "html", "main", "article"}:
            break
        if ancestor.tag == "figure" or _has_interactive_controls(ancestor):
            return True
    return False


def widget(node) -> bool:
    if is_hidden(node):
        return False
    if any(_is_real_image(img) for img in node.iter("img")) and not _has_active_widget(node):
        return False
    parent = node.getparent()
    if (
        node.tag == "div"
        and not " ".join(node.text_content().split())
        and parent is not None
        and any(_is_real_image(child) for child in parent)
        and not _has_active_widget(parent)
    ):
        return False
    for candidate in node.iter():
        if not isinstance(candidate.tag, str) or math_source(candidate) is not None or is_hidden(candidate):
            continue
        if candidate.tag == "canvas":
            return True
        if candidate.tag == "script":
            return True
        if candidate.tag == "svg" and candidate.get("id") and not " ".join(candidate.text_content().split()):
            if _is_icon_size(candidate):
                continue
            if not _is_widget_mount(candidate):
                continue
            return True
        if candidate.tag == "div" and len(candidate) == 0 and candidate.get("id") and not (candidate.text or "").strip():
            if not _is_widget_mount(candidate):
                continue
            return True
    return False


def contains_prose(node) -> bool:
    return any(isinstance(child.tag, str) and child.tag in PROSE for child in node.iter() if child is not node)


_VALID_ID = re.compile(r"^[A-Za-z_][\w-]*$")


def _is_unique_id(node, identifier: str) -> bool:
    if not _VALID_ID.match(identifier):
        return False
    tree = node.getroottree()
    if tree is None:
        return True
    root = tree.getroot()
    if root is None:
        return True
    return len(root.xpath(f'//*[@id="{identifier}"]')) == 1


def selector(node) -> str:
    """A CSS selector that finds the element in the live page: its own id, or the shortest path of tags
    anchored at the nearest unique ancestor id (falling back to body when none exists)."""
    identifier = node.get("id") or ""
    if _VALID_ID.match(identifier):
        return f"#{identifier}"
    parts: list[str] = []
    current = node
    while isinstance(getattr(current, "tag", None), str) and current.tag != "html":
        if current is not node:
            anc_id = current.get("id") or ""
            if anc_id and _is_unique_id(current, anc_id):
                parts.append(f"#{anc_id}")
                break
        parent = current.getparent()
        if parent is None:
            parts.append(current.tag)
            break
        index = 1
        for sibling in parent:
            if not isinstance(sibling.tag, str) or sibling.tag != current.tag:
                continue
            if sibling is current:
                break
            index += 1
        parts.append(f"{current.tag}:nth-of-type({index})")
        if current.tag == "body":
            break
        current = parent
    return " > ".join(reversed(parts))


def math_source(node) -> tuple[str, bool] | None:
    """The TeX of a formula and whether it stands on its own line, for the element that is the whole formula."""
    kind = node.get("type") or ""
    if node.tag == "script" and "math/tex" in kind:
        return (node.text or "").strip(), "display" in kind
    if node.tag == "math":
        tex = _tex(node) or (node.get("alttext") or "").strip()
        if tex:
            return tex, _displayed(node)
    annotations = _annotations(node)
    if len(annotations) != 1 or not _formula_box(node):
        return None
    parent = node.getparent()
    if parent is not None and len(_annotations(parent)) == 1 and _formula_box(parent):
        return None
    return _tex(node), _displayed(node)


def _annotations(node):
    return [item for item in node.xpath(_TEX) if item.text and item.text.strip()]


def _formula_box(node) -> bool:
    if node.tag == "math":
        return True
    tokens = set((node.get("class") or "").split())
    if "katex" in tokens or "katex-display" in tokens:
        return True
    return any("katex-html" in set((child.get("class") or "").split()) for child in node if isinstance(child.tag, str))


def _displayed(node) -> bool:
    if node.xpath('.//*[local-name()="math"][@display="block"]') or (
        node.tag == "math" and node.get("display") == "block"
    ):
        return True
    return bool(
        node.xpath(
            'ancestor-or-self::*[contains(concat(" ", normalize-space(@class), " "), " katex-display ")]'
            '|.//*[contains(concat(" ", normalize-space(@class), " "), " katex-display ")]'
        )
    )


def _tex(node) -> str:
    found = _annotations(node)
    return found[0].text.strip() if found else ""


_PROSE_EXCLUDED = {"details", "script", "style", "template", "button", "select", "option", "textarea", "svg"}
_CONTROL_SELECTOR_TAGS = {"select", "form"}
_CONTROL_ROLES = {"tablist", "group"}
_CONTROL_INPUT_TYPES = {"radio", "range", "url"}
_FRONT_MATTER_TAGS = {"d-front-matter", "dt-front-matter", "d-bibliography", "dt-bibliography"}
_DATA_SCRIPT_TYPES = {"application/json", "application/ld+json", "text/json", "text/front-matter", "text/bibtex"}
_SKIP_RENDER_TAGS = {"script", "template", "nav", "style", "head"} | _FRONT_MATTER_TAGS
_CHROME_TAGS = {"header", "footer", "nav", "aside"}
_TABLE_INNER_TAGS = {"td", "th", "tr", "tbody", "thead", "tfoot"}
_BOUNDARY_TAGS = {"article", "main", "body", "html", "head", "figure"} | _CHROME_TAGS


@dataclass(frozen=True)
class NodeStats:
    prose_words: int
    total_words: int
    link_words: int
    button_count: int
    has_control_tag: bool
    has_canvas: bool
    has_active_widget: bool
    has_real_image: bool
    has_plot_mount: bool
    has_prose_descendant: bool
    has_section_heading: bool
    has_figure_descendant: bool
    has_iframe_descendant: bool
    has_table_descendant: bool
    has_pre_descendant: bool
    has_direct_blockquote: bool

    @property
    def has_controls(self) -> bool:
        return self.has_control_tag or self.button_count >= 2


class PageIndex:
    def __init__(self, stats: dict, widget_roots: set, math_nodes: dict, roles: dict):
        self._stats = stats
        self._widget_roots = widget_roots
        self._math_nodes = math_nodes
        self._roles = roles

    @property
    def crop_roots(self) -> set:
        return self._widget_roots

    def stats(self, node) -> NodeStats | None:
        return self._stats.get(node)

    def math(self, node) -> tuple[str, bool] | None:
        return self._math_nodes.get(node)

    def is_widget_root(self, node) -> bool:
        return node in self._widget_roots

    def role(self, node) -> str:
        return self._roles.get(node, "content")


def _own_control_tag(node) -> bool:
    if node.tag in _CONTROL_SELECTOR_TAGS:
        return True
    if (node.get("role") or "").lower() in _CONTROL_ROLES:
        return True
    return node.tag == "input" and (node.get("type") or "").lower() in _CONTROL_INPUT_TYPES


def _is_named_empty_mount(node) -> bool:
    if node.tag not in {"div", "svg"} or len(node) > 0:
        return False
    if node.tag == "svg" and _is_icon_size(node):
        return False
    if "".join(node.itertext()).strip():
        return False
    name = f"{node.get('id') or ''} {node.get('class') or ''}"
    return bool(_MOUNT_HINT.search(name) and not _EMPTY_STUB.search(name) and not NEGATIVE.search(name))


def _is_chart_box(node, node_stats: NodeStats, *, allow_empty_stub: bool = False) -> bool:
    if node.tag not in {"div", "section"} or is_hidden(node):
        return False
    name = f"{node.get('id') or ''} {node.get('class') or ''}"
    if not _CHART_CONTAINER.search(name) or NEGATIVE.search(name):
        return False
    if not allow_empty_stub and _EMPTY_STUB.search(name) and not node_stats.has_plot_mount:
        return False
    if _PROSE_WRAPPER.search(name) and not node_stats.has_plot_mount:
        return False
    if node_stats.has_real_image and not node_stats.has_active_widget and not node_stats.has_controls and not node_stats.has_plot_mount:
        return False
    return node_stats.prose_words <= 180


def _is_widget_layout_table(node, node_stats: NodeStats) -> bool:
    return (
        node.tag == "table"
        and not node_stats.has_prose_descendant
        and not node_stats.has_section_heading
        and not node_stats.has_iframe_descendant
        and not node_stats.has_pre_descendant
        and not node_stats.has_direct_blockquote
        and not (node_stats.has_real_image and not node_stats.has_active_widget)
        and node_stats.prose_words <= 60
    )


def _is_widget_pair_wrapper(node, node_stats: NodeStats) -> bool:
    return (
        node.tag in {"div", "section"}
        and node_stats.has_controls
        and (node_stats.has_canvas or node_stats.has_plot_mount)
        and not node_stats.has_prose_descendant
        and not node_stats.has_section_heading
        and not node_stats.has_iframe_descendant
        and not node_stats.has_table_descendant
        and not node_stats.has_pre_descendant
        and not node_stats.has_direct_blockquote
        and node_stats.prose_words <= 45
    )


def _enclosing_widget_pair_wrapper(node, stats: dict):
    for ancestor in node.iterancestors():
        if not isinstance(ancestor.tag, str) or ancestor.tag in _BOUNDARY_TAGS:
            return None
        ancestor_stats = stats.get(ancestor)
        if ancestor_stats is not None and _is_widget_pair_wrapper(ancestor, ancestor_stats):
            return ancestor
    return None


def _is_plot_only_figure(node, node_stats: NodeStats) -> bool:
    return (
        node.tag == "figure"
        and not node_stats.has_real_image
        and not node_stats.has_prose_descendant
        and not node_stats.has_iframe_descendant
        and not node_stats.has_direct_blockquote
        and not node_stats.has_pre_descendant
        and not node_stats.has_table_descendant
        and (node_stats.has_canvas or node_stats.has_plot_mount or node_stats.prose_words <= 15)
    )


def _is_interactive_figure_boundary(node, node_stats: NodeStats) -> bool:
    is_pic = node_stats.has_real_image and not node_stats.has_active_widget
    if (
        is_pic
        or node_stats.has_direct_blockquote
        or node_stats.has_pre_descendant
        or node_stats.has_table_descendant
    ):
        return False
    if node_stats.has_iframe_descendant:
        return node_stats.has_active_widget and node_stats.has_controls
    return True


def _enclosing_widget_layout_table(node, stats: dict):
    for ancestor in node.iterancestors():
        if not isinstance(ancestor.tag, str) or ancestor.tag in _BOUNDARY_TAGS:
            return None
        if ancestor.tag == "table":
            ancestor_stats = stats.get(ancestor)
            if ancestor_stats is not None and _is_widget_layout_table(ancestor, ancestor_stats):
                return ancestor
            return None
    return None


def _can_coalesce_into(parent, parent_stats: NodeStats, *, css_hidden: bool = False, stats: dict | None = None) -> bool:
    if css_hidden:
        return False
    if _is_widget_layout_table(parent, parent_stats):
        return True
    if parent.tag in _TABLE_INNER_TAGS and stats is not None and _enclosing_widget_layout_table(parent, stats) is not None:
        return True
    if parent.tag not in {"div", "section"}:
        return False
    name = f"{parent.get('id') or ''} {parent.get('class') or ''}"
    if NEGATIVE.search(name):
        return False
    if parent_stats.has_iframe_descendant:
        return False
    if (
        parent_stats.has_figure_descendant
        and not _is_widget_pair_wrapper(parent, parent_stats)
        and (stats is None or _enclosing_widget_pair_wrapper(parent, stats) is None)
    ):
        return False
    if _is_chart_box(parent, parent_stats):
        return parent_stats.has_plot_mount or parent_stats.has_controls or parent_stats.has_canvas
    if parent_stats.has_section_heading:
        return False
    if parent_stats.has_real_image and not parent_stats.has_active_widget:
        return False
    if parent_stats.has_table_descendant or parent_stats.has_pre_descendant or parent_stats.has_direct_blockquote:
        return False
    if parent_stats.has_controls:
        return parent_stats.prose_words <= 45
    return not parent_stats.has_prose_descendant and parent_stats.prose_words <= 60


def _has_control_ancestor(node, stats: dict) -> bool:
    for ancestor in node.iterancestors():
        if not isinstance(ancestor.tag, str) or ancestor.tag in {"body", "html", "main", "article"}:
            break
        if ancestor.tag == "figure":
            return True
        ancestor_stats = stats.get(ancestor)
        if ancestor_stats is not None and ancestor_stats.has_controls:
            return True
    return False


def _is_code_lines_block(node, node_stats: NodeStats) -> bool:
    """A syntax-highlighted code block built from a div of code-line elements rather than <pre><code>."""
    if node.tag != "div":
        return False
    if (
        node_stats.has_prose_descendant
        or node_stats.has_real_image
        or node_stats.has_canvas
        or node_stats.has_iframe_descendant
        or node_stats.has_figure_descendant
        or node_stats.has_active_widget
        or node_stats.has_controls
    ):
        return False
    children = [child for child in node if isinstance(child.tag, str)]
    if len(children) < 2:
        return False
    if (node.text or "").strip():
        return False
    code_rows = 0
    nonempty_lines = 0
    for child in children:
        if (child.tail or "").strip():
            return False
        full_text = "".join(child.itertext())
        if child.tag == "code":
            code_rows += 1
            if full_text.strip():
                nonempty_lines += 1
            continue
        inner_codes = [inner for inner in child.iter("code")]
        if len(inner_codes) != 1:
            return False
        code_text = "".join(inner_codes[0].itertext())
        if code_text.strip() != full_text.strip():
            return False
        code_rows += 1
        if full_text.strip():
            nonempty_lines += 1
    return code_rows >= 2 and nonempty_lines >= 2


def code_block_text(node) -> str:
    """Extracts line-by-line text from a custom div-of-code-rows block."""
    lines: list[str] = []
    for child in node:
        if not isinstance(child.tag, str):
            continue
        lines.append(child.text_content().rstrip("\n"))
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)


def index_tree(root) -> PageIndex:
    """Single bottom-up post-order pass that computes structural stats, coalesces interactive widget
    seeds up to their enclosing owner container, and assigns each node one rendering role."""
    order: list = []
    stack = [root]
    while stack:
        current = stack.pop()
        if not isinstance(current.tag, str):
            continue
        order.append(current)
        stack.extend(child for child in reversed(current) if isinstance(child.tag, str))

    stats: dict = {}
    math_nodes: dict = {}
    hidden_nodes: set = set()
    css_hidden_nodes: set = set()
    in_excluded: set = set()
    in_link: set = set()

    for node in order:
        parent = node.getparent()
        style = node.get("style") or ""
        node_css_hidden = node is not root and (
            parent in css_hidden_nodes
            or node.get("hidden") is not None
            or bool(style and _HIDDEN_STYLE.search(style))
            or (
                node.tag == "iframe"
                and any(size in {"0", "1"} for size in ((node.get("width") or "").strip(), (node.get("height") or "").strip()))
            )
        )
        if node_css_hidden:
            css_hidden_nodes.add(node)
        if node is not root and (parent in hidden_nodes or is_hidden(node)):
            hidden_nodes.add(node)
        if parent in in_excluded or node.tag in _PROSE_EXCLUDED:
            in_excluded.add(node)
        if parent in in_link or node.tag == "a":
            in_link.add(node)
        found_math = math_source(node)
        if found_math is not None:
            math_nodes[node] = found_math

    for node in reversed(order):
        node_hidden = node in hidden_nodes
        node_css_hidden = node in css_hidden_nodes
        node_math = node in math_nodes
        child_stats = [stats[child] for child in node if child in stats]

        own_prose = 0
        own_total = 0
        own_link = 0
        if not node_hidden and not node_math:
            text_words = len((node.text or "").split())
            own_total += text_words
            if node not in in_excluded:
                own_prose += text_words
            if node in in_link:
                own_link += text_words
            for child in node:
                tail_words = len((child.tail or "").split())
                if not tail_words:
                    continue
                own_total += tail_words
                if node not in in_excluded:
                    own_prose += tail_words
                if node in in_link:
                    own_link += tail_words

        child_has_plot_mount = any(item.has_plot_mount for item in child_stats)
        has_canvas = (not node_css_hidden and not node_math and node.tag == "canvas") or any(item.has_canvas for item in child_stats)
        has_active = (
            (not node_css_hidden and not node_math and node.tag in {"canvas", "script", "template"})
            or any(item.has_active_widget for item in child_stats)
        )
        has_real_image = (not node_hidden and _is_real_image(node)) or any(item.has_real_image for item in child_stats)
        has_plot_mount = has_canvas or child_has_plot_mount or (
            not node_hidden and not node_math and any(_is_named_empty_mount(child) for child in node if isinstance(child.tag, str))
        )
        has_button = (not node_hidden and node.tag == "button")
        has_control_tag = (not node_hidden and _own_control_tag(node)) or any(item.has_control_tag for item in child_stats)
        has_prose_desc = any((child.tag in PROSE) or stats[child].has_prose_descendant for child in node if child in stats)
        has_section_heading = (not node_hidden and node.tag in {"h1", "h2"}) or any(item.has_section_heading for item in child_stats)
        has_figure_desc = any((child.tag == "figure") or stats[child].has_figure_descendant for child in node if child in stats)
        has_iframe_desc = any((child.tag == "iframe") or stats[child].has_iframe_descendant for child in node if child in stats)
        has_table_desc = any((child.tag == "table") or stats[child].has_table_descendant for child in node if child in stats)
        has_pre_desc = any((child.tag == "pre") or stats[child].has_pre_descendant for child in node if child in stats)
        has_direct_blockquote = any(child.tag == "blockquote" for child in node if isinstance(child.tag, str))

        stats[node] = NodeStats(
            prose_words=own_prose + sum(item.prose_words for item in child_stats),
            total_words=own_total + sum(item.total_words for item in child_stats),
            link_words=own_link + sum(item.link_words for item in child_stats),
            button_count=(1 if has_button else 0) + sum(item.button_count for item in child_stats),
            has_control_tag=has_control_tag,
            has_canvas=has_canvas,
            has_active_widget=has_active,
            has_real_image=has_real_image,
            has_plot_mount=has_plot_mount,
            has_prose_descendant=has_prose_desc,
            has_section_heading=has_section_heading,
            has_figure_descendant=has_figure_desc,
            has_iframe_descendant=has_iframe_desc,
            has_table_descendant=has_table_desc,
            has_pre_descendant=has_pre_desc,
            has_direct_blockquote=has_direct_blockquote,
        )

    hard_boundaries: set = set()
    seeds: list = []
    for node in order:
        if node in css_hidden_nodes or node in math_nodes:
            continue
        if node in hidden_nodes and node.tag != "canvas":
            continue
        node_stats = stats[node]
        if holds_templates(node):
            hard_boundaries.add(node)
            continue
        if node.tag == "figure":
            if _is_interactive_figure_boundary(node, node_stats):
                if _is_plot_only_figure(node, node_stats) and _enclosing_widget_pair_wrapper(node, stats) is not None:
                    seeds.append(node)
                else:
                    hard_boundaries.add(node)
            continue
        if _is_chart_box(node, node_stats) and (node_stats.has_plot_mount or node_stats.has_controls):
            seeds.append(node)
            continue
        if node.tag == "canvas":
            seeds.append(node)
            continue
        if node.tag == "svg" and node.get("id") and not _is_icon_size(node) and not "".join(node.itertext()).strip():
            name = f"{node.get('id') or ''} {node.get('class') or ''}"
            if not NEGATIVE.search(name) and not _EMPTY_STUB.search(name) and (_MOUNT_HINT.search(name) or _has_control_ancestor(node, stats)):
                seeds.append(node)
            continue
        if node.tag == "div" and len(node) == 0 and node.get("id") and not (node.text or "").strip():
            name = f"{node.get('id') or ''} {node.get('class') or ''}"
            if not NEGATIVE.search(name) and not _EMPTY_STUB.search(name) and (_MOUNT_HINT.search(name) or _has_control_ancestor(node, stats)):
                seeds.append(node)
            continue
        if node.tag == "script" and node.getparent() is not None:
            script_type = (node.get("type") or "").split(";", 1)[0].strip().lower()
            if script_type in _DATA_SCRIPT_TYPES:
                continue
            if any(ancestor.tag in _CHROME_TAGS for ancestor in node.iterancestors()):
                continue
            parent = node.getparent()
            if (
                parent in stats
                and parent.tag not in _BOUNDARY_TAGS
                and parent.tag not in _FRONT_MATTER_TAGS
                and not stats[parent].has_prose_descendant
                and not stats[parent].has_real_image
            ):
                seeds.append(parent)

    widget_roots: set = set(hard_boundaries)
    for seed in seeds:
        ancestors = list(seed.iterancestors())
        if any(ancestor in hard_boundaries for ancestor in ancestors):
            continue
        current = seed
        while True:
            parent = current.getparent()
            if parent is None or parent is root or parent not in stats:
                break
            if parent.tag in _BOUNDARY_TAGS or parent in hard_boundaries:
                break
            if not _can_coalesce_into(parent, stats[parent], css_hidden=parent in css_hidden_nodes, stats=stats):
                break
            current = parent
        if current is seed:
            name = f"{current.get('id') or ''} {current.get('class') or ''}"
            if NEGATIVE.search(name):
                continue
        if current.getparent() is not None and current.tag == "div" and not " ".join(current.text_content().split()):
            parent = current.getparent()
            parent_stats = stats.get(parent)
            if parent_stats is not None and parent_stats.has_real_image and not parent_stats.has_active_widget:
                continue
        widget_roots.add(current)

    pruned_roots = {
        node
        for node in widget_roots
        if not any(ancestor in widget_roots for ancestor in node.iterancestors())
    }
    code_candidates = {
        node
        for node in order
        if node not in math_nodes
        and node not in css_hidden_nodes
        and node not in hidden_nodes
        and node not in pruned_roots
        and not any(ancestor in pruned_roots for ancestor in node.iterancestors())
        and _is_code_lines_block(node, stats[node])
    }
    pruned_code = {
        node
        for node in code_candidates
        if not any(ancestor in code_candidates for ancestor in node.iterancestors())
    }

    roles: dict = {}
    crop_ancestors = {ancestor for node in pruned_roots for ancestor in node.iterancestors()}
    for node in order:
        if node in math_nodes:
            roles[node] = "math"
        elif node.get("type") == "text/front-matter" or node.tag in _SKIP_RENDER_TAGS or node in css_hidden_nodes:
            roles[node] = "drop"
        elif node in pruned_roots:
            roles[node] = "crop"
        elif node in pruned_code:
            roles[node] = "code"
        elif node in hidden_nodes and node not in crop_ancestors:
            roles[node] = "drop"
        elif node.tag == "iframe":
            roles[node] = "iframe"
        else:
            roles[node] = "content"

    return PageIndex(stats=stats, widget_roots=pruned_roots, math_nodes=math_nodes, roles=roles)
