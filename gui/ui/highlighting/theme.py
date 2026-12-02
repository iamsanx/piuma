from functools import cache

from PySide6.QtGui import QColor, QTextCharFormat
from pygments.token import Comment, Error, Generic, Keyword, Name, Number, Operator, Punctuation, String, Token


COLORS = {
    Token: "#CED4DF",
    Punctuation: "#9AA4B4",
    Comment: "#7F899A",
    Comment.Preproc: "#C792EA",
    Keyword: "#C792EA",
    Keyword.Constant: "#E6A16B",
    Keyword.Type: "#E5C07B",
    Operator: "#89B4CE",
    Operator.Word: "#C792EA",
    String: "#A3C982",
    String.Doc: "#91AD80",
    String.Escape: "#E5B777",
    String.Interpol: "#E5B777",
    Number: "#E6A16B",
    Name.Function: "#82B8EF",
    Name.Class: "#E5C07B",
    Name.Exception: "#E5C07B",
    Name.Builtin: "#80C7BB",
    Name.Builtin.Pseudo: "#D8A0B4",
    Name.Decorator: "#E5C07B",
    Name.Namespace: "#B5C9E2",
    Name.Tag: "#E58F9B",
    Name.Attribute: "#E5C07B",
    Name.Constant: "#E6A16B",
    Generic.Heading: "#82B8EF",
    Generic.Subheading: "#C792EA",
    Generic.Deleted: "#E58F9B",
    Generic.Inserted: "#A3C982",
    Error: "#EF929C",
}


@cache
def token_format(token) -> QTextCharFormat:
    while token not in COLORS:
        token = token.parent
    char_format = QTextCharFormat()
    char_format.setForeground(QColor(COLORS[token]))
    return char_format
