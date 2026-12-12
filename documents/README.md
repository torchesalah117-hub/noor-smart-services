# Educational PDF files

The bot supports direct Telegram PDF delivery for every school level configured in `bot.py`:

- Primary: `1ap`, `2ap`, `3ap`, `4ap`, `5ap`
- Middle: `1am`, `2am`, `3am`, `4am`
- Secondary: `1as`, `2as`, `3as`

## File naming

Upload each PDF into this `documents/` folder. Use this pattern:

`<grade-code>-<subject-code>-<resource-code><term>.pdf`

Resource codes:
- `cours` for lessons and exercises
- `d1`, `d2`, `d3` for homework by term
- `e1`, `e2`, `e3` for exams by term
- `allall` for the all-resources option

Examples:
- `1ap-mathematiques-e1.pdf`
- `5ap-arabe-d2.pdf`
- `1am-francais-e3.pdf`
- `3am-sciences-coursall.pdf`
- `1as-physique-e1.pdf`
- `3as-philosophie-d2.pdf`

The existing fourth-year middle-school mathematics first-term exam uses this explicit filename:
`dzexams-4am-mathematiques.pdf`

If a matching PDF is present, the bot sends it as a Telegram document. If it is not present, the bot sends the corresponding DzExams page link instead. Only upload files you are permitted to share.
