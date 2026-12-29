import re
from collections import Counter

_WORD = re.compile(r"[^\W\d_]{3,}")

STOPWORDS = frozenset(
    """
    the and for are but not you all any can had her was one our out has him his how its may new
    now see two who did get let she too use that this with have from they will would there their
    what about which when were been more some them than then these into only other also such
    could should your each between because where while after before over under very just like
    img image copy kopya new yeni final son
    import return def class self none true false function const var int str string null void
    public private static else elif http https www com org html

    ile için bir ve veya ama fakat çünkü gibi daha çok olarak olan oldu olur olduğu kadar sonra
    önce göre her hem hiç ise bu şu biz siz ben sen onlar bunu buna bunun şey tüm bütün ancak
    yani değil var yok mı mi mu mü ne nasıl neden hangi üzere ayrıca böyle şekilde tarafından
    üzerinde içinde arasında iki ilk son yer diye ederek edilen edilir etmek yapılan
    """.split()
)


def lower(text: str) -> str:
    # str.lower() turns "İ" into "i" plus a combining dot
    return text.replace("İ", "i").lower()


def words(text: str) -> list[str]:
    return [w for w in _WORD.findall(lower(text)) if w not in STOPWORDS]


def top_words(text: str, count: int = 25) -> list[str]:
    return [w for w, _ in Counter(words(text)).most_common(count)]
