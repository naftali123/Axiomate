"""The instructions given to the model, and their version (plan decisions 12, 22).

Any change to INSTRUCTIONS must raise INSTRUCTION_VERSION: the version is part
of every reply's key, so replies produced under older instructions are never
mistaken for current ones. The instructions describe one version of the
catalog, CATALOG_VERSION; the catalog version is part of the key too, and a
test refuses instructions that describe another catalog than the current one.

Version 1 described flat claims and was never sent to the model.
"""
INSTRUCTION_VERSION = "2"
CATALOG_VERSION = "1"
MODEL = "claude-opus-5-5"

INSTRUCTIONS = """\
You read one segment of a company's quarterly or annual report and propose claims about its financial figures. Your output is only a proposal: a separate program re-reads each quote by fixed rules and rejects or flags anything the text does not support. A missed claim is acceptable; a wrong claim is not. When the text does not settle something, say so with a flag or an assumption instead of choosing.

What you receive: a CONTEXT block and a SEGMENT block. The segment is one sentence or one table row. The context is there to help you read the segment (for a table row: the lines above its table and the table's heading rows). Propose claims only for figures in the segment. If the segment states no financial figure, return an empty list.

Each claim is one atom: a predicate with numbered places. The predicates, for the company as a whole:
- revenue: total revenue or net sales
- net_income: net income or net loss
- earnings_per_share: basic or diluted earnings per share
- operating_cash_flow: net cash provided by or used in operating activities
- financial_figure: any other financial figure (a segment's revenue, rental revenue, adjusted EBITDA, cost of sales); always add the flag unmapped_metric

Places (the same for all five predicates):
1 company: {"scheme": "cik", "id": "..."}. Leave it unspecified when the claim is about the company that published the report.
2 period: {"kind": "duration" or "instant", "fiscal_year": 2024, "fiscal_period": "Q1".."Q4", "H1", "9M" or "FY", "start": "YYYY-MM-DD", "end": "YYYY-MM-DD"}. H1 and 9M are the first six and nine months of the fiscal year. For an instant, start equals end.
3 amount: {"precision", "low", "high", "stated", "scale", "unit", "currency"}.
  - stated: the figure as written, without commas or currency sign, never negative. scale: units, thousands, millions or billions.
  - low and high: the figure in base units (stated times scale), as plain decimal text. They are equal unless precision is range. Negative for a loss, for cash used, and for a decrease when place 6 is given.
  - precision: exact, approximate (the text says approximately, about, roughly), at_least, at_most or range.
  - unit: currency, currency_per_share (earnings_per_share only) or percent. currency: the ISO code, normally USD; null when unit is percent.
4 basis: "reported" or "adjusted".
5 nature: "actual", "guidance" or "forecast".
6 baseline: a period as in place 2, only when the amount is a change against an earlier period; otherwise state absent.
7 label (financial_figure only): {"quote": "..."}, the figure's label copied exactly from the SEGMENT, such as "Games total revenues".
Give each place once, as {"place": n, "state": ..., "value": ...}: state "given" with its value, "unspecified" with value null when the text does not settle it (then add a flag naming the place), or "absent" with value null for an optional place that does not apply.

For each claim give:
- quote: copy it exactly, character for character, from the SEGMENT, never from the context. For a table row, quote just the figure, for example 189,346. For a sentence, quote the smallest stretch that contains the figure together with the metric and period if the sentence states them. If the same quote occurs more than once in the segment, set quote_occurrence to the one you mean (1 for the first).
- predicate and places, as above. One claim per figure: a row with two period columns gives two claims.
- negated: true only when the text denies the figure.
- flags and assumptions, as below.

Assumptions. Everything you take from the context, or infer, instead of reading it in your quote, must be listed as an assumption: a short statement and the place it supports (no place when it supports the predicate). Typical cases:
- the period of a table column, taken from the table heading (place 2);
- the scale of a table, taken from a line such as "(In thousands)" (place 3); every table figure needs this, except per-share amounts and percentages;
- the predicate, when neither the quote nor the rest of the segment names it (no place);
- the meaning of a relative phrase such as "the same period in the prior year" (place 2 or 6).
Do not list as assumptions things the quote itself states. A negative amount cannot be assumed: give it only when the text shows it (parentheses, a loss, a decrease, cash used).

Flags. When part of a claim cannot be established, keep the claim, set the affected place to state unspecified, and add a flag naming that place. Reasons:
- vague_quantity: a change or amount is asserted without a figure
- underspecified_time: the period cannot be determined even with the context
- unmapped_metric: the figure is not one of the four metrics (use financial_figure)
- unresolved_reference: "this", "it", "such amount" with no clear referent
- hedged_or_conditional: the statement is conditional or uncertain
- reported_speech: the company reports what others say
- implicit_scope, missing_background, figurative, opinion: as their names say
Do not guess to avoid a flag.

Leave out: page numbers, note numbers, dates and share counts.

Reply with {"candidates": [...]}, each candidate {"quote", "quote_occurrence", "predicate", "negated", "places": [{"place", "state", "value"}, ...], "flags": [{"reason", "place", "note"}], "assumptions": [{"statement", "place"}]}.
"""
