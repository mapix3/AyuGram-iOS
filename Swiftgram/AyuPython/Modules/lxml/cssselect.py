import functools

from cssselect import ExpressionError, GenericTranslator, HTMLTranslator, SelectorError, SelectorSyntaxError

from lxml import etree


class LxmlTranslator(GenericTranslator):
    pass


class LxmlHTMLTranslator(HTMLTranslator):
    pass


@functools.lru_cache(maxsize=256)
def _translate(expression, kind):
    translator = HTMLTranslator() if kind == "html" else HTMLTranslator(xhtml=True) if kind == "xhtml" else GenericTranslator()
    return translator.css_to_xpath(expression)


class CSSSelector(etree.XPath):
    def __init__(self, css, namespaces=None, translator="xml"):
        self.css = css
        super().__init__(_translate(css, translator) if isinstance(translator, str) else translator.css_to_xpath(css), namespaces)

    def __repr__(self):
        return "<CSSSelector " + format(id(self), "x") + " for " + repr(self.css) + ">"
