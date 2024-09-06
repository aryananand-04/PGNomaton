"""Ready-made token specifications. Order is priority: earlier rows win ties.

PGN reference: "Portable Game Notation Specification and Implementation Guide"
(Steven J. Edwards, 1994), sections 8 (movetext) and 7 (tokens).
"""

# Each entry: (name, regex, description)
PGN_TOKENS: list[tuple[str, str, str]] = [
    # Tag pair:  [Event "F/S Return Match"]   (\" and \\ are the escapes allowed in strings)
    ("TAG", r'\[[A-Za-z0-9][A-Za-z0-9_+#=:\-]*[ \t]+"([^"\\\n]|\\.)*"[ \t]*\]', "Header tag pair"),
    ("COMMENT", r"\{[^}]*\}", "Brace comment, may span lines"),
    ("LINE_COMMENT", r";[^\n]*", "Rest-of-line comment"),
    ("ESCAPE_LINE", r"%[^\n]*", "Escape line (% in column 1)"),
    ("RESULT", r"1-0|0-1|1/2-1/2|\*", "Game termination marker"),
    ("MOVE_NUMBER", r"[0-9]+\.", "White move number, e.g. 12."),
    ("CONTINUATION", r"[0-9]+\.\.\.", "Black move number, e.g. 12..."),
    ("CASTLE", r"O-O(-O)?|0-0(-0)?", "Castling, king- or queenside"),
    ("PIECE_MOVE", r"[KQRBN][a-h]?[1-8]?x?[a-h][1-8]", "Piece move in SAN, with optional disambiguation and capture"),
    ("PAWN_MOVE", r"[a-h](x[a-h])?[1-8]", "Pawn push or capture in SAN"),
    ("PROMOTION", r"=?[QRBN]", "Promotion suffix, e.g. =Q"),
    ("CHECK", r"\+", "Check"),
    ("MATE", r"#", "Checkmate"),
    ("ANNOTATION", r"[!?][!?]?", "Move suffix annotation: ! ? !! ?? !? ?!"),
    ("NAG", r"\$[0-9]+", "Numeric annotation glyph, e.g. $1"),
    ("NULL_MOVE", r"--|Z0", "Null move (used in analysis)"),
    ("VAR_OPEN", r"\(", "Start of a recursive annotation variation"),
    ("VAR_CLOSE", r"\)", "End of a variation"),
]

PGN_SAMPLE = """[Event "Paris Opera"]
[Site "Paris FRA"]
[Date "1858.??.??"]
[White "Morphy, Paul"]
[Black "Duke Karl / Count Isouard"]
[Result "1-0"]

1. e4 e5 2. Nf3 d6 3. d4 Bg4 $6 { This pin is already dubious. }
(3... exd4 4. Nxd4 (4. Qxd4 Nc6 5. Qd1) 4... Nf6)
4. dxe5 Bxf3 5. Qxf3 dxe5 6. Bc4 Nf6 7. Qb3 Qe7 8. Nc3 c6 9. Bg5 b5 $2
10. Nxb5! cxb5 11. Bxb5+ Nbd7 12. O-O-O Rd8 13. Rxd7 Rxd7 14. Rd1 Qe6
15. Bxd7+ Nxd7 16. Qb8+!! Nxb8 17. Rd8# 1-0

[Event "Promotion demo"]
[Result "*"]

1. e4 d5 2. exd5 c6 3. dxc6 Nf6 4. cxb7 Nbd7 5. bxa8=Q *
"""

C_TOKENS: list[tuple[str, str, str]] = [
    ("KW_IF", "if", ""), ("KW_THEN", "then", ""), ("KW_ELSE", "else", ""),
    ("KW_WHILE", "while", ""), ("KW_FOR", "for", ""), ("KW_RETURN", "return", ""),
    ("KW_CONTINUE", "continue", ""), ("KW_BREAK", "break", ""),
    ("KW_INT", "int", ""), ("KW_FLOAT", "float", ""),
    ("ID", "[A-Za-z][A-Za-z0-9_]*", ""), ("NUM", r"[0-9]+(\.[0-9]+)?", ""),
    ("EQ", "==", ""), ("NEQ", "!=", ""), ("LEQ", "<=", ""), ("GEQ", ">=", ""),
    ("ASSIGN", "=", ""), ("LT", "<", ""), ("GT", ">", ""),
    ("OP_PLUS", r"\+", ""), ("OP_MINUS", "-", ""), ("OP_MUL", r"\*", ""), ("OP_DIV", "/", ""),
    ("LPAREN", r"\(", ""), ("RPAREN", r"\)", ""), ("LBRACE", "{", ""), ("RBRACE", "}", ""),
    ("SEMI", ";", ""), ("COMMA", ",", ""), ("PERIOD", r"\.", ""),
]

C_SAMPLE = """int my_var = 10 ;
float x = 3.14 ;
for ( int i = 0 , i < 10 ; i = i + 1.5 ) {
    while ( i <= 5 ) {
        if ( x == 3.14 ) then {
            x = x * 2.0 / 1.5 - 0.5 ;
            continue ;
        } else {
            if ( x != 0.0 ) break ;
        }
    }
}
return x >= 10.0 > 5 ."""

PRESETS = {
    "pgn": {"label": "PGN (chess)", "tokens": PGN_TOKENS, "sample": PGN_SAMPLE,
            "step_sample": "12. O-O-O Rd8 13. Rxd7+"},
    "c": {"label": "C-like language", "tokens": C_TOKENS, "sample": C_SAMPLE,
          "step_sample": "int x = 5;"},
}

MOVE_TOKENS = ("CASTLE", "PIECE_MOVE", "PAWN_MOVE", "NULL_MOVE")
MOVE_SUFFIX_TOKENS = ("PROMOTION", "CHECK", "MATE")
