def tokenize(text):
    """Split a tiny arithmetic expression into tokens and return a list of (kind, text) tuples, in order. Whitespace separates
    tokens and is otherwise ignored. Token kinds:
      "NUM"    a number: digits with an optional decimal part (`12`, `3.5`, `.5`, `3.`), optionally followed by an exponent
               (`e` or `E`, an optional + or -, then at least one digit), e.g. `1e5`, `2.5E-3`, `1e-3`. If `e` is not followed
               by digits (with optional sign) it is not part of the number: `2e` is NUM `2` then ID `e`. A number never
               includes a leading sign.
      "ID"     an identifier: a letter or underscore, then letters, digits or underscores (`x`, `_tmp`, `a1_b2`).
      "OP"     one of + - * / ^ (every one is its own token, so unary minus is just an OP: `-3` is OP `-` then NUM `3`,
               and `2*-3` is NUM, OP, OP, NUM).
      "LPAREN" ( and "RPAREN" ) .
    The text of each token is exactly the characters matched. Any other character raises ValueError whose message is
    "unexpected character {ch!r} at position {i}", where i is the 0-based index of that character in `text`.
    A lone `.` with no digit next to it is an unexpected character. An empty or all-whitespace string returns []."""
    raise NotImplementedError
