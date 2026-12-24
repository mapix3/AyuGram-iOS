from lxml import html


def fromstring(data, beautifulsoup=None, makeelement=None, **options):
    return html.document_fromstring(data)


def parse(file, beautifulsoup=None, makeelement=None, **options):
    return html.parse(file)
