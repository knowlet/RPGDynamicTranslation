# Validate translation files before caching

Base: 83ceac969392e7ea1948652d0b2dd6d06233ddeb.

The documented format is a key-value JSON translation dictionary. JSON parsing
alone also accepts arrays, primitives and dictionaries whose values are not
strings. The loader previously published those values as successful translations.
The translation/rendering path expects strings (including substring operations),
so a malformed file can return non-text data or throw during game UI rendering.
JSON null was even assigned to the cache before Object.keys threw, causing a
failed reload to destroy a previously usable dictionary.

Validate a non-null, non-array object with string values before replacing the
cache. Invalid data follows the existing callback(false) path and leaves the last
usable dictionary intact. Empty dictionaries, empty translated strings, and
Unicode remain valid. A `hasOwnProperty` key is preserved by the loader, but
full-mode lookup still treats it as a method (TypeError): the substring scan
calls the shadowed property. A direct dictionary hit still returns the stored
string. This does not change language selection ordering, dictionary lookup
rules, or options handlers in open PRs #7, #8 and #9.

The installer copies the first suitable project-root JSON file to
`translations/zh.json` and stops searching. It still requires a nonempty
dictionary. Every value must be a string, the same value rule as the loader.
A mixed candidate such as `{"Level":"等級","version":1}` is skipped and the
search continues. `json.load` otherwise accepts `NaN`, `Infinity`, and
`-Infinity`, including when a later duplicate key would leave only a string.
Those tokens are rejected and the search continues, because `JSON.parse`
rejects the original bytes. Ordinary duplicate keys still keep the last value.

Regression: ten invalid shapes failed the new checks on the unchanged base;
two valid controls passed. After the fix all twelve pass, checking both callback
results and preservation of the previous dictionary/working translation.
The tests use the actual plugin loader with synthetic XMLHttpRequest responses,
not game files or external network traffic. The installer regression lists
`{"Level":"等級","version":1}` before a valid dictionary and checks that the
valid file is installed and `TextManager.basic(0)` returns its translation.
