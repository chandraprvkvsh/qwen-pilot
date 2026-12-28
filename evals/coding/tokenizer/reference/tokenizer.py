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
    tokens = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch.isspace():
            i += 1
        elif ch.isdigit() or (ch == "." and i + 1 < n and text[i + 1].isdigit()):
            j = i
            while j < n and text[j].isdigit():
                j += 1
            if j < n and text[j] == ".":
                j += 1
                while j < n and text[j].isdigit():
                    j += 1
            if j < n and text[j] in "eE":
                k = j + 1
                if k < n and text[k] in "+-":
                    k += 1
                if k < n and text[k].isdigit():
                    while k < n and text[k].isdigit():
                        k += 1
                    j = k
            tokens.append(("NUM", text[i:j]))
            i = j
        elif ch.isalpha() or ch == "_":
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] == "_"):
                j += 1
            tokens.append(("ID", text[i:j]))
            i = j
        elif ch in "+-*/^":
            tokens.append(("OP", ch)); i += 1
        elif ch == "(":
            tokens.append(("LPAREN", ch)); i += 1
        elif ch == ")":
            tokens.append(("RPAREN", ch)); i += 1
        else:
            raise ValueError(f"unexpected character {ch!r} at position {i}")
    return tokens
