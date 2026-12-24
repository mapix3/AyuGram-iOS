from lxml.html import HtmlElement


def _maker(name):
    def make(*children, **attributes):
        out = HtmlElement(name)
        for child in children:
            if isinstance(child, dict):
                for key, value in child.items():
                    out.set(key, value)
            elif isinstance(child, str):
                if len(out):
                    out[-1].tail = (out[-1].tail or "") + child
                else:
                    out.text = (out.text or "") + child
            else:
                out.append(child)
        for key, value in attributes.items():
            out.set(key.rstrip("_"), value)
        return out
    return make


def CLASS(value):
    return {"class": value}


def FOR(value):
    return {"for": value}


def __getattr__(name):
    if name.isupper():
        return _maker(name.lower())
    raise AttributeError(name)
