# T027 independent rollup totals

The two rollup summaries are actual CLI output over controlled source rows.
The duplicate second execution input repeats `gateway:row-2`; the output shows
the retained source row once, while `launch-2` remains its invocation identity.

## Complete subtotal

- prompt: `10 + 20 + 7 = 37`
- completion: `2 + 2 + 2 = 6`
- requests: `1 + 1 + 1 = 3`
- spend: `0.01 + 0.02 + 0.00 = 0.03`
- unknown usage contributors: `0`; totals complete: `true`
- predecessor: US2 `attempt-1`
- packet gap: US2 selected packet is absent

## Partial subtotal

- prompt known: `13`
- completion, request count, and spend: unknown (`null`, not zero)
- unknown usage contributors: `1`; totals complete: `false`
- predecessor content: attested `baseline` and observed `attempt-1`
- selection: US1 `landed-2`

The complete-subtotal archive was independently verified offline with
`ergane attestation verify`; the partial-subtotal archive also verifies while
reporting its required missing-packet gap.
