from pygments.style import Style
from pygments.token import (Comment, Error, Generic, Keyword, Name, Number, Operator, Punctuation,
                            String, Text, Token)


class LightClean(Style):
    """A plain light palette: blue keywords, teal functions, orange strings, purple numbers."""
    background_color = "#f6f8fa"
    styles = {
        Token: "#24292f",
        Text: "#24292f",
        Comment: "italic #6a737d",
        Keyword: "#0b5cad",
        Keyword.Constant: "#0b5cad",
        Operator: "#24292f",
        Operator.Word: "#0b5cad",
        Punctuation: "#24292f",
        Name: "#24292f",
        Name.Builtin: "#0b5cad",
        Name.Builtin.Pseudo: "#0b5cad",
        Name.Function: "#0a7a8f",
        Name.Class: "#0a7a8f",
        Number: "#7b3fc4",
        String: "#a35200",
        String.Doc: "italic #6a737d",
        Error: "#cf222e",
    }
