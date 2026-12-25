"""The keys each program gets, and what a screen reader should say after them.

A step is (key, words...). Every word has to be heard, in any order and any case; "a|b" is either.
=abc types, w3 waits, c-x is Control. Nothing is judged for a step without words, only written down."""
STEPS = {
 "fzf": [("start", "apple|search"), ("up", "apricot"), ("up", "banana"), ("=ap", ), ("down", "apple"), ("bs", ), ("return", )],
 "atuin": [("start", "search|make install"), ("up", "ls -la"), ("up", "git status"), ("=car", "cargo"), ("up", "cargo"), ("bs", ), ("esc", )],
 "lazygit": [("start", "files|folder"), ("down", "a.txt"), ("down", "b.txt"), ("3", "main"), ("down", "feature"), ("4", "add a"), ("down", "first commit"), ("?", "keybindings"), ("esc", "first commit"), ("q", )],
 "opencode": [("start", "message"), ("=hello", ), ("c-p", "command"), ("=open diff", ), ("esc", ), ("c-c", ), ("c-c", )],
 "nanocoder": [("start", "yes, proceed"), ("down", "no, exit"), ("up", "yes, proceed"), ("return", "message"), ("w2", ), ("=hi", ), ("return", "pretend"), ("w6", ), ("=/", ), ("down", ), ("esc", ), ("c-c", ), ("c-c", )],
 "wiki": [("start", "keywords"), ("=otter", "3 results"), ("down", "otter"), ("down", "otterbein"), ("return", "private university"), ("esc", "otterbein"), ("c-c", )],
 "posting": [("start", "url"), ("c-o", "jump"), ("tab", "requests|list plants"), ("down", "list tools"), ("up", "list plants"), ("return", ), ("c-j", "200 ok"), ("c-o", ), ("a", "response|body"), ("down", ), ("c-c", )],
 "molerat": [("start", ), ("down", "basil"), ("return", "checked|packed"), ("=on", ), ("return", "packed"), ("bs", ), ("esc", )],
 "dialog": [("start", "apples"), ("down", "bananas"), ("return", "basket"), ("space", "checked|selected|on"), ("down", "bananas"), ("return", "save your basket"), ("right", "no"), ("return", )],
 "zellij": [("start", "apple|search"), ("up", "apricot"), ("up", "banana"), ("=ap", ), ("down", "apple"), ("return", ), ("c-q", )],
}
